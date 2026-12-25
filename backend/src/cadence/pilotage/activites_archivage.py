"""Activités de l'archivage d'un projet (RP-2, ADR 0026) : arrêter le travail, retenir GitHub."""

import asyncio
import uuid
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.service import RPCError, RPCStatusCode

from cadence.domaine.etats.modele import TypePasse
from cadence.github.depot import Depot
from cadence.persistance.identifiants import uuid7_depuis
from cadence.persistance.modeles import Acces, Cloture, Passe, Plan, Projet, Session
from cadence.pilotage.activites import ActivitesPersistance
from cadence.pilotage.archivage import SIGNAL_ARRET
from cadence.pilotage.regles import (
    id_essai_acces,
    id_passe,
    id_passe_finale,
    id_passe_planification,
    id_protection,
)
from cadence.pilotage.types import ACTEUR_ORCHESTRATEUR, BilanArret, EcritureEvenement, RefProjet

INTERVALLE = timedelta(seconds=2)
CALME = timedelta(seconds=30)
"""Sans passe en cours pendant ce temps : une passe choisie juste avant l'archivage met quelques
secondes à être consignée, et serait manquée par une seule lecture."""
PATIENCE = timedelta(minutes=10)
"""Au plus, pour les passes déjà signalées. Celle dont l'agent avait fini (conteneur arrêté, clé
révoquée) peut attendre la restauration pour écrire sur GitHub."""


ECRITURES = frozenset(
    {
        "preparer_branche",
        "passer_pr_prete",
        "ouvrir_pr",
        "fusionner",
        "creer_tag",
        "publier_non_verifies",
        "ecrire_sur_main",
        "modifier_sur_main",
        "ouvrir_issue_escalade",
        "proteger",
    }
)
"""Méthodes de `Depot` qui écrivent sur GitHub (complétude vérifiée par un essai)."""


class _DepotRetenu:
    """Dépôt dont les écritures attendent la restauration du projet archivé qui le porte.

    L'activité échoue et Temporal la relance (`RELANCES`, une minute au plus entre deux) : elle
    s'exécute telle quelle après la restauration, sans rien perdre ni refaire."""

    def __init__(self, depot: Depot, nom: str, fabrique: async_sessionmaker[AsyncSession]) -> None:
        self._depot, self._nom, self._fabrique = depot, nom, fabrique

    def __getattr__(self, attribut: str) -> Any:
        methode = getattr(self._depot, attribut)
        if attribut not in ECRITURES:
            return methode

        async def retenue(*args: Any, **kwargs: Any) -> Any:
            async with self._fabrique() as bd:
                archives = list(
                    await bd.scalars(
                        select(Projet.archive_le.is_not(None)).where(Projet.depot == self._nom)
                    )
                )
            if archives and all(archives):
                raise ApplicationError("projet archivé : écriture GitHub retenue")
            return await methode(*args, **kwargs)

        return retenue


def retenir_les_ecritures(
    depots: Callable[[str], Depot], fabrique: async_sessionmaker[AsyncSession]
) -> Callable[[str], Depot]:
    return lambda nom: cast(Depot, _DepotRetenu(depots(nom), nom, fabrique))


