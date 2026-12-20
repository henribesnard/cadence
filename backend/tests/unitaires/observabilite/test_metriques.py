"""Métriques du worker et exposition de l'état (session 25)."""

import uuid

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
    passe_id = uuid.uuid4()
    nom = "cadence_passe_dernier_battement_horodatage_secondes"
    etiquettes = {"adaptateur": "simule", "passe": "passe-essai-metriques"}
    metriques.battement(poignee, passe_id)
    assert valeur(nom, **etiquettes, passe_id=str(passe_id)) == 1234.0
    # Un battement sans identifiant (ancienne entrée d'activité) garde l'identifiant connu.
    monkeypatch.setattr(metriques, "horloge", lambda: 1300.0)
    metriques.battement(poignee)
    assert valeur(nom, **etiquettes, passe_id=str(passe_id)) == 1300.0
    metriques.fin_de_suivi(poignee)
    metriques.fin_de_suivi(poignee)  # déjà retirée : sans effet
    assert valeur(nom, **etiquettes, passe_id=str(passe_id)) is None


def test_une_serie_oubliee_depuis_un_jour_est_retiree(monkeypatch: pytest.MonkeyPatch) -> None:
    """D3 : une passe terminée de force (sans `annuler_passe`) ne garde pas sa série."""
    nom = "cadence_passe_dernier_battement_horodatage_secondes"
    orpheline, active = PoigneePasse("simule", "orpheline"), PoigneePasse("simule", "active")
    monkeypatch.setattr(metriques, "horloge", lambda: 0.0)
    metriques.battement(orpheline, uuid.uuid4())
    monkeypatch.setattr(metriques, "horloge", lambda: metriques.OUBLI_SERIE_SECONDES + 1.0)
    metriques.battement(active, uuid.uuid4())
    restantes = {s.labels["passe"] for m in REGISTRY.collect() for s in m.samples if s.name == nom}
    assert "orpheline" not in restantes and "active" in restantes
    metriques.fin_de_suivi(active)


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
