"""Lecture du flux « Chat Completions » de la passerelle (session 33)."""

import json
from typing import Any

import httpx
import pytest

from cadence.passerelle.client import ErreurPasserelle, PasserelleIndisponible
from cadence.passerelle.inference import AppelOutil, ClientInference, Fragment, Texte, Usage


def _client(reponse: Any, recues: list[httpx.Request] | None = None) -> ClientInference:
    def traiter(requete: httpx.Request) -> httpx.Response:
        if recues is not None:
            recues.append(requete)
        if isinstance(reponse, Exception):
            raise reponse
        assert isinstance(reponse, httpx.Response)
        return reponse

    return ClientInference("http://passerelle.exemple.test/", httpx.MockTransport(traiter))


def _flux(*morceaux: Any, fin: bool = True) -> httpx.Response:
    lignes = [f"data: {m if isinstance(m, str) else json.dumps(m)}\n\n" for m in morceaux]
    if fin:
        lignes.append("data: [DONE]\n\n")
    return httpx.Response(
        200, headers={"content-type": "text/event-stream"}, content="".join(lignes).encode()
    )


def _delta(**delta: Any) -> dict[str, Any]:
    return {"choices": [{"index": 0, "delta": delta}]}


async def _lire(client: ClientInference, outils: Any = ()) -> list[Fragment]:
    messages = [{"role": "user", "content": "Bonjour"}]
    return [f async for f in client.repondre("cle-virtuelle", "essai/m", messages, outils, 50)]


async def test_texte_outil_en_morceaux_et_usage() -> None:
    recues: list[httpx.Request] = []
    flux = _flux(
        _delta(role="assistant", content="Bon"),
        _delta(content="jour"),
        _delta(tool_calls=[{"index": 0, "function": {"name": "consulter", "arguments": '{"a'}}]),
        _delta(tool_calls=[{"index": 0, "function": {"arguments": '": 1}'}}]),
        {"choices": [], "usage": {"prompt_tokens": 12, "completion_tokens": 3}},
    )
    lus = await _lire(_client(flux, recues), [{"type": "function"}])
    assert lus == [Texte("Bon"), Texte("jour"), Usage(12, 3), AppelOutil("consulter", '{"a": 1}')]
    [requete] = recues
    corps = json.loads(requete.content)
    assert requete.url.path == "/v1/chat/completions"
    assert requete.headers["authorization"] == "Bearer cle-virtuelle"
    assert corps["stream_options"] == {"include_usage": True} and corps["max_tokens"] == 50
    assert corps["tools"] == [{"type": "function"}]


async def test_sans_outil_la_requete_n_en_porte_aucun() -> None:
    recues: list[httpx.Request] = []
    await _lire(_client(_flux(_delta(content="ok")), recues))
    assert not {"tools", "tool_choice"} & set(json.loads(recues[0].content))


@pytest.mark.parametrize(
    ("reponse", "erreur"),
    [
        (httpx.Response(401), ErreurPasserelle),
        (httpx.Response(429), PasserelleIndisponible),
        (httpx.Response(502), PasserelleIndisponible),
        (httpx.Response(200, json={"choices": []}), PasserelleIndisponible),
        (_flux("{pas du json"), PasserelleIndisponible),
        (_flux("[1]"), PasserelleIndisponible),
        (_flux({"error": {"message": "détail du fournisseur"}}), PasserelleIndisponible),
        (_flux(_delta(content="coupé"), fin=False), PasserelleIndisponible),
        (httpx.ReadTimeout("lent"), PasserelleIndisponible),
    ],
)
async def test_pannes_dites_sans_detail_du_fournisseur(
    reponse: Any, erreur: type[Exception]
) -> None:
    with pytest.raises(erreur) as levee:
        await _lire(_client(reponse))
    assert "fournisseur" not in str(levee.value) and "cle-virtuelle" not in str(levee.value)
