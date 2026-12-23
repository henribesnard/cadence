"""Forfait publié, heure de reprise et essai d'un accès (session 30).

Messages repris de la documentation officielle de Claude Code (« Errors ») ou constatés avec
les versions épinglées face à un faux serveur : ADR 0011 § 10.
"""

import base64
import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import pytest
from pydantic import SecretStr

from aides.faux_runner import FauxRunner, execution
from cadence.adaptateurs.claude_code import AdaptateurClaudeCode, lire_claude, releves_claude
from cadence.adaptateurs.cli_abonnement import (
    IssueEssai,
    JetonAbonnement,
    Marqueurs,
    ParametresCli,
    conclure_essai,
    lire_marqueurs,
)
from cadence.adaptateurs.conteneur import AccesDepot
from cadence.adaptateurs.interface import RelevePublie
from cadence.adaptateurs.reprise import reprise_annoncee
from cadence.adaptateurs.vibe import AdaptateurVibe, lire_vibe
from cadence.bac_a_sable.runner import ResultatExecution, Runner
from cadence.domaine.fenetres import Fenetre

D = Decimal
INSTANT = datetime(2026, 12, 23, 13, 0, tzinfo=UTC)  # un mercredi


def utc(*parties: int) -> datetime:
    return datetime(*parties, tzinfo=UTC)  # type: ignore[arg-type,misc]


@pytest.mark.parametrize(
    ("texte", "instant", "attendue"),
    [
        # Documentés (« Errors »). La minute affichée est tronquée : on attend la suivante.
        ("You've hit your session limit · resets 3:45pm", INSTANT, utc(2026, 12, 23, 15, 46)),
        ("You've hit your weekly limit · resets Mon 12:00am", INSTANT, utc(2026, 12, 28, 0, 1)),
        ("You've hit your Opus limit · resets 3:45pm", INSTANT, utc(2026, 12, 23, 15, 46)),
        # Constatés avec la version épinglée.
        (
            "You've hit your 5-hour limit · resets 2:06pm (UTC)",
            INSTANT,
            utc(2026, 12, 23, 14, 7),
        ),
        (
            "You've hit your weekly limit · resets Dec 26, 11:26pm (UTC)",
            INSTANT,
            utc(2026, 12, 26, 23, 27),
        ),
        ("You've hit your session limit · resets 2am (UTC)", INSTANT, utc(2026, 12, 24, 2, 1)),
        # Fuseau écrit : 2 h à Paris, 1 h UTC.
        ("resets 2am (Europe/Paris)", INSTANT, utc(2026, 12, 24, 1, 1)),
        ("resets 12pm (America/New_York)", INSTANT, utc(2026, 12, 23, 17, 1)),
        # Année non écrite, de part et d'autre du 1er janvier.
        ("resets Jan 2, 9am (UTC)", INSTANT, utc(2027, 1, 2, 9, 1)),
        ("resets Jan 2, 2027, 9am (UTC)", INSTANT, utc(2027, 1, 2, 9, 1)),
        # Le jour même, mais l'heure est passée : la semaine suivante.
        ("resets Wed 9am", INSTANT, utc(2026, 12, 30, 9, 1)),
        # Dans la minute en cours : reprise à la minute suivante, pas le lendemain.
        (
            "resets 1:00pm (UTC)",
            INSTANT + timedelta(seconds=30),
            utc(2026, 12, 23, 13, 1),
        ),
        # Passage à l'heure d'été (28 mars 2027, Paris) : 2 h 30 n'existe pas, 3 h 30.
        ("resets 2:30am (Europe/Paris)", utc(2027, 3, 27, 22), utc(2027, 3, 28, 1, 31)),
        ("resets 9am (Europe/Paris)", utc(2027, 3, 27, 22), utc(2027, 3, 28, 7, 1)),
        # Retour à l'heure d'hiver (31 octobre 2027) : 2 h 30 deux fois, on prend la seconde.
        ("resets 2:30am (Europe/Paris)", utc(2027, 10, 30, 22), utc(2027, 10, 31, 1, 31)),
        # Limites de dépense de Mistral : jour seul, minuit UTC.
        ("spending limit reached. It resets on 2027-01-01.", INSTANT, utc(2027, 1, 1)),
        ("Vibe plan: 42% used, resets on 1 Jan 2027.", INSTANT, utc(2027, 1, 1)),
    ],
)
def test_heure_de_reprise_lue(texte: str, instant: datetime, attendue: datetime) -> None:
    assert reprise_annoncee(texte, instant) == attendue


