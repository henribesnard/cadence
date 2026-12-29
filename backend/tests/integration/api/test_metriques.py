"""Métriques Prometheus et alertes de la spécification (§ 3.11), session 25.

Chaque alerte est **déclenchée** à partir de ce que Cadence expose réellement : un état est
créé en base (escalade Sécurité ouverte, budget consommé à 85 %, passes) et dans le worker
(battement de cœur ancien, CI de `main` rouge), les métriques sont collectées par
`GET /metrics` et par le registre du worker, puis rejouées dans `promtool test rules` avec
les règles de `infra/prometheus/alertes.yml`. `promtool` est installé par la CI (somme de
contrôle vérifiée) ; il est cherché sur le `PATH`.
"""

import shutil
import subprocess
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from fastapi import FastAPI
from prometheus_client import REGISTRY, generate_latest
from prometheus_client.parser import text_string_to_metric_families
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.api import application_de_test, client_http, configuration_api
from cadence.adaptateurs.interface import PoigneePasse
from cadence.config import Configuration
from cadence.observabilite import metriques
from cadence.persistance.modeles import Agent, Cout, Escalade, Passe, Projet, Session

JETON = "jeton-des-metriques-de-test-0123456789"
REGLES = Path(__file__).resolve().parents[4] / "infra" / "prometheus" / "alertes.yml"
ALERTES = {
    "CadencePasseSansBattement",
    "CadenceEscaladeSecuriteOuverte",
    "CadenceBudget80",
    "CadenceCiMainRouge",
}


@pytest.fixture
def config_metriques(environnement: dict[str, str], organisation: uuid.UUID) -> Configuration:
    return configuration_api(environnement, organisation, CADENCE_METRIQUES_JETON=JETON)


@pytest.fixture
def app_metriques(
    config_metriques: Configuration, fabrique: async_sessionmaker[AsyncSession]
) -> FastAPI:
    return application_de_test(config_metriques, fabrique)


async def peupler(fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID) -> uuid.UUID:
    """Un projet au budget consommé à 85 %, une escalade Sécurité ouverte, trois passes ;
    rend l'identifiant de la passe en cours."""
    maintenant = datetime.now(UTC)
    async with fabrique() as bd, bd.begin():
        projet = Projet(
            organisation_id=organisation,
            nom="Jouet",
            depot="exemple/jouet",
            etat="EXECUTION",
            budget_total_eur=Decimal("10"),
        )
        agent = Agent(
            organisation_id=organisation,
            adaptateur="simule",
            fournisseur="aucun",
            modele="simule",
            type_acces="cle_api",
        )
        bd.add_all([projet, agent])
        await bd.flush()
        session = Session(organisation_id=organisation, projet_id=projet.id, numero="01", nom="S")
        bd.add(session)
        await bd.flush()
        for numero, etat, cout in (
            (1, "ECHEC", "0.40"),
            (2, "TERMINEE", "1.20"),
            (3, "EN_COURS", None),
        ):
            passe = Passe(
                organisation_id=organisation,
                session_id=session.id,
                numero=numero,
                type="DEVELOPPEMENT",
                agent_id=agent.id,
                etat=etat,
                debut=maintenant - timedelta(minutes=40),
                fin=None if etat == "EN_COURS" else maintenant - timedelta(minutes=20),
                cout_eur=None if cout is None else Decimal(cout),
            )
            bd.add(passe)
            await bd.flush()
            if etat == "EN_COURS":
                en_cours = passe.id
        bd.add_all(
            [
                Cout(
                    organisation_id=organisation,
                    projet_id=projet.id,
                    fournisseur="mistral",
                    montant_eur=Decimal("8.5"),
                    source="MESURE",
                ),
                Escalade(
                    organisation_id=organisation,
                    projet_id=projet.id,
                    categorie="SECURITE",
                    question="Un secret a fuité ?",
                ),
                Escalade(
                    organisation_id=organisation,
                    projet_id=projet.id,
                    categorie="BUDGET",
                    question="Rallonge ?",
                    etat="REPONDUE",
                ),
            ]
        )
    return en_cours


async def collecter(application: FastAPI) -> str:
    async with client_http(application) as client:
        reponse = await client.get("/metrics", headers={"Authorization": f"Bearer {JETON}"})
    assert reponse.status_code == 200, reponse.text
    return reponse.text


def echantillons(texte: str) -> dict[str, list[tuple[dict[str, str], float]]]:
    resultat: dict[str, list[tuple[dict[str, str], float]]] = {}
    for famille in text_string_to_metric_families(texte):
        for e in famille.samples:
            resultat.setdefault(e.name, []).append((dict(e.labels), e.value))
    return resultat


