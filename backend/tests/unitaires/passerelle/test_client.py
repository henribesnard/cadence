"""Client de l'API d'administration de LiteLLM : requêtes émises et réponses d'erreur.

Le comportement réel de LiteLLM est vérifié contre l'image officielle dans
`tests/integration/pilotage/test_passerelle_litellm.py` ; ici, un transport httpx simulé
couvre les cas rares (pannes, pagination, erreurs) sans conteneur.
"""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx
import pytest

from cadence.passerelle.client import (
    COMPTAGE_SANS_PLAFOND,
    ClientPasserelle,
    ErreurPasserelle,
    EtatCle,
    ModelePose,
    ModeleRegle,
    PasserelleIndisponible,
    lire_servis,
)
from cadence.passerelle.regles import routes_de_passe

D = Decimal
MAITRE = "sk-maitre-factice"


def client(repondre: Callable[[httpx.Request], httpx.Response]) -> ClientPasserelle:
    return ClientPasserelle("http://passerelle.test/", MAITRE, httpx.MockTransport(repondre))


async def test_creation_de_cle() -> None:
    recues: list[httpx.Request] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        recues.append(requete)
        return httpx.Response(200, json={"key": "sk-x"})

    await client(repondre).creer_cle(
        "sk-cadence-x", "cadence-passe-1", "acces/modele", D("0.25"), "3600s", {"passe": "1"}
    )
    (requete,) = recues
    assert requete.url == "http://passerelle.test/key/generate"
    assert requete.headers["authorization"] == f"Bearer {MAITRE}"
    corps = json.loads(requete.content)
    assert corps == {
        "key": "sk-cadence-x",
        "key_alias": "cadence-passe-1",
        "models": ["acces/modele"],
        "duration": "3600s",
        "metadata": {"passe": "1"},
        "allowed_routes": ["/v1/chat/completions", "/chat/completions"],
        "max_budget": 0.25,
        "budget_limits": [{"max_budget": 0.25, "budget_duration": "30d"}],
    }


async def test_cle_sans_budget_fenetre_de_comptage_seule() -> None:
    corps: dict[str, Any] = {}

    def repondre(requete: httpx.Request) -> httpx.Response:
        corps.update(json.loads(requete.content))
        return httpx.Response(200, json={})

    await client(repondre).creer_cle("sk-c", "a", "m", None, "1s", {})
    assert "max_budget" not in corps
    assert corps["budget_limits"][0]["max_budget"] == float(COMPTAGE_SANS_PLAFOND)


