"""Ce que la passerelle peut joindre, contre la vraie LiteLLM (session 34, ADR 0030).

Un service ajouté par son adresse n'est jamais joint sans la garde : ni par une route quelconque,
ni par une passerelle relancée sans elle. Une clé de passe n'ouvre que les routes que l'agent
emploie. Banc : `aides/passerelle_tls.py`. Les routes sont lues dans l'image elle-même : une version
future de LiteLLM est donc essayée avec ses routes nouvelles.
"""

import asyncio
import re
from collections.abc import AsyncIterator, Iterable, Iterator
from dataclasses import replace
from typing import Any

import httpx
import pytest

from aides.passerelle_tls import LIBRE, Banc34, banc_tls
from cadence.passerelle.client import ModeleRegle
from cadence.passerelle.regles import (
    PREFIXE_ALIAS,
    PREFIXE_ALIAS_ASSISTANT,
    ROUTES_CONVERSATION,
    empreinte,
    routes_de_passe,
)
from cadence.passerelle.sortie_sure import sceller

ADRESSE = f"https://{LIBRE}/v1"
CLE_SERVICE = "essai-bonne-sorties"
SANS_MODELE = {
    "model_list": [],
    "general_settings": {
        "master_key": "os.environ/LITELLM_MASTER_KEY",
        "database_url": "os.environ/DATABASE_URL",
    },
}
ADMINISTRATION = re.compile(
    r"delete|regenerate|reset|config|shutdown|flush|block|/key/|/user/|/team/|sso|log(in|out)|update"
)
"""Non rejouées avec la clé maîtresse : elles démonteraient la passerelle d'essai. Elles le sont
avec une clé virtuelle ordinaire."""


@pytest.fixture(scope="module")
def tls(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Banc34]:
    with banc_tls(tmp_path_factory.mktemp("sorties"), SANS_MODELE, {}) as banc:
        yield banc


def modele(nom: str, api_base: str, vrai: str = "simule-dev-a") -> ModeleRegle:
    return ModeleRegle(
        id=nom,
        nom=nom,
        acces_id="essai",
        parametres={
            "model": f"openai/{vrai}",
            "api_base": api_base,
            "api_key": CLE_SERVICE,
            "input_cost_per_token": 0.000001,
            "output_cost_per_token": 0.000002,
            "use_chat_completions_api": True,
        },
        adresse_libre=True,
    )


@pytest.fixture
async def regler(tls: Banc34) -> AsyncIterator[Banc34]:
    yield tls
    tls.resoudre(LIBRE, tls.adresse_faux)
    for pose in await tls.client().modeles_poses():
        await tls.client().oter_modele(pose.id)


async def ancienne_cle(tls: Banc34, alias: str, nom: str) -> str:
    """Clé telle que Cadence l'émettait avant : toutes les routes des modèles."""
    async with httpx.AsyncClient(
        base_url=tls.url, headers={"Authorization": f"Bearer {tls.cle_maitre}"}
    ) as admin:
        reponse = await admin.post(
            "/key/generate",
            json={"key_alias": alias, "models": [nom], "key_type": "llm_api", "max_budget": 5},
        )
    assert reponse.status_code == 200, reponse.text
    return str(reponse.json()["key"])


async def balayer(
    tls: Banc34, routes: Iterable[tuple[str, str]], cle: str, nom: str
) -> dict[tuple[str, str], int]:
    """Appelle chaque route en désignant le modèle de toutes les façons connues ; rend le statut
    de chacune (0 : pas de réponse dans le délai)."""
    corps: dict[str, Any] = {
        "model": nom,
        "messages": [{"role": "user", "content": "un"}],
        "contents": [{"parts": [{"text": "un"}]}],
        "input": "un",
        "prompt": "un",
        "query": "un",
        "documents": ["un"],
        "max_tokens": 3,
        "voice": "alloy",
        "purpose": "batch",
        "target_model_names": nom,
        "custom_llm_provider": "openai",
    }
    choix = {"model": nom, "target_model_names": nom, "provider": "openai", "call_endpoint": "true"}
    entetes = {
        "Authorization": f"Bearer {cle}",
        "x-litellm-model": nom,
        "custom-llm-provider": "openai",
    }
    places = asyncio.Semaphore(12)
    async with httpx.AsyncClient(base_url=tls.url, headers=entetes, timeout=5) as client:

        async def une(methode: str, chemin: str) -> int:
            adresse = re.sub(r"\{[^}]*\}", nom, chemin).replace("*", "x")
            async with places:
                try:
                    reponse = await client.request(
                        methode, adresse, params=choix, json=None if methode == "GET" else corps
                    )
                except httpx.HTTPError:
                    return 0
                return reponse.status_code

        liste = list(routes)
        statuts = await asyncio.gather(*(une(m, c) for m, c in liste))
    return dict(zip(liste, statuts, strict=True))


async def test_aucune_route_ne_joint_une_adresse_devenue_interne(regler: Banc34) -> None:
    tls = regler
    routes = tls.routes()
    assert len(routes) > 1000
    for connue in ("/v1/chat/completions", "/v1/files", "/v1/responses", "/v1/embeddings"):
        assert ("POST", connue) in routes
    client = tls.client()
    await client.poser_modele(modele("scelle", sceller(ADRESSE)))
    large = await ancienne_cle(tls, "essai-large", "scelle")
    prudentes = [r for r in routes if not ADMINISTRATION.search(r[1])]
    assert len(prudentes) > 700

    tls.resoudre(LIBRE, tls.adresse_interne)
    await balayer(tls, routes, large, "scelle")
    await balayer(tls, prudentes, tls.cle_maitre, "scelle")
    await asyncio.sleep(3)  # une route peut répondre avant d'appeler
    assert tls.recues_interne() == 0
    ailleurs = [
        hote for hote, cles in tls.cles_vues().items() if any(CLE_SERVICE in c for c in cles)
    ]
    assert ailleurs == []

    # Témoin : le même balayage, sans garde, joint bien le serveur interne par de nombreuses routes.
    await client.poser_modele(replace(modele("temoin", ADRESSE), adresse_libre=False))
    temoin = await ancienne_cle(tls, "essai-temoin", "temoin")
    await balayer(tls, routes, temoin, "temoin")
    assert tls.recues_interne() > 50


