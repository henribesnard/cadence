"""Courriels réellement envoyés par SMTP à Mailpit (`infra/docker-compose.dev.yml`), puis relus.

Le temps reste simulé (relances, récapitulatif), mais l'envoi passe par `NotifieurSmtp` et
le serveur SMTP de développement. On relit chaque courriel par l'API de Mailpit
(`/api/v1/search`, `/api/v1/message/{ID}`) : sujet et corps en français, lien direct vers
l'escalade, aucune valeur de secret.
"""

import asyncio
import json
import os
import uuid
from datetime import timedelta
from typing import Any
from urllib.parse import quote
from urllib.request import urlopen

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import Banc, SessionJouet, creer_projet, escalades_ouvertes
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.config import charger_configuration
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.notifications.courriel import NotifieurSmtp
from cadence.pilotage.activites_escalade import ParametresCourriel
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.types import ReponseEscalade
from integration.conftest import environnement_integration
from integration.pilotage.test_escalades import REGLAGES_LENTS, attendre

MAILPIT = f"http://127.0.0.1:{os.environ.get('CADENCE_DEV_MAILPIT_UI_PORT', '8025')}"
TABLEAU = "http://tableau.exemple.test"
SECRET_FACTICE = "valeur-secrete-factice-de-recette"  # noqa: S105 (factice)


def _api(chemin: str) -> Any:
    with urlopen(f"{MAILPIT}{chemin}", timeout=10) as reponse:  # noqa: S310 (Mailpit local)
        return json.load(reponse)


def courriels_pour(adresse: str) -> list[dict[str, Any]]:
    """Courriels reçus par Mailpit pour `adresse`, du plus ancien au plus récent."""
    resume = _api(f"/api/v1/search?query={quote(f'to:{adresse}')}&limit=50")["messages"]
    return [_api(f"/api/v1/message/{m['ID']}") for m in reversed(resume)]


def banc_smtp(env: WorkflowEnvironment, fabrique: Any, scenario: Scenario) -> tuple[Banc, str]:
    adresse = f"porteur-{uuid.uuid4().hex[:12]}@exemple.test"
    configuration = charger_configuration(
        {
            **environnement_integration(),
            "CADENCE_SMTP_HOST": "127.0.0.1",
            "CADENCE_SMTP_PORT": os.environ.get("CADENCE_DEV_MAILPIT_SMTP_PORT", "1025"),
            "CADENCE_SMTP_SECURITY": "aucune",
            "CADENCE_SMTP_PASSWORD": SECRET_FACTICE,
            "CADENCE_EMAIL_FROM": "cadence@exemple.test",
            "CADENCE_EMAIL_TO": adresse,
            "CADENCE_DASHBOARD_URL": TABLEAU,
        }
    )
    banc = Banc(
        env.client,
        fabrique,
        scenario,
        notifieur=NotifieurSmtp(configuration),
        parametres=ParametresCourriel.depuis(configuration),
    )
    return banc, adresse


async def test_scenario_complet_courriels_relus_dans_mailpit(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(
        fabrique, [SessionJouet("01", "Socle", fichiers=("src/**",))]
    )
    scenario = Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.BLOQUE})
    banc, adresse = banc_smtp(env, fabrique, scenario)

    async def nombre_de_courriels() -> int:
        return len(await asyncio.to_thread(courriels_pour, adresse))

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES_LENTS)

        async def escalade_ouverte() -> bool:
            return bool(await escalades_ouvertes(fabrique, projet_id, "01"))

        await attendre(escalade_ouverte)
        [escalade] = await escalades_ouvertes(fabrique, projet_id, "01")
        await env.sleep(timedelta(hours=73))

        async def trois_courriels() -> bool:
            return await nombre_de_courriels() >= 3

        await attendre(trois_courriels)
        await repondre_escalade(env.client, projet_id, escalade.id, ReponseEscalade("A"))
        bilan = await asyncio.wait_for(handle.result(), 60)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    courriels = await asyncio.to_thread(courriels_pour, adresse)
    sujets = [c["Subject"] for c in courriels]
    assert len(courriels) == 3, sujets
    # DP-8 : une session bloquée est annoncée tout de suite, plus par le récapitulatif.
    assert sum("Décision produit : " in s for s in sujets) == 1
    assert not any("Récapitulatif du" in s for s in sujets)
    assert sum("Relance n° " in s for s in sujets) == 2
    lien = f"{TABLEAU}/escalades/{escalade.id}"
    for courriel in courriels:
        texte = courriel["Text"]
        assert courriel["From"]["Address"] == "cadence@exemple.test"
        assert [d["Address"] for d in courriel["To"]] == [adresse]
        assert texte.startswith("Bonjour,")
        assert lien in texte
        assert "Session 01 : quel comportement retenir ?" in texte
        assert "Options\n  A. A\n  B. B" in texte.replace("\r\n", "\n")
        assert "Il ne contient jamais de valeur de secret" in texte
        assert SECRET_FACTICE not in texte and SECRET_FACTICE not in courriel["Subject"]
    assert any("C'est la dernière relance" in c["Text"] for c in courriels)
