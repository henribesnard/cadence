"""Protection de `main` (RP-3) : ce que les règles interdisent, ce qu'elles laissent passer.

GitHub est simulé (`aides.faux_github`) d'après sa documentation des rulesets. Chaque flux
réel d'un projet est rejoué **sous les règles posées** : aucun ne doit être empêché.
"""

import asyncio
import re
from dataclasses import replace
from typing import Any

import httpx
import pytest
from githubkit import GitHub
from githubkit.exception import RequestError

from aides.faux_github import FauxGitHub
from cadence.github.client import (
    APP_AGENTS,
    APP_ORCHESTRATEUR,
    DepotGitHub,
    IdentiteApp,
    creer_client,
    verifier_app,
)
from cadence.github.faits import AccesApp, EtatAcces, EtatProtection
from cadence.github.protection import (
    RULESET_AUTRES,
    RULESET_CHECKS,
    RULESET_MAIN,
    RULESET_SESSIONS,
)

ORCH, AGENTS, PORTEUR = "cadence-orchestrateur[bot]", "cadence-agents[bot]", "porteur"


class Banc:
    def __init__(self) -> None:
        self.serveur = FauxGitHub()
        self.orch = self.serveur.ajouter_app(101, 1001, "cadence-orchestrateur")
        self.agents = self.serveur.ajouter_app(102, 1002, "cadence-agents")
        self.depot = self.depot_de(self.orch)

    def depot_de(self, identite: IdentiteApp) -> DepotGitHub:
        client: GitHub[Any] = creer_client(
            identite, self.serveur.depot, transport=self.serveur.transport()
        )
        return DepotGitHub(
            self.serveur.depot,
            client,
            login_orchestrateur=self.orch.login,
            login_agents=self.agents.login,
            app_orchestrateur_id=self.orch.app_id,
            app_agents_id=self.agents.app_id,
        )

    def noms(self) -> list[str]:
        return [str(r["name"]) for r in self.serveur.rulesets]


@pytest.fixture
def banc() -> Banc:
    return Banc()


async def test_protection_posee_puis_relue(banc: Banc) -> None:
    protection = await banc.depot.proteger()
    assert protection.etat is EtatProtection.PROTEGEE
    assert protection.creees == (RULESET_MAIN, RULESET_SESSIONS, RULESET_AUTRES)
    assert protection.points == ()
    # L'effet est relu sur GitHub après la création, pas supposé.
    lus = [(m, c) for m, c, _ in banc.serveur.requetes if "/rules/branches/" in c]
    assert any(c.endswith("/rules/branches/main") for _, c in lus)
    creation = max(
        i
        for i, (m, c, _) in enumerate(banc.serveur.requetes)
        if (m, c[-9:]) == ("POST", "/rulesets")
    )
    assert any("/rules/branches/" in c for _, c, _ in banc.serveur.requetes[creation:])


async def test_protection_idempotente(banc: Banc) -> None:
    await banc.depot.proteger()
    avant = [dict(r) for r in banc.serveur.rulesets]
    seconde = await banc.depot.proteger()
    assert seconde.etat is EtatProtection.PROTEGEE and seconde.creees == ()
    assert banc.serveur.rulesets == avant


@pytest.mark.parametrize("branche", ["main", "autre"])
async def test_un_agent_n_ecrit_ni_sur_main_ni_ailleurs(banc: Banc, branche: str) -> None:
    assert banc.serveur.refus_de_regle(AGENTS, branche) is None  # avant : rien ne l'empêche
    await banc.depot.proteger()
    assert banc.serveur.refus_de_regle(AGENTS, branche) is not None
    assert banc.serveur.refus_de_regle(AGENTS, branche, par_pr=True) is not None
    assert banc.serveur.refus_de_regle(AGENTS, branche, "deletion") is not None


@pytest.mark.parametrize("branche", ["plan/v1", "plan/v12", "session/01-socle", "session/R1-x"])
@pytest.mark.parametrize("compte", [ORCH, AGENTS, PORTEUR])
async def test_branches_de_travail_ouvertes(banc: Banc, branche: str, compte: str) -> None:
    """L'agent planificateur écrit sur `plan/*`, les autres sur `session/*` (réparation de
    `main` comprise), et le porteur corrige la PR du plan."""
    await banc.depot.proteger()
    for operation in ("creation", "update"):
        assert banc.serveur.refus_de_regle(compte, branche, operation) is None


@pytest.mark.parametrize("branche", ["plan/v1", "session/01-socle"])
async def test_pas_de_reecriture_par_un_agent(banc: Banc, branche: str) -> None:
    await banc.depot.proteger()
    for operation in ("non_fast_forward", "deletion"):
        assert banc.serveur.refus_de_regle(AGENTS, branche, operation) is not None


