"""Client GitHub (`DepotGitHub`) contre le faux serveur : Apps, faits, fusion, journal."""

import asyncio
import contextlib
import io
import uuid
import zipfile
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest
from githubkit.exception import RequestError, RequestFailed

from aides.faux_github import FauxGitHub
from cadence.adaptateurs.compte_rendu import CompteRenduAgent, en_bloc
from cadence.adaptateurs.interface import AccesDepotRefuse
from cadence.controles.modele import ComptageTests
from cadence.domaine.plan.roadmap import LigneJournal
from cadence.github.client import (
    DepotGitHub,
    IdentiteApp,
    _refus_definitif,
    ci_verte,
    creer_client,
    jeton_installation,
    lire_ci,
    message_acces_refuse,
    non_verifies_du_corps,
    verdict_sur_dernier_commit_de_code,
)
from cadence.github.faits import EtatCI, FichierExistant, FusionRefusee, PrRefusee, TagRefuse
from cadence.github.journal import consigner_ligne
from cadence.github.protection import rulesets

B = "session/03-module"


class Banc:
    def __init__(self) -> None:
        self.serveur = FauxGitHub()
        self.orch = self.serveur.ajouter_app(101, 1001, "cadence-orchestrateur")
        self.agents = self.serveur.ajouter_app(102, 1002, "cadence-agents")
        self.depot = self.depot_de(self.orch)

    def depot_de(self, identite: IdentiteApp) -> DepotGitHub:
        return DepotGitHub(
            self.serveur.depot,
            creer_client(identite, self.serveur.depot, transport=self.serveur.transport()),
            login_orchestrateur=self.orch.login,
            login_agents=self.agents.login,
        )

    def session_prete(self) -> int:
        """Branche de session avec code, rapports, CI verte et PR ouverte ; rend la PR."""
        self.serveur.pousser(B, {"src/a.py": "a", "rapports/03-module.md": "r"})
        sha = self.serveur.pousser(B, {"rapports/03-module.recette.md": "v"}, "recette")
        self.serveur.poser_check(sha, "tests")
        return self.serveur.ouvrir_pr(B)


@pytest.fixture
def banc() -> Banc:
    return Banc()


# --- Règles pures -------------------------------------------------------------------------


def test_ci_verte() -> None:
    vert = {"status": "completed", "conclusion": "success"}
    assert not ci_verte([], {"total_count": 0})
    assert ci_verte([vert], {"total_count": 0, "state": "pending"})
    assert ci_verte([vert, {**vert, "conclusion": "skipped"}], {"total_count": 0})
    assert not ci_verte([vert, {"status": "in_progress", "conclusion": None}], {})
    assert not ci_verte([{**vert, "conclusion": "failure"}], {})
    assert ci_verte([], {"total_count": 1, "state": "success"})
    assert not ci_verte([vert], {"total_count": 2, "state": "failure"})


def test_verdict_sur_dernier_commit_de_code() -> None:
    code = ("a", ("src/a.py",))
    recette = ("b", ("rapports/03-x.recette.md",))
    assert verdict_sur_dernier_commit_de_code([code, recette], "03")
    assert not verdict_sur_dernier_commit_de_code([code], "03")
    assert not verdict_sur_dernier_commit_de_code([recette, code], "03")
    # Fusion de `main` sans fichier après le verdict : il reste valable.
    assert verdict_sur_dernier_commit_de_code([code, recette, ("c", ())], "03")
    # Rapport de recette d'une autre session : ne vaut pas verdict.
    assert not verdict_sur_dernier_commit_de_code(
        [code, ("d", ("rapports/04-y.recette.md",))], "03"
    )


def test_non_verifies_du_corps() -> None:
    corps = "Résumé\n\n## Non vérifié\n\n- point A\n* point B\n\n## Suites\n- autre\n"
    assert non_verifies_du_corps(corps) == ("point A", "point B")
    assert non_verifies_du_corps(None) == ()
    assert non_verifies_du_corps("## Tests\n- x") == ()


def test_rulesets_reservent_main_a_l_orchestrateur() -> None:
    main, sessions, autres, obligatoires = rulesets(101, ["tests"])
    contournement = {"actor_id": 101, "actor_type": "Integration", "bypass_mode": "always"}
    for r in (main, sessions, autres, obligatoires):
        # Seule App dans la liste ; l'autre acteur est le porteur, administrateur du dépôt.
        assert [a for a in r["bypass_actors"] if a["actor_type"] == "Integration"] == [
            contournement
        ]
        assert [a["actor_type"] for a in r["bypass_actors"]] == ["Integration", "RepositoryRole"]
        assert r["enforcement"] == "active"
    # Sur `main`, le porteur ne contourne la règle que par une pull request.
    for r in (main, obligatoires):
        assert r["bypass_actors"][1]["bypass_mode"] == "pull_request"
    assert main["conditions"]["ref_name"]["include"] == ["~DEFAULT_BRANCH"]
    types_main = {r["type"] for r in main["rules"]}
    assert {"update", "deletion", "non_fast_forward", "required_linear_history"} <= types_main
    assert obligatoires["conditions"] == main["conditions"]
    checks = next(r for r in obligatoires["rules"] if r["type"] == "required_status_checks")
    assert checks["parameters"]["required_status_checks"] == [{"context": "tests"}]
    assert sessions["conditions"]["ref_name"]["include"] == [
        "refs/heads/session/**",
        "refs/heads/plan/**",
    ]
    assert {r["type"] for r in sessions["rules"]} == {"deletion", "non_fast_forward"}
    assert "refs/heads/session/**" in autres["conditions"]["ref_name"]["exclude"]
    assert "refs/heads/plan/**" in autres["conditions"]["ref_name"]["exclude"]
    assert not any(
        r["type"] == "required_status_checks" for jeu in rulesets(1, []) for r in jeu["rules"]
    )


