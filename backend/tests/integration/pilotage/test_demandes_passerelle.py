"""Ce que la passerelle accepte d'une clé de passe, contre la vraie LiteLLM (lot 5, RL-38, RL-40).

Une clé de Cadence n'envoie que ce qu'OpenHands et l'assistant emploient. Les autres réglages que
LiteLLM connaît sont lus dans l'image elle-même : une version future est essayée avec les siens.
Banc : `aides/passerelle_tls.py`.
"""

import asyncio
import json
import re
from collections.abc import Iterator
from dataclasses import replace
from typing import Any, cast

import httpx
import pytest

from aides.passerelle_tls import LIBRE, Banc34, banc_tls
from cadence.catalogue.fournisseurs import REGISTRE, FournisseurCle
from cadence.passerelle.client import ModeleRegle
from cadence.passerelle.inference import AppelOutil, ClientInference, Texte, Usage
from cadence.passerelle.regles import (
    PREFIXE_ALIAS,
    PREFIXE_ALIAS_ASSISTANT,
    ROUTES_CONVERSATION,
    routes_de_passe,
)
from cadence.pilotage.activites_synchro import parametres

TARIF = {"input_cost_per_token": 0.000001, "output_cost_per_token": 0.000002}
OUTIL = {
    "type": "function",
    "function": {
        "name": "terminal",
        "description": "Lance une commande.",
        "parameters": {"type": "object", "properties": {"commande": {"type": "string"}}},
    },
}
OUTIL_REPONSES = {"type": "function", **cast(dict[str, Any], OUTIL["function"]), "strict": False}
REGLAGES = """
import inspect, json, litellm
from litellm.types.utils import all_litellm_params
connus = set(all_litellm_params) | set(inspect.signature(litellm.completion).parameters)
print("REGLAGES" + json.dumps(sorted(connus)))
"""
OPENHANDS_CONVERSATION: dict[str, Any] = {
    "max_completion_tokens": 50,
    "temperature": 0.5,
    "top_p": 0.9,
    "tools": [OUTIL],
    "tool_choice": "auto",
    "stop": ["</function"],
    "seed": 1,
}
OPENHANDS_REPONSES: dict[str, Any] = {
    "input": [{"role": "user", "content": [{"type": "input_text", "text": "un deux"}]}],
    "instructions": "Tu es un agent.",
    "include": ["reasoning.encrypted_content"],
    "max_output_tokens": 50,
    "prompt_cache_key": "essai",
    "prompt_cache_retention": "24h",
    "reasoning": {"effort": "high"},
    "store": False,
    "temperature": 1.0,
    "tool_choice": "auto",
    "tools": [OUTIL_REPONSES],
}
"""Champs relevés sur de vraies passes d'OpenHands 1.16.0 contre la vraie passerelle."""


@pytest.fixture(scope="module")
def tls(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Banc34]:
    configuration = {
        "model_list": [],
        "general_settings": {
            "master_key": "os.environ/LITELLM_MASTER_KEY",
            "database_url": "os.environ/DATABASE_URL",
        },
    }
    with banc_tls(tmp_path_factory.mktemp("demandes"), configuration, {}) as banc:
        yield banc


def service_libre() -> FournisseurCle:
    """Un service ajouté par son adresse, réglé comme le fait la synchronisation."""
    modele = next(iter(REGISTRE.values()))
    return replace(
        modele, identifiant="libre", prefixe="openai", api_base=f"https://{LIBRE}/v1", libre=True
    )


async def ouvrir(
    tls: Banc34, fournisseur: FournisseurCle, vrai: str, assistant: bool = False
) -> tuple[str, str]:
    """Pose le modèle et ouvre une clé telle que Cadence l'émet ; rend la clé et le nom public."""
    nom = f"cadence/{fournisseur.identifiant}/{vrai}"
    client = tls.client()
    if nom not in {p.nom for p in await client.modeles_poses()}:
        valeurs = {**parametres(fournisseur, vrai, TARIF), "api_key": f"essai-bonne-{vrai}"}
        await client.poser_modele(
            ModeleRegle(nom.replace("/", "-"), nom, "essai", valeurs, fournisseur.libre)
        )
    genre = "assistant" if assistant else "passe"
    alias = (PREFIXE_ALIAS_ASSISTANT if assistant else PREFIXE_ALIAS) + nom.replace("/", "-")
    cle = "-".join(("sk", "essai", genre, re.sub(r"\W", "-", nom)))
    routes = ROUTES_CONVERSATION if assistant else routes_de_passe(nom)
    await client.supprimer_cle(alias)
    await client.creer_cle(cle, alias, nom, None, "600s", {}, routes)
    return cle, nom


def reglages_inconnus_des_agents(tls: Banc34) -> list[str]:
    """Réglages que LiteLLM sait lire dans une demande et que nos agents n'envoient jamais."""
    sortie = cast(bytes, tls.passerelle.exec_run(["python", "-c", REGLAGES]).output).decode()
    [ligne] = [li for li in sortie.splitlines() if li.startswith("REGLAGES")]
    employes = {"model", "messages", "max_tokens", "stream", "stream_options"}
    employes |= {"reasoning_effort", "thinking", "top_k", *OPENHANDS_CONVERSATION}
    employes |= OPENHANDS_REPONSES.keys()
    return sorted(set(json.loads(ligne.removeprefix("REGLAGES"))) - employes)


def libre_et_connu() -> list[FournisseurCle]:
    return [REGISTRE["mistral"], service_libre()]


