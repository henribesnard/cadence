"""Adaptateurs de CLI d'abonnement (`vibe`, `claude_code`) sans Docker (session 20).

Règles pures (ordre d'exécution, lecture des sorties, quota épuisé) et cycle de vie sur un
faux runner. Le fonctionnement dans le bac à sable (proxy réel, CLI simulées, faux
fournisseur) est vérifié par `tests/integration/cli_abonnement`.

Les sorties utilisées ici reprennent les formats constatés avec Vibe 3.2.3 (`export.json`,
schéma 1) et Claude Code 2.1.346 (objet `result`) : `docs/adr/0017-cli-abonnement.md`.
"""

import base64
import json
import re
import uuid
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest
from pydantic import SecretStr

from aides.faux_runner import FauxRunner, execution
from cadence.adaptateurs.claude_code import (
    PROFIL as PROFIL_CLAUDE,
)
from cadence.adaptateurs.claude_code import (
    AdaptateurClaudeCode,
    lire_claude,
    quota_claude,
)
from cadence.adaptateurs.cli_abonnement import (
    DEBUT_AGENT,
    EXPORT,
    FIN_AGENT,
    MARGE_EXPORT,
    SORTIE,
    UNITE_COUT_CLI,
    JetonAbonnement,
    JetonHorsAdaptateur,
    Marqueurs,
    ParametresCli,
    SortieCli,
    conclure_cli,
    construire_execution_cli,
    decimal_ou_none,
    duree_cli,
    lire_marqueurs,
)
from cadence.adaptateurs.compte_rendu import Relancer, en_bloc, valider
from cadence.adaptateurs.conteneur import MARGE_ARRET, TAILLE_PROMPT_MAX, AccesDepot
from cadence.adaptateurs.interface import EtatPasse, OrdreDePasse, ResultatPasse
from cadence.adaptateurs.moteur_neutre import entete_git_basic
from cadence.adaptateurs.vibe import PROFIL as PROFIL_VIBE
from cadence.adaptateurs.vibe import (
    AdaptateurVibe,
    lire_vibe,
    quota_vibe,
    textes_assistant,
)
from cadence.bac_a_sable.runner import OrdreInvalide, Runner, SecretInjecte
from cadence.config import charger_configuration
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse
from cadence.pilotage import worker

# Forme PEM factice (sans valeur réelle) : la configuration exige « -----BEGIN ».
CLE_FACTICE_AGENTS = (
    "-----BEGIN RSA PRIVATE KEY-----\ncle-privee-factice-agents\n-----END RSA PRIVATE KEY-----\n"
)

JETON_VIBE = JetonAbonnement("vibe", SecretStr("valeur-de-test-vibe"))
JETON_CLAUDE = JetonAbonnement("claude_code", SecretStr("valeur-de-test-claude"))
PARAMETRES = ParametresCli(image="cadence-passe-vibe:essai")
ACCES = AccesDepot(
    url="https://depot.exemple.test/exemple/projet.git",
    secrets=(SecretInjecte("depot.exemple.test", "Authorization", entete_git_basic("jeton")),),
)
COMPTE_RENDU = {
    "type_passe": "developpement",
    "etat": "terminée",
    "criteres": [{"code": "C1", "atteint": True, "preuve": "test_c1"}],
    "commits": ["abc1234"],
}
BLOC = en_bloc(valider(COMPTE_RENDU))


def ordre(**options: Any) -> OrdreDePasse:
    valeurs: dict[str, Any] = {
        "passe_id": uuid.uuid4(),
        "session_numero": "01",
        "type_passe": TypePasse.DEVELOPPEMENT,
        "agent": "vibe",
        "depot": "exemple/projet",
        "branche": "session/01-socle",
        "prompt": "Réalise la session 01.",
        "domaines_reseau": ("pypi.org",),
        "duree_max": timedelta(hours=1),
    }
    return OrdreDePasse(**(valeurs | options))


def b64(objet: Any) -> str:
    return base64.b64encode(json.dumps(objet).encode()).decode()