async def test_creation_refusee() -> None:
    def repondre(requete: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": "alias déjà pris"}})

    with pytest.raises(ErreurPasserelle, match=r"refusée \(400\) : alias déjà pris"):
        await client(repondre).creer_cle("sk-c", "a", "m", None, "1s", {})


@pytest.mark.parametrize(
    "reponse",
    [httpx.Response(503, text="indisponible"), httpx.Response(500, json={})],
)
async def test_erreur_serveur_a_relancer(reponse: httpx.Response) -> None:
    with pytest.raises(PasserelleIndisponible, match="erreur 5"):
        await client(lambda _: reponse).etat_cle("e")


async def test_passerelle_injoignable_sans_fuite_de_la_cle_maitre() -> None:
    def repondre(requete: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"refus de connexion {requete.headers['authorization']}")

    with pytest.raises(PasserelleIndisponible) as erreur:
        await client(repondre).etat_cle("e")
    assert MAITRE not in str(erreur.value)
    assert "ConnectError" in str(erreur.value)


async def test_etat_cle_et_compteur_temps_reel() -> None:
    def repondre(requete: httpx.Request) -> httpx.Response:
        assert requete.url.params["key"] == "empreinte"
        return httpx.Response(
            200,
            json={
                "info": {
                    "status": "revoked",
                    "spend": 0.0,
                    "max_budget": 0.5,
                    "budget_limits_usage": {"30d": {"current_spend": 0.0017}},
                }
            },
        )

    etat = await client(repondre).etat_cle("empreinte")
    assert etat == EtatCle("revoked", D("0.0"), D("0.5"), D("0.0017"))
    assert etat.depense_courante == D("0.0017")


def test_depense_courante_sans_compteur() -> None:
    assert EtatCle("deleted", D("0.3"), None).depense_courante == D("0.3")
    assert EtatCle("active", D("0.3"), None, D("0.1")).depense_courante == D("0.3")


@pytest.mark.parametrize("statut", [400, 404])
async def test_cle_inconnue(statut: int) -> None:
    assert await client(lambda _: httpx.Response(statut, json={})).etat_cle("e") is None


async def test_lecture_refusee() -> None:
    with pytest.raises(ErreurPasserelle, match=r"\(403\) : interdit"):
        await client(lambda _: httpx.Response(403, text="interdit")).etat_cle("e")


@pytest.mark.parametrize(("statut", "attendu"), [(200, True), (404, False)])
async def test_blocage(statut: int, attendu: bool) -> None:
    def repondre(requete: httpx.Request) -> httpx.Response:
        assert requete.url.path == "/key/block"
        assert json.loads(requete.content) == {"key": "empreinte"}
        return httpx.Response(statut, json={})

    assert await client(repondre).bloquer_cle("empreinte") is attendu


@pytest.mark.parametrize(("statut", "attendu"), [(200, True), (404, False)])
async def test_suppression(statut: int, attendu: bool) -> None:
    def repondre(requete: httpx.Request) -> httpx.Response:
        assert requete.url.path == "/key/delete"
        assert json.loads(requete.content) == {"key_aliases": ["alias"]}
        return httpx.Response(statut, json={})

    assert await client(repondre).supprimer_cle("alias") is attendu


@pytest.mark.parametrize("methode", ["bloquer_cle", "supprimer_cle"])
async def test_revocation_refusee(methode: str) -> None:
    erreur = httpx.Response(401, json={"error": "non autorisé"})
    with pytest.raises(ErreurPasserelle, match="non autorisé"):
        await getattr(client(lambda _: erreur), methode)("x")


async def test_journal_des_depenses_pagine() -> None:
    pages: list[httpx.QueryParams] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        pages.append(requete.url.params)
        page = int(requete.url.params["page"])
        ligne = {
            "model_group": "acces/m",
            "prompt_tokens": page,
            "completion_tokens": 2 * page,
            "spend": 0.001,
        }
        return httpx.Response(200, json={"data": [ligne], "total_pages": 2})

    debut = datetime(2026, 12, 7, 23, 0, tzinfo=UTC)
    fin = datetime(2026, 12, 9, 1, 2, 3, tzinfo=UTC)
    appels = await client(repondre).appels("empreinte", debut, fin)
    assert [(a.modele, a.jetons_entree, a.jetons_sortie) for a in appels] == [
        ("acces/m", 1, 2),
        ("acces/m", 2, 4),
    ]
    assert appels[0].depense == D("0.001")
    assert pages[0]["api_key"] == "empreinte"
    assert pages[0]["start_date"] == "2026-12-07 23:00:00"
    assert pages[0]["end_date"] == "2026-12-09 01:02:03"
    assert pages[0]["page_size"] == "1000"


async def test_journal_lignes_incompletes_et_refus() -> None:
    def repondre(requete: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"model": "m"}]})

    (appel,) = await client(repondre).appels("e", datetime.now(UTC), datetime.now(UTC))
    assert (appel.modele, appel.jetons_entree, appel.depense) == ("m", 0, D(0))
    refus = client(lambda _: httpx.Response(400, json={"error": {"message": "dates"}}))
    with pytest.raises(ErreurPasserelle, match="dates"):
        await refus.appels("e", datetime.now(UTC), datetime.now(UTC))


async def test_message_d_erreur_non_dictionnaire() -> None:
    with pytest.raises(ErreurPasserelle, match=r"\['a'\]"):
        await client(lambda _: httpx.Response(400, json=["a"])).creer_cle(
            "k", "a", "m", None, "1s", {}
        )


async def test_modeles_servis() -> None:
    def repondre(requete: httpx.Request) -> httpx.Response:
        assert (requete.method, requete.url.path) == ("GET", "/v1/models")
        return httpx.Response(200, json={"object": "list", "data": [{"id": "studio/a"}]})

    assert await client(repondre).modeles_servis() == frozenset({"studio/a"})
    assert await lire_servis(client(repondre)) == frozenset({"studio/a"})
    assert await lire_servis(None) is None


@pytest.mark.parametrize(
    "reponse",
    [
        httpx.Response(401, json={"error": "refus"}),
        httpx.Response(503),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json={"data": [{}]}),
    ],
)
async def test_modeles_servis_inconnus_si_la_passerelle_ne_le_dit_pas(
    reponse: httpx.Response,
) -> None:
    """Rien n'est déduit d'une réponse qui ne dit rien : `None`, pas « aucun modèle »."""
    assert await lire_servis(client(lambda _: reponse)) is None


# --- Modèles réglés par Cadence (session 34) ------------------------------------------------

REGLE = ModeleRegle("id-1", "cadence/a/m", "a", {"model": "openai/m", "api_key": "essai"}, True)


async def test_modeles_poses_ignore_ceux_du_fichier() -> None:
    donnees = [
        {"model_name": "studio/m", "model_info": {"id": "x"}},
        {"model_name": "cadence/a/m", "model_info": {"id": "id-1", "cadence_acces": "a"}},
        {"model_name": "sans-infos"},
    ]
    c = client(lambda _: httpx.Response(200, json={"data": donnees}))
    assert await c.modeles_poses() == [ModelePose("id-1", "cadence/a/m", "a")]
    for reponse in (httpx.Response(200, json={"data": [1]}), httpx.Response(403)):
        with pytest.raises(ErreurPasserelle):
            await client(lambda _, r=reponse: r).modeles_poses()  # type: ignore[misc]


