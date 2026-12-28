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

AILLEURS = "cadence/openai/ailleurs"
"""Modèle d'un autre accès, qu'aucune clé d'essai ne permet."""
AUTRE_NOM = "cadence/mistral/autre-nom"


@pytest.fixture(scope="module")
def tls(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Banc34]:
    configuration = {
        "model_list": [],
        "general_settings": {
            "master_key": "os.environ/LITELLM_MASTER_KEY",
            "database_url": "os.environ/DATABASE_URL",
        },
        # Réglage qu'un porteur pourrait ajouter : il mène ailleurs que le modèle demandé.
        "router_settings": {"model_group_alias": {AUTRE_NOM: AILLEURS}},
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


async def cle_du_porteur(tls: Banc34, modele: str) -> str:
    """Témoin : mêmes droits qu'une clé de passe, mais un nom que la garde ne contrôle pas."""
    cle, alias = f"sk-essai-porteur-{re.sub(r'\W', '-', modele)}", f"porteur-{modele}"
    await tls.client().supprimer_cle(alias)
    await tls.client().creer_cle(cle, alias, modele, None, "600s", {}, routes_de_passe(modele))
    return cle


async def demander(
    tls: Banc34, cle: str, chemin: str, corps: dict[str, Any], entetes: dict[str, str] | None = None
) -> tuple[int, list[str]]:
    """Statut, et services joints par cette demande."""
    avant = len(tls.recues())
    async with httpx.AsyncClient(base_url=tls.url, timeout=30) as agent:
        reponse = await agent.post(
            chemin, json=corps, headers={**(entetes or {}), "Authorization": f"Bearer {cle}"}
        )
    return reponse.status_code, [r["hote"] for r in tls.recues()[avant:]]


CONNU, AUTRE = "api.mistral.ai", "api.openai.com"
ADRESSES = {
    "simple": f"?model={AILLEURS}",
    "encodée": f"?%6Dodel={AILLEURS.replace('/', '%2F')}",
    "répétée": f"?model=cadence/mistral/modele-essai&model={AILLEURS}",
    "avec un autre paramètre": f"?essai=1&model={AILLEURS}",
}


@pytest.mark.parametrize("assistant", [False, True], ids=["passe", "assistant"])
async def test_aucun_autre_modele_par_l_adresse(tls: Banc34, assistant: bool) -> None:
    await ouvrir(tls, REGISTRE["openai"], "ailleurs")
    cle, nom = await ouvrir(tls, REGISTRE["mistral"], "modele-essai", assistant)
    temoin = await cle_du_porteur(tls, nom)
    corps = {"model": nom, "messages": [{"role": "user", "content": "un"}], "max_tokens": 3}
    for chemin in ROUTES_CONVERSATION:
        for forme, suite in ADRESSES.items():
            # Témoin : l'essai voit bien les envois.
            assert await demander(tls, temoin, chemin + suite, corps) == (200, [AUTRE]), forme
            for variante in (corps, {**corps, "stream": True}):
                assert await demander(tls, cle, chemin + suite, variante) == (400, []), forme
        # Tout paramètre est refusé, même sans modèle.
        for suite in ("?api-version=1", "?essai"):
            assert await demander(tls, cle, chemin + suite, corps) == (400, [])
        assert await demander(tls, cle, chemin, corps) == (200, [CONNU])
    for debut in (f"/engines/{AILLEURS}", f"/openai/deployments/{AILLEURS}"):
        statut, joints = await demander(tls, cle, f"{debut}/chat/completions", corps)
        assert statut in (400, 401, 403, 404) and joints == []
    # Un modèle de l'autre accès dans le corps, ou nommé en en-tête.
    statut, joints = await demander(tls, cle, "/v1/chat/completions", {**corps, "model": AILLEURS})
    assert statut in (400, 401, 403) and joints == []
    for entete in ("x-litellm-model", "model", "x-model", "x-litellm-target-model"):
        _, joints = await demander(tls, cle, "/v1/chat/completions", corps, {entete: AILLEURS})
        assert set(joints) <= {CONNU}, entete


async def test_aucun_autre_modele_par_responses(tls: Banc34) -> None:
    await ouvrir(tls, REGISTRE["openai"], "ailleurs")
    cle, nom = await ouvrir(tls, service_libre(), "mon-gpt-5")
    corps = {"model": nom, "input": "un"}
    for suite in ADRESSES.values():
        assert await demander(tls, cle, "/responses" + suite, corps) == (400, [])
    statut, joints = await demander(tls, cle, "/responses", {**corps, "model": AILLEURS})
    assert statut in (400, 401, 403) and joints == []
    assert await demander(tls, cle, "/responses", corps) == (200, [LIBRE])


async def test_nom_permis_mene_ailleurs_par_un_reglage(tls: Banc34) -> None:
    """La demande nomme le modèle permis ; un réglage de la passerelle en sert un autre."""
    await ouvrir(tls, REGISTRE["openai"], "ailleurs")
    corps = {"model": AUTRE_NOM, "messages": [{"role": "user", "content": "un"}], "max_tokens": 3}
    temoin = await cle_du_porteur(tls, AUTRE_NOM)
    assert await demander(tls, temoin, ROUTES_CONVERSATION[0], corps) == (200, [AUTRE])
    cle, routes = "sk-essai-passe-autre-nom", routes_de_passe(AUTRE_NOM)
    await tls.client().creer_cle(
        cle, f"{PREFIXE_ALIAS}autre-nom", AUTRE_NOM, None, "600s", {}, routes
    )
    assert await demander(tls, cle, ROUTES_CONVERSATION[0], corps) == (400, [])


ENVOI = """
import asyncio, json, sys
from types import SimpleNamespace
sys.path.insert(0, "/app")
from garde_sortie import garde

def envoi(alias, **noms):
    cle = SimpleNamespace(key_alias=alias, models=["permis"])
    demande = {"model": "x", "litellm_metadata": {"user_api_key_auth": cle, **noms}}
    try:
        asyncio.run(garde.async_pre_call_deployment_hook(demande, "acompletion"))
    except Exception:
        return "refus"
    return "envoi"

def arrivee(modele, adresse="http://x/v1/chat/completions"):
    cle = SimpleNamespace(key_alias="cadence-passe-x", models=["permis"])
    demande = {"model": modele, "messages": [], "proxy_server_request": {"url": adresse}}
    try:
        asyncio.run(garde.async_pre_call_hook(cle, None, demande, "acompletion"))
    except Exception:
        return "refus"
    return "arrivée"

permis = {"model_group": "permis", "deployment_model_name": "permis"}
print("ENVOIS" + json.dumps([
    envoi("cadence-passe-x", **permis),
    envoi("cadence-passe-x", **permis | {"deployment_model_name": "autre"}),
    envoi("cadence-passe-x", **permis | {"model_group": "autre"}),
    envoi("cadence-assistant-x", model_group="permis"),
    envoi("cle-du-porteur", model_group="autre"),
    arrivee("permis"),
    arrivee("autre"),
    arrivee(None),
    arrivee("permis", "http://x/v1/chat/completions?essai=1"),
]))
"""


def test_modele_relu_au_moment_de_l_envoi(tls: Banc34) -> None:
    """Dans l'image, sur la garde elle-même : contrôle à l'arrivée, puis après le choix du
    service."""
    sortie = cast(bytes, tls.passerelle.exec_run(["python", "-c", ENVOI]).output).decode()
    [ligne] = [li for li in sortie.splitlines() if li.startswith("ENVOIS")]
    attendu = ["envoi", "refus", "refus", "refus", "envoi"]
    attendu += ["arrivée", "refus", "refus", "refus"]
    assert json.loads(ligne.removeprefix("ENVOIS")) == attendu


async def test_flux_sans_demander_l_usage(tls: Banc34) -> None:
    """LiteLLM ajoute alors l'usage et pose ses propres marques, que le client ne peut imposer."""
    cle, nom = await ouvrir(tls, service_libre(), "modele-essai")
    corps = {"model": nom, "messages": [{"role": "user", "content": "un"}], "stream": True}
    assert await demander(tls, cle, "/v1/chat/completions", corps) == (200, [LIBRE])
    assert "stream_options" in tls.recues()[-1]["champs"]
    usage = {"stream_options": {"include_usage": True}}
    for marque in ("_litellm_stream_usage_injected", "_litellm_strip_stream_usage"):
        for valeur in (True, False, "essai"):
            for envoi in ({**corps, **usage}, {**corps, "stream": False}):
                demande = {**envoi, marque: valeur}
                assert await demander(tls, cle, "/v1/chat/completions", demande) == (400, [])


async def test_metadonnees_du_client_otees(tls: Banc34) -> None:
    """Une étiquette posée par l'agent changerait la répartition et les comptes de LiteLLM."""
    cle, nom = await ouvrir(tls, REGISTRE["mistral"], "modele-essai")
    etiquette = {"metadata": {"tags": ["etiquette-essai"], "essai": "autre"}}
    corps = {"model": nom, "messages": [{"role": "user", "content": "un"}], **etiquette}

    async def etiquettes(valeur: str) -> list[str]:
        async with httpx.AsyncClient(base_url=tls.url, timeout=30) as agent:
            reponse = await agent.post(
                "/v1/chat/completions", json=corps, headers={"Authorization": f"Bearer {valeur}"}
            )
            assert reponse.status_code == 200, reponse.text
            for _ in range(60):
                lignes = await agent.get(
                    "/spend/logs",
                    params={"request_id": reponse.json()["id"]},
                    headers={"Authorization": f"Bearer {tls.cle_maitre}"},
                )
                if lignes.status_code == 200 and (trouvees := lignes.json()):
                    return cast(list[str], trouvees[0]["request_tags"])
                await asyncio.sleep(1)
        raise AssertionError("dépense jamais écrite par LiteLLM")

    assert "etiquette-essai" in await etiquettes(await cle_du_porteur(tls, nom))
    assert "etiquette-essai" not in await etiquettes(cle)