# --- Authentification ---------------------------------------------------------------------


async def test_jwt_et_jeton_d_installation_limite_au_depot(banc: Banc) -> None:
    await banc.depot.tete("main")
    assert len(banc.serveur.jetons_emis) == 1
    _, _, depots = banc.serveur.jetons[banc.serveur.jetons_emis[0]]
    assert depots == ["projet-jouet"]
    # Les requêtes suivantes réutilisent le jeton en cache.
    await banc.depot.tete("main")
    assert len(banc.serveur.jetons_emis) == 1


async def test_jeton_d_installation_renouvele_avant_expiration(banc: Banc) -> None:
    """Jeton d'une minute : githubkit le renouvelle (marge d'une minute), sans erreur 401."""
    banc.serveur.duree_jeton = banc.serveur.duree_jeton / 60
    await banc.depot.tete("main")
    premier = banc.serveur.jetons_emis[-1]
    # Le serveur considère désormais le premier jeton comme expiré.
    installation, _, depots = banc.serveur.jetons[premier]
    banc.serveur.jetons[premier] = (installation, datetime.now(UTC), depots)
    assert await banc.depot.tete("main") is not None
    assert len(banc.serveur.jetons_emis) == 2
    assert banc.serveur.jetons_emis[-1] != premier


async def test_mauvaise_cle_privee_refusee(banc: Banc) -> None:
    autre = banc.serveur.ajouter_app(103, 1003, "intrus")
    usurpateur = IdentiteApp(101, autre.cle_privee, 1001, banc.orch.login)
    with pytest.raises(RequestError) as erreur:
        await banc.depot_de(usurpateur).tete("main")
    assert "401" in str(erreur.value)
    assert banc.serveur.jetons_emis == []


async def test_jeton_pour_le_conteneur_de_passe(banc: Banc) -> None:
    jeton, expire = await jeton_installation(
        banc.agents, banc.serveur.depot, transport=banc.serveur.transport()
    )
    installation, _, depots = banc.serveur.jetons[jeton]
    assert installation == 1002
    assert depots == ["projet-jouet"]
    assert expire > datetime.now(UTC)


async def test_depot_hors_installation_refus_permanent_qui_nomme_l_action(banc: Banc) -> None:
    """D-P3-3 : GitHub répond 422 quand le dépôt n'est pas dans l'installation de l'App
    « Agents ». Ce n'est pas une erreur passagère : `AccesDepotRefuse`, avec la cause et
    l'action du porteur, au lieu d'une erreur que Temporal relancerait sans fin."""
    banc.serveur.installations_sans_le_depot.add(1002)
    with pytest.raises(AccesDepotRefuse) as refus:
        await jeton_installation(
            banc.agents, banc.serveur.depot, transport=banc.serveur.transport()
        )
    message = str(refus.value)
    assert "GitHub 422" in message
    assert banc.serveur.depot in message
    assert "Action du porteur : ajoutez ce dépôt à l'installation" in message
    assert banc.serveur.jetons_emis == []


def test_messages_d_acces_refuse() -> None:
    assert "introuvable" in message_acces_refuse("o/d", 404)
    assert "CADENCE_GITHUB_AGENTS_PRIVATE_KEY" in message_acces_refuse("o/d", 401)


async def test_mauvaise_cle_de_l_app_agents_refus_permanent(banc: Banc) -> None:
    autre = banc.serveur.ajouter_app(104, 1004, "intrus")
    usurpateur = IdentiteApp(102, autre.cle_privee, 1002, banc.agents.login)
    with pytest.raises(AccesDepotRefuse, match="GitHub 401"):
        await jeton_installation(usurpateur, banc.serveur.depot, transport=banc.serveur.transport())


# --- Branches et faits ---------------------------------------------------------------------


async def test_preparer_branche_idempotent(banc: Banc) -> None:
    base = banc.serveur.refs["main"]
    assert await banc.depot.tete(B) is None
    assert await banc.depot.preparer_branche(B) == base
    assert await banc.depot.tete(B) == base
    banc.serveur.pousser(B, {"src/a.py": "a"})
    assert await banc.depot.preparer_branche(B) == base


async def test_faits_passe(banc: Banc) -> None:
    sha_avant = banc.serveur.pousser(B, {"src/a.py": "a", "rapports/03-module.md": "r"})
    tete = banc.serveur.pousser(B, {"src/b.py": "b"})
    banc.serveur.poser_check(tete, "tests")
    numero = banc.serveur.ouvrir_pr(B, corps="## Non vérifié\n- version de X\n")
    faits = await banc.depot.faits_passe(B, "03", uuid.uuid4(), sha_avant)
    assert faits.pr_presente and faits.pr_numero == numero
    assert faits.ci_verte and faits.rapport_present
    assert faits.fichiers_branche == ("rapports/03-module.md", "src/a.py", "src/b.py")
    assert faits.fichiers_passe == ("src/b.py",)
    assert faits.non_verifies_pr == ("version de X",)
    # Sans tête de départ : toute la branche.
    assert (await banc.depot.faits_passe(B, "03", uuid.uuid4())).fichiers_passe == (
        faits.fichiers_branche
    )


