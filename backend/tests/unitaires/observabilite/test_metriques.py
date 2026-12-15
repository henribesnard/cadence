"""Métriques du worker et exposition de l'état (session 25)."""

import pytest
from prometheus_client import REGISTRY
from prometheus_client.parser import text_string_to_metric_families

from cadence.adaptateurs.interface import PoigneePasse
from cadence.api.metriques import EnveloppeLue, Instantane, PasseClose, exposition
from cadence.config import charger_configuration
from cadence.notifications.canaux import AdresseRefusee
from cadence.observabilite import metriques
from cadence.pilotage.worker import canaux_notification


def valeur(nom: str, **etiquettes: str) -> float | None:
    return REGISTRY.get_sample_value(nom, etiquettes)


def test_battement_puis_fin_de_suivi(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(metriques, "horloge", lambda: 1234.0)
    poignee = PoigneePasse("simule", "passe-essai-metriques")
    nom = "cadence_passe_dernier_battement_horodatage_secondes"
    metriques.battement(poignee)
    assert valeur(nom, adaptateur="simule", passe="passe-essai-metriques") == 1234.0
    metriques.fin_de_suivi(poignee)
    metriques.fin_de_suivi(poignee)  # déjà retirée : sans effet
    assert valeur(nom, adaptateur="simule", passe="passe-essai-metriques") is None


def test_ci_retard_et_notifications() -> None:
    metriques.ci_main("exemple/essai-metriques", False)
    assert valeur("cadence_ci_main_verte", depot="exemple/essai-metriques") == 0
    metriques.ci_main("exemple/essai-metriques", True)
    assert valeur("cadence_ci_main_verte", depot="exemple/essai-metriques") == 1
    avant = valeur("cadence_webhook_retard_secondes_count", evenement="essai") or 0
    metriques.retard_webhook("essai", -3)  # horloges décalées : jamais négatif
    assert valeur("cadence_webhook_retard_secondes_count", evenement="essai") == avant + 1
    assert valeur("cadence_webhook_retard_secondes_bucket", evenement="essai", le="0.5") >= 1  # type: ignore[operator]
    avant = valeur("cadence_notifications_total", canal="ESSAI", resultat="echec") or 0
    metriques.notification("ESSAI", "echec")
    assert valeur("cadence_notifications_total", canal="ESSAI", resultat="echec") == avant + 1


def test_exposition_d_un_instantane() -> None:
    instantane = Instantane(
        en_cours={"simule": 2},
        closes=[
            PasseClose("simule", "RECETTE", "ECHEC", 120.0, 0.05),
            PasseClose("simule", "RECETTE", "TERMINEE", 4000.0, None),
            PasseClose("inconnu", "DEVELOPPEMENT", "ANNULEE", None, None),
        ],
        escalades={"BUDGET": (2, 3600.0)},
        budgets=[EnveloppeLue("Jouet", "ACCES_MENSUEL", "mistral", 0.5)],
    )
    familles = {f.name: f for f in text_string_to_metric_families(exposition(instantane).decode())}
    seaux = {
        e.labels["le"]: e.value
        for e in familles["cadence_passe_duree_secondes"].samples
        if e.name.endswith("_bucket")
    }
    assert seaux["300.0"] == 1 and seaux["7200.0"] == 2 and seaux["+Inf"] == 2
    assert {e.labels["etat"] for e in familles["cadence_passes_terminees"].samples} == {
        "ECHEC",
        "TERMINEE",
        "ANNULEE",
    }
    assert familles["cadence_escalade_ouverte_age_max_secondes"].samples[0].value == 3600.0
    assert familles["cadence_budget_consomme_ratio"].samples[0].labels["acces"] == "mistral"


ENV = {
    "CADENCE_DATABASE_URL": "postgresql+asyncpg://u:p@localhost/b",
    "CADENCE_TEMPORAL_ADDRESS": "localhost:7233",
}


def test_canaux_du_worker() -> None:
    canaux = canaux_notification(charger_configuration(ENV))
    assert not canaux["WEBHOOK"].actif and not canaux["MOBILE"].actif
    configuration = charger_configuration(
        {**ENV, "CADENCE_NOTIF_MOBILE_URL": "ntfys://ntfy.exemple.test/sujet"}
    )
    assert canaux_notification(configuration)["MOBILE"].actif
    mauvaise = charger_configuration(
        {**ENV, "CADENCE_NOTIF_WEBHOOK_URL": "ntfys://ntfy.exemple.test/sujet"}
    )
    with pytest.raises(AdresseRefusee):
        canaux_notification(mauvaise)