@pytest.mark.parametrize(
    "texte",
    [
        "",
        "Claude AI usage limit reached",
        "You've hit your session limit · resets soon",
        "resets 15:45",
        "resets 13pm (UTC)",
        "resets 3:75pm (UTC)",
        "resets 3pm (Atlantide/Capitale)",
        "resets 3pm (../../etc/passwd)",
        "resets Feb 30, 3pm (UTC)",
        "resets on 2027-13-01",
        "resets on 2026-12-01.",
        "resets Dec 1, 2026, 3pm (UTC)",
        "resets on 31 Feb 2027",
    ],
)
def test_message_illisible_ou_passe_jamais_une_erreur(texte: str) -> None:
    assert reprise_annoncee(texte, INSTANT) is None


# --- Claude Code ------------------------------------------------------------------------

CINQ_HEURES, SEMAINE = 1798034788, 1798327588
ALERTE: dict[str, Any] = {
    "type": "rate_limit_event",
    "rate_limit_info": {
        "status": "allowed_warning",
        "resetsAt": CINQ_HEURES,
        "rateLimitType": "five_hour",
        "utilization": 0.92,
        "isUsingOverage": False,
        "unifiedWindows": {
            "five_hour": {"utilization": 0.92, "resetsAt": CINQ_HEURES, "status": "allowed"},
            "seven_day": {"utilization": 0.4, "resetsAt": SEMAINE, "status": "allowed"},
        },
    },
}
"""Évènement constaté avec la version épinglée (faux serveur)."""


def resultat(texte: str = "OK", **autres: Any) -> dict[str, Any]:
    return {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": texte,
        "num_turns": 1,
        "total_cost_usd": 0.0245,
        "api_error_status": None,
        "terminal_reason": "completed",
        **autres,
    }


def lignes(*objets: Any) -> Marqueurs:
    return Marqueurs(0, "\n".join(json.dumps(o) for o in objets).encode())


def epuise(texte: str) -> dict[str, Any]:
    return resultat(texte, is_error=True, api_error_status=429, total_cost_usd=0)


def rejet(type_: str, instant: int | None) -> dict[str, Any]:
    return {
        "type": "rate_limit_event",
        "rate_limit_info": {"status": "rejected", "resetsAt": instant, "rateLimitType": type_},
    }


def test_taux_publies_par_fenetre() -> None:
    sortie = lire_claude(lignes(ALERTE, resultat()), INSTANT)
    assert sortie.releves == (
        RelevePublie(Fenetre.HEURE, 5, D("92.00"), datetime.fromtimestamp(CINQ_HEURES, UTC)),
        RelevePublie(Fenetre.SEMAINE, 1, D("40.00"), datetime.fromtimestamp(SEMAINE, UTC)),
    )
    assert (sortie.quantite, sortie.quota, sortie.textes) == (D("0.0245"), None, ("OK",))


def test_champs_documentes_seuls_et_valeurs_inattendues() -> None:
    def evenement(**info: Any) -> dict[str, Any]:
        return {"type": "rate_limit_event", "rate_limit_info": info}

    documente = evenement(rateLimitType="seven_day_opus", utilization=0.5, resetsAt=SEMAINE)
    (opus,) = releves_claude([documente])
    assert (opus.famille, opus.taux) == ("opus", D(50))
    # `status: allowed` sans taux : rien n'est inventé.
    for illisible in (
        evenement(status="allowed", rateLimitType="five_hour"),
        evenement(rateLimitType="overage", utilization=0.3),
        evenement(rateLimitType=["five_hour"], utilization=0.3),
        evenement(rateLimitType="five_hour", utilization="beaucoup"),
        evenement(rateLimitType="five_hour", utilization=92),
        evenement(unifiedWindows={"five_hour": 3}),
        {"type": "rate_limit_event", "rate_limit_info": None},
    ):
        assert releves_claude([illisible]) == ()
    # Heure aberrante : le taux reste, sans heure.
    (sans_heure,) = releves_claude(
        [evenement(rateLimitType="five_hour", utilization=0.1, resetsAt=10**20)]
    )
    assert sans_heure.reinitialisation is None


