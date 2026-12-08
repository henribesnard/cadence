"""Faux fournisseur de modèles compatible OpenAI, pour les tests de la passerelle LLM.

Il répond à `POST /v1/chat/completions` comme un vrai fournisseur, avec un nombre de
jetons **déterministe**, que les tests recalculent (`jetons_entree`, `jetons_sortie`) :

- jetons d'entrée : nombre de mots des messages (contenus textuels) ;
- jetons de sortie : `max_tokens` de la requête, ou `SORTIE_PAR_DEFAUT`.

Il garde chaque requête reçue (modèle, jetons, en-tête `Authorization`) et la rend sur
`GET /requetes` : les tests vérifient ainsi que la passerelle appelle le fournisseur avec la
clé du fournisseur, jamais avec la clé virtuelle de la passe.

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


class Gestionnaire(BaseHTTPRequestHandler):
    recues: ClassVar[list[dict[str, Any]]] = []

    def _repondre(self, code: int, corps: Any) -> None:
        donnees = json.dumps(corps).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(donnees)))
        self.end_headers()
        self.wfile.write(donnees)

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
        self._repondre(200, reponse)

    def log_message(self, format: str, *args: Any) -> None:
        """Silencieux : les tests lisent `/requetes`."""


if __name__ == "__main__":  # pragma: no cover - lancé dans un conteneur par les tests
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    ThreadingHTTPServer(("0.0.0.0", port), Gestionnaire).serve_forever()  # noqa: S104