def export_vibe(outcome: str = "finished", **autres: Any) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "vibe_version": "3.2.3",
        "outcome": outcome,
        "stop_reason": None,
        "error": None,
        "usage": {
            "input_tokens": 120,
            "output_tokens": 30,
            "cached_input_tokens": 0,
            "total_tokens": 150,
        },
        "cost_usd": 0.0125,
        "steps": 3,
        "exit_code": 0,
        **autres,
    }


def sortie_vibe(
    textes: list[str], export: dict[str, Any] | None = None, code: int = 0, bruit: str = ""
) -> str:
    lignes = ["Cloning…", DEBUT_AGENT, bruit, f"{FIN_AGENT} {code}", f"{SORTIE} {b64(textes)}"]
    if export is not None:
        lignes.append(f"{EXPORT} {b64(export)}")
    return "\n".join(lignes)


def resultat_claude(texte: str = BLOC, **autres: Any) -> dict[str, Any]:
    return {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": texte,
        "num_turns": 7,
        "total_cost_usd": 0.42,
        "api_error_status": None,
        "terminal_reason": "completed",
        **autres,
    }


def sortie_claude(resultat: dict[str, Any] | None, code: int = 0) -> str:
    lignes = [DEBUT_AGENT, f"{FIN_AGENT} {code}"]
    if resultat is not None:
        lignes.append(f"{SORTIE} {b64(resultat)}")
    return "\n".join(lignes)


# --- Jeton et ordre d'exécution -------------------------------------------------------------


def test_jeton_pose_par_le_proxy_vers_le_seul_domaine_officiel() -> None:
    o = ordre(modele="devstral-2")
    ex = construire_execution_cli(PROFIL_VIBE, o, PARAMETRES, JETON_VIBE, ACCES, o.prompt, 0, {})
    jeton, depot = ex.secrets
    assert (jeton.domaine, jeton.entete, jeton.variable) == (
        "api.mistral.ai",
        "Authorization",
        "MISTRAL_API_KEY",
    )
    assert jeton.valeur.get_secret_value() == "Bearer valeur-de-test-vibe"
    assert depot.domaine == "depot.exemple.test"
    # Aucune variable ne porte la valeur : le runner pose une valeur factice dans la variable.
    assert all("valeur-de-test" not in v for v in ex.variables.values())
    assert "MISTRAL_API_KEY" not in ex.variables
    assert ex.domaines == ("pypi.org", "api.mistral.ai", "depot.exemple.test")
    assert ex.commande == ("cadence-passe-vibe",)
    assert ex.variables["CADENCE_MODELE"] == "devstral-2"
    assert ex.variables["CADENCE_TOURS_MAX"] == "150"
    assert ex.variables["CADENCE_DUREE_CLI_S"] == str(int((o.duree_max - MARGE_EXPORT).seconds))
    assert ex.limites.duree == o.duree_max + MARGE_ARRET


def test_jeton_refuse_hors_de_son_adaptateur() -> None:
    o = ordre()
    with pytest.raises(JetonHorsAdaptateur):
        construire_execution_cli(PROFIL_CLAUDE, o, PARAMETRES, JETON_VIBE, ACCES, o.prompt, 0, {})
    runner = cast(Runner, FauxRunner())

    async def acces(_: str) -> AccesDepot:
        return ACCES

    with pytest.raises(JetonHorsAdaptateur):
        AdaptateurClaudeCode(runner, PARAMETRES, JETON_VIBE, acces)
    with pytest.raises(JetonHorsAdaptateur):
        AdaptateurVibe(runner, PARAMETRES, JETON_CLAUDE, acces)
    with pytest.raises(JetonHorsAdaptateur):
        AdaptateurVibe(runner, PARAMETRES, JetonAbonnement("moteur_neutre", SecretStr("x")), acces)


