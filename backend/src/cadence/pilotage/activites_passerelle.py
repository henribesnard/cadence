"""Activités de la passerelle LLM : clé virtuelle de chaque passe et coût mesuré.

`PasseWorkflow` ouvre une clé avant de lancer l'agent (`ouvrir_cle_passe`), relit sa
dépense pendant la passe (`depense_cle_passe`), la révoque à la fin quelle que soit l'issue
(`revoquer_cle_passe` : clé bloquée, tout appel refusé), puis lit le coût mesuré et
supprime la clé (`mesurer_cle_passe`). La clé n'est supprimée qu'après la mesure : son
compteur de dépense en temps réel n'est lisible que tant qu'elle existe. Une passe dont le
modèle ne relève pas d'un accès `cle_api` du projet, ou un worker sans passerelle
configurée, n'a pas de clé : `ouvrir_cle_passe` rend `None`.

Idempotence (reprises de Temporal) : la valeur de la clé est dérivée de l'identifiant de
la passe, donc une seconde ouverture retrouve la clé déjà créée ; une clé déjà révoquée
n'est jamais recréée ; révoquer ou supprimer une clé absente n'est pas une erreur ; les
événements ont
un identifiant fixé par le workflow.

Clé partagée dont toute la marge est déjà promise à d'autres passes : l'activité échoue avec
`MargeReservee`, que Temporal relance jusqu'à ce que la marge se libère. Rien n'est compté comme
un échec de la passe. Seule une limite vraiment consommée la refuse.

Choix : `docs/adr/0015-passerelle-llm.md` et `docs/adr/0033-cles-partagees-entre-projets.md`.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.exceptions import ApplicationError

from cadence.domaine.budgets import GrilleTarifaire, Perimetre, enveloppes
from cadence.notifications.gabarits import FUSEAU_DEFAUT
from cadence.passerelle.client import PASSERELLE_A_METTRE_A_JOUR, ErreurPasserelle, Passerelle
from cadence.passerelle.regles import (
    ConfigurationPasserelleInvalide,
    alias_cle,
    cle_de_passe,
    cout_mesure,
    duree_cle,
    empreinte,
    mesure_complete,
    routes_de_passe,
)
from cadence.persistance.cles import ACTIF
from cadence.persistance.fournisseurs import fournisseur_de, grille_de, nom_servi
from cadence.persistance.modeles import Acces, CleAcces, Evenement, Passe
from cadence.pilotage.activites import ActivitesPersistance
from cadence.pilotage.activites_budget import ActivitesBudget
from cadence.pilotage.types import (
    ACTEUR_ORCHESTRATEUR,
    ClePasse,
    DemandeClePasse,
    EcritureEvenement,
    FermetureCle,
    LectureMesure,
    MesurePasserelle,
)

EVENEMENT_CLE_OUVERTE = "passerelle.cle_ouverte"
EVENEMENT_CLE_REVOQUEE = "passerelle.cle_revoquee"
EVENEMENT_ATTENTE = "passe.en_attente"
"""La passe attend la marge d'une clé partagée."""
EVENEMENT_ATTENTE_FINIE = "passe.attente_finie"

RELANCE_MARGE = timedelta(seconds=30)
"""Délai entre deux lectures de la marge d'une clé partagée."""

DUREE_MAX_MESURE = timedelta(minutes=5)
"""Durée réelle, depuis la révocation, au-delà de laquelle la mesure est rendue telle
quelle, marquée incomplète. Comptée sur l'horloge des activités, pas en nombre de
tentatives : l'intervalle des relances ne dépend alors ni de la politique de relance ni d'un
environnement de test à temps simulé."""

MARGE_JOURNAL = timedelta(days=1)
"""Fenêtre de lecture du journal des dépenses autour de la passe (dates de LiteLLM en UTC)."""


class ClePasseRefusee(ApplicationError):
    """La passerelle refuse la clé de la passe : relancer n'y changerait rien."""

    def __init__(self, message: str) -> None:
        super().__init__(message, type="ClePasseRefusee", non_retryable=True)


