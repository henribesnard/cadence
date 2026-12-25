"""Faux fournisseur de modèles compatible OpenAI, pour les tests de la passerelle LLM.

Il répond à `POST /v1/chat/completions` comme un vrai fournisseur, avec un nombre de
jetons **déterministe**, que les tests recalculent (`jetons_entree`, `jetons_sortie`) :

- jetons d'entrée : nombre de mots des messages (contenus textuels) ;
- jetons de sortie : `max_tokens` de la requête, ou `SORTIE_PAR_DEFAUT`.

Il garde chaque requête reçue (modèle, jetons, en-tête `Authorization`) et la rend sur
`GET /requetes` : les tests vérifient ainsi que la passerelle appelle le fournisseur avec la
clé du fournisseur, jamais avec la clé virtuelle de la passe.

Avec `stream`, il rend la même réponse au fil de l'eau (SSE), usage compris ; avec `tools`, il
appelle le premier outil, arguments coupés en deux morceaux (dialogue, session 33).

Bibliothèque standard seulement (`http.server`) : il tourne tel quel dans le conteneur de
l'image LiteLLM (`python faux_fournisseur_llm.py [port]`), sans installation ni réseau.
C'est un double de test, pas un composant du service.
"""

import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar

SORTIE_PAR_DEFAUT = 7
"""Jetons de sortie d'une réponse quand la requête ne fixe pas `max_tokens`."""


def jetons_entree(messages: list[dict[str, Any]]) -> int:
    """Jetons d'entrée comptés par le faux fournisseur : les mots des contenus textuels."""
    total = 0
    for message in messages:
        contenu = message.get("content")
        if isinstance(contenu, str):
            total += len(contenu.split())
        elif isinstance(contenu, list):
            total += sum(
                len(str(partie.get("text", "")).split())
                for partie in contenu
                if isinstance(partie, dict)
            )
    return total


def jetons_sortie(requete: dict[str, Any]) -> int:
    """Jetons de sortie rendus par le faux fournisseur."""
    maximum = requete.get("max_tokens")
    return maximum if isinstance(maximum, int) and maximum > 0 else SORTIE_PAR_DEFAUT


def completion(corps: dict[str, Any], numero: int) -> dict[str, Any]:
    """Réponse `chat.completion` au format OpenAI, usage compris."""
    entree = jetons_entree(list(corps.get("messages", [])))
    sortie = jetons_sortie(corps)
    return {
        "id": f"faux-{numero}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": corps.get("model", "faux"),
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": " ".join(["ok"] * sortie)},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": entree,
            "completion_tokens": sortie,
            "total_tokens": entree + sortie,
        },
    }


ARGUMENTS_OUTIL = '{"question": "AVANCEMENT"}'


def morceaux(corps: dict[str, Any], numero: int) -> list[dict[str, Any]]:
    """La réponse de `completion`, en `chat.completion.chunk` au format OpenAI."""
    entiere = completion(corps, numero)
    tete = {k: entiere[k] for k in ("id", "created", "model")}
    tete["object"] = "chat.completion.chunk"
    outils = corps.get("tools") or []
    deltas: list[dict[str, Any]]
    if outils:
        nom = outils[0]["function"]["name"]
        milieu = len(ARGUMENTS_OUTIL) // 2
        deltas = [
            {
                "role": "assistant",
                "tool_calls": [
                    {
                        "index": 0,
                        "id": f"appel-{numero}",
                        "type": "function",
                        "function": {"name": nom, "arguments": ARGUMENTS_OUTIL[:milieu]},
                    }
                ],
            },
            {
                "tool_calls": [
                    {"index": 0, "function": {"arguments": ARGUMENTS_OUTIL[milieu:]}},
                ]
            },
        ]
    else:
        mots = entiere["choices"][0]["message"]["content"].split()
        deltas = [{"content": f"{mot} "} for mot in mots]
    rendus = [
        {**tete, "choices": [{"index": 0, "delta": d, "finish_reason": None}]} for d in deltas
    ]
    fin = "tool_calls" if outils else "stop"
    rendus.append({**tete, "choices": [{"index": 0, "delta": {}, "finish_reason": fin}]})
    rendus.append({**tete, "choices": [], "usage": entiere["usage"]})
    return rendus


class Gestionnaire(BaseHTTPRequestHandler):
    recues: ClassVar[list[dict[str, Any]]] = []

    def _repondre(self, code: int, corps: Any) -> None:
        donnees = json.dumps(corps).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(donnees)))
        self.end_headers()
        self.wfile.write(donnees)

    def _diffuser(self, rendus: list[dict[str, Any]]) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()  # HTTP/1.0 : la fin de la connexion termine la réponse
        for rendu in rendus:
            self.wfile.write(f"data: {json.dumps(rendu)}\n\n".encode())
            self.wfile.flush()
        self.wfile.write(b"data: [DONE]\n\n")

    def do_GET(self) -> None:
        if self.path == "/requetes":
            self._repondre(200, self.recues)
        elif self.path in ("/sante", "/v1/models"):
            self._repondre(200, {"object": "list", "data": []})
        else:
            self._repondre(404, {"error": {"message": "inconnu"}})

    def do_POST(self) -> None:
        if self.path not in ("/v1/chat/completions", "/chat/completions"):
            self._repondre(404, {"error": {"message": "inconnu"}})
            return
        longueur = int(self.headers.get("Content-Length", "0"))
        corps: dict[str, Any] = json.loads(self.rfile.read(longueur) or b"{}")
        reponse = completion(corps, len(self.recues) + 1)
        self.recues.append(
            {
                "modele": corps.get("model"),
                "jetons_entree": reponse["usage"]["prompt_tokens"],
                "jetons_sortie": reponse["usage"]["completion_tokens"],
                "authorization": self.headers.get("Authorization", ""),
            }
        )
        if corps.get("stream"):
            self._diffuser(morceaux(corps, len(self.recues)))
            return
        self._repondre(200, reponse)

    def log_message(self, format: str, *args: Any) -> None:
        """Silencieux : les tests lisent `/requetes`."""


if __name__ == "__main__":  # pragma: no cover - lancé dans un conteneur par les tests
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    ThreadingHTTPServer(("0.0.0.0", port), Gestionnaire).serve_forever()  # noqa: S104