@pytest.mark.parametrize("assistant", [False, True], ids=["passe", "assistant"])
@pytest.mark.parametrize("fournisseur", libre_et_connu(), ids=["connu", "libre"])
async def test_seuls_les_champs_des_agents_passent(
    tls: Banc34, fournisseur: FournisseurCle, assistant: bool
) -> None:
    cle, nom = await ouvrir(tls, fournisseur, "modele-essai", assistant)
    corps = {"model": nom, "messages": [{"role": "user", "content": "un"}], "max_tokens": 3}
    reglages = reglages_inconnus_des_agents(tls)
    assert len(reglages) > 80
    async with httpx.AsyncClient(
        base_url=tls.url,
        headers={"Authorization": f"Bearer {cle}"},
        timeout=30,
        limits=httpx.Limits(max_keepalive_connections=0),
    ) as agent:
        places = asyncio.Semaphore(8)

        async def demander(champ: str | None, valeur: Any = None) -> int:
            async with places:
                envoi = corps if champ is None else {**corps, champ: valeur}
                return (await agent.post("/v1/chat/completions", json=envoi)).status_code

        assert await demander(None) == 200
        [reference] = tls.recues()[-1:]
        avant = len(tls.recues())
        essais = [(c, v) for c in reglages for v in ("essai", {"essai": "essai"})]
        statuts = await asyncio.gather(*(demander(c, v) for c, v in essais))
        # Ce qui passe est ce que LiteLLM a ôté d'elle-même : rien n'en arrive au service.
        for recue in tls.recues()[avant:]:
            longueur = "content-length"
            assert {**recue, "entetes": recue["entetes"] | {longueur: ""}} == {
                **reference,
                "entetes": reference["entetes"] | {longueur: ""},
            }
        acceptes = {c for (c, _), statut in zip(essais, statuts, strict=True) if statut == 200}
        assert len(tls.recues()) - avant == statuts.count(200)
        assert len(acceptes) < len(reglages) / 4, acceptes
        # Un outil exécuté ailleurs que par l'agent n'est pas un outil de Cadence.
        assert await demander("tools", [{"type": "essai"}]) == 400


async def test_openhands_et_assistant_toujours_servis(tls: Banc34) -> None:
    for fournisseur in libre_et_connu():
        cle, nom = await ouvrir(tls, fournisseur, "modele-essai")
        async with httpx.AsyncClient(
            base_url=tls.url, headers={"Authorization": f"Bearer {cle}"}, timeout=30
        ) as agent:
            corps = {"model": nom, "messages": [{"role": "user", "content": "un"}]}
            reponse = await agent.post(
                "/chat/completions",
                json=corps | OPENHANDS_CONVERSATION,
                headers={"anthropic-beta": "essai-2025-01-01"},  # OpenHands, selon le modèle
            )
            assert reponse.status_code == 200, reponse.text
            assert {"tools", "tool_choice", "stop"} <= set(tls.recues()[-1]["champs"])
        cle, nom = await ouvrir(tls, fournisseur, "modele-essai", assistant=True)
        fragments = [
            f
            async for f in ClientInference(tls.url).repondre(
                cle, nom, [{"role": "user", "content": "un"}], [OUTIL], jetons_max=3
            )
        ]
        assert any(isinstance(f, Texte | AppelOutil) for f in fragments)
        assert any(isinstance(f, Usage) for f in fragments)


@pytest.mark.parametrize("vrai", ["gpt-5.9-turbo", "mon-gpt-5"])
async def test_nom_contenant_gpt_5_inconnu_de_litellm(tls: Banc34, vrai: str) -> None:
    """RL-38 : OpenHands passe par « Responses », avec ses outils. La passe échouait au premier
    appel, LiteLLM refusant le choix d'outil."""
    cle, nom = await ouvrir(tls, service_libre(), vrai)
    async with httpx.AsyncClient(
        base_url=tls.url, headers={"Authorization": f"Bearer {cle}"}, timeout=30
    ) as agent:
        corps = {"model": nom, **OPENHANDS_REPONSES}
        reponse = await agent.post("/responses", json=corps)
        assert reponse.status_code == 200, reponse.text
        recue = tls.recues()[-1]
        assert (recue["hote"], recue["chemin"]) == (LIBRE, "/v1/chat/completions")
        assert {"tools", "tool_choice"} <= set(recue["champs"])
        # La même route, avec un réglage que nos agents n'envoient pas ou pour un autre usage.
        avant = len(tls.recues())
        assert (await agent.post("/responses", json=corps | {"essai": 1})).status_code == 400
        assert (await agent.get("/responses/essai")).status_code == 400
        assert (await agent.post("/responses/compact", json=corps)).status_code == 400
        assert len(tls.recues()) == avant


async def test_service_libre_servi_pour_la_seule_conversation(tls: Banc34) -> None:
    """RL-41 : clé ouverte à toutes les routes, adresse publique ; seule la conversation part."""
    _, nom = await ouvrir(tls, service_libre(), "modele-essai")
    async with httpx.AsyncClient(
        base_url=tls.url, headers={"Authorization": f"Bearer {tls.cle_maitre}"}, timeout=30
    ) as porteur:
        dehors = len(tls.recues())
        refus = await porteur.post("/v1/embeddings", json={"model": nom, "input": "un"})
        assert refus.status_code >= 400
        assert "que pour la conversation" in refus.text
        assert len(tls.recues()) == dehors
        corps = {"model": nom, "messages": [{"role": "user", "content": "un"}]}
        assert (await porteur.post("/v1/chat/completions", json=corps)).status_code == 200