class ActivitesArchivage:
    def __init__(
        self,
        fabrique: async_sessionmaker[AsyncSession],
        intervalle: timedelta = INTERVALLE,
        calme: timedelta = CALME,
        patience: timedelta = PATIENCE,
    ) -> None:
        self.fabrique = fabrique
        self.intervalle = intervalle
        self.calme = calme
        self.patience = patience

    @activity.defn(name="arreter_travail")
    async def arreter_travail(self, ref: RefProjet) -> BilanArret:
        """Arrête les passes jusqu'à ce qu'aucune ne tourne, puis le consigne une fois.

        Idempotente : une relance reprend la lecture, un arrêt déjà demandé ne change rien."""
        async with self.fabrique() as bd:
            projet = await bd.get(Projet, ref.projet_id)
            if projet is None or projet.organisation_id != ref.organisation_id:
                raise ApplicationError("projet introuvable", non_retryable=True)
            acces = list(await bd.scalars(select(Acces.id).where(Acces.projet_id == ref.projet_id)))
            archive_le = projet.archive_le
        if archive_le is None:
            # L'écriture de l'API n'est pas encore visible, ou n'a pas abouti.
            if activity.info().attempt < 5:
                raise ApplicationError("archivage pas encore enregistré")
            return BilanArret(restaure=True)
        for cible in (id_protection(ref.projet_id), *(id_essai_acces(a) for a in acces)):
            await self._joindre(cible, None)
        arretees: set[str] = set()
        calme = timedelta(0)
        limite = asyncio.get_running_loop().time() + self.patience.total_seconds()
        while calme < self.calme and asyncio.get_running_loop().time() < limite:
            async with self.fabrique() as bd:
                if not await self._archive(bd, ref.projet_id):
                    return BilanArret(len(arretees), restaure=True)
                en_cours = await self._passes_en_cours(bd, ref.projet_id)
            vivantes = [p for p in en_cours if await self._joindre(p, SIGNAL_ARRET)]
            arretees.update(vivantes)
            calme = timedelta(0) if vivantes else calme + self.intervalle
            activity.heartbeat(len(arretees))
            await asyncio.sleep(self.intervalle.total_seconds())
        # Identifiant tiré de l'instant d'archivage : une relance ne l'écrit pas deux fois.
        async with self.fabrique() as bd, bd.begin():
            await ActivitesPersistance._inserer_evenement(
                bd,
                EcritureEvenement(
                    id=uuid7_depuis(
                        int(archive_le.timestamp() * 1000), 0, ref.projet_id.int & (2**62 - 1)
                    ),
                    projet_id=ref.projet_id,
                    organisation_id=ref.organisation_id,
                    type="projet.archive",
                    acteur=ACTEUR_ORCHESTRATEUR,
                    horodatage=datetime.now(UTC),
                    donnees={"passes_arretees": len(arretees)},
                ),
                None,
            )
        return BilanArret(len(arretees))

    @staticmethod
    async def _archive(bd: AsyncSession, projet_id: uuid.UUID) -> bool:
        return (
            await bd.scalar(select(Projet.archive_le).where(Projet.id == projet_id))
        ) is not None

    @staticmethod
    async def _passes_en_cours(bd: AsyncSession, projet_id: uuid.UUID) -> Iterable[str]:
        """Workflows des passes consignées en cours : session, planification, recette finale."""
        livraison = (
            select(func.max(Cloture.numero))
            .where(Cloture.projet_id == projet_id, Cloture.plan_id == Passe.plan_id)
            .scalar_subquery()
        )
        lignes = await bd.execute(
            select(Passe.type, Passe.numero, Session.numero, Plan.version, livraison)
            .outerjoin(Session, Session.id == Passe.session_id)
            .outerjoin(Plan, Plan.id == Passe.plan_id)
            .where(
                Passe.etat == "EN_COURS",
                (Session.projet_id == projet_id) | (Plan.projet_id == projet_id),
            )
        )
        cibles = []
        for type_, numero, session, version, derniere in lignes:
            if session is not None:
                cibles.append(id_passe(projet_id, session, numero))
            elif type_ == TypePasse.PLANIFICATION.value:
                cibles.append(id_passe_planification(projet_id, version, numero))
            else:
                cibles.append(id_passe_finale(projet_id, derniere, numero))
        return cibles

    @staticmethod
    async def _joindre(workflow_id: str, signal: str | None) -> bool:
        """Signale (ou annule, sans signal) ; faux si le workflow ne tourne plus."""
        poignee = activity.client().get_workflow_handle(workflow_id)
        try:
            await (poignee.signal(signal) if signal is not None else poignee.cancel())
        except RPCError as erreur:
            if erreur.status is RPCStatusCode.NOT_FOUND:
                return False
            raise
        return True

    def toutes(self) -> Sequence[Any]:
        return [self.arreter_travail]
