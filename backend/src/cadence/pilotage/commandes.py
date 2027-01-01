"""Ce que le porteur a demandé, relu en base (RP-22, ADR 0025).

L'API consigne chaque demande puis la signale à Temporal. Le signal ne fait qu'accélérer sa
prise en compte : envoyé pendant une panne de Temporal, il est perdu. La base fait foi :

- `lire_commandes` accompagne l'état du budget à chaque tour de `ProjetWorkflow`, donc avant
  tout lancement et sans activité de plus ;
- `projet_arrete` est relu juste avant de choisir le modèle d'une passe et juste avant une
  fusion ;
- hors des sessions, `attendre_reprise` et `attendre_reglages` veillent sur la base pendant
  qu'une planification ou une livraison attend (`veille`).
"""

import hashlib
import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.common import RetryPolicy
from temporalio.exceptions import ApplicationError, ApplicationErrorCategory

from cadence.domaine.etats.modele import ETATS_FINAUX, Etat
from cadence.domaine.etats.table import TRANSITION_LAISSEE_BLOQUEE
from cadence.persistance.cles import ACTIF
from cadence.persistance.modeles import (
    Acces,
    CleAcces,
    Evenement,
    Jalon,
    Projet,
    Session,
    SessionJalon,
)
from cadence.pilotage.types import CommandesPorteur, DemandeSession, RefProjet, VeilleReglages

DEMANDES = {
    "humain.session.abandon_demande": "abandon",
    "humain.session.reprise_demandee": "reprise",
}
"""Demandes sur une session : événement du journal → signal de `SessionWorkflow`."""

TRANSITION = "session.transition"

PAS_ENCORE = "PasEncore"
"""Type de l'erreur d'une veille qui n'a rien vu changer."""

DELAI_SIGNAL_PERDU = timedelta(seconds=30)
"""Une demande plus récente est sans doute en route : son signal n'est pas répété."""

RELECTURE = RetryPolicy(
    initial_interval=timedelta(minutes=5), backoff_coefficient=1.0, maximum_attempts=0
)
"""Interrogation peu fréquente par les relances de l'activité, comme le recommande Temporal :
l'attente n'ajoute rien à l'historique du workflow."""


async def projet_arrete(bd: AsyncSession, projet_id: uuid.UUID) -> bool:
    """Projet en pause, en arrêt d'urgence ou archivé."""
    projet = await bd.scalar(select(Projet).where(Projet.id == projet_id))
    return projet is not None and arrete(projet)


def arrete(projet: Projet) -> bool:
    return projet.pause or projet.arret_urgence or projet.archive_le is not None


async def projet_archive(bd: AsyncSession, projet_id: uuid.UUID) -> bool:
    return (await bd.scalar(select(Projet.archive_le).where(Projet.id == projet_id))) is not None


async def lire_commandes(
    bd: AsyncSession, organisation_id: uuid.UUID, projet_id: uuid.UUID, maintenant: datetime
) -> CommandesPorteur | None:
    projet = await bd.scalar(
        select(Projet).where(Projet.organisation_id == organisation_id, Projet.id == projet_id)
    )
    if projet is None:
        return None
    ouverts = await bd.scalars(
        select(Session.numero)
        .join(SessionJalon, SessionJalon.session_id == Session.id)
        .join(Jalon, Jalon.id == SessionJalon.jalon_id)
        .where(
            Session.organisation_id == organisation_id,
            Session.projet_id == projet_id,
            Jalon.etat != "LEVE",
        )
        .distinct()
    )
    return CommandesPorteur(
        arret=arrete(projet),
        parallelisme_max=projet.parallelisme_max,
        heure_recapitulatif=projet.heure_recapitulatif,
        jalons_ouverts=tuple(sorted(ouverts)),
        demandes=await _demandes_sans_effet(bd, organisation_id, projet_id, maintenant),
    )