async def test_fichiers_modifies_depuis_un_commit(banc: Banc) -> None:
    propose = banc.serveur.pousser(B, {"sessions/01-a.md": "a"})
    assert await banc.depot.fichiers_modifies(B, propose) == ()
    banc.serveur.pousser(B, {"sessions/02-b.md": "b"})
    assert await banc.depot.fichiers_modifies(B, propose) == ("sessions/02-b.md",)
    # Commit perdu (branche réécrite) : toute la branche, plutôt que rien.
    assert await banc.depot.fichiers_modifies(B, "0" * 40) == (
        "sessions/01-a.md",
        "sessions/02-b.md",
    )


async def test_faits_passe_sans_pr_ni_branche(banc: Banc) -> None:
    faits = await banc.depot.faits_passe(B, "03", uuid.uuid4())
    assert not faits.pr_presente and not faits.ci_verte and faits.fichiers_branche == ()
    banc.serveur.pousser(B, {"src/a.py": "a"})
    faits = await banc.depot.faits_passe(B, "03", uuid.uuid4())
    assert faits.fichiers_branche == ("src/a.py",) and not faits.ci_verte


async def test_ci_de_main(banc: Banc) -> None:
    assert (await banc.depot.ci_main()).etat is EtatCI.ABSENTE
    banc.serveur.poser_check(banc.serveur.refs["main"], "tests")
    assert (await banc.depot.ci_main()).verte


async def test_pr_passee_prete(banc: Banc) -> None:
    numero = banc.session_prete()
    assert banc.serveur.prs[numero].brouillon
    await banc.depot.passer_pr_prete(B)
    assert not banc.serveur.prs[numero].brouillon
    await banc.depot.passer_pr_prete(B)  # déjà prête : rien à faire
    await banc.depot.passer_pr_prete("session/99-absente")


# --- Fusion ----------------------------------------------------------------------------------


async def test_faits_de_fusion_puis_fusion_par_squash(banc: Banc) -> None:
    numero = banc.session_prete()
    faits = await banc.depot.faits_fusion(B, "03")
    assert faits.ci_verte and faits.verdict_sur_dernier_commit_de_code
    assert faits.rapports_presents and not faits.conflit
    assert faits.sha_tete == banc.serveur.refs[B]
    sha = await banc.depot.fusionner(B, faits.sha_tete, "[S-03] Module (#1)")
    assert banc.serveur.refs["main"] == sha
    assert banc.serveur.prs[numero].fusionnee
    assert banc.serveur.fichier_main("src/a.py") == "a"
    assert banc.serveur.commits[sha].message == "[S-03] Module (#1)"
    # Rejouée (activité relancée) : même résultat, pas de seconde fusion.
    assert await banc.depot.fusionner(B, faits.sha_tete, "[S-03] Module (#1)") == sha
    assert banc.serveur.ecritures_main == [(banc.orch.login, f"fusion #{numero}")]


async def test_commit_entre_verification_et_fusion(banc: Banc) -> None:
    """Critère d'acceptation : la fusion échoue sans dégât."""
    numero = banc.session_prete()
    faits = await banc.depot.faits_fusion(B, "03")
    main_avant = banc.serveur.refs["main"]
    banc.serveur.pousser(B, {"src/tardif.py": "x"})  # arrive après la vérification
    with pytest.raises(FusionRefusee) as refus:
        await banc.depot.fusionner(B, faits.sha_tete, "[S-03] Module")
    assert refus.value.motif == "tete_modifiee"
    assert banc.serveur.refs["main"] == main_avant
    assert not banc.serveur.prs[numero].fusionnee
    assert banc.serveur.prs[numero].etat == "open"
    # Les faits relus montrent du code après le verdict : la recette est à refaire.
    assert not (await banc.depot.faits_fusion(B, "03")).verdict_sur_dernier_commit_de_code


async def test_pr_non_fusionnable(banc: Banc) -> None:
    numero = banc.session_prete()
    banc.serveur.prs[numero].fusionnable = False
    faits = await banc.depot.faits_fusion(B, "03")
    assert faits.conflit
    with pytest.raises(FusionRefusee) as refus:
        await banc.depot.fusionner(B, faits.sha_tete, "t")
    assert refus.value.motif == "non_fusionnable"


async def test_fusion_sans_pr(banc: Banc) -> None:
    with pytest.raises(FusionRefusee) as refus:
        await banc.depot.fusionner(B, None, "t")
    assert refus.value.motif == "pr_absente"
    assert await banc.depot.faits_fusion(B, "03") == (
        await banc.depot.faits_fusion("session/04-x", "04")
    )


