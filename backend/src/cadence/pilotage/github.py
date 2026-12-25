"""Webhooks GitHub et réconciliation, convertis en signaux Temporal (`spec` § 3.6).

**Réception d'un webhook** (`recevoir_livraison`, appelée par l'API) : signature vérifiée,
puis démarrage de `LivraisonGitHubWorkflow` avec l'identifiant `github-livraison-{X-GitHub-
Delivery}` et la politique `REJECT_DUPLICATE` : une livraison rejouée (relivraison manuelle
depuis GitHub, double envoi) se heurte à l'identifiant déjà pris et n'a **aucun** effet
supplémentaire. Le workflow confie le traitement à l'activité `traiter_livraison`, relancée
par Temporal en cas d'échec : la livraison n'est pas perdue si le worker tombe.

**Approbation du plan** (session 22) : une revue « Approve » sur une PR `plan/vN`, par un
auteur de la liste blanche, devient la mise à jour `approuver` de `PlanificationWorkflow`.

**Changement de spécification** (session 23) : une poussée sur la branche par défaut qui
touche le dossier de la spécification enregistre une nouvelle version de la spécification
et, si le projet a un plan, signale la planification (`signaler_specification`).

**Effet** : une PR, un commit ou une CI qui change sur `session/*` → signal `ci_changee` à
`session-{projet}-{numero}` (la session relit elle-même ses faits ; le webhook ne transporte
aucune décision) ; un `/choix X` sur une issue d'escalade → mise à jour `repondre` de
`EscaladeWorkflow` si l'auteur est sur la liste blanche, sinon commande ignorée et journalisée.

**Réconciliation** (`ReconciliationWorkflow`, `reconciliation-github-{projet}`) : toutes les
10 minutes (minuterie durable), relit l'état des PR ouvertes et de leurs checks et signale les
sessions dont l'état a changé depuis le passage précédent, au cas où un webhook serait perdu
(GitHub ne relivre pas tout seul). `continue_as_new` borne son historique.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from temporalio import activity, workflow
from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode

with workflow.unsafe.imports_passed_through():
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from cadence.domaine.changement_specification import (
        DOSSIER_SPECIFICATION_DEFAUT,
        doit_replanifier,
        specification_touchee,
    )
    from cadence.github.client import DepotGitHub
    from cadence.github.commandes import auteur_autorise
    from cadence.github.webhooks import (
        ApprobationParRevue,
        EtatDepotChange,
        Ignoree,
        Livraison,
        LivraisonRefusee,
        PousseeBrancheParDefaut,
        ReponseParIssue,
        lire_livraison,
        numero_de_branche,
        traduire,
    )
    from cadence.observabilite import metriques
    from cadence.persistance.modeles import Evenement, Plan, Projet, Specification
    from cadence.pilotage.escalade import ReponseRefusee, repondre_escalade
    from cadence.pilotage.journal import nouvel_id
    from cadence.pilotage.passe import COURTE, RELANCES
    from cadence.pilotage.planification import (
        ApprobationRefusee,
        approuver_plan,
        signaler_specification,
    )
    from cadence.pilotage.regles import en_json, id_planification, id_session
    from cadence.pilotage.types import (
        CATALOGUE_ORGANISATION,
        DemandeApprobation,
        EntreePlanification,
        Reglages,
        ReponseEscalade,
    )

INTERVALLE_RECONCILIATION = timedelta(minutes=10)
TOURS_AVANT_CONTINUE_AS_NEW = 144
"""Un jour de réconciliation par exécution, puis `continue_as_new` (historique borné)."""


def id_livraison(identifiant: str) -> str:
    return f"github-livraison-{identifiant}"


def id_reconciliation(projet_id: uuid.UUID) -> str:
    return f"reconciliation-github-{projet_id}"


@dataclass(frozen=True)
class LivraisonRecue:
    identifiant: str
    evenement: str
    action: str | None
    depot: str | None
    charge: dict[str, Any] = field(repr=False)
    recue_le: datetime | None = None


@dataclass(frozen=True)
class TraitementLivraison:
    livraison: LivraisonRecue
    evenement_id: uuid.UUID


@dataclass(frozen=True)
class BilanLivraison:
    """Ce que la livraison a produit ; `effet` : signal, reponse, approbation,
    planification, refusee, ignoree."""

    effet: str
    motif: str = ""
    cible: str | None = None


@dataclass(frozen=True)
class EntreeReconciliation:
    projet_id: uuid.UUID
    etats: dict[str, str] = field(default_factory=dict)
    intervalle: timedelta = INTERVALLE_RECONCILIATION


@dataclass(frozen=True)
class DemandeReconciliation:
    projet_id: uuid.UUID
    etats: dict[str, str]


@dataclass(frozen=True)
class ResultatReconciliation:
    etats: dict[str, str]
    signalees: list[str]


@dataclass(frozen=True)
class ParametresGitHub:
    """Réglages du traitement des webhooks (lus dans la configuration)."""

    login_orchestrateur: str
    auteurs_autorises: tuple[str, ...] = ()


# --- Côté API : réception ----------------------------------------------------------------


@dataclass(frozen=True)
class Accuse:
    """Réponse à rendre à GitHub : code HTTP et texte court (jamais de donnée reçue)."""

    code: int
    message: str


async def recevoir_livraison(
    client: Client,
    file_de_taches: str,
    secret: str,
    entetes: dict[str, str],
    corps: bytes,
    maintenant: datetime | None = None,
) -> Accuse:
    """Vérifie la livraison et démarre son traitement durable ; idempotent par livraison.

    Rend 401 si la signature est invalide (rien n'est démarré), 400 si la livraison est
    illisible, 202 si elle est prise en charge, 200 si elle l'a déjà été (doublon).
    """
    try:
        livraison: Livraison = lire_livraison(secret, entetes, corps)
    except LivraisonRefusee as refus:
        return Accuse(refus.code, str(refus))
    recue = LivraisonRecue(
        livraison.identifiant,
        livraison.evenement,
        livraison.action,
        livraison.depot,
        livraison.charge,
        maintenant,
    )
    try:
        await client.start_workflow(
            LivraisonGitHubWorkflow.run,
            recue,
            id=id_livraison(livraison.identifiant),
            task_queue=file_de_taches,
            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
        )
    except WorkflowAlreadyStartedError:
        return Accuse(200, "livraison déjà reçue")
    return Accuse(202, "livraison prise en charge")


# --- Workflows -----------------------------------------------------------------------------


@workflow.defn(name="LivraisonGitHubWorkflow")
class LivraisonGitHubWorkflow:
    @workflow.run
    async def run(self, livraison: LivraisonRecue) -> BilanLivraison:
        bilan: BilanLivraison = await workflow.execute_activity(
            "traiter_livraison",
            TraitementLivraison(livraison, nouvel_id(0)),
            result_type=BilanLivraison,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        return bilan


@workflow.defn(name="ReconciliationWorkflow")
class ReconciliationWorkflow:
    @workflow.run
    async def run(self, entree: EntreeReconciliation) -> None:
        etats = dict(entree.etats)
        for _ in range(TOURS_AVANT_CONTINUE_AS_NEW):
            resultat: ResultatReconciliation = await workflow.execute_activity(
                "reconcilier",
                DemandeReconciliation(entree.projet_id, etats),
                result_type=ResultatReconciliation,
                start_to_close_timeout=COURTE * 5,
                retry_policy=RELANCES,
            )
            etats = resultat.etats
            await workflow.sleep(entree.intervalle)
        workflow.continue_as_new(EntreeReconciliation(entree.projet_id, etats, entree.intervalle))


# --- Activités -----------------------------------------------------------------------------


def changements(avant: dict[str, str], apres: dict[str, str]) -> list[str]:
    """Branches dont l'état a changé (nouvelles comprises), triées ; pur."""
    return sorted(b for b, etat in apres.items() if avant.get(b) != etat)


class ActivitesGitHub:
    """Traitement des livraisons et réconciliation (base, Temporal et GitHub)."""

    def __init__(
        self,
        fabrique: async_sessionmaker[AsyncSession],
        client: Client,
        depots: Callable[[str], DepotGitHub],
        parametres: ParametresGitHub,
    ) -> None:
        self.fabrique = fabrique
        self.client = client
        self.depots = depots
        self.parametres = parametres

    async def _projet(self, depot: str) -> Projet | None:
        async with self.fabrique() as bd:
            projet: Projet | None = await bd.scalar(
                select(Projet)
                # Un projet archivé ne réagit plus à son dépôt (RP-2).
                .where(Projet.depot == depot, Projet.archive_le.is_(None))
                .order_by(Projet.cree_le.desc())
            )
            return projet

    async def _journaliser(
        self,
        evenement_id: uuid.UUID,
        projet: Projet,
        type_evenement: str,
        acteur: str,
        donnees: dict[str, Any],
    ) -> None:
        async with self.fabrique() as bd, bd.begin():
            await bd.execute(
                insert(Evenement)
                .values(
                    id=evenement_id,
                    organisation_id=projet.organisation_id,
                    projet_id=projet.id,
                    type=type_evenement,
                    acteur=acteur,
                    donnees=en_json(donnees),
                )
                .on_conflict_do_nothing(index_elements=[Evenement.id])
            )

    async def _signaler(self, projet_id: uuid.UUID, numero: str) -> bool:
        """Signal `ci_changee` à la session ; faux si elle ne tourne pas (rien à faire)."""
        try:
            await self.client.get_workflow_handle(id_session(projet_id, numero)).signal(
                "ci_changee"
            )
        except RPCError as erreur:
            if erreur.status is RPCStatusCode.NOT_FOUND:
                return False
            raise
        return True

    @activity.defn(name="traiter_livraison")
    async def traiter_livraison(self, traitement: TraitementLivraison) -> BilanLivraison:
        """Traite la livraison, puis mesure son retard depuis la réception (`spec` § 2.10)."""
        bilan = await self._traiter(traitement)
        recue = traitement.livraison
        if recue.recue_le is not None:
            retard = datetime.now(UTC) - recue.recue_le
            metriques.retard_webhook(recue.evenement, retard.total_seconds())
        return bilan

    async def _traiter(self, traitement: TraitementLivraison) -> BilanLivraison:
        recue = traitement.livraison
        livraison = Livraison(
            recue.identifiant, recue.evenement, recue.action, recue.depot, recue.charge
        )
        intention = traduire(livraison, self.parametres.login_orchestrateur)
        if isinstance(intention, Ignoree):
            return BilanLivraison("ignoree", intention.motif)
        projet = await self._projet(intention.depot)
        if projet is None:
            return BilanLivraison("ignoree", "dépôt d'aucun projet")
        base = {"livraison": recue.identifiant, "evenement_github": recue.evenement}
        if isinstance(intention, EtatDepotChange):
            cible = id_session(projet.id, intention.session_numero)
            if not await self._signaler(projet.id, intention.session_numero):
                return BilanLivraison("ignoree", "session sans workflow en cours", cible)
            await self._journaliser(
                traitement.evenement_id,
                projet,
                "github.signal",
                "github",
                {**base, "branche": intention.branche, "signal": "ci_changee"},
            )
            return BilanLivraison("signal", "ci_changee", cible)
        if isinstance(intention, ApprobationParRevue):
            return await self._approuver(traitement, projet, intention, base)
        if isinstance(intention, PousseeBrancheParDefaut):
            return await self._specification(traitement, projet, intention, base)
        return await self._repondre(traitement, projet, intention, base)

    async def _approuver(
        self,
        traitement: TraitementLivraison,
        projet: Projet,
        intention: ApprobationParRevue,
        base: dict[str, Any],
    ) -> BilanLivraison:
        """Revue « Approve » sur la PR `[PLAN]` : mise à jour `approuver` de la planification
        si l'auteur est sur la liste blanche (session 22)."""
        donnees = {
            **base,
            "branche": intention.branche,
            "pr": intention.pr_numero,
            "auteur": intention.auteur,
        }
        if not auteur_autorise(intention.auteur, self.parametres.auteurs_autorises):
            await self._journaliser(
                traitement.evenement_id,
                projet,
                "github.approbation_ignoree",
                "github",
                {**donnees, "motif": "auteur hors liste blanche"},
            )
            return BilanLivraison("ignoree", "auteur hors liste blanche")
        try:
            resultat = await approuver_plan(
                self.client,
                projet.id,
                DemandeApprobation(f"github:{intention.auteur}", "revue_github", intention.branche),
            )
        except ApprobationRefusee as refus:
            await self.depots(projet.depot).commenter(
                intention.pr_numero, f"Approbation non prise en compte : {refus}"
            )
            await self._journaliser(
                traitement.evenement_id,
                projet,
                "github.approbation_refusee",
                "github",
                {**donnees, "motif": str(refus)},
            )
            return BilanLivraison("refusee", str(refus))
        if resultat is None:
            return BilanLivraison("ignoree", "aucune planification en cours")
        return BilanLivraison("approbation", f"plan v{resultat.version} approuvé")

    async def _specification(
        self,
        traitement: TraitementLivraison,
        projet: Projet,
        intention: PousseeBrancheParDefaut,
        base: dict[str, Any],
    ) -> BilanLivraison:
        """Poussée sur la branche par défaut (session 23) : nouvelle version de la
        spécification si son dossier a changé, puis planification (différentielle)."""
        async with self.fabrique() as bd:
            derniere = await bd.scalar(
                select(Specification)
                .where(
                    Specification.organisation_id == projet.organisation_id,
                    Specification.projet_id == projet.id,
                )
                .order_by(Specification.version.desc())
                .limit(1)
            )
        dossier = derniere.chemin if derniere is not None else DOSSIER_SPECIFICATION_DEFAUT
        if intention.chemins_connus:
            touchee = specification_touchee(intention.chemins, dossier)
        else:
            depot = self.depots(projet.depot)
            touchee = await depot.lire_dossier(intention.avant, dossier) != (
                await depot.lire_dossier(intention.apres, dossier)
            )
        if not touchee:
            return BilanLivraison("ignoree", "spécification inchangée")
        async with self.fabrique() as bd, bd.begin():
            existante = await bd.scalar(
                select(Specification).where(
                    Specification.organisation_id == projet.organisation_id,
                    Specification.projet_id == projet.id,
                    Specification.commit_sha == intention.apres,
                )
            )
            if existante is None:
                existante = Specification(
                    organisation_id=projet.organisation_id,
                    projet_id=projet.id,
                    version=(derniere.version + 1) if derniere is not None else 1,
                    commit_sha=intention.apres,
                    chemin=dossier,
                )
                bd.add(existante)
                await bd.flush()
            elif await bd.scalar(
                select(Plan.id).where(Plan.specification_id == existante.id).limit(1)
            ):
                # Commit des retours du porteur (session 29) ou livraison répétée : cette
                # version a déjà sa planification.
                return BilanLivraison(
                    "ignoree", f"spécification v{existante.version} déjà planifiée"
                )
            version = existante.version
            etats_plans = list(
                await bd.scalars(
                    select(Plan.etat).where(
                        Plan.organisation_id == projet.organisation_id,
                        Plan.projet_id == projet.id,
                    )
                )
            )
        replanifier = doit_replanifier(etats_plans)
        await self._journaliser(
            traitement.evenement_id,
            projet,
            "specification.detectee",
            "github",
            {
                **base,
                "version": version,
                "commit": intention.apres,
                "dossier": dossier,
                "planification": replanifier,
            },
        )
        if not replanifier:
            return BilanLivraison("ignoree", f"spécification v{version} enregistrée, aucun plan")
        await signaler_specification(
            self.client,
            activity.info().task_queue,
            EntreePlanification(
                projet_id=projet.id,
                organisation_id=projet.organisation_id,
                depot=projet.depot,
                projet_nom=projet.nom,
                # Comme l'API : catalogue de l'organisation, jamais les agents simulés.
                adaptateur=CATALOGUE_ORGANISATION,
                parallelisme_max=projet.parallelisme_max,
                recettes_max=projet.recettes_max,
                plafond_passe_eur=projet.plafond_passe_eur,
                # R2 (pilote réel) : l'heure du récapitulatif suit le projet.
                reglages=Reglages(heure_recapitulatif=projet.heure_recapitulatif),
            ),
            version,
        )
        return BilanLivraison(
            "planification", f"spécification v{version}", id_planification(projet.id)
        )

    async def _repondre(
        self,
        traitement: TraitementLivraison,
        projet: Projet,
        intention: ReponseParIssue,
        base: dict[str, Any],
    ) -> BilanLivraison:
        if intention.projet_id != projet.id:
            return BilanLivraison("ignoree", "issue d'un autre projet")
        donnees = {
            **base,
            "issue": intention.issue_numero,
            "escalade": intention.escalade_id,
            "auteur": intention.auteur,
            "choix": intention.commande.choix,
        }
        if not auteur_autorise(intention.auteur, self.parametres.auteurs_autorises):
            await self._journaliser(
                traitement.evenement_id,
                projet,
                "github.commande_ignoree",
                "github",
                {**donnees, "motif": "auteur hors liste blanche"},
            )
            return BilanLivraison("ignoree", "auteur hors liste blanche")
        depot = self.depots(projet.depot)
        try:
            decision = await repondre_escalade(
                self.client,
                projet.id,
                intention.escalade_id,
                ReponseEscalade(
                    intention.commande.choix,
                    intention.commande.commentaire,
                    f"github:{intention.auteur}",
                ),
            )
        except ReponseRefusee as refus:
            await depot.commenter(intention.issue_numero, f"Réponse non prise en compte : {refus}")
            await self._journaliser(
                traitement.evenement_id,
                projet,
                "github.commande_refusee",
                "github",
                {**donnees, "motif": str(refus)},
            )
            return BilanLivraison("refusee", str(refus))
        await depot.commenter(
            intention.issue_numero,
            f"Réponse enregistrée : option {intention.commande.choix}. "
            f"Décision consignée dans `{decision.fichier}`.",
        )
        return BilanLivraison("reponse", decision.fichier)

    @activity.defn(name="reconcilier")
    async def reconcilier(self, demande: DemandeReconciliation) -> ResultatReconciliation:
        async with self.fabrique() as bd:
            nom_depot = await bd.scalar(select(Projet.depot).where(Projet.id == demande.projet_id))
        if nom_depot is None:
            return ResultatReconciliation(demande.etats, [])
        etats = await self.depots(nom_depot).etats_pr_ouvertes()
        signalees: list[str] = []
        for branche in changements(demande.etats, etats):
            numero = numero_de_branche(branche)
            if numero is not None and await self._signaler(demande.projet_id, numero):
                signalees.append(branche)
        return ResultatReconciliation(etats, signalees)

    def toutes(self) -> list[Any]:
        return [self.traiter_livraison, self.reconcilier]
