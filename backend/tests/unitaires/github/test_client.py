"""Client GitHub (`DepotGitHub`) contre le faux serveur : Apps, faits, fusion, journal."""

import asyncio
import contextlib
import io
import uuid
import zipfile
from collections.abc import AsyncIterator
from datetime import UTC, datetime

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
    ci_verte,
    creer_client,
    jeton_installation,
    message_acces_refuse,
    non_verifies_du_corps,
    rulesets,
    verdict_sur_dernier_commit_de_code,
)
from cadence.github.faits import FichierExistant, FusionRefusee
from cadence.github.journal import consigner_ligne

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
    main, sessions, autres = rulesets(101, ["tests"])
    contournement = {"actor_id": 101, "actor_type": "Integration", "bypass_mode": "always"}
    for r in (main, sessions, autres):
        assert r["bypass_actors"] == [contournement]
        assert r["enforcement"] == "active"
    assert main["conditions"]["ref_name"]["include"] == ["~DEFAULT_BRANCH"]
    types_main = {r["type"] for r in main["rules"]}
    assert {"update", "deletion", "non_fast_forward", "required_linear_history"} <= types_main
    checks = next(r for r in main["rules"] if r["type"] == "required_status_checks")
    assert checks["parameters"]["required_status_checks"] == [{"context": "tests"}]
    assert sessions["conditions"]["ref_name"]["include"] == ["refs/heads/session/**"]
    assert {r["type"] for r in sessions["rules"]} == {"deletion", "non_fast_forward"}
    assert "refs/heads/session/**" in autres["conditions"]["ref_name"]["exclude"]
    assert not any(r["type"] == "required_status_checks" for r in rulesets(1, [])[0]["rules"])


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


async def test_faits_passe_sans_pr_ni_branche(banc: Banc) -> None:
    faits = await banc.depot.faits_passe(B, "03", uuid.uuid4())
    assert not faits.pr_presente and not faits.ci_verte and faits.fichiers_branche == ()
    banc.serveur.pousser(B, {"src/a.py": "a"})
    faits = await banc.depot.faits_passe(B, "03", uuid.uuid4())
    assert faits.fichiers_branche == ("src/a.py",) and not faits.ci_verte


async def test_ci_de_main(banc: Banc) -> None:
    assert not await banc.depot.ci_main_verte()
    banc.serveur.poser_check(banc.serveur.refs["main"], "tests")
    assert await banc.depot.ci_main_verte()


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