async def test_flux_de_l_orchestrateur_sous_les_regles(banc: Banc) -> None:
    """Branche préparée, décision et journal écrits, tag posé, PR du plan et PR de session
    fusionnées, même quand le check obligatoire porte un autre nom."""
    await banc.depot.proteger()
    depot = banc.depot
    await depot.ecrire_sur_main("decisions/2026-12-24-a.md", "A", "[DECISION] a")
    await depot.modifier_sur_main("ROADMAP.md", lambda _: "journal\n", "[ROADMAP] S-01")
    for branche in ("plan/v1", "session/01-socle", "session/R1-reparation"):
        await depot.preparer_branche(branche)
        sha = banc.serveur.pousser(branche, {f"{branche}.md": "x"})
        banc.serveur.poser_check(sha, "Tests Python 3.12")
        await depot.ouvrir_pr(branche, "t", "c")
        assert await depot.fusionner(branche, sha, "t")
    assert (await depot.proteger()).checks == ("Tests Python 3.12",)
    sha = banc.serveur.pousser("session/02-suite", {"b.py": "b"})
    banc.serveur.poser_check(sha, "job renommé")
    await depot.ouvrir_pr("session/02-suite", "t", "c")
    assert await depot.fusionner("session/02-suite", sha, "t")
    assert await depot.creer_tag("v1.0.0", banc.serveur.refs["main"])


async def test_le_porteur_passe_par_une_pull_request(banc: Banc) -> None:
    """Il ne pousse plus sur `main`, mais fusionne lui-même ses PR (CI, spécification)."""
    protection = await banc.depot.proteger()
    assert banc.serveur.refus_de_regle(PORTEUR, "main") is not None
    assert banc.serveur.refus_de_regle(PORTEUR, "main", par_pr=True) is None
    assert banc.serveur.refus_de_regle(PORTEUR, "ci-du-projet", "creation") is None
    assert "pull request" in protection.message


async def test_checks_obligatoires_seulement_s_ils_existent(banc: Banc) -> None:
    """Un nom de check inventé bloquerait toute fusion : seuls les noms observés servent."""
    assert RULESET_CHECKS not in (await banc.depot.proteger()).creees
    await banc.depot.preparer_branche("session/01-socle")
    sha = banc.serveur.pousser("session/01-socle", {"a.py": "a"})
    banc.serveur.poser_check(sha, "Tests Python 3.12")
    banc.serveur.poser_check(sha, "lint", "failure")
    await banc.depot.ouvrir_pr("session/01-socle", "t", "c")
    await banc.depot.fusionner("session/01-socle", sha, "t")
    protection = await banc.depot.proteger()
    assert protection.creees == (RULESET_CHECKS,)
    regle = next(r for r in banc.serveur.rulesets if r["name"] == RULESET_CHECKS)
    assert regle["rules"][0]["parameters"]["required_status_checks"] == [
        {"context": "Tests Python 3.12"}
    ]


# --- Refus et règles déjà là -----------------------------------------------------------


async def test_droit_administration_manquant(banc: Banc) -> None:
    banc.serveur.refus_rulesets = (403, "Resource not accessible by integration")
    protection = await banc.depot.proteger()
    assert protection.etat is EtatProtection.REFUSEE
    assert "Administration" in (protection.action or "")
    assert "Orchestrateur" in (protection.action or "")


async def test_offre_github_insuffisante(banc: Banc) -> None:
    banc.serveur.refus_rulesets = (
        403,
        "Upgrade to GitHub Pro or make this repository public to enable this feature.",
    )
    protection = await banc.depot.proteger()
    assert protection.etat is EtatProtection.REFUSEE
    assert "privé" in protection.message
    assert "public" in (protection.action or "") and "Pro" in (protection.action or "")


@pytest.mark.parametrize("code", [500, 503])
async def test_panne_github_n_est_pas_un_refus(banc: Banc, code: int) -> None:
    """Une panne est passagère : elle remonte, Temporal relance."""
    banc.serveur.panne = code
    with pytest.raises(RequestError):
        await banc.depot.proteger()


async def test_regle_du_porteur_ni_ecrasee_ni_ignoree(banc: Banc) -> None:
    """Le porteur exige une revue sur `main` : Cadence la garde et dit ce qu'elle bloque."""
    sienne = banc.serveur.poser_ruleset(
        {
            "name": "Mes règles",
            "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
            "rules": [{"type": "pull_request", "parameters": {}}],
        }
    )
    copie = dict(sienne)
    protection = await banc.depot.proteger()
    assert sienne == copie and sienne in banc.serveur.rulesets
    assert protection.etat is EtatProtection.INCOMPLETE
    assert any("Mes règles" in p and "main" in p for p in protection.points)


async def test_regle_du_porteur_sans_effet_sur_cadence(banc: Banc) -> None:
    banc.serveur.poser_ruleset(
        {
            "name": "Anti-suppression",
            "conditions": {"ref_name": {"include": ["~ALL"], "exclude": []}},
            "rules": [{"type": "deletion"}, {"type": "non_fast_forward"}],
        }
    )
    assert (await banc.depot.proteger()).etat is EtatProtection.PROTEGEE