def test_aucun_autre_secret_vers_le_domaine_de_l_abonnement() -> None:
    o = ordre()
    acces = AccesDepot(
        url=ACCES.url,
        secrets=(SecretInjecte("api.mistral.ai", "X-Autre", SecretStr("valeur")),),
    )
    with pytest.raises(JetonHorsAdaptateur):
        construire_execution_cli(PROFIL_VIBE, o, PARAMETRES, JETON_VIBE, acces, o.prompt, 0, {})


def test_jeton_invalide_et_masque() -> None:
    for valeur in ("", "  ", "a\nb"):
        with pytest.raises(ValueError, match="jeton"):
            JetonAbonnement("vibe", SecretStr(valeur))
    assert "valeur-de-test" not in repr(JETON_VIBE)
    assert "valeur-de-test" not in str(JETON_VIBE)


def test_parametres_et_durees() -> None:
    with pytest.raises(ValueError, match="image"):
        ParametresCli(image=" ")
    with pytest.raises(ValueError, match="tours"):
        ParametresCli(image="i", tours_max=0)
    sans_tours = ParametresCli(image="i", tours_max=None)
    o = ordre()
    ex = construire_execution_cli(PROFIL_VIBE, o, sans_tours, JETON_VIBE, ACCES, o.prompt, 2, {})
    assert "CADENCE_TOURS_MAX" not in ex.variables
    assert "CADENCE_MODELE" not in ex.variables
    assert ex.variables["CADENCE_TENTATIVE"] == "2"
    assert duree_cli(timedelta(minutes=3)) == 60
    assert duree_cli(timedelta(hours=1)) == 3300


def test_ordre_trop_long_refuse() -> None:
    o = ordre()
    with pytest.raises(OrdreInvalide):
        construire_execution_cli(
            PROFIL_VIBE, o, PARAMETRES, JETON_VIBE, ACCES, "x" * (TAILLE_PROMPT_MAX + 1), 0, {}
        )