async def test_rulesets_crees_une_fois_et_main_reservee(banc: Banc) -> None:
    assert await banc.depot.creer_rulesets(101, ["tests"]) == [
        "cadence-main",
        "cadence-sessions",
        "cadence-autres-branches",
        "cadence-checks",
    ]
    assert await banc.depot.creer_rulesets(101, ["tests"]) == []
    banc.session_prete()
    faits = await banc.depot.faits_fusion(B, "03")
    # L'App Agents ne peut ni fusionner ni écrire sur `main`.
    agents = banc.depot_de(banc.agents)
    with pytest.raises(RequestFailed) as erreur:
        await agents.fusionner(B, faits.sha_tete, "t")
    assert erreur.value.response.status_code == 403
    with pytest.raises(RequestFailed):
        await agents.ecrire_sur_main("decisions/x.md", "x", "m")
    # L'App Orchestrateur, seule dans la liste de contournement, le peut.
    assert await banc.depot.fusionner(B, faits.sha_tete, "t")


# --- Écritures sur main, labels, commentaires ----------------------------------------------


async def test_ecrire_sur_main_idempotent(banc: Banc) -> None:
    sha = await banc.depot.ecrire_sur_main("decisions/2026-12-08-a.md", "A", "[DECISION] a")
    assert banc.serveur.fichier_main("decisions/2026-12-08-a.md") == "A"
    assert await banc.depot.ecrire_sur_main("decisions/2026-12-08-a.md", "A", "m") == sha
    with pytest.raises(FichierExistant):
        await banc.depot.ecrire_sur_main("decisions/2026-12-08-a.md", "B", "m")
    await banc.depot.ecrire_sur_main("decisions/2026-12-08-b.md", "B", "m")
    assert await banc.depot.lire_dossier_main("decisions") == {
        "decisions/2026-12-08-a.md": "A",
        "decisions/2026-12-08-b.md": "B",
    }
    assert await banc.depot.lire_dossier_main("absent") == {}


def _ligne(passe: str, resultat: str) -> LigneJournal:
    return LigneJournal("03", (passe, "2026-12-08 10:00", "Développement", "a", "b", resultat))


async def test_modifier_sur_main(banc: Banc) -> None:
    def ajout(texte: str | None) -> str:
        return consigner_ligne(texte, _ligne("1", "en cours"), "Module")

    sha = await banc.depot.modifier_sur_main("ROADMAP.md", ajout, "[ROADMAP] S-03")
    assert sha is not None
    assert "| 1 | 2026-12-08 10:00 |" in (banc.serveur.fichier_main("ROADMAP.md") or "")
    assert await banc.depot.modifier_sur_main("ROADMAP.md", ajout, "m") is None


class VerrouMemoire:
    """Verrou par projet dans le processus : le contrat de `journal.Verrou`, sans base."""

    def __init__(self) -> None:
        self.verrous: dict[uuid.UUID, asyncio.Lock] = {}

    @contextlib.asynccontextmanager
    async def tenir(self, projet_id: uuid.UUID) -> AsyncIterator[None]:
        async with self.verrous.setdefault(projet_id, asyncio.Lock()):
            yield


async def _deux_passes(banc: Banc, verrou: VerrouMemoire | None) -> list[BaseException | None]:
    projet = uuid.uuid4()
    await banc.depot.ecrire_sur_main("ROADMAP.md", "# Feuille de route\n", "init")

    async def ecrire(passe: str) -> None:
        def ajout(texte: str | None) -> str:
            return consigner_ligne(texte, _ligne(passe, "en cours"))

        if verrou is None:
            await banc.depot.modifier_sur_main("ROADMAP.md", ajout, f"[ROADMAP] {passe}")
            return
        async with verrou.tenir(projet):
            await banc.depot.modifier_sur_main("ROADMAP.md", ajout, f"[ROADMAP] {passe}")

    resultats = await asyncio.gather(ecrire("1"), ecrire("2"), return_exceptions=True)
    return list(resultats)


async def test_sans_verrou_deux_passes_entrent_en_conflit(banc: Banc) -> None:
    """Témoin : sans verrou, GitHub refuse la seconde écriture (409), rien n'est écrasé."""
    resultats = await _deux_passes(banc, None)
    erreurs = [r for r in resultats if isinstance(r, RequestFailed)]
    assert len(erreurs) == 1 and erreurs[0].response.status_code == 409


async def test_verrou_deux_passes_sans_conflit(banc: Banc) -> None:
    """Critère d'acceptation : deux passes parallèles écrivant le journal, sans conflit."""
    assert await _deux_passes(banc, VerrouMemoire()) == [None, None]
    texte = banc.serveur.fichier_main("ROADMAP.md") or ""
    assert "| 1 | 2026-12-08 10:00 |" in texte and "| 2 | 2026-12-08 10:00 |" in texte


async def test_labels_et_commentaires(banc: Banc) -> None:
    numero = banc.session_prete()
    await banc.depot.creer_labels()
    await banc.depot.creer_labels()
    assert "orchestrateur:escalade" in banc.serveur.labels
    await banc.depot.poser_label(numero, "session:en-cours")
    await banc.depot.poser_label(numero, "session:en-recette")
    await banc.depot.poser_label(numero, "recette:validee")
    assert banc.serveur.issues[numero].labels == ["session:en-recette", "recette:validee"]
    await banc.depot.commenter(numero, "Bonjour")
    assert banc.serveur.issues[numero].commentaires[-1]["user"]["login"] == banc.orch.login