async def test_l_etat_de_la_base_est_expose(
    app_metriques: FastAPI, fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> None:
    await peupler(fabrique, organisation)
    valeurs = echantillons(await collecter(app_metriques))
    assert valeurs["cadence_passes_en_cours"] == [({"adaptateur": "simule"}, 1.0)]
    [(etiquettes_passe, un)] = valeurs["cadence_passe_en_cours"]
    assert etiquettes_passe["adaptateur"] == "simule" and un == 1.0
    assert sorted(valeurs["cadence_passes_terminees_total"], key=str) == sorted(
        [
            ({"adaptateur": "simule", "etat": "ECHEC"}, 1.0),
            ({"adaptateur": "simule", "etat": "TERMINEE"}, 1.0),
        ],
        key=str,
    )
    assert ({"adaptateur": "simule", "type": "DEVELOPPEMENT"}, 2.0) in valeurs[
        "cadence_passe_duree_secondes_count"
    ]
    couts = {tuple(sorted(e.items())): v for e, v in valeurs["cadence_passe_cout_eur_sum"]}
    assert couts[(("adaptateur", "simule"), ("type", "DEVELOPPEMENT"))] == pytest.approx(1.6)
    assert valeurs["cadence_escalades_ouvertes"] == [({"categorie": "SECURITE"}, 1.0)]
    [(etiquettes, age)] = valeurs["cadence_escalade_ouverte_age_max_secondes"]
    assert etiquettes == {"categorie": "SECURITE"} and 0 <= age < 300
    ratios = {tuple(sorted(e.items())): v for e, v in valeurs["cadence_budget_consomme_ratio"]}
    cle = (("acces", "projet"), ("perimetre", "PROJET_TOTAL"), ("projet", "Jouet"))
    assert ratios[cle] == pytest.approx(0.85)


async def test_la_route_exige_son_jeton(app_metriques: FastAPI, application: FastAPI) -> None:
    async with client_http(app_metriques) as client:
        assert (await client.get("/metrics")).status_code == 401
        refus = await client.get("/metrics", headers={"Authorization": "Bearer autre"})
        assert refus.status_code == 401
        assert JETON not in refus.text
    async with client_http(application) as client:  # sans CADENCE_METRIQUES_JETON
        assert (await client.get("/metrics")).status_code == 404


def _series(texte: str) -> list[dict[str, str]]:
    """Échantillons d'une exposition → séries d'entrée de promtool (valeur constante)."""
    series = []
    for nom, liste in echantillons(texte).items():
        for etiquettes, valeur in liste:
            corps = ",".join(f'{k}="{v}"' for k, v in sorted(etiquettes.items()))
            series.append({"series": f"{nom}{{{corps}}}", "values": f"{valeur:g}x20"})
    return series


async def test_chaque_alerte_de_la_specification_se_declenche(
    app_metriques: FastAPI,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool absent du PATH (installé par la CI)"
    en_cours = await peupler(fabrique, organisation)
    # Worker : battement à t = 0 (origine du temps de promtool) puis plus rien ; CI rouge.
    monkeypatch.setattr(metriques, "horloge", lambda: 0.0)
    poignee = PoigneePasse("simule", f"passe-{uuid.uuid4()}")
    metriques.battement(poignee, en_cours)
    metriques.ci_main("exemple/jouet", False)
    worker = generate_latest(REGISTRY).decode()
    metriques.fin_de_suivi(poignee)
    metriques.CI_MAIN.remove("exemple/jouet")

    series = _series(await collecter(app_metriques)) + [
        s
        for s in _series(worker)
        if s["series"].startswith(("cadence_passe_dernier", "cadence_ci"))
    ]
    attendu: list[dict[str, object]] = [
        {"labels": f'{{alertname="{a}"}}', "value": 1} for a in sorted(ALERTES)
    ]
    essai = {
        "rule_files": [str(REGLES)],
        "evaluation_interval": "1m",
        "tests": [
            {
                "interval": "1m",
                "input_series": series,
                "promql_expr_test": [
                    {
                        "expr": 'count by (alertname) (ALERTS{alertstate="firing"})',
                        "eval_time": t,
                        "exp_samples": [
                            e for e in attendu if t == "16m" or "Battement" not in str(e["labels"])
                        ],
                    }
                    for t in ("14m", "16m")
                ],
            }
        ],
    }
    fichier = tmp_path / "alertes-cadence.test.yml"
    fichier.write_text(yaml.safe_dump(essai, allow_unicode=True), encoding="utf-8")
    resultat = subprocess.run(
        [promtool, "test", "rules", str(fichier)], capture_output=True, text=True, check=False
    )
    assert resultat.returncode == 0, resultat.stdout + resultat.stderr


@pytest.mark.parametrize("nom", ["alertes", "alertes-serveur"])
def test_les_regles_sont_valides(nom: str) -> None:
    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool absent du PATH (installé par la CI)"
    for commande in (["check", "rules", f"{nom}.yml"], ["test", "rules", f"{nom}.test.yml"]):
        resultat = subprocess.run(
            [promtool, *commande], capture_output=True, text=True, check=False, cwd=REGLES.parent
        )
        assert resultat.returncode == 0, resultat.stdout + resultat.stderr