async def test_regle_qui_bloque_les_agents(banc: Banc) -> None:
    """Anciennes règles de Cadence, posées à la main : `plan/*` y était fermée aux agents."""
    banc.serveur.poser_ruleset(
        {
            "name": RULESET_AUTRES,
            "bypass_actors": [
                {"actor_id": 101, "actor_type": "Integration", "bypass_mode": "always"}
            ],
            "conditions": {
                "ref_name": {
                    "include": ["~ALL"],
                    "exclude": ["~DEFAULT_BRANCH", "refs/heads/session/**"],
                }
            },
            "rules": [{"type": "creation"}, {"type": "update"}, {"type": "deletion"}],
        }
    )
    protection = await banc.depot.proteger()
    assert protection.etat is EtatProtection.INCOMPLETE
    assert any("plan/" in p and RULESET_AUTRES in p for p in protection.points)


async def test_ruleset_desactive_a_la_main_signale(banc: Banc) -> None:
    await banc.depot.proteger()
    banc.serveur.rulesets[0]["enforcement"] = "disabled"
    protection = await banc.depot.proteger()
    assert protection.etat is EtatProtection.INCOMPLETE
    assert protection.creees == ()
    assert any(RULESET_MAIN in p for p in protection.points)
    assert banc.serveur.rulesets[0]["enforcement"] == "disabled"


async def test_ancienne_protection_de_branche_signalee(banc: Banc) -> None:
    banc.serveur.protection_classique = {"required_pull_request_reviews": {}}
    protection = await banc.depot.proteger()
    assert protection.etat is EtatProtection.INCOMPLETE
    assert any(re.search("branch protection", p) for p in protection.points)


async def test_creation_simultanee(banc: Banc) -> None:
    """Le bouton de l'interface et le pilotage protègent en même temps : un seul jeu de
    règles, et aucun des deux ne s'arrête sur le refus « nom déjà pris »."""
    a, b = await asyncio.gather(banc.depot.proteger(), banc.depot.proteger())
    assert a.etat is b.etat is EtatProtection.PROTEGEE
    assert banc.noms() == [RULESET_MAIN, RULESET_SESSIONS, RULESET_AUTRES]


async def test_message_de_github_sans_jeton(banc: Banc) -> None:
    banc.serveur.refus_rulesets = (422, "Invalid rule " + "x" * 2000)
    protection = await banc.depot.proteger()
    assert protection.etat is EtatProtection.REFUSEE
    assert len(protection.message) < 700
    assert httpx.codes.UNPROCESSABLE_ENTITY.value == 422 and "422" in protection.message


# --- Accès des deux Apps avant la création d'un projet (RP-1) ---------------------------


async def _acces(banc: Banc, identite: IdentiteApp, app: str, depot: str | None = None) -> AccesApp:
    return await verifier_app(
        identite, depot or banc.serveur.depot, app, transport=banc.serveur.transport()
    )


async def test_les_deux_apps_atteignent_le_depot(banc: Banc) -> None:
    for identite, app in ((banc.orch, APP_ORCHESTRATEUR), (banc.agents, APP_AGENTS)):
        assert (await _acces(banc, identite, app)).etat is EtatAcces.ACCESSIBLE


@pytest.mark.parametrize("app", [APP_ORCHESTRATEUR, APP_AGENTS])
async def test_depot_hors_de_l_installation(banc: Banc, app: str) -> None:
    identite = banc.orch if app == APP_ORCHESTRATEUR else banc.agents
    banc.serveur.installations_sans_le_depot.add(identite.installation_id)
    lu = await _acces(banc, identite, app)
    assert lu.etat is EtatAcces.REFUSE
    assert f"App « {app} »" in lu.cause and "Repository access" in lu.action


async def test_homonyme_d_un_autre_compte(banc: Banc) -> None:
    """GitHub ne reçoit que le nom du dépôt : `ailleurs/projet-jouet` n'est pas le nôtre."""
    lu = await _acces(banc, banc.agents, APP_AGENTS, "ailleurs/projet-jouet")
    assert lu.etat is EtatAcces.REFUSE


async def test_installation_inconnue_ou_cle_invalide(banc: Banc) -> None:
    perdue = replace(banc.agents, installation_id=9999)
    lu = await _acces(banc, perdue, APP_AGENTS)
    assert lu.etat is EtatAcces.REFUSE and "INSTALLATION_ID" in lu.action
    usurpee = replace(banc.orch, cle_privee=banc.agents.cle_privee)
    lu = await _acces(banc, usurpee, APP_ORCHESTRATEUR)
    assert lu.etat is EtatAcces.REFUSE and "CADENCE_GITHUB_ORCH_PRIVATE_KEY" in lu.action


async def test_panne_de_github_n_est_pas_un_acces_manquant(banc: Banc) -> None:
    banc.serveur.panne = 503
    assert (await _acces(banc, banc.agents, APP_AGENTS)).etat is EtatAcces.PANNE

    def coupure(requete: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("réseau coupé", request=requete)

    lu = await verifier_app(
        banc.agents, banc.serveur.depot, APP_AGENTS, transport=httpx.MockTransport(coupure)
    )
    assert lu.etat is EtatAcces.PANNE


async def test_protection_impossible_sans_acces(banc: Banc) -> None:
    banc.serveur.installations_sans_le_depot.add(banc.orch.installation_id)
    protection = await banc.depot.proteger()
    assert protection.etat is EtatProtection.REFUSEE
    assert "Repository access" in (protection.action or "")