async def test_compte_rendu_lu_entre_marqueurs_seulement_de_l_app_agents(banc: Banc) -> None:
    numero = banc.session_prete()
    assert await banc.depot.compte_rendu_pr(numero) is None
    compte_rendu = CompteRenduAgent.model_validate(
        {"type_passe": "developpement", "etat": "terminée", "non_verifie": ["Fait."]}
    )
    bloc = en_bloc(compte_rendu)
    banc.serveur.commenter(numero, banc.agents.login, f"Compte rendu :\n{bloc}")
    faux = bloc.replace("Fait.", "Faux.")
    banc.serveur.commenter(numero, "inconnu", f"Ignore-moi\n{faux}")
    banc.serveur.commenter(numero, banc.agents.login, "pas de bloc")
    lu = await banc.depot.compte_rendu_pr(numero)
    assert lu is not None and lu.non_verifie == ["Fait."]


async def test_issue_d_escalade_et_etats_des_pr(banc: Banc) -> None:
    projet, escalade = uuid.uuid4(), uuid.uuid4()
    numero = await banc.depot.ouvrir_issue_escalade(projet, escalade, "Question", "Contexte")
    issue = banc.serveur.issues[numero]
    assert issue.auteur == banc.orch.login and issue.labels == ["orchestrateur:escalade"]
    assert f"escalade={escalade}" in issue.corps
    # D2 : rappelée (reprise de l'activité), elle rend la même issue sans en créer d'autre.
    assert (
        await banc.depot.ouvrir_issue_escalade(projet, escalade, "Question", "Contexte") == numero
    )
    autre = await banc.depot.ouvrir_issue_escalade(projet, uuid.uuid4(), "Autre", "Contexte")
    assert autre != numero and len(banc.serveur.issues) == 2
    banc.session_prete()
    banc.serveur.ouvrir_pr("autre/branche")
    banc.serveur.refs["autre/branche"] = banc.serveur.refs["main"]
    etats = await banc.depot.etats_pr_ouvertes()
    assert list(etats) == [B]
    assert etats[B].startswith(banc.serveur.refs[B]) and etats[B].endswith(":True")


# --- Contrôles après passe (session 16) ------------------------------------------------------


def archive_junit(*noms: str) -> bytes:
    cas = "".join(f'<testcase classname="t" name="{n}"/>' for n in noms)
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as zip_:
        zip_.writestr("junit.xml", f"<testsuite>{cas}</testsuite>")
    return tampon.getvalue()


async def test_donnees_controles(banc: Banc) -> None:
    serveur = banc.serveur
    serveur.pousser("main", {"backend/uv.lock": "AVANT\n", "rapports/MODELE.md": "## Bilan\n"})
    base = serveur.refs["main"]
    serveur.publier_artefact(base, archive_junit("a", "b"))
    serveur.pousser(
        B,
        {
            "src/a.py": "x = 1\nJETON = 2\n",
            "rapports/03-module.md": "## Bilan\n",
            "backend/uv.lock": "APRES\n",
            "gros.txt": "l1\nl2\n",
        },
    )
    tete = serveur.pousser(B, {"src/a.py": "x = 1\nJETON = 3\n"})
    serveur.sans_patch.add("gros.txt")
    serveur.publier_artefact(tete, archive_junit("x"), expire=True)
    serveur.publier_artefact(tete, archive_junit("a", "c"))
    serveur.ouvrir_pr(B)
    donnees = await banc.depot.donnees_controles(B, "03")
    par_chemin = {f.chemin: f for f in donnees.fichiers}
    assert par_chemin["src/a.py"].statut == "added"
    assert par_chemin["src/a.py"].lignes_ajoutees == ((1, "x = 1"), (2, "JETON = 3"))
    assert par_chemin["gros.txt"].lignes_ajoutees == ((1, "l1"), (2, "l2"))  # sans patch
    assert par_chemin["backend/uv.lock"].statut == "modified"
    assert (par_chemin["backend/uv.lock"].ajouts, par_chemin["backend/uv.lock"].suppressions) == (
        1,
        1,
    )
    assert [(m.chemin, m.avant, m.apres) for m in donnees.manifestes] == [
        ("backend/uv.lock", "AVANT\n", "APRES\n")
    ]
    assert donnees.tests_avant == ComptageTests(2, 0, frozenset({"t::a", "t::b"}))
    assert donnees.tests_apres == ComptageTests(2, 0, frozenset({"t::a", "t::c"}))
    assert donnees.rapport == ("rapports/03-module.md", "## Bilan\n")
    assert donnees.modele_rapport == "## Bilan\n"
    # L'archive est téléchargée sur un autre hôte, sans le jeton de l'App.
    assert serveur.telechargements
    assert all("authorization" not in r.headers for r in serveur.telechargements)


async def test_donnees_controles_sans_pr_ni_artefact(banc: Banc) -> None:
    banc.serveur.pousser(B, {"src/a.py": "a\n"})
    donnees = await banc.depot.donnees_controles(B, "03")
    assert [f.chemin for f in donnees.fichiers] == ["src/a.py"]
    assert (
        isinstance(donnees.tests_apres, str) and "aucun artefact « junit »" in donnees.tests_apres
    )
    assert donnees.rapport is None and donnees.modele_rapport is None


async def test_donnees_controles_artefact_invalide_et_branche_absente(banc: Banc) -> None:
    tete = banc.serveur.pousser(B, {"src/a.py": "a\n"})
    banc.serveur.publier_artefact(tete, b"pas une archive")
    donnees = await banc.depot.donnees_controles(B, "03")
    assert isinstance(donnees.tests_apres, str) and "illisible" in donnees.tests_apres
    absente = await banc.depot.donnees_controles("session/99-absente", "99")
    assert absente.fichiers == () and absente.tests_avant == "branche absente"