def test_l_heure_structuree_passe_avant_le_texte() -> None:
    sortie = lire_claude(
        lignes(
            rejet("five_hour", CINQ_HEURES),
            epuise("You've hit your 5-hour limit · resets 2:06pm (UTC)"),
        ),
        INSTANT,
    )
    assert sortie.quota is not None and sortie.quota.forfait
    assert sortie.quota.reprise == datetime.fromtimestamp(CINQ_HEURES, UTC)
    assert (sortie.quota.fenetre, sortie.quota.nb) == (Fenetre.HEURE, 5)
    (seul,) = sortie.releves
    assert seul.taux == 100


def test_limite_d_une_famille_de_modeles() -> None:
    sortie = lire_claude(
        lignes(ALERTE, epuise("You've hit your Opus limit · resets 3:45pm")), INSTANT
    )
    assert sortie.quota is not None
    assert (sortie.quota.famille, sortie.quota.fenetre) == ("opus", Fenetre.SEMAINE)
    assert sortie.quota.reprise == utc(2026, 12, 23, 15, 46)
    # Le relevé à 100 % ne vise qu'Opus ; les fenêtres communes gardent le leur.
    assert {(r.famille, r.taux) for r in sortie.releves} == {
        (None, D("92.00")),
        (None, D("40.00")),
        ("opus", D(100)),
    }


def test_limite_illisible_garde_le_signalement() -> None:
    sortie = lire_claude(lignes(epuise("You've hit your weekly limit · resets bientôt")), INSTANT)
    assert sortie.quota is not None and sortie.quota.reprise is None
    assert sortie.quota.forfait and sortie.quota.fenetre is Fenetre.SEMAINE
    assert sortie.releves == ()
    # 429 sans nom de limite : cause incertaine, la règle d'une heure suffit.
    sortie = lire_claude(lignes(epuise("API Error: 429")), INSTANT)
    assert sortie.quota is not None and not sortie.quota.forfait


# --- Vibe -------------------------------------------------------------------------------


def export(message: str, code: str | None, **autres: Any) -> Marqueurs:
    contenu = {
        "outcome": "infrastructure_failure",
        "error": {"message": message, "code": code},
        "usage": {"total_tokens": 0},
        "cost_usd": 0.0,
        "steps": 1,
        **autres,
    }
    return Marqueurs(2, b"[]", json.dumps(contenu).encode())


def test_vibe_allocation_epuisee() -> None:
    sortie = lire_vibe(export("Vibe budget exhausted.", "model_billing_denied"), INSTANT)
    assert sortie.quota is not None and sortie.quota.forfait
    assert sortie.quota.reprise is None
    limite = "API key spending limit of 10 EUR reached. It resets on 2027-01-01."
    sortie = lire_vibe(export(limite, "model_billing_denied"), INSTANT)
    assert sortie.quota is not None and sortie.quota.reprise == utc(2027, 1, 1)


# --- Essai d'un accès -------------------------------------------------------------------


def journaux(sortie: bytes | None, export_: bytes | None = None, code: int = 0) -> str:
    texte = ["cadence:debut-agent", f"cadence:fin-agent {code}"]
    if sortie is not None:
        texte.append("cadence:sortie " + base64.b64encode(sortie).decode())
    if export_ is not None:
        texte.append("cadence:export " + base64.b64encode(export_).decode())
    return "\n".join(texte)


REFUS_CLAUDE = resultat(
    "Failed to authenticate. API Error: 401 clé sk-valeur-citee",
    is_error=True,
    api_error_status=401,
    total_cost_usd=0,
)


@pytest.mark.parametrize(
    ("marqueurs", "issue"),
    [
        (lignes(ALERTE, resultat()), IssueEssai.VALIDE),
        (lignes(REFUS_CLAUDE), IssueEssai.INVALIDE),
        (lignes(epuise("You've hit your weekly limit · resets 3pm")), IssueEssai.QUOTA_EPUISE),
        (lignes(epuise("API Error: 429")), IssueEssai.QUOTA_EPUISE),
        (
            lignes(resultat("API Error: Connection error", is_error=True, total_cost_usd=0)),
            IssueEssai.INJOIGNABLE,
        ),
        (Marqueurs(124, None), IssueEssai.INJOIGNABLE),
    ],
)
def test_issues_d_un_essai_claude(marqueurs: Marqueurs, issue: IssueEssai) -> None:
    texte = journaux(marqueurs.sortie, code=marqueurs.code_cli or 0)
    lus = lire_marqueurs(texte)
    essai = conclure_essai(execution(texte), lire_claude(lus, INSTANT), lus)
    assert essai.issue is issue
    # Aucun texte du fournisseur, qui pourrait citer la clé.
    assert "sk-valeur" not in essai.message and "API Error" not in essai.message