async def test_cle_de_passe_limitee_a_ses_routes(regler: Banc34) -> None:
    tls = regler
    await tls.client().poser_modele(modele("scelle", sceller(ADRESSE)))
    for nom, routes in (("passe", routes_de_passe("scelle")), ("assistant", ROUTES_CONVERSATION)):
        cle = f"sk-essai-{nom}-routes-limitees"
        await tls.client().creer_cle(cle, f"essai-{nom}", "scelle", None, "600s", {}, routes)
        statuts = await balayer(tls, tls.routes(), cle, "scelle")
        ouvertes = {chemin for (_, chemin), statut in statuts.items() if statut in (0, 200)}
        # Ce qui reste est public chez LiteLLM (santé, page d'accueil) : ouvert sans clé non plus.
        publiques = await balayer(
            tls, [r for r, s in statuts.items() if s in (0, 200)], "sk-essai-inconnue", "scelle"
        )
        sans_cle = {chemin for (_, chemin), statut in publiques.items() if statut in (0, 200)}
        # `/spend/logs` : LiteLLM laisse toujours une clé lire ses propres dépenses.
        assert ouvertes - sans_cle - {"/spend/logs"} == set(routes)


async def test_cles_deja_emises_restreintes(regler: Banc34) -> None:
    """Après la mise à jour : le premier passage de la synchronisation les ramène au nécessaire."""
    tls = regler
    client = tls.client()
    await client.poser_modele(modele("scelle", sceller(ADRESSE)))
    passe = await ancienne_cle(tls, f"{PREFIXE_ALIAS}ancienne", "scelle")
    assistant = await ancienne_cle(tls, f"{PREFIXE_ALIAS_ASSISTANT}ancienne", "scelle")
    autre = await ancienne_cle(tls, "cle-du-porteur", "scelle")
    fichiers = [("GET", "/v1/files")]
    for cle in (passe, assistant):  # déjà vue par LiteLLM, donc dans son cache
        assert (await balayer(tls, fichiers, cle, "scelle"))[fichiers[0]] != 403
    assert await client.restreindre_cles() == 2
    assert await client.restreindre_cles() == 0
    conversation = [("POST", "/v1/chat/completions")]
    for cle in (passe, assistant):
        assert (await balayer(tls, fichiers, cle, "scelle"))[fichiers[0]] == 403
        assert (await balayer(tls, conversation, cle, "scelle"))[conversation[0]] == 200
    assert (await balayer(tls, fichiers, autre, "scelle"))[fichiers[0]] != 403
    etat = await client.etat_cle(empreinte(passe))
    assert etat is not None and etat.budget == 5 and etat.statut == "active"


async def test_modele_appele_par_responses(regler: Banc34) -> None:
    """OpenHands emploie « Responses » d'après le nom du modèle : la garde le sert en
    conversation, et rien d'autre ne part."""
    tls = regler
    nom = "cadence/essai/gpt-5-compatible"
    await tls.client().poser_modele(modele(nom, sceller(ADRESSE), "gpt-5-compatible"))
    cle = "sk-essai-passe-responses"
    await tls.client().creer_cle(
        cle, "essai-responses", nom, None, "600s", {}, routes_de_passe(nom)
    )
    async with httpx.AsyncClient(
        base_url=tls.url, headers={"Authorization": f"Bearer {cle}"}, timeout=30
    ) as agent:
        corps = {"model": nom, "input": "un deux", "max_output_tokens": 5}
        reponse = await agent.post("/responses", json=corps)
        assert reponse.status_code == 200, reponse.text
        assert reponse.json()["usage"]["output_tokens"] > 0
        assert tls.recues()[-1]["chemin"] == "/v1/chat/completions"
        infos = await agent.get("/v1/model/info")
        assert [m["model_name"] for m in infos.json()["data"]] == [nom]
        assert LIBRE not in infos.text or "garde.invalid" in infos.text


async def test_passerelle_relancee_sans_sa_garde(regler: Banc34) -> None:
    """Même base, modèle encore posé, clé encore valide : rien ne part vers le service."""
    tls = regler
    await tls.client().poser_modele(modele("scelle", sceller(ADRESSE)))
    cle = await ancienne_cle(tls, "essai-sans-garde", "scelle")
    conversation = ("POST", "/v1/chat/completions")
    assert (await balayer(tls, [conversation], cle, "scelle"))[conversation] == 200
    await asyncio.to_thread(tls.recreer, False)
    try:
        assert not await tls.client().garde_active()
        assert [p.id for p in await tls.client().modeles_poses()] == ["scelle"]
        tls.resoudre(LIBRE, tls.adresse_interne)
        interne, dehors = tls.recues_interne(), len(tls.recues())
        assert (await balayer(tls, [conversation], cle, "scelle"))[conversation] != 200
        assert (tls.recues_interne(), len(tls.recues())) == (interne, dehors)
    finally:
        await asyncio.to_thread(tls.recreer, True)
    assert await tls.client().garde_active()
    assert (await balayer(tls, [conversation], cle, "scelle"))[conversation] == 200
