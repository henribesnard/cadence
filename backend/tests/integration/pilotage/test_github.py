"""Intégration GitHub côté pilotage : webhooks idempotents, `/choix`, réconciliation, verrou.

Temporal : serveur de test du SDK (temps simulé). GitHub : faux serveur (`aides.faux_github`)
derrière le vrai client githubkit. PostgreSQL : base neuve migrée du module.
"""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import time, timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import Client
from temporalio.service import RPCError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from aides.faux_github import FauxGitHub
from aides.pilotage import Banc, SessionJouet, creer_projet, etats_sessions, evenements
from aides.temoins_github import TemoinEscalade, TemoinPlanification, TemoinSession
from cadence.github.client import DepotGitHub, creer_client
from cadence.github.commandes import marque_escalade
from cadence.github.faits import FaitsFusion
from cadence.github.faux_depot import DepotSimule, FauxDepot
from cadence.github.journal import VerrouProjet
from cadence.github.webhooks import signer
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Evenement, Plan, Projet, Specification
from cadence.persistance.repositories import ProjetRepository
from cadence.pilotage.activites import ActivitesDepot
from cadence.pilotage.github import (
    ActivitesGitHub,
    BilanLivraison,
    EntreeReconciliation,
    LivraisonGitHubWorkflow,
    ParametresGitHub,
    ReconciliationWorkflow,
    changements,
    id_livraison,
    id_reconciliation,
    recevoir_livraison,
)
from cadence.pilotage.regles import id_escalade, id_planification, id_session
from cadence.pilotage.types import (
    CATALOGUE_ORGANISATION,
    DemandeApprobation,
    EcritureJournalDepot,
    EntreePlanification,
    ReponseEscalade,
)

SECRET = "secret-webhook-de-test"  # noqa: S105 (valeur factice)
B = "session/03-module"


# --- Banc ---------------------------------------------------------------------------------------


@dataclass
class BancGitHub:
    client: Client
    fabrique: async_sessionmaker[AsyncSession]
    projet_id: uuid.UUID
    depot: str
    serveur: FauxGitHub = field(init=False)
    file: str = field(default_factory=lambda: f"essai-github-{uuid.uuid4().hex}")

    def __post_init__(self) -> None:
        self.serveur = FauxGitHub(self.depot)
        self.orch = self.serveur.ajouter_app(101, 1001, "cadence-orchestrateur")
        self.agents = self.serveur.ajouter_app(102, 1002, "cadence-agents")
        self.depot_github = DepotGitHub(
            self.depot,
            creer_client(self.orch, self.depot, transport=self.serveur.transport()),
            login_orchestrateur=self.orch.login,
            login_agents=self.agents.login,
        )

    def depots(self, nom: str) -> DepotGitHub:
        assert nom == self.depot
        return self.depot_github

    def worker(self, *activites: Any) -> Worker:
        github = ActivitesGitHub(
            self.fabrique,
            self.client,
            self.depots,
            ParametresGitHub(self.orch.login, ("Porteur",)),
        )
        return Worker(
            self.client,
            task_queue=self.file,
            workflows=[
                LivraisonGitHubWorkflow,
                ReconciliationWorkflow,
                TemoinSession,
                TemoinEscalade,
                TemoinPlanification,
            ],
            activities=[*github.toutes(), *activites],
        )

    async def temoin_session(self, numero: str = "03") -> Any:
        return await self.client.start_workflow(
            TemoinSession.run, id=id_session(self.projet_id, numero), task_queue=self.file
        )

    async def livrer(
        self, evenement: str, charge: dict[str, Any], delivery: str, secret: str = SECRET
    ) -> tuple[int, str]:
        corps = json.dumps({**charge, "repository": {"full_name": self.depot}}).encode()
        entetes = {
            "X-Hub-Signature-256": signer(secret, corps),
            "X-GitHub-Event": evenement,
            "X-GitHub-Delivery": delivery,
        }
        accuse = await recevoir_livraison(self.client, self.file, SECRET, entetes, corps)
        return accuse.code, accuse.message

    async def bilan(self, delivery: str) -> BilanLivraison:
        resultat: BilanLivraison = await self.client.get_workflow_handle(
            id_livraison(delivery), result_type=BilanLivraison
        ).result()
        return resultat