async def test_donnees_controles_suppression_et_renommage(banc: Banc) -> None:
    serveur = banc.serveur
    serveur.pousser("main", {"poetry.lock": "ANCIEN\n"})
    serveur.pousser(B, {"poetry.lock": None})
    pr = serveur.ouvrir_pr(B)
    donnees = await banc.depot.donnees_controles(B, "03")
    (fichier,) = donnees.fichiers
    assert fichier.statut == "removed" and fichier.lignes_ajoutees == ()
    assert donnees.manifestes[0].avant == "ANCIEN\n" and donnees.manifestes[0].apres is None
    assert pr


# --- CI en cours, rouge, absente (passe 4 du pilote réel, D-P4-1) ----------------------------

FINI = {"name": "tests", "status": "completed", "conclusion": "success"}
RATE = {"name": "lint", "status": "completed", "conclusion": "failure"}
COURT = {"name": "e2e", "status": "in_progress", "conclusion": None}
SANS_STATUT = {"state": "pending", "total_count": 0}


@pytest.mark.parametrize(
    ("checks", "statut", "runs", "etat", "detail"),
    [
        ([], SANS_STATUT, [], EtatCI.ABSENTE, "aucun contrôle"),
        ([FINI], SANS_STATUT, [], EtatCI.VERTE, ""),
        ([FINI, COURT], SANS_STATUT, [], EtatCI.EN_COURS, "e2e"),
        ([RATE, COURT], SANS_STATUT, [], EtatCI.ROUGE, "lint"),
        ([FINI], SANS_STATUT, [{"name": "CI", "status": "queued"}], EtatCI.EN_COURS, "CI"),
        ([], SANS_STATUT, [{"name": "CI", "status": "queued"}], EtatCI.EN_COURS, "CI"),
        (
            [],
            SANS_STATUT,
            [{"name": "CI", "status": "completed", "conclusion": "startup_failure"}],
            EtatCI.ROUGE,
            "CI",
        ),
        ([FINI], {"state": "pending", "total_count": 1}, [], EtatCI.EN_COURS, "statut"),
        ([FINI], {"state": "failure", "total_count": 1}, [], EtatCI.ROUGE, "statut"),
        ([], {"state": "success", "total_count": 1}, [], EtatCI.VERTE, ""),
    ],
)
def test_lire_ci(
    checks: list[Any], statut: dict[str, Any], runs: list[Any], etat: EtatCI, detail: str
) -> None:
    lecture = lire_ci(checks, statut, runs)
    assert lecture.etat is etat
    assert detail in lecture.detail
    assert lecture.verte is (etat is EtatCI.VERTE)


async def test_ci_de_main_en_cours_juste_apres_une_fusion(banc: Banc) -> None:
    """Reproduit D-P4-1 : la CI du commit fusionné n'a pas fini, ou pas même démarré."""
    ancien = banc.serveur.refs["main"]
    banc.serveur.poser_check(ancien, "tests", "failure")
    recent = banc.serveur.pousser("main", {"sessions/01-socle.md": "s"})
    banc.serveur.commits[recent].date = datetime.now(UTC)
    assert (await banc.depot.ci_main()).etat is EtatCI.EN_COURS  # pas le rouge du parent
    banc.serveur.poser_check(recent, "tests", None)
    assert (await banc.depot.ci_main()).etat is EtatCI.EN_COURS
    banc.serveur.checks[recent] = [RATE]
    lecture = await banc.depot.ci_main()
    assert lecture.etat is EtatCI.ROUGE and "lint" in lecture.detail


async def test_ci_de_main_remonte_les_commits_sans_ci(banc: Banc) -> None:
    banc.serveur.poser_check(banc.serveur.refs["main"], "tests", "failure")
    banc.serveur.pousser("main", {"ROADMAP.md": "journal"})
    assert (await banc.depot.ci_main()).etat is EtatCI.ROUGE


async def test_ci_d_une_branche(banc: Banc) -> None:
    assert (await banc.depot.ci_branche(B)).detail == "branche absente"
    sha = banc.serveur.pousser(B, {"src/a.py": "a"})
    banc.serveur.poser_run(sha, "CI")
    assert (await banc.depot.ci_branche(B)).etat is EtatCI.EN_COURS


async def test_tests_de_base_lus_sous_un_commit_de_suivi(banc: Banc) -> None:
    """Un commit de journal sur `main` n'a pas toujours d'artefact : il ne change aucun test."""
    serveur = banc.serveur
    serveur.publier_artefact(serveur.refs["main"], archive_junit("a", "b"))
    serveur.pousser("main", {"ROADMAP.md": "journal", "decisions/d.md": "d"})
    serveur.publier_artefact(serveur.pousser(B, {"src/a.py": "a"}), archive_junit("a", "b", "c"))
    serveur.ouvrir_pr(B)
    donnees = await banc.depot.donnees_controles(B, "03")
    assert isinstance(donnees.tests_avant, ComptageTests)
    assert donnees.tests_avant.executes == 2