async def test_poser_un_modele_devenu_illisible_ote_d_abord_sa_ligne() -> None:
    """Clé maîtresse changée : LiteLLM garde la ligne et refuse de poser deux fois le même id."""
    demandes: list[str] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        demandes.append(requete.url.path)
        deja = demandes.count("/model/new") == 1 and requete.url.path == "/model/new"
        return httpx.Response(500, text="Unique constraint") if deja else httpx.Response(200)

    await client(repondre).poser_modele(REGLE)
    assert demandes == ["/model/new", "/model/delete", "/model/new"]


async def test_poser_un_modele() -> None:
    recues: list[httpx.Request] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        recues.append(requete)
        return httpx.Response(200, json={})

    await client(repondre).poser_modele(REGLE)
    assert recues[0].url.path == "/model/new"
    assert json.loads(recues[0].content) == {
        "model_name": "cadence/a/m",
        "litellm_params": {"model": "openai/m", "api_key": "essai"},
        "model_info": {"id": "id-1", "cadence_acces": "a", "cadence_adresse_libre": True},
    }


@pytest.mark.parametrize(
    ("code", "texte", "erreur", "message"),
    [
        (500, "Set `'STORE_MODEL_IN_DB='True'`", ErreurPasserelle, "Mettre à jour la passerelle"),
        (502, "panne", PasserelleIndisponible, "502"),
        (400, "clé essai refusée", ErreurPasserelle, r"refusé \(400\)"),
    ],
)
async def test_modele_refuse_sans_citer_la_reponse(
    code: int, texte: str, erreur: type[Exception], message: str
) -> None:
    """La réponse de LiteLLM pourrait contenir la clé : elle n'est jamais recopiée."""
    with pytest.raises(erreur, match=message) as levee:
        await client(lambda _: httpx.Response(code, text=texte)).poser_modele(REGLE)
    assert texte not in str(levee.value)


async def test_oter_un_modele_deja_ote() -> None:
    for code in (200, 400, 404):
        await client(lambda _, c=code: httpx.Response(c, json={})).oter_modele("id-1")  # type: ignore[misc]
    with pytest.raises(ErreurPasserelle, match="403"):
        await client(lambda _: httpx.Response(403)).oter_modele("id-1")


async def test_cles_deja_emises_restreintes() -> None:
    cles = [
        {"token": "e1", "key_alias": "cadence-passe-1", "models": ["a/m"], "allowed_routes": ["x"]},
        {"token": "e2", "key_alias": "cadence-passe-2", "models": ["a/gpt-5.5"]},
        {
            "token": "e3",
            "key_alias": "cadence-passe-3",
            "models": ["a/m"],
            "allowed_routes": list(routes_de_passe("a/m")),
        },
        {"token": "e4", "key_alias": "autre-cadence-passe-4", "models": ["a/m"]},
        {"token": "e5", "key_alias": "cadence-passe-5", "models": []},
    ]
    changees: dict[str, list[str]] = {}

    def repondre(requete: httpx.Request) -> httpx.Response:
        if requete.url.path == "/key/list":
            if requete.url.params["key_alias"] != "cadence-passe-":
                return httpx.Response(200, json={"keys": [], "total_pages": 0})
            page = int(requete.url.params["page"])
            return httpx.Response(200, json={"keys": cles[(page - 1) * 3 :][:3], "total_pages": 2})
        corps = json.loads(requete.content)
        changees[corps["key"]] = corps["allowed_routes"]
        return httpx.Response(404 if corps["key"] == "e5" else 200, json={})

    assert await client(repondre).restreindre_cles() == 2
    assert changees["e1"] == list(routes_de_passe("a/m"))
    assert "/responses" not in changees["e1"] and "/responses" in changees["e2"]
    assert set(changees) == {"e1", "e2", "e5"}


@pytest.mark.parametrize(
    ("liste", "changement", "message"),
    [
        (httpx.Response(403), httpx.Response(200), r"liste des clés refusée \(403\)"),
        (httpx.Response(200, json=[]), httpx.Response(200), "illisible"),
        (
            httpx.Response(200, json={"keys": [{"token": "e", "key_alias": "cadence-passe-1"}]}),
            httpx.Response(400),
            r"restriction d'une clé refusée \(400\)",
        ),
    ],
)
async def test_restriction_des_cles_impossible(
    liste: httpx.Response, changement: httpx.Response, message: str
) -> None:
    with pytest.raises(ErreurPasserelle, match=message):
        await client(
            lambda r: liste if r.url.path == "/key/list" else changement
        ).restreindre_cles()


async def test_garde_de_sortie_chargee() -> None:
    assert await client(lambda _: httpx.Response(200, text='["GardeSortie"]')).garde_active()
    assert not await client(lambda _: httpx.Response(200, text="[]")).garde_active()
    with pytest.raises(ErreurPasserelle):
        await client(lambda _: httpx.Response(401)).garde_active()