@pytest.fixture
async def banc(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> AsyncIterator[BancGitHub]:
    depot = f"exemple/projet-{uuid.uuid4().hex[:8]}"
    async with fabrique() as bd, bd.begin():
        projet = await ProjetRepository(bd, uuid7()).ajouter(
            Projet(nom="Projet GitHub", depot=depot, etat="EXECUTION")
        )
    yield BancGitHub(env.client, fabrique, projet.id, depot)


async def types_evenements(banc: BancGitHub) -> list[str]:
    async with banc.fabrique() as bd:
        lignes = await bd.scalars(
            select(Evenement.type)
            .where(Evenement.projet_id == banc.projet_id)
            .order_by(Evenement.id)
        )
        return list(lignes)


PUSH = {"ref": f"refs/heads/{B}"}


# --- Webhooks -------------------------------------------------------------------------------------


async def test_webhook_rejoue_deux_fois_n_a_qu_un_effet(banc: BancGitHub) -> None:
    """Critère d'acceptation : idempotence par identifiant de livraison."""
    async with banc.worker():
        temoin = await banc.temoin_session()
        assert await banc.livrer("push", PUSH, "livraison-1") == (202, "livraison prise en charge")
        assert await banc.bilan("livraison-1") == BilanLivraison(
            "signal", "ci_changee", id_session(banc.projet_id, "03")
        )
        assert await banc.livrer("push", PUSH, "livraison-1") == (200, "livraison déjà reçue")
        assert await temoin.query("recus") == 1
        # Une autre livraison du même événement a bien son propre effet.
        await banc.livrer("check_suite", {"check_suite": {"head_branch": B}}, "livraison-2")
        await banc.bilan("livraison-2")
        assert await temoin.query("recus") == 2
        await temoin.signal("finir")
    assert await types_evenements(banc) == ["github.signal", "github.signal"]


async def test_signature_invalide_rejetee_sans_aucun_effet(banc: BancGitHub) -> None:
    """Critère d'acceptation : une signature invalide est rejetée."""
    async with banc.worker():
        temoin = await banc.temoin_session()
        code, message = await banc.livrer("push", PUSH, "livraison-x", secret="mauvais")  # noqa: S106
        assert (code, message) == (401, "signature invalide")
        with pytest.raises(RPCError):
            await banc.client.get_workflow_handle(id_livraison("livraison-x")).describe()
        assert await temoin.query("recus") == 0
        await temoin.signal("finir")
    assert await types_evenements(banc) == []


async def test_livraisons_sans_effet(banc: BancGitHub) -> None:
    async with banc.worker():
        corps = b"{}"
        accuse = await recevoir_livraison(
            banc.client, banc.file, SECRET, {"X-Hub-Signature-256": signer(SECRET, corps)}, corps
        )
        assert accuse.code == 400
        await banc.livrer("push", {"ref": "refs/heads/main"}, "l-main")
        assert (await banc.bilan("l-main")).effet == "ignoree"
        # Session sans workflow en cours : rien à signaler.
        await banc.livrer("push", PUSH, "l-sans-session")
        assert (await banc.bilan("l-sans-session")).motif == "session sans workflow en cours"
        # Dépôt d'aucun projet.
        corps = json.dumps({**PUSH, "repository": {"full_name": "inconnu/x"}}).encode()
        entetes = {
            "X-Hub-Signature-256": signer(SECRET, corps),
            "X-GitHub-Event": "push",
            "X-GitHub-Delivery": "l-inconnu",
        }
        await recevoir_livraison(banc.client, banc.file, SECRET, entetes, corps)
        assert (await banc.bilan("l-inconnu")).motif == "dépôt d'aucun projet"


def commentaire_escalade(
    banc: BancGitHub, escalade: uuid.UUID, auteur: str, corps: str
) -> dict[str, Any]:
    return {
        "action": "created",
        "issue": {
            "number": 7,
            "user": {"login": banc.orch.login},
            "body": "Question\n" + marque_escalade(banc.projet_id, escalade),
        },
        "comment": {"body": corps, "user": {"login": auteur}},
    }


async def test_reponse_par_issue_avec_liste_blanche(banc: BancGitHub) -> None:
    escalade = uuid.uuid4()
    banc.serveur.commenter(7, banc.orch.login, "Issue d'escalade")
    async with banc.worker():
        temoin = await banc.client.start_workflow(
            TemoinEscalade.run, id=id_escalade(banc.projet_id, escalade), task_queue=banc.file
        )
        # Auteur hors liste blanche : ignoré et journalisé, aucune réponse transmise.
        await banc.livrer(
            "issue_comment", commentaire_escalade(banc, escalade, "intrus", "/choix A"), "c-1"
        )
        assert await banc.bilan("c-1") == BilanLivraison("ignoree", "auteur hors liste blanche")
        assert await temoin.query("reponses") == []
        # Auteur autorisé (casse indifférente) : réponse transmise, accusé sur l'issue.
        corps = "/choix b Allons-y"
        await banc.livrer(
            "issue_comment", commentaire_escalade(banc, escalade, "porteur", corps), "c-2"
        )
        assert await banc.bilan("c-2") == BilanLivraison("reponse", "decisions/2026-12-08-x.md")
        reponses = await temoin.query("reponses", result_type=list[ReponseEscalade])
        assert reponses == [ReponseEscalade("B", "Allons-y", "github:porteur")]
    dernier = banc.serveur.issues[7].commentaires[-1]
    assert dernier["user"]["login"] == banc.orch.login
    assert "option B" in dernier["body"]
    assert await types_evenements(banc) == ["github.commande_ignoree"]


async def test_reponse_par_issue_refusee(banc: BancGitHub) -> None:
    """Escalade déjà close : la réponse est refusée, le porteur en est averti sur l'issue."""
    escalade = uuid.uuid4()
    banc.serveur.commenter(7, banc.orch.login, "Issue d'escalade")
    async with banc.worker():
        await banc.livrer(
            "issue_comment", commentaire_escalade(banc, escalade, "Porteur", "/choix A"), "c-3"
        )
        bilan = await banc.bilan("c-3")
    assert bilan.effet == "refusee"
    assert "n'attend plus de réponse" in banc.serveur.issues[7].commentaires[-1]["body"]
    assert await types_evenements(banc) == ["github.commande_refusee"]
    # Issue d'un autre projet (marqueur d'un autre projet sur ce dépôt) : ignorée.
    charge = commentaire_escalade(banc, escalade, "Porteur", "/choix A")
    charge["issue"]["body"] = marque_escalade(uuid.uuid4(), escalade)
    async with banc.worker():
        await banc.livrer("issue_comment", charge, "c-4")
        assert (await banc.bilan("c-4")).motif == "issue d'un autre projet"


def revue_de_plan(auteur: str, etat: str = "approved") -> dict[str, Any]:
    return {
        "action": "submitted",
        "review": {"state": etat, "user": {"login": auteur}},
        "pull_request": {"number": 7, "head": {"ref": "plan/v1"}},
    }


async def test_approbation_du_plan_par_revue_github(banc: BancGitHub) -> None:
    """Revue « Approve » sur la PR `[PLAN]` : approbation transmise à la planification si
    l'auteur est sur la liste blanche ; refus signalé en commentaire de la PR (session 22)."""
    banc.serveur.commenter(7, banc.orch.login, "PR [PLAN]")
    async with banc.worker():
        # Sans planification en cours : rien à approuver.
        await banc.livrer("pull_request_review", revue_de_plan("porteur"), "r-0")
        assert await banc.bilan("r-0") == BilanLivraison("ignoree", "aucune planification en cours")
        temoin = await banc.client.start_workflow(
            TemoinPlanification.run, id=id_planification(banc.projet_id), task_queue=banc.file
        )
        await banc.livrer("pull_request_review", revue_de_plan("intrus"), "r-1")
        assert await banc.bilan("r-1") == BilanLivraison("ignoree", "auteur hors liste blanche")
        await banc.livrer("pull_request_review", revue_de_plan("porteur", "commented"), "r-2")
        assert (await banc.bilan("r-2")).motif == "revue de plan sans approbation"
        await banc.livrer("pull_request_review", revue_de_plan("Porteur"), "r-3")
        assert await banc.bilan("r-3") == BilanLivraison("approbation", "plan v1 approuvé")
        await banc.livrer("pull_request_review", revue_de_plan("porteur"), "r-4")
        refus = await banc.bilan("r-4")
        demandes = await temoin.query("demandes", result_type=list[DemandeApprobation])
    assert refus.effet == "refusee" and "cycle de dépendances" in refus.motif
    assert demandes[0] == DemandeApprobation("github:Porteur", "revue_github", "plan/v1")
    assert "Approbation non prise en compte" in banc.serveur.issues[7].commentaires[-1]["body"]
    assert await types_evenements(banc) == [
        "github.approbation_ignoree",
        "github.approbation_refusee",
    ]


# --- Changement de spécification (session 23) -------------------------------------------------


def poussee_main(apres: str, *chemins: str, avant: str = "0" * 40) -> dict[str, Any]:
    return {
        "ref": "refs/heads/main",
        "before": avant,
        "after": apres,
        "commits": [{"added": [], "modified": list(chemins), "removed": []}],
    }


async def specifications(banc: BancGitHub) -> list[tuple[int, str]]:
    async with banc.fabrique() as bd:
        lignes = await bd.execute(
            select(Specification.version, Specification.commit_sha)
            .where(Specification.projet_id == banc.projet_id)
            .order_by(Specification.version)
        )
        return [(v, c) for v, c in lignes.all()]


async def test_poussee_de_la_specification_signale_la_planification(banc: BancGitHub) -> None:
    """Une poussée sur `main` qui touche `spec/` enregistre une nouvelle version de la
    spécification ; si le projet a un plan, la planification est signalée (signal-with-start).
    Une poussée hors `spec/` est sans effet ; une relivraison ne crée pas de doublon."""
    async with banc.worker():
        await banc.livrer("push", poussee_main("a" * 40, "src/a.py"), "s-0")
        assert await banc.bilan("s-0") == BilanLivraison("ignoree", "spécification inchangée")
        # Sans plan : la version est enregistrée, aucune planification.
        await banc.livrer("push", poussee_main("b" * 40, "spec/a.md"), "s-1")
        assert await banc.bilan("s-1") == BilanLivraison(
            "ignoree", "spécification v1 enregistrée, aucun plan"
        )
        async with banc.fabrique() as bd, bd.begin():
            projet = await bd.get(Projet, banc.projet_id)
            assert projet is not None
            await ProjetRepository(bd, projet.organisation_id).ajouter_plan(
                Plan(projet_id=projet.id, version=1, etat="APPROUVE", approuve_par="porteur")
            )
        temoin = await banc.client.start_workflow(
            TemoinPlanification.run, id=id_planification(banc.projet_id), task_queue=banc.file
        )
        await banc.livrer("push", poussee_main("c" * 40, "README.md", "spec/a.md"), "s-2")
        assert await banc.bilan("s-2") == BilanLivraison(
            "planification", "spécification v2", id_planification(banc.projet_id)
        )
        # Relivraison sous un autre identifiant : même version, signalée de nouveau.
        await banc.livrer("push", poussee_main("c" * 40, "spec/a.md"), "s-3")
        assert (await banc.bilan("s-3")).motif == "spécification v2"
        recues = await temoin.query("specifications", result_type=list[int])
    assert recues == [2, 2]
    assert await specifications(banc) == [(1, "b" * 40), (2, "c" * 40)]
    assert await types_evenements(banc) == ["specification.detectee"] * 3


async def test_poussee_de_la_specification_planifie_avec_le_catalogue(banc: BancGitHub) -> None:
    """Correction transverse « adaptateur de l'API » : sans planification en cours, la
    poussée démarre `PlanificationWorkflow` avec le catalogue de l'organisation, jamais avec
    les agents simulés (l'entrée de démarrage est relue dans l'historique Temporal)."""
    async with banc.fabrique() as bd, bd.begin():
        projet = await bd.get(Projet, banc.projet_id)
        assert projet is not None
        projet.heure_recapitulatif = time(7, 45)
        await ProjetRepository(bd, projet.organisation_id).ajouter_plan(
            Plan(projet_id=projet.id, version=1, etat="APPROUVE", approuve_par="porteur")
        )
    async with banc.worker():
        await banc.livrer("push", poussee_main("d" * 40, "spec/a.md"), "c-1")
        assert (await banc.bilan("c-1")).effet == "planification"
    handle = banc.client.get_workflow_handle(id_planification(banc.projet_id))
    historique = await handle.fetch_history()
    debut = historique.events[0].workflow_execution_started_event_attributes
    assert debut.workflow_type.name == "PlanificationWorkflow"
    [entree] = await banc.client.data_converter.decode(debut.input.payloads, [EntreePlanification])
    await handle.terminate("fin de l'essai")
    assert isinstance(entree, EntreePlanification)
    assert entree.adaptateur == CATALOGUE_ORGANISATION
    assert entree.projet_id == banc.projet_id and entree.depot == banc.depot
    # R2 (pilote réel) : les réglages du projet accompagnent la planification.
    assert entree.reglages.heure_recapitulatif == time(7, 45)


async def test_poussee_d_une_version_deja_planifiee(banc: BancGitHub) -> None:
    """Session 29 : le commit des retours est planifié par la livraison ; son webhook arrive
    ensuite et n'ouvre pas un second plan. Revenir à l'ancien texte est un autre commit."""
    async with banc.fabrique() as bd, bd.begin():
        projet = await bd.get(Projet, banc.projet_id)
        assert projet is not None
        organisation = projet.organisation_id
        retours = Specification(
            organisation_id=organisation,
            projet_id=projet.id,
            version=1,
            commit_sha="d" * 40,
            chemin="spec/",
        )
        bd.add(retours)
        await bd.flush()
        await ProjetRepository(bd, organisation).ajouter_plan(
            Plan(projet_id=projet.id, version=1, etat="PROPOSE", specification_id=retours.id)
        )
    async with banc.worker():
        temoin = await banc.client.start_workflow(
            TemoinPlanification.run, id=id_planification(banc.projet_id), task_queue=banc.file
        )
        await banc.livrer("push", poussee_main("d" * 40, "spec/retours-01.md"), "r-1")
        assert await banc.bilan("r-1") == BilanLivraison(
            "ignoree", "spécification v1 déjà planifiée"
        )
        await banc.livrer("push", poussee_main("e" * 40, "spec/retours-01.md"), "r-2")
        assert (await banc.bilan("r-2")).effet == "planification"
        assert await temoin.query("specifications", result_type=list[int]) == [2]


async def test_poussee_sans_liste_de_fichiers_compare_la_specification(
    banc: BancGitHub,
) -> None:
    """Charge sans listes `added`/`modified`/`removed` : le dossier de la spécification est
    relu avant et après la poussée."""
    avant = banc.serveur.pousser("main", {"spec/a.md": "version 1"})
    meme = banc.serveur.pousser("main", {"src/b.py": "code"})
    apres = banc.serveur.pousser("main", {"spec/a.md": "version 2"})
    sans_listes = {"ref": "refs/heads/main", "commits": [{"id": "x"}]}
    async with banc.worker():
        await banc.livrer("push", {**sans_listes, "before": avant, "after": meme}, "l-0")
        assert (await banc.bilan("l-0")).motif == "spécification inchangée"
        await banc.livrer("push", {**sans_listes, "before": meme, "after": apres}, "l-1")
        assert (await banc.bilan("l-1")).motif == "spécification v1 enregistrée, aucun plan"
    assert await specifications(banc) == [(1, apres)]


# --- Réconciliation ---------------------------------------------------------------------------


def test_changements() -> None:
    assert changements({}, {"a": "1"}) == ["a"]
    assert changements({"a": "1", "b": "1"}, {"b": "2", "a": "1"}) == ["b"]
    assert changements({"a": "1"}, {}) == []


async def test_reconciliation_toutes_les_10_minutes(
    env: WorkflowEnvironment, banc: BancGitHub
) -> None:
    """Filet de sécurité : un changement sans webhook est rattrapé au passage suivant."""
    sha = banc.serveur.pousser(B, {"src/a.py": "a"})
    banc.serveur.ouvrir_pr(B)
    async with banc.worker():
        temoin = await banc.temoin_session()
        await banc.client.start_workflow(
            ReconciliationWorkflow.run,
            EntreeReconciliation(banc.projet_id),
            id=id_reconciliation(banc.projet_id),
            task_queue=banc.file,
        )

        async def recus(attendu: int) -> None:
            async with asyncio.timeout(30):
                while await temoin.query("recus") != attendu:
                    await asyncio.sleep(0.05)

        await recus(1)  # premier passage : la PR ouverte est signalée
        await env.sleep(timedelta(minutes=11))
        assert await temoin.query("recus") == 1  # rien n'a changé : pas de signal
        banc.serveur.poser_check(sha, "tests")  # CI terminée, webhook perdu
        await env.sleep(timedelta(minutes=11))
        await recus(2)
        await temoin.signal("finir")
        await banc.client.get_workflow_handle(id_reconciliation(banc.projet_id)).terminate()


# --- Verrou réel du journal ----------------------------------------------------------------------


async def test_verrou_postgresql_exclusif(fabrique: async_sessionmaker[AsyncSession]) -> None:
    verrou = VerrouProjet(fabrique)
    projet, autre = uuid.uuid4(), uuid.uuid4()
    ordre: list[str] = []
    tenu = asyncio.Event()

    async def premier() -> None:
        async with verrou.tenir(projet):
            ordre.append("1-debut")
            tenu.set()
            await asyncio.sleep(0.3)
            ordre.append("1-fin")

    async def second() -> None:
        await tenu.wait()
        async with verrou.tenir(projet):
            ordre.append("2")

    async def autre_projet() -> None:
        await tenu.wait()
        async with verrou.tenir(autre):
            ordre.append("autre")

    await asyncio.gather(premier(), second(), autre_projet())
    assert ordre == ["1-debut", "autre", "1-fin", "2"]


async def test_deux_passes_ecrivent_le_journal_sans_conflit(banc: BancGitHub) -> None:
    """Critère d'acceptation : verrou par projet autour des commits `[ROADMAP]`."""
    await banc.depot_github.ecrire_sur_main("ROADMAP.md", "# Feuille de route\n", "init")
    activites = ActivitesDepot(banc.depots, VerrouProjet(banc.fabrique))

    def ecriture(numero: str) -> EcritureJournalDepot:
        return EcritureJournalDepot(
            banc.projet_id,
            numero,
            ("1", "2026-12-08 10:00", "Développement", "Claude", "—", "en cours", "", ""),
            f"Session {numero}",
            depot=banc.depot,
        )

    resultats = await asyncio.gather(
        *(activites.consigner_journal_depot(ecriture(n)) for n in ("03", "04", "05"))
    )
    assert all(resultats)
    texte = banc.serveur.fichier_main("ROADMAP.md") or ""
    for numero in ("03", "04", "05"):
        assert f"### S-{numero} — Session {numero}" in texte
    messages = [c.message for c in banc.serveur.commits.values()]
    assert sorted(m for m in messages if m.startswith("[ROADMAP]")) == [
        f"[ROADMAP] S-{n} passe 1 : en cours" for n in ("03", "04", "05")
    ]
    # Rejouée : aucune écriture.
    assert await activites.consigner_journal_depot(ecriture("03")) is None
    sans_verrou = ActivitesDepot(banc.depots)
    with pytest.raises(Exception, match="verrou"):
        await sans_verrou.consigner_journal_depot(ecriture("06"))


# --- Fusion refusée dans le workflow de session -----------------------------------------------


class DepotCommitTardif(DepotSimule):
    """Un commit de code arrive juste après la première vérification avant fusion."""

    def __init__(self, depot: FauxDepot) -> None:
        super().__init__(depot)
        self.fait = False

    async def faits_fusion(self, branche: str, numero: str) -> FaitsFusion:
        faits = await super().faits_fusion(branche, numero)
        if not self.fait and faits.ci_verte and faits.verdict_sur_dernier_commit_de_code:
            self.fait = True
            self.depot.pousser(branche, "intrus", ("src/tardif.py",))
        return faits


async def test_session_commit_entre_verification_et_fusion(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """La fusion est refusée sans dégât : rien n'est fusionné, le refus est journalisé et la
    session relit ses faits. Le verdict ne porte plus sur le dernier commit de code : la
    table d'états garde la session `A_FUSIONNER` en attente (RG-04), sans fusionner."""
    plan = [SessionJouet("01", "Socle", fichiers=("src/**",))]
    projet_id, organisation = await creer_projet(fabrique, plan)
    banc = Banc(env.client, fabrique)
    intrus = DepotCommitTardif(banc.depot)
    banc.depots = lambda _nom: intrus

    async def attente_apres_refus() -> bool:
        types = [
            (e.type, e.donnees.get("transition")) for _, e in await evenements(fabrique, projet_id)
        ]
        if ("fusion.refusee", None) not in types:
            return False
        apres = types[types.index(("fusion.refusee", None)) :]
        return ("session.transition", "A_FUSIONNER/ConditionsFusionEvaluees/en-attente") in apres

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        async with asyncio.timeout(60):
            while not await attente_apres_refus():
                await asyncio.sleep(0.05)
        await handle.terminate()
    journal = [e for _, e in await evenements(fabrique, projet_id)]
    refus = [e for e in journal if e.type == "fusion.refusee"]
    assert len(refus) == 1 and refus[0].donnees["motif"] == "tete_modifiee"
    assert not any(e.type == "session.fusionnee" for e in journal)
    assert "fusion" not in [op for _, op, _ in banc.depot.journal]
    assert not banc.depot.branche("session/01-socle").fusionnee
    assert (await etats_sessions(fabrique, projet_id)) == {"01": "A_FUSIONNER"}