async def test_tests_de_base_absents_sous_un_commit_de_code(banc: Banc) -> None:
    """Tout autre commit sans artefact reste un échec : rien n'est supposé."""
    serveur = banc.serveur
    serveur.publier_artefact(serveur.refs["main"], archive_junit("a", "b"))
    serveur.pousser("main", {"src/z.py": "z"})
    serveur.pousser(B, {"src/a.py": "a"})
    serveur.ouvrir_pr(B)
    donnees = await banc.depot.donnees_controles(B, "03")
    assert isinstance(donnees.tests_avant, str)


# --- Liste « non vérifié » publiée par l'Orchestrateur (RG-10, D-P4-2) ------------------------

PASSE = uuid.UUID("01890000-0000-7000-8000-00000000000a")
ELEMENTS = ("Rendu sous Windows", "Droits du volume <b>réel</b> &lt;!-- x")


async def test_non_verifies_publies_puis_relus_sans_doublon(banc: Banc) -> None:
    numero = banc.session_prete()
    for _ in range(2):  # activité relancée : le même commentaire
        assert await banc.depot.publier_non_verifies(B, PASSE, ELEMENTS) == ELEMENTS
    assert len(banc.serveur.issues[numero].commentaires) == 1
    assert await banc.depot.publier_non_verifies(B, PASSE, ("autre",)) == ("autre",)
    [commentaire] = banc.serveur.issues[numero].commentaires
    assert commentaire["user"]["login"] == banc.orch.login
    autre_passe = uuid.uuid4()
    assert await banc.depot.publier_non_verifies(B, autre_passe, ("x",)) == ("x",)
    assert len(banc.serveur.issues[numero].commentaires) == 2


def _corps_pr(banc: Banc, *puces: str) -> None:
    liste = "\n".join(f"- {p}" for p in puces)
    next(iter(banc.serveur.prs.values())).corps = f"## Non vérifié\n\n{liste}\n"


async def test_non_verifies_deja_listes_a_l_identique_non_repetes(banc: Banc) -> None:
    """D-P5-3 : pas de doublon ; RG-10 reste entière, chaque élément est lu dans la PR."""
    numero = banc.session_prete()
    _corps_pr(banc, ELEMENTS[0], f"[ ] {ELEMENTS[1]}")
    assert await banc.depot.publier_non_verifies(B, PASSE, ELEMENTS) == ELEMENTS
    assert banc.serveur.issues[numero].commentaires == []


async def test_non_verifies_reformules_ou_manquants_publies(banc: Banc) -> None:
    """Un élément absent ou reformulé est publié, et lui seul ; relancée, l'activité ne
    change plus rien."""
    numero = banc.session_prete()
    _corps_pr(banc, ELEMENTS[0], "Droits du volume réel")
    for _ in range(2):
        lus = await banc.depot.publier_non_verifies(B, PASSE, ELEMENTS)
        assert set(lus) == set(ELEMENTS)
        [commentaire] = banc.serveur.issues[numero].commentaires
        assert ELEMENTS[1] in commentaire["body"] and ELEMENTS[0] not in commentaire["body"]
    # Publication refusée : seul l'élément du corps compte, la règle échoue pour l'autre.
    banc.serveur.refus_commentaires = (403, {})
    assert await banc.depot.publier_non_verifies(B, uuid.uuid4(), ELEMENTS) == ELEMENTS[:1]


async def test_non_verifies_cites_hors_de_leur_section_sont_publies(banc: Banc) -> None:
    numero = banc.session_prete()
    next(iter(banc.serveur.prs.values())).corps = f"## Vérifié\n\n- {ELEMENTS[0]}\n"
    assert await banc.depot.publier_non_verifies(B, PASSE, ELEMENTS[:1]) == ELEMENTS[:1]
    assert len(banc.serveur.issues[numero].commentaires) == 1


async def test_non_verifies_marque_imitee_par_l_agent_ignoree(banc: Banc) -> None:
    numero = banc.session_prete()
    imitation = f"<!-- cadence:non-verifies:{PASSE} -->\n- Rendu sous Windows"
    banc.serveur.commenter(numero, banc.agents.login, imitation)
    banc.serveur.refus_commentaires = (403, {})
    assert await banc.depot.publier_non_verifies(B, PASSE, ELEMENTS) == ()


async def test_non_verifies_sans_pr_ou_refuses_ne_sont_pas_dits_publies(banc: Banc) -> None:
    banc.serveur.pousser(B, {"src/a.py": "a"})
    assert await banc.depot.publier_non_verifies(B, PASSE, ELEMENTS) == ()
    banc.serveur.ouvrir_pr(B)
    banc.serveur.refus_commentaires = (422, {})
    assert await banc.depot.publier_non_verifies(B, PASSE, ELEMENTS) == ()


@pytest.mark.parametrize(
    ("code", "entetes", "definitif"),
    [
        (403, {}, True),
        (404, {}, True),
        (422, {}, True),
        (403, {"x-ratelimit-remaining": "0"}, False),
        (403, {"retry-after": "60"}, False),
        (500, {}, False),
    ],
)
def test_refus_definitif_d_une_ecriture(
    code: int, entetes: dict[str, str], definitif: bool
) -> None:
    reponse = SimpleNamespace(status_code=code, headers=entetes)
    erreur = cast(RequestFailed, SimpleNamespace(response=reponse))
    assert _refus_definitif(erreur) is definitif