@pytest.mark.parametrize(
    ("marqueurs", "issue"),
    [
        (
            Marqueurs(
                0,
                b'["OK"]',
                json.dumps(
                    {"outcome": "finished", "usage": {"total_tokens": 8542}, "cost_usd": 0.0}
                ).encode(),
            ),
            IssueEssai.VALIDE,
        ),
        (
            export("Invalid API key.", "invalid_api_key", outcome="config_error"),
            IssueEssai.INVALIDE,
        ),
        (export("Vibe budget exhausted.", "model_billing_denied"), IssueEssai.QUOTA_EPUISE),
        (export("Connection refused", None), IssueEssai.INJOIGNABLE),
    ],
)
def test_issues_d_un_essai_vibe(marqueurs: Marqueurs, issue: IssueEssai) -> None:
    texte = journaux(marqueurs.sortie, marqueurs.export)
    lus = lire_marqueurs(texte)
    assert conclure_essai(execution(texte), lire_vibe(lus, INSTANT), lus).issue is issue


def test_image_anterieure_dite_a_reconstruire() -> None:
    texte = "fatal: unable to access dépôt"
    lus = lire_marqueurs(texte)
    essai = conclure_essai(execution(texte, 128), lire_claude(lus, INSTANT), lus)
    assert essai.issue is IssueEssai.NON_TESTABLE and "reconstruisez" in essai.message


class RunnerEssai(FauxRunner):
    async def executer(self, ordre: Any) -> ResultatExecution:
        await self.demarrer(ordre)
        fini = await self.resultat(ordre.passe_id)
        await self.supprimer(ordre.passe_id)
        return fini


async def aucun_depot(_: str) -> AccesDepot:
    raise AssertionError("un essai ne demande aucun accès au dépôt")


async def test_l_essai_ne_donne_que_le_jeton_et_ne_clone_rien() -> None:
    runner = RunnerEssai(sorties=[journaux(json.dumps(resultat()).encode())])
    adaptateur = AdaptateurClaudeCode(
        cast(Runner, runner),
        ParametresCli(image="image:essai"),
        JetonAbonnement("claude_code", SecretStr("valeur-de-test")),
        aucun_depot,
    )
    essai_id = uuid.uuid4()
    essai = await adaptateur.essayer(essai_id, "claude-sonnet-5")
    assert (essai.issue, essai.quantite, essai.unite) == (
        IssueEssai.VALIDE,
        D("0.0245"),
        "usd_cli",
    )
    (lance,) = runner.lances
    (secret,) = lance.secrets
    assert secret.domaine == "api.anthropic.com" and lance.domaines == ("api.anthropic.com",)
    assert lance.variables["CADENCE_ESSAI"] == "1"
    assert lance.variables["CADENCE_TOURS_MAX"] == "1"
    assert lance.variables["CADENCE_MODELE"] == "claude-sonnet-5"
    assert "CADENCE_DEPOT_URL" not in lance.variables
    assert all("valeur-de-test" not in v for v in lance.variables.values())
    assert runner.supprimes == [essai_id]


async def test_l_essai_vibe_sans_modele_precise() -> None:
    contenu = {"outcome": "finished", "usage": {"total_tokens": 8542}, "cost_usd": 0.0}
    runner = RunnerEssai(sorties=[journaux(b'["OK"]', json.dumps(contenu).encode())])
    adaptateur = AdaptateurVibe(
        cast(Runner, runner),
        ParametresCli(image="image:essai"),
        JetonAbonnement("vibe", SecretStr("valeur-de-test")),
        aucun_depot,
    )
    essai = await adaptateur.essayer(uuid.uuid4(), None)
    assert (essai.issue, essai.quantite, essai.unite) == (IssueEssai.VALIDE, D(8542), "jetons")
    assert "CADENCE_MODELE" not in runner.lances[0].variables
