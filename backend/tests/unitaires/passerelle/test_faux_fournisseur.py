"""Le faux fournisseur compatible OpenAI compte ses jetons de façon déterministe."""

import json
import threading
import urllib.request
from collections.abc import Iterator
from http.server import ThreadingHTTPServer
from typing import Any

import pytest

from aides.faux_fournisseur_llm import (
    SORTIE_PAR_DEFAUT,
    Gestionnaire,
    completion,
    jetons_entree,
    jetons_sortie,
)


def test_jetons_entree_mots_des_contenus() -> None:
    assert jetons_entree([{"content": "un deux  trois"}, {"content": "quatre"}]) == 4
    assert jetons_entree([{"content": [{"type": "text", "text": "a b"}, "ignoré"]}]) == 2
    assert jetons_entree([{"role": "system"}]) == 0


def test_jetons_sortie() -> None:
    assert jetons_sortie({"max_tokens": 3}) == 3
    assert jetons_sortie({}) == SORTIE_PAR_DEFAUT
    assert jetons_sortie({"max_tokens": 0}) == SORTIE_PAR_DEFAUT


def test_reponse_au_format_openai() -> None:
    reponse = completion({"model": "m", "messages": [{"content": "a b"}], "max_tokens": 2}, 1)
    assert reponse["usage"] == {"prompt_tokens": 2, "completion_tokens": 2, "total_tokens": 4}
    assert reponse["choices"][0]["message"]["content"] == "ok ok"


@pytest.fixture
def serveur() -> Iterator[str]:
    Gestionnaire.recues = []
    http = ThreadingHTTPServer(("127.0.0.1", 0), Gestionnaire)
    fil = threading.Thread(target=http.serve_forever, daemon=True)
    fil.start()
    yield f"http://127.0.0.1:{http.server_address[1]}"
    http.shutdown()


def _json(
    url: str, corps: dict[str, Any] | None = None, entetes: dict[str, str] | None = None
) -> Any:
    requete = urllib.request.Request(  # noqa: S310 (adresse locale du test)
        url,
        data=json.dumps(corps).encode() if corps is not None else None,
        headers={"Content-Type": "application/json", **(entetes or {})},
    )
    with urllib.request.urlopen(requete) as reponse:  # noqa: S310
        return json.loads(reponse.read())


def test_serveur_garde_les_requetes(serveur: str) -> None:
    assert _json(f"{serveur}/sante") == {"object": "list", "data": []}
    reponse = _json(
        f"{serveur}/v1/chat/completions",
        {"model": "m", "messages": [{"content": "un deux"}], "max_tokens": 1},
        {"Authorization": "Bearer cle-du-fournisseur"},
    )
    assert reponse["usage"]["prompt_tokens"] == 2
    assert _json(f"{serveur}/requetes") == [
        {
            "modele": "m",
            "jetons_entree": 2,
            "jetons_sortie": 1,
            "authorization": "Bearer cle-du-fournisseur",
        }
    ]
    for chemin, corps in (("/inconnu", None), ("/v1/autre", {})):
        with pytest.raises(urllib.error.HTTPError, match="404"):
            _json(f"{serveur}{chemin}", corps)