async def test_non_verifies_erreur_passagere_remonte(banc: Banc) -> None:
    """Temporal relance l'activité : rien n'est conclu sur une panne de GitHub."""
    banc.session_prete()
    banc.serveur.refus_commentaires = (500, {})
    with pytest.raises((RequestFailed, RequestError)):
        await asyncio.wait_for(banc.depot.publier_non_verifies(B, PASSE, ELEMENTS), 20)


async def test_dossier_de_main(banc: Banc) -> None:
    assert await banc.depot.lister_dossier_main("sessions") == ()
    banc.serveur.pousser("main", {"sessions/01-socle.md": "s", "sessions/02-notes.md": "n"})
    assert await banc.depot.lister_dossier_main("sessions/") == (
        "sessions/01-socle.md",
        "sessions/02-notes.md",
    )


# --- Tags (session 29) --------------------------------------------------------------------


async def test_tag_cree_une_seule_fois_jamais_deplace(banc: Banc) -> None:
    livre = banc.serveur.refs["main"]
    assert await banc.depot.creer_tag("v1.0.0", livre) == livre
    suivant = banc.serveur.pousser("main", {"src/a.py": "a"})
    # Rejouée, l'activité retrouve le tag ; `main` a avancé, le tag ne bouge pas.
    assert await banc.depot.creer_tag("v1.0.0", livre) == livre
    assert await banc.depot.creer_tag("v1.0.0", suivant) == livre
    assert await banc.depot.tags() == banc.serveur.tags == {"v1.0.0": livre}


async def test_tag_annote_du_porteur_lu_par_son_commit(banc: Banc) -> None:
    livre = banc.serveur.refs["main"]
    banc.serveur.tags["v1.0.0"] = livre
    banc.serveur.tags_annotes["v1.0.0"] = "f" * 40
    assert await banc.depot.creer_tag("v1.0.0", livre) == livre


async def test_tag_reponse_perdue_apres_la_creation(
    banc: Banc, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Le tag apparaît entre la lecture et la création : GitHub répond 422, le tag est relu."""
    livre = banc.serveur.refs["main"]
    lire, lectures = banc.depot._commit_du_tag, 0

    async def lire_en_retard(nom: str) -> str | None:
        nonlocal lectures
        lectures += 1
        if lectures == 1:
            banc.serveur.tags[nom] = livre
            return None
        return await lire(nom)

    monkeypatch.setattr(banc.depot, "_commit_du_tag", lire_en_retard)
    assert await banc.depot.creer_tag("v1.0.0", livre) == livre
    assert lectures == 2


async def test_tag_refuse_par_github_dit_quoi_verifier(banc: Banc) -> None:
    banc.serveur.refus_tag = (403, {})
    with pytest.raises(TagRefuse, match="Contents : Read and write"):
        await banc.depot.creer_tag("v1.0.0", banc.serveur.refs["main"])
    assert banc.serveur.tags == {}


async def test_ci_du_commit_livre_et_non_de_la_tete(banc: Banc) -> None:
    livre = banc.serveur.refs["main"]
    banc.serveur.poser_check(livre, "tests")
    banc.serveur.poser_check(banc.serveur.pousser("main", {"src/a.py": "a"}), "tests", "failure")
    assert (await banc.depot.ci_commit(livre)).verte
    assert (await banc.depot.ci_main()).etat is EtatCI.ROUGE


# --- PR ouverte par l'Orchestrateur (DP-6) --------------------------------------------------------


async def test_pr_ouverte_une_seule_fois(banc: Banc) -> None:
    banc.serveur.pousser("plan/v2", {"sessions/04-tri.md": "s"})
    numero = await banc.depot.ouvrir_pr("plan/v2", "[PLAN] v2", "Corps")
    pr = banc.serveur.prs[numero]
    assert (pr.titre, pr.corps, pr.brouillon) == ("[PLAN] v2", "Corps", True)
    # Activité rejouée, ou PR ouverte entre-temps par l'agent.
    assert await banc.depot.ouvrir_pr("plan/v2", "[PLAN] v2", "Corps") == numero
    assert len(banc.serveur.prs) == 1


async def test_pr_refusee_dit_quelle_permission_verifier(banc: Banc) -> None:
    banc.serveur.pousser("plan/v2", {"sessions/04-tri.md": "s"})
    banc.serveur.refus_pr = (403, {"message": "Resource not accessible by integration"})
    with pytest.raises(PrRefusee, match="Pull requests : Read and write"):
        await banc.depot.ouvrir_pr("plan/v2", "[PLAN] v2", "Corps")


async def test_pr_refusee_par_un_422_n_accuse_pas_les_droits(banc: Banc) -> None:
    banc.serveur.pousser("plan/v2", {"sessions/04-tri.md": "s"})
    banc.serveur.refus_pr = (422, {"message": "Validation Failed"})
    with pytest.raises(PrRefusee, match="apporte au moins un commit") as refus:
        await banc.depot.ouvrir_pr("plan/v2", "[PLAN] v2", "Corps")
    assert "permission" not in str(refus.value)


async def test_fichiers_lus_a_une_reference(banc: Banc) -> None:
    sha = banc.serveur.pousser("main", {"pyproject.toml": "a"})
    banc.serveur.pousser("main", {"pyproject.toml": "b"})
    assert await banc.depot.lire_fichiers(["pyproject.toml", "absent"], sha) == {
        "pyproject.toml": "a"
    }
    assert await banc.depot.lire_fichiers(["pyproject.toml"]) == {"pyproject.toml": "b"}