def test_variables_propres_aux_cli() -> None:
    runner = cast(Runner, FauxRunner())

    async def acces(_: str) -> AccesDepot:
        return ACCES

    o = ordre()
    vibe = AdaptateurVibe(runner, PARAMETRES, JETON_VIBE, acces).construire(o, ACCES, "p", 0)
    assert vibe.variables["VIBE_ENABLE_TELEMETRY"] == "false"
    claude = AdaptateurClaudeCode(runner, PARAMETRES, JETON_CLAUDE, acces).construire(
        o, ACCES, "p", 0
    )
    assert claude.variables["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] == "1"
    assert claude.secrets[0].domaine == "api.anthropic.com"
    assert claude.secrets[0].variable == "CLAUDE_CODE_OAUTH_TOKEN"
    # Jamais de clé d'API Anthropic : elle passerait avant le jeton d'abonnement (`-p`).
    assert "ANTHROPIC_API_KEY" not in claude.variables


# --- Lecture des sorties --------------------------------------------------------------------


def test_marqueurs() -> None:
    m = lire_marqueurs(sortie_vibe(["a"], export_vibe(), code=3))
    assert m.code_cli == 3
    assert json.loads(m.sortie or b"") == ["a"]
    assert json.loads(m.export or b"")["outcome"] == "finished"
    assert lire_marqueurs(f"{FIN_AGENT} x\n{SORTIE} !!!") == Marqueurs(None, None, None)


def test_decimal_ou_none() -> None:
    assert decimal_ou_none(0.0125) == Decimal("0.0125")
    assert decimal_ou_none(3) == Decimal(3)
    for valeur in (None, True, "1", -1, float("nan"), float("inf")):
        assert decimal_ou_none(valeur) is None


def test_vibe_fini_textes_et_consommation() -> None:
    sortie = lire_vibe(lire_marqueurs(sortie_vibe(["Je commence.", BLOC], export_vibe())))
    assert sortie.textes == (BLOC, "Je commence.")
    assert sortie.echec is None and sortie.quota is None
    assert (sortie.quantite, sortie.unite) == (Decimal("0.0125"), UNITE_COUT_CLI)
    assert "finished" in sortie.bilan and "150 jetons" in sortie.bilan


def test_vibe_cout_inconnu_consommation_en_jetons() -> None:
    """D-P5-2 : 0,0 $ veut dire « prix inconnu » ; Vibe publie alors les jetons."""
    sortie = lire_vibe(lire_marqueurs(sortie_vibe([BLOC], export_vibe(cost_usd=0.0))))
    assert (sortie.quantite, sortie.unite) == (Decimal(150), "jetons")


@pytest.mark.parametrize(
    "autres",
    [
        {"cost_usd": 0.0, "usage": {}},
        {"cost_usd": None, "usage": None},
        # Des appels de modèle sans jeton rapporté : Vibe ne les a pas comptés.
        {"cost_usd": 0.0, "usage": {"total_tokens": 0}},
    ],
)
def test_vibe_consommation_non_mesuree_jamais_zero(autres: dict[str, Any]) -> None:
    sortie = lire_vibe(lire_marqueurs(sortie_vibe([BLOC], export_vibe(**autres))))
    assert sortie.quantite is None and sortie.unite is None


def test_vibe_sans_appel_de_modele_zero_jeton() -> None:
    export = export_vibe("cancelled", cost_usd=0.0, usage={"total_tokens": 0}, steps=0)
    sortie = lire_vibe(lire_marqueurs(sortie_vibe([], export, 1)))
    assert (sortie.quantite, sortie.unite) == (Decimal(0), "jetons")


def test_vibe_textes_depuis_la_sortie_complete() -> None:
    messages = [
        {"role": "user", "content": [{"type": "text", "text": "ordre"}]},
        {"role": "assistant", "content": [{"type": "text", "text": "un"}]},
        {"role": "assistant", "content": "deux"},
        {"role": "assistant", "content": [{"type": "image"}]},
        "trois",
        42,
    ]
    assert textes_assistant(messages) == ("trois", "deux", "un")
    assert textes_assistant({"pas": "une liste"}) == ()


def test_vibe_arret_sur_une_limite() -> None:
    sortie = lire_vibe(
        lire_marqueurs(sortie_vibe(["en cours"], export_vibe("turn_limit", exit_code=3), 3))
    )
    assert sortie.echec == "arrêt sur une limite (turn_limit)"
    assert sortie.quota is None


def test_vibe_lancement_refuse_et_export_absent() -> None:
    erreur = {"message": "unknown model alias", "code": None}
    sortie = lire_vibe(lire_marqueurs(sortie_vibe([], export_vibe("usage_error", error=erreur))))
    assert sortie.echec == "lancement refusé (usage_error) : unknown model alias"
    absent = lire_vibe(lire_marqueurs(sortie_vibe(["x"], None, 1)))
    assert absent.echec == "export.json absent ou illisible"
    assert absent.textes == ("x",)


@pytest.mark.parametrize(
    "message",
    [
        "Error response 429: Requests rate limit exceeded",
        "Monthly usage limit reached for this workspace",
        "quota exceeded",
    ],
)
def test_vibe_quota_epuise_par_l_erreur_d_api(message: str) -> None:
    export = export_vibe("infrastructure_failure", error={"message": message, "code": None})
    sortie = lire_vibe(lire_marqueurs(sortie_vibe([], export, 2)))
    assert sortie.quota is not None and sortie.quota.message == message
    assert sortie.echec is not None and "infrastructure_failure" in sortie.echec


def test_vibe_quota_forme_constatee() -> None:
    """Export de Vibe 3.2.3 après ses relances face à des 429 (constaté ; le corps de la
    réponse vient du faux serveur de l'essai)."""
    message = 'API error occurred: Status 429. Body: {"object": "error"}'
    export = export_vibe(
        "infrastructure_failure",
        error={"message": message, "code": "rate_limit"},
        usage={"input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0, "total_tokens": 0},
        cost_usd=0.0,
        steps=1,
        exit_code=2,
    )
    quota = quota_vibe(export)
    assert quota is not None and quota.message == f"rate_limit {message}"
    assert quota_vibe(dict(export, error={"message": "inconnue", "code": "rate_limit"}))


def test_vibe_panne_d_api_qui_n_est_pas_un_quota() -> None:
    export = export_vibe(
        "infrastructure_failure", error={"message": "Connection reset by peer", "code": None}
    )
    assert quota_vibe(export) is None


def test_vibe_relances_429_jusqu_a_la_limite_de_temps() -> None:
    """Constaté avec Vibe 3.2.3 : face à des 429, il relance jusqu'à `--time-limit` et
    rend `deadline` sans jeton consommé ni erreur dans l'export."""
    vide = {"input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0, "total_tokens": 0}
    export = export_vibe("deadline", usage=vide, cost_usd=0.0, steps=1)
    assert quota_vibe(export) is not None
    # Une limite de temps atteinte après un vrai travail n'est pas un quota épuisé.
    assert quota_vibe(export_vibe("deadline")) is None
    assert quota_vibe(export_vibe("deadline", usage=vide, steps=0)) is None


def test_claude_succes() -> None:
    sortie = lire_claude(lire_marqueurs(sortie_claude(resultat_claude())))
    assert sortie.textes == (BLOC,)
    assert sortie.echec is None and sortie.quota is None
    assert (sortie.quantite, sortie.unite) == (Decimal("0.42"), UNITE_COUT_CLI)
    assert "7 tours" in sortie.bilan


def test_claude_limite_de_tours() -> None:
    resultat = resultat_claude(
        "", subtype="error_max_turns", is_error=True, errors=["Reached maximum number of turns"]
    )
    sortie = lire_claude(lire_marqueurs(sortie_claude(resultat, 1)))
    assert sortie.echec == "error_max_turns : Reached maximum number of turns"
    assert sortie.textes == ()
    assert sortie.quota is None


def test_claude_quota_epuise_forme_constatee() -> None:
    resultat = resultat_claude(
        "You've hit your 5-hour limit · resets 2am (UTC)",
        is_error=True,
        api_error_status=429,
        terminal_reason="api_error",
    )
    sortie = lire_claude(lire_marqueurs(sortie_claude(resultat, 1)))
    assert sortie.quota is not None
    assert sortie.quota.message.startswith("You've hit your 5-hour limit")
    assert sortie.quota.reprise is None


def test_claude_limitation_de_debit_qui_n_est_pas_le_quota() -> None:
    resultat = resultat_claude(
        "API Error: Server is temporarily limiting requests (not your usage limit) · …",
        is_error=True,
        api_error_status=429,
    )
    assert quota_claude(resultat) is None
    assert quota_claude(resultat_claude("You've hit your weekly limit")) is None  # pas d'erreur
    assert quota_claude(resultat_claude("", is_error=True, api_error_status=429)) is not None


def test_claude_sortie_absente_ou_illisible() -> None:
    for marqueurs in (
        Marqueurs(1, None),
        Marqueurs(1, b"{pas du json"),
        Marqueurs(0, json.dumps({"type": "system"}).encode()),
    ):
        assert lire_claude(marqueurs).echec == "sortie JSON de Claude Code absente ou illisible"


# --- Conclusion ---------------------------------------------------------------------------


def test_conclure_compte_rendu_accepte_avec_consommation() -> None:
    ex = execution("journal\n" + sortie_claude(resultat_claude()))
    sortie = lire_claude(lire_marqueurs(ex.journaux))
    issue = conclure_cli("claude_code", TypePasse.DEVELOPPEMENT, ex, 0, sortie, Marqueurs(0))
    assert isinstance(issue, ResultatPasse) and issue.compte_rendu is not None
    assert issue.compte_rendu.etat is EtatCompteRendu.TERMINEE
    assert (issue.quantite, issue.unite) == (Decimal("0.42"), UNITE_COUT_CLI)
    assert issue.cout_eur == 0 and not issue.cout_mesure
    assert issue.journaux[0].startswith("claude_code : tentative 1")
    assert all(not ligne.startswith("cadence:") for ligne in issue.journaux)
    assert "journal" in issue.journaux


def test_conclure_relance_puis_echec_sans_compte_rendu() -> None:
    ex = execution("")
    sortie = SortieCli(textes=("Fini, sans bloc.",))
    assert isinstance(conclure_cli("vibe", None, ex, 0, sortie, Marqueurs(0)), Relancer)
    echec = conclure_cli("vibe", None, ex, 1, sortie, Marqueurs(0))
    assert isinstance(echec, ResultatPasse) and echec.compte_rendu is None
    assert echec.motif_echec


def test_conclure_quota_epuise_sans_relance() -> None:
    export = export_vibe("infrastructure_failure", error={"message": "429 rate limit"})
    ex = execution(sortie_vibe([], export, 2), code=2)
    marqueurs = lire_marqueurs(ex.journaux)
    issue = conclure_cli("vibe", None, ex, 0, lire_vibe(marqueurs), marqueurs)
    assert isinstance(issue, ResultatPasse)
    assert issue.quota_epuise is not None and issue.compte_rendu is None
    assert issue.motif_echec == "quota de l'abonnement épuisé (vibe) : 429 rate limit"


def test_conclure_echec_de_la_cli_sans_relance() -> None:
    sortie = SortieCli(echec="arrêt sur une limite (turn_limit)")
    issue = conclure_cli("vibe", None, execution("", code=3), 0, sortie, Marqueurs(3))
    assert isinstance(issue, ResultatPasse) and issue.compte_rendu is None
    assert issue.motif_echec is not None
    assert issue.motif_echec.startswith("vibe en échec : arrêt sur une limite")
    assert issue.quantite is None and issue.unite is None


def test_conclure_code_non_nul_apres_relance() -> None:
    issue = conclure_cli("vibe", None, execution("", code=1), 1, SortieCli(), Marqueurs(1))
    assert isinstance(issue, ResultatPasse)
    assert issue.motif_echec is not None and issue.motif_echec.startswith("vibe en échec (code 1")


def test_conclure_compte_rendu_d_un_autre_type() -> None:
    sortie = SortieCli(textes=(BLOC,))
    issue = conclure_cli("vibe", TypePasse.RECETTE, execution(""), 0, sortie, Marqueurs(0))
    assert isinstance(issue, ResultatPasse) and issue.compte_rendu is None
    assert issue.motif_echec == "compte rendu d'une passe DEVELOPPEMENT, attendu RECETTE"


def test_conclure_planification_acceptee() -> None:
    """D-P3-4 : la critique d'un planificateur réel (Claude Code, Vibe) n'est plus classée en
    échec « hors de la machine à états » ; la consommation reste rapportée."""
    bloc = en_bloc(valider(dict(COMPTE_RENDU, type_passe="planification")))
    ex = execution("")
    sortie = SortieCli(textes=(bloc,), quantite=Decimal("0.3551"), unite=UNITE_COUT_CLI)
    issue = conclure_cli("claude_code", TypePasse.PLANIFICATION, ex, 0, sortie, Marqueurs(0))
    assert isinstance(issue, ResultatPasse) and issue.motif_echec is None
    assert issue.compte_rendu is not None
    assert issue.compte_rendu.type_passe is TypePasse.PLANIFICATION
    assert (issue.quantite, issue.unite) == (Decimal("0.3551"), UNITE_COUT_CLI)


async def test_claude_passe_de_planification_reussie() -> None:
    bloc = en_bloc(valider(dict(COMPTE_RENDU, type_passe="planification")))
    runner = FauxRunner([sortie_claude(resultat_claude(bloc))])
    a = claude(runner)
    o = ordre(
        agent="claude_code",
        session_numero="00",
        type_passe=TypePasse.PLANIFICATION,
        branche="plan/v1",
    )
    poignee = await a.demarrer(o)
    runner.finir(o.passe_id)
    assert await a.etat(poignee) is EtatPasse.TERMINEE
    resultat = await a.resultat(poignee)
    assert resultat.motif_echec is None
    assert resultat.compte_rendu is not None
    assert resultat.compte_rendu.type_passe is TypePasse.PLANIFICATION


# --- Cycle de vie sur un faux runner --------------------------------------------------------


def vibe(runner: FauxRunner) -> AdaptateurVibe:
    async def acces(_: str) -> AccesDepot:
        return ACCES

    return AdaptateurVibe(cast(Runner, runner), PARAMETRES, JETON_VIBE, acces)


def claude(runner: FauxRunner) -> AdaptateurClaudeCode:
    async def acces(_: str) -> AccesDepot:
        return ACCES

    return AdaptateurClaudeCode(cast(Runner, runner), PARAMETRES, JETON_CLAUDE, acces)


async def test_vibe_passe_reussie() -> None:
    runner = FauxRunner([sortie_vibe([BLOC], export_vibe())])
    a = vibe(runner)
    o = ordre()
    poignee = await a.demarrer(o)
    assert poignee.adaptateur == "vibe"
    assert await a.demarrer(o) == poignee  # idempotent
    assert await a.etat(poignee) is EtatPasse.EN_COURS
    runner.finir(o.passe_id)
    assert await a.etat(poignee) is EtatPasse.TERMINEE
    resultat = await a.resultat(poignee)
    assert resultat.compte_rendu is not None and resultat.quantite == Decimal("0.0125")
    assert runner.supprimes == [o.passe_id]
    assert len(runner.lances) == 1


async def test_claude_relance_avec_rappel_puis_succes() -> None:
    runner = FauxRunner(
        [sortie_claude(resultat_claude("Fini.")), sortie_claude(resultat_claude(BLOC))]
    )
    a = claude(runner)
    o = ordre(agent="claude_code")
    poignee = await a.demarrer(o)
    runner.finir(o.passe_id)
    assert await a.etat(poignee) is EtatPasse.EN_COURS  # relance lancée
    assert len(runner.lances) == 2
    assert runner.lances[1].variables["CADENCE_TENTATIVE"] == "1"
    assert runner.lances[1].variables["CADENCE_PROMPT"].endswith(o.prompt)
    runner.finir(o.passe_id)
    assert await a.etat(poignee) is EtatPasse.TERMINEE


async def test_quota_epuise_passe_en_echec_sans_relance() -> None:
    resultat = resultat_claude("You've hit your session limit", is_error=True, api_error_status=429)
    runner = FauxRunner([sortie_claude(resultat, 1)])
    a = claude(runner)
    o = ordre(agent="claude_code")
    poignee = await a.demarrer(o)
    runner.finir(o.passe_id)
    assert await a.etat(poignee) is EtatPasse.ECHEC
    fin = await a.resultat(poignee)
    assert fin.quota_epuise is not None
    assert len(runner.lances) == 1


async def test_annulation() -> None:
    runner = FauxRunner([sortie_vibe([BLOC], export_vibe())])
    a = vibe(runner)
    o = ordre()
    poignee = await a.demarrer(o)
    await a.annuler(poignee)
    assert runner.supprimes == [o.passe_id]
    assert (await a.resultat(poignee)).motif_echec == "passe annulée par l'Orchestrateur"


# --- Configuration du worker et cloisonnement du jeton --------------------------------------

BASE = {
    "CADENCE_DATABASE_URL": "postgresql+asyncpg://u:mdp-factice@127.0.0.1:5432/base",
    "CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:7233",
}
APP_AGENTS = {
    "CADENCE_GITHUB_AGENTS_APP_ID": "12",
    "CADENCE_GITHUB_AGENTS_PRIVATE_KEY": CLE_FACTICE_AGENTS,
    "CADENCE_GITHUB_AGENTS_INSTALLATION_ID": "34",
}
ABONNEMENTS = {
    "CADENCE_VIBE_IMAGE": "cadence-passe-vibe:essai",
    "CADENCE_VIBE_CLE": "essai-vibe-factice",
    "CADENCE_CLAUDE_CODE_IMAGE": "cadence-passe-claude-code:essai",
    "CADENCE_CLAUDE_CODE_JETON": "essai-claude-factice",
}


def test_adaptateurs_d_abonnement_inactifs_par_defaut() -> None:
    configuration = charger_configuration(BASE)
    assert not configuration.vibe_actif and not configuration.claude_code_actif
    assert worker.adaptateurs_abonnement(configuration) == []
    # Sans l'App « Agents », aucun accès au dépôt : inactifs aussi.
    sans_app = charger_configuration({**BASE, **ABONNEMENTS})
    assert not sans_app.vibe_actif and not sans_app.claude_code_actif


def test_worker_remet_chaque_jeton_a_son_seul_adaptateur(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    monkeypatch.setenv("CADENCE_BAC_A_SABLE_DOSSIER_ETAT", str(tmp_path))
    monkeypatch.setattr(worker, "Runner", lambda configuration: ("runner", configuration))
    configuration = charger_configuration({**BASE, **APP_AGENTS, **ABONNEMENTS})
    assert configuration.vibe_actif and configuration.claude_code_actif
    secretes = configuration.valeurs_secretes()
    assert "essai-vibe-factice" in secretes and "essai-claude-factice" in secretes
    vibe_a, claude_a = worker.adaptateurs_abonnement(configuration)
    assert isinstance(vibe_a, AdaptateurVibe) and isinstance(claude_a, AdaptateurClaudeCode)
    assert vibe_a.parametres.image == "cadence-passe-vibe:essai"
    o = ordre()
    ex_vibe = vibe_a.construire(o, ACCES, "p", 0)
    ex_claude = claude_a.construire(o, ACCES, "p", 0)
    assert ex_vibe.secrets[0].valeur.get_secret_value() == "Bearer essai-vibe-factice"
    assert ex_claude.secrets[0].valeur.get_secret_value() == "Bearer essai-claude-factice"
    # Un seul des deux : l'autre adaptateur n'est pas enregistré.
    seul = charger_configuration(
        {**BASE, **APP_AGENTS, **{k: v for k, v in ABONNEMENTS.items() if "VIBE" in k}}
    )
    assert [a.nom for a in worker.adaptateurs_abonnement(seul)] == ["vibe"]


SOURCES = Path(__file__).resolve().parents[3] / "src" / "cadence"
LECTEURS_AUTORISES = {"config.py", "pilotage/worker.py"}
CONSTRUCTEURS_AUTORISES = {
    # Jeton saisi dans l'interface, lu du coffre par le worker (session 38, ADR 0033).
    "pilotage/jetons.py",
    "pilotage/worker.py",
    "adaptateurs/cli_abonnement.py",
    "adaptateurs/vibe.py",
    "adaptateurs/claude_code.py",
}


def test_jeton_d_abonnement_lu_seulement_par_la_configuration_et_le_worker() -> None:
    """Interdiction technique (§ 3.5) : aucun autre module ne lit les jetons d'abonnement ni
    ne construit de `JetonAbonnement` ; la passerelle LLM et le moteur neutre n'y ont pas
    accès."""
    for fichier in SOURCES.rglob("*.py"):
        relatif = fichier.relative_to(SOURCES).as_posix()
        texte = fichier.read_text(encoding="utf-8")
        if re.search(r"\b(vibe_cle|claude_code_jeton|CADENCE_VIBE_CLE|CLAUDE_CODE_JETON)\b", texte):
            assert relatif in LECTEURS_AUTORISES, relatif
        if "JetonAbonnement" in texte:
            assert relatif in CONSTRUCTEURS_AUTORISES, relatif
    for module in ("passerelle", "adaptateurs/moteur_neutre.py", "adaptateurs/conteneur.py"):
        chemin = SOURCES / module
        for fichier in [chemin] if chemin.is_file() else chemin.rglob("*.py"):
            texte = fichier.read_text(encoding="utf-8")
            assert not re.search(
                r"^\s*(from|import) cadence\.adaptateurs\.(cli_abonnement|vibe|claude_code)",
                texte,
                re.M,
            )
            assert "JetonAbonnement" not in texte