async def _demandes_sans_effet(
    bd: AsyncSession, organisation_id: uuid.UUID, projet_id: uuid.UUID, maintenant: datetime
) -> tuple[DemandeSession, ...]:
    """Abandons et reprises demandés qui n'ont encore rien changé : la session n'est pas
    terminée et, pour une reprise, elle est toujours laissée bloquée."""
    lignes = await bd.execute(
        select(Session.numero, Session.etat, Evenement)
        .join(Session, Session.id == Evenement.session_id)
        .where(
            Evenement.organisation_id == organisation_id,
            Evenement.projet_id == projet_id,
            Evenement.type.in_((*DEMANDES, TRANSITION)),
            Session.etat.not_in([e.value for e in ETATS_FINAUX]),
            Session.id.in_(
                select(Evenement.session_id).where(
                    Evenement.organisation_id == organisation_id,
                    Evenement.projet_id == projet_id,
                    Evenement.type.in_(DEMANDES),
                )
            ),
        )
        .order_by(Evenement.xact, Evenement.rang)
    )
    retenues: dict[tuple[str, str], DemandeSession] = {}
    transitions: dict[str, Any] = {}
    for numero, etat, evenement in lignes:
        if evenement.type == TRANSITION:
            transitions[numero] = evenement.donnees.get("transition")
            retenues.pop((numero, "reprise"), None)
            continue
        signal = DEMANDES[evenement.type]
        if evenement.cree_le > maintenant - DELAI_SIGNAL_PERDU:
            continue
        if signal == "reprise" and (
            etat != Etat.BLOQUEE.value or transitions.get(numero) != TRANSITION_LAISSEE_BLOQUEE
        ):
            continue
        retenues[numero, signal] = DemandeSession(evenement.id, numero, signal, evenement.acteur)
    return tuple(retenues.values())


async def empreinte_reglages(bd: AsyncSession, projet_id: uuid.UUID) -> str:
    """Change dès qu'une limite, un budget, un accès ou un niveau accepté du projet change."""
    projet = (
        await bd.execute(
            select(
                Projet.budget_total_eur,
                Projet.budget_mensuel_eur,
                Projet.plafond_passe_eur,
                Projet.niveau_inferieur_accepte_le,
            ).where(Projet.id == projet_id)
        )
    ).one_or_none()
    acces = await bd.execute(
        select(
            Acces.id,
            Acces.modeles,
            Acces.plafond_mensuel_eur,
            Acces.arret_pct,
            CleAcces.quotas,
            CleAcces.secret_ref_id,
            CleAcces.retrait_le,
        )
        .join(CleAcces, CleAcces.id == Acces.cle_id)
        .where(Acces.projet_id == projet_id, ACTIF)
        .order_by(Acces.id)
    )
    lu = (tuple(projet) if projet is not None else (), [tuple(a) for a in acces])
    return hashlib.sha256(repr(lu).encode()).hexdigest()


def _pas_encore(motif: str) -> ApplicationError:
    """Rien de neuf : Temporal relancera la veille. Ni alerte ni pile dans les journaux."""
    return ApplicationError(motif, type=PAS_ENCORE, category=ApplicationErrorCategory.BENIGN)


class ActivitesCommandes:
    def __init__(self, fabrique: async_sessionmaker[AsyncSession]) -> None:
        self.fabrique = fabrique

    @activity.defn(name="attendre_reprise")
    async def attendre_reprise(self, ref: RefProjet) -> None:
        """Réussit quand le projet n'est plus arrêté. Sinon échoue, et Temporal la relance
        (`RELECTURE`)."""
        async with self.fabrique() as bd:
            if await projet_arrete(bd, ref.projet_id):
                raise _pas_encore("projet en pause ou en arrêt d'urgence")

    @activity.defn(name="attendre_restauration")
    async def attendre_restauration(self, ref: RefProjet) -> None:
        """Réussit quand le projet n'est plus archivé (RP-2)."""
        async with self.fabrique() as bd:
            if await projet_archive(bd, ref.projet_id):
                raise _pas_encore("projet archivé")

    @activity.defn(name="attendre_reglages")
    async def attendre_reglages(self, veille: VeilleReglages) -> None:
        """Réussit quand les réglages ne sont plus ceux du dernier choix de modèle."""
        async with self.fabrique() as bd:
            if await empreinte_reglages(bd, veille.projet_id) == veille.empreinte:
                raise _pas_encore("réglages inchangés")

    def toutes(self) -> Sequence[Any]:
        return [self.attendre_reprise, self.attendre_restauration, self.attendre_reglages]