async def _verrouiller(bd: AsyncSession, acces: Acces) -> None:
    """Une passe à la fois juge et réserve la marge d'une clé."""
    await bd.execute(select(CleAcces.id).where(CleAcces.id == acces.cle_id).with_for_update())


def _id_attente(demande: DemandeClePasse) -> uuid.UUID:
    """Le même à chaque relance : l'attente ne s'écrit qu'une fois au journal."""
    return uuid.uuid5(demande.evenement_id, EVENEMENT_ATTENTE)


class MargeReservee(ApplicationError):
    """Toute la marge de la clé est promise à des passes en cours : Temporal relance, sans fin."""

    def __init__(self, message: str, relance: timedelta) -> None:
        super().__init__(message, type="MargeReservee", next_retry_delay=relance)


class MesureIncomplete(ApplicationError):
    """Le journal des dépenses n'a pas encore rattrapé la dépense de la clé : à relancer."""

    def __init__(self, message: str) -> None:
        super().__init__(message, type="MesureIncomplete")


def _le_moindre(plafond: Decimal | None, marge: Decimal) -> Decimal:
    return marge if plafond is None else min(plafond, marge)


class ActivitesPasserelle:
    def __init__(
        self,
        fabrique: async_sessionmaker[AsyncSession],
        grille: GrilleTarifaire,
        passerelle: Passerelle | None = None,
        sel: str | None = None,
        relance_marge: timedelta = RELANCE_MARGE,
    ) -> None:
        self.fabrique = fabrique
        self.grille = grille
        self.passerelle = passerelle
        self.sel = sel
        self.relance_marge = relance_marge

    async def _journaliser(
        self,
        bd: AsyncSession,
        ecriture: EcritureEvenement,
    ) -> None:
        # Passe de planification (session 22) : pas de session, l'événement est de projet.
        session_id = (
            await ActivitesPersistance._session_id(
                bd, ecriture.organisation_id, ecriture.projet_id, ecriture.session_numero
            )
            if ecriture.session_numero
            else None
        )
        await ActivitesPersistance._inserer_evenement(bd, ecriture, session_id)

    def _client(self) -> Passerelle:
        if self.passerelle is None:  # pragma: no cover (pas de clé sans passerelle)
            raise ClePasseRefusee("aucune passerelle LLM configurée")
        return self.passerelle

    @activity.defn(name="ouvrir_cle_passe")
    async def ouvrir_cle_passe(self, demande: DemandeClePasse) -> ClePasse | None:
        """Crée la clé virtuelle plafonnée de la passe, si son modèle passe par la passerelle."""
        if self.passerelle is None or not self.sel:
            return None
        async with self.fabrique() as bd:
            acces = await bd.scalar(
                select(Acces).where(
                    Acces.organisation_id == demande.organisation_id,
                    Acces.projet_id == demande.projet_id,
                    Acces.type_acces == "cle_api",
                    Acces.modeles.any_() == demande.modele,
                    ACTIF,
                )
            )
            grille = await grille_de(bd, demande.organisation_id, self.grille)
            fournisseur = (
                await fournisseur_de(bd, demande.organisation_id, acces.fournisseur)
                if acces is not None
                else None
            )
        libre = fournisseur is not None and fournisseur.libre
        if acces is None:
            return None
        if acces.cle.quotas:
            # Les autres projets dépensent sur la même clé : sa marge se juge à l'ouverture, une
            # passe à la fois.
            try:
                async with self.fabrique() as verrou, verrou.begin():
                    await _verrouiller(verrou, acces)
                    partage = await self._part_disponible(verrou, acces, demande)
                    budget = (
                        demande.budget_eur
                        if partage is None
                        else _le_moindre(demande.budget_eur, partage)
                    )
                    return await self._ouvrir(acces, demande, budget, libre, grille)
            except MargeReservee as attente:
                await self._dire_l_attente(acces, demande, attente.message)
                raise
        return await self._ouvrir(acces, demande, demande.budget_eur, libre, grille)

    async def _dire_l_attente(self, acces: Acces, demande: DemandeClePasse, raison: str) -> None:
        """Une seule fois par passe, quel que soit le nombre de relances : l'écran le montre.

        Sous le même verrou que l'ouverture : une tentative abandonnée par Temporal, qui finirait
        après celle qui a ouvert la clé, n'annonce pas une attente déjà terminée."""
        async with self.fabrique() as bd, bd.begin():
            await _verrouiller(bd, acces)
            if await bd.scalar(select(Evenement.id).where(Evenement.id == demande.evenement_id)):
                return
            await self._journaliser(
                bd,
                EcritureEvenement(
                    id=_id_attente(demande),
                    projet_id=demande.projet_id,
                    organisation_id=demande.organisation_id,
                    type=EVENEMENT_ATTENTE,
                    acteur=ACTEUR_ORCHESTRATEUR,
                    horodatage=datetime.now(UTC),
                    donnees={"acces": acces.nom, "raison": raison},
                    session_numero=demande.session_numero,
                    passe_id=demande.passe_id,
                ),
            )

    async def _part_disponible(
        self, bd: AsyncSession, acces: Acces, demande: DemandeClePasse
    ) -> Decimal | None:
        """Ce qui reste des limites en euros de la clé, une fois comptées les dépenses de tous ses
        projets et ce que leurs passes en cours peuvent encore dépenser. `None` : cette clé n'a
        qu'un projet, dont l'ordonnancement a déjà compté les passes.

        Les passes en cours d'abord, les dépenses ensuite : une passe qui se termine entre les deux
        lectures compte deux fois un instant, jamais zéro."""
        ailleurs = await bd.scalar(
            select(Acces.id)
            .where(Acces.cle_id == acces.cle_id, Acces.projet_id != acces.projet_id)
            .limit(1)
        )
        if ailleurs is None:
            return None
        deja = await bd.scalar(
            select(Evenement.donnees["budget_eur"].astext).where(
                Evenement.organisation_id == acces.organisation_id,
                Evenement.id == demande.evenement_id,
            )
        )
        if deja is not None:  # reprise de l'activité : la part de cette passe est déjà fixée
            return Decimal(deja)
        en_cours = list(
            await bd.scalars(
                select(Evenement.donnees["budget_eur"].astext)
                .join(Passe, Passe.id == Evenement.passe_id)
                .join(
                    Acces,
                    (Acces.projet_id == Evenement.projet_id)
                    & (Acces.nom == Evenement.donnees["acces"].astext),
                )
                .where(
                    Evenement.organisation_id == acces.organisation_id,
                    Evenement.type == EVENEMENT_CLE_OUVERTE,
                    Passe.etat == "EN_COURS",
                    Acces.cle_id == acces.cle_id,
                )
            )
        )
        reserve = sum((Decimal(b) for b in en_cours if b is not None), Decimal(0))
        # La passe a pu attendre des heures : les fenêtres se jugent maintenant.
        maintenant = max(demande.instant, datetime.now(UTC))
        donnees = await ActivitesBudget(self.fabrique, self.grille).lire(
            demande.organisation_id, demande.projet_id, maintenant
        )
        marges = [
            e.plafond - e.consomme
            for e in enveloppes(
                donnees.plafonds,
                donnees.depenses,
                maintenant,
                ZoneInfo(FUSEAU_DEFAUT),
            )
            if e.perimetre is Perimetre.QUOTA and e.concerne(acces.nom, demande.modele)
        ]
        if not marges:
            return None
        marge = min(marges)
        if marge <= 0:
            raise ClePasseRefusee(f"la limite de la clé « {acces.nom} » est atteinte")
        libre = marge - reserve
        # Une part rognée par les autres couperait la passe en plein travail : elle attend.
        if libre <= 0 or libre < _le_moindre(demande.budget_eur, marge):
            raise MargeReservee(
                f"D'autres passes ont réservé la limite de la clé « {acces.nom} » : il n'en reste "
                "pas assez. Celle-ci partira seule dès que l'une d'elles sera finie. "
                "Pour les mener ensemble, réglez un plafond par passe.",
                self.relance_marge,
            )
        return libre

    async def _ouvrir(
        self,
        acces: Acces,
        demande: DemandeClePasse,
        budget_eur: Decimal | None,
        libre: bool,
        grille: GrilleTarifaire,
    ) -> ClePasse:
        assert self.passerelle is not None and self.sel is not None  # noqa: S101
        cle = cle_de_passe(self.sel, demande.passe_id)
        trace = empreinte(cle)
        alias = alias_cle(demande.passe_id)
        modele = nom_servi(acces, demande.modele)
        if modele is None:
            raise ClePasseRefusee(f"la clé de l'accès « {acces.nom} » a été retirée")
        try:
            etat = await self.passerelle.etat_cle(trace)
            if etat is None:
                if modele not in await self.passerelle.modeles_servis():
                    # Choisi pendant que la passerelle ne répondait pas : la raison, sans attendre
                    # que chaque appel de l'agent soit refusé.
                    raise ClePasseRefusee(
                        f"la passerelle des clés d'API ne sert pas encore « {demande.modele} » "
                        f"pour l'accès « {acces.nom} » : voyez son état dans les Réglages"
                    )
                if libre and not await self.passerelle.garde_active():
                    # Sans attendre la synchronisation, qui l'ôte dans les cinq minutes.
                    raise ClePasseRefusee(PASSERELLE_A_METTRE_A_JOUR)
                await self.passerelle.creer_cle(
                    cle,
                    alias,
                    modele,
                    budget_eur,
                    duree_cle(demande.duree_max),
                    {
                        "organisation": str(demande.organisation_id),
                        "projet": str(demande.projet_id),
                        "session": demande.session_numero,
                        "passe": str(demande.passe_id),
                    },
                    routes_de_passe(modele),
                )
            elif etat.statut != "active":
                # Reprise après la révocation : une clé révoquée ne renaît jamais.
                raise ClePasseRefusee(f"clé {alias} déjà {etat.statut} : elle n'est pas recréée")
        except ErreurPasserelle as erreur:
            raise ClePasseRefusee(str(erreur)) from None
        ouverte = ClePasse(
            passe_id=demande.passe_id,
            alias=alias,
            empreinte=trace,
            acces=acces.nom,
            modele=demande.modele,
            modele_passerelle=modele,
            budget_eur=budget_eur,
            ouverte_le=demande.instant,
            tarif=grille.confirmes.get((acces.fournisseur, demande.modele)),
        )
        async with self.fabrique() as bd, bd.begin():
            await self._journaliser(
                bd,
                EcritureEvenement(
                    id=demande.evenement_id,
                    projet_id=demande.projet_id,
                    organisation_id=demande.organisation_id,
                    type=EVENEMENT_CLE_OUVERTE,
                    acteur=ACTEUR_ORCHESTRATEUR,
                    horodatage=demande.instant,
                    donnees={
                        "alias": alias,
                        "acces": acces.nom,
                        "modele": modele,
                        "budget_eur": f"{budget_eur:f}" if budget_eur is not None else None,
                    },
                    session_numero=demande.session_numero,
                    passe_id=demande.passe_id,
                ),
            )
            attente = _id_attente(demande)
            if await bd.scalar(select(Evenement.id).where(Evenement.id == attente)) is not None:
                await self._journaliser(
                    bd,
                    EcritureEvenement(
                        id=uuid.uuid5(attente, EVENEMENT_ATTENTE_FINIE),
                        projet_id=demande.projet_id,
                        organisation_id=demande.organisation_id,
                        type=EVENEMENT_ATTENTE_FINIE,
                        acteur=ACTEUR_ORCHESTRATEUR,
                        horodatage=datetime.now(UTC),
                        donnees={"acces": acces.nom},
                        session_numero=demande.session_numero,
                        passe_id=demande.passe_id,
                    ),
                )
        return ouverte

    @activity.defn(name="depense_cle_passe")
    async def depense_cle_passe(self, cle: ClePasse) -> Decimal | None:
        """Dépense déjà comptée par la passerelle pour la clé (euros, grille de Cadence)."""
        try:
            etat = await self._client().etat_cle(cle.empreinte)
        except ErreurPasserelle as erreur:
            raise ClePasseRefusee(str(erreur)) from None
        return etat.depense_courante if etat is not None else None

    @activity.defn(name="revoquer_cle_passe")
    async def revoquer_cle_passe(self, fermeture: FermetureCle) -> datetime:
        """Révoque la clé (bloquée : tout appel refusé ; idempotent) et le consigne.

        Rend l'instant réel de la révocation (horloge du worker), gardé dans l'historique :
        il borne la durée de la mesure (`DUREE_MAX_MESURE`).
        """
        try:
            supprimee = await self._client().bloquer_cle(fermeture.cle.empreinte)
        except ErreurPasserelle as erreur:
            raise ClePasseRefusee(str(erreur)) from None
        async with self.fabrique() as bd, bd.begin():
            await self._journaliser(
                bd,
                EcritureEvenement(
                    id=fermeture.evenement_id,
                    projet_id=fermeture.projet_id,
                    organisation_id=fermeture.organisation_id,
                    type=EVENEMENT_CLE_REVOQUEE,
                    acteur=ACTEUR_ORCHESTRATEUR,
                    horodatage=fermeture.instant,
                    donnees={"alias": fermeture.cle.alias, "deja_revoquee": not supprimee},
                    session_numero=fermeture.session_numero,
                    passe_id=fermeture.cle.passe_id,
                ),
            )
        return datetime.now(UTC)

    @activity.defn(name="mesurer_cle_passe")
    async def mesurer_cle_passe(self, lecture: LectureMesure) -> MesurePasserelle:
        """Jetons et coût de la passe, depuis le journal des dépenses ; puis suppression.

        Le coût est recalculé par Cadence (jetons fois grille, `Decimal`). Tant que le journal
        ne couvre pas la dépense temps réel de la clé (écriture par lots de LiteLLM),
        l'activité échoue et Temporal la relance ; après `DUREE_MAX_MESURE` depuis la révocation, la
        mesure est rendue telle quelle (`complete=False`). La clé, déjà révoquée, est
        supprimée une fois mesurée.
        """
        client = self._client()
        cle = lecture.cle
        try:
            etat = await client.etat_cle(cle.empreinte)
            appels = await client.appels(
                cle.empreinte, cle.ouverte_le - MARGE_JOURNAL, lecture.fin + MARGE_JOURNAL
            )
        except ErreurPasserelle as erreur:
            raise ClePasseRefusee(str(erreur)) from None
        depense = etat.depense_courante if etat is not None else Decimal(0)
        complete = mesure_complete(appels, depense)
        ecoule = datetime.now(UTC) - (lecture.revoquee_le or datetime.now(UTC))
        if not complete and ecoule < DUREE_MAX_MESURE:
            raise MesureIncomplete(
                f"journal des dépenses de {cle.alias} incomplet : écriture par lots en cours"
            )
        try:
            mesure = cout_mesure(appels, cle.modele, self.grille, cle.tarif)
            await client.supprimer_cle(cle.alias)
        except (ConfigurationPasserelleInvalide, ErreurPasserelle) as erreur:
            raise ClePasseRefusee(str(erreur)) from None
        return MesurePasserelle(
            cout_eur=mesure.cout_eur,
            jetons_entree=mesure.jetons_entree,
            jetons_sortie=mesure.jetons_sortie,
            nb_appels=mesure.nb_appels,
            acces=cle.acces,
            depense_passerelle=depense,
            complete=complete,
        )

    def toutes(self) -> list[Any]:
        return [
            self.ouvrir_cle_passe,
            self.depense_cle_passe,
            self.revoquer_cle_passe,
            self.mesurer_cle_passe,
        ]
