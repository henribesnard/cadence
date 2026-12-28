"""Faux fournisseurs de modèles en HTTPS, un par nom d'hôte (session 34).

Un seul serveur répond pour tous les noms que le banc lui donne (`api.openai.com`…) : la vraie
passerelle et l'API de Cadence les joignent à leurs adresses officielles, sans rien changer à leur
code. Chacun publie sa liste de modèles dans son propre format, refuse une clé qui n'est pas
« bonne » (préfixe `essai-bonne`), et note chaque requête reçue (`GET /requetes`).

- `POST …/chat/completions` : réponse de `faux_fournisseur_llm`, après `attendre-<s>` secondes si un
  message contient ce mot ; un message `mille-<n>` compte pour n mille jetons lus ;
- `GET /cles` : clés reçues par nom d'hôte, quelle que soit la route ;
- un chemin sous `/redirige` renvoie vers `http://interne:9999/…`.

Bibliothèque standard seulement : il tourne dans l'image de LiteLLM.
"""

import json
import re
import ssl
import sys
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aides.faux_fournisseur_llm import Gestionnaire, completion, morceaux

SIMULES = ("simule-dev-a", "simule-dev-b", "simule-recette-a", "simule-recette-b")


def _nus(*noms: str) -> dict[str, Any]:
    return {"object": "list", "data": [{"id": n, "object": "model"} for n in noms]}


LISTES: dict[str, dict[str, Any]] = {
    "api.mistral.ai": {
        "object": "list",
        "data": [
            {
                "id": "mistral-5-flash",
                "capabilities": {"completion_chat": True, "function_calling": True},
                "max_context_length": 262_144,
            }
        ],
    },
    "openrouter.ai": {
        "data": [
            {
                "id": "editeur/modele-ouvert",
                "context_length": 200_000,
                "supported_parameters": ["tools"],
                "pricing": {"prompt": "0.000003", "completion": "0.000015"},
            }
        ]
    },
    "api.openai.com": _nus("gpt-6.3-astra", "gpt-6.2-sol", "whisper-essai"),
    "api.deepseek.com": _nus("deepseek-flash", "deepseek-v4-pro"),
    "api.moonshot.ai": _nus("kimi-k3"),
}


class Fournisseurs(Gestionnaire):
    def _autorise(self) -> bool:
        return self.headers.get("Authorization", "").startswith("Bearer essai-bonne")

    cles_vues: ClassVar[dict[str, list[str]]] = {}

    def _refuse(self) -> bool:
        vues = self.cles_vues.setdefault(self.headers.get("Host", ""), [])
        if (cle := self.headers.get("Authorization", "")) not in vues:
            vues.append(cle)
        if self.path.startswith("/redirige"):
            self.send_response(307)
            self.send_header("Location", "http://interne:9999/latest/meta-data")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        if not self._autorise():
            self._repondre(401, {"error": {"message": "clé refusée"}})
            return True
        return False

    def do_GET(self) -> None:
        if self.path == "/requetes":
            self._repondre(200, self.recues)
            return
        if self.path == "/cles":
            self._repondre(200, [self.cles_vues])
            return
        hote = self.headers.get("Host", "")
        # OpenRouter publie sa liste sans clé.
        if hote == "openrouter.ai" and self.path.endswith("/models"):
            self._repondre(200, LISTES[hote])
        elif self._refuse():
            return
        elif self.path.endswith("/models"):
            self._repondre(200, LISTES.get(hote, _nus(*SIMULES)))
        else:
            self._repondre(200, {"data": {"label": "essai"}})

    def do_POST(self) -> None:
        corps: dict[str, Any] = json.loads(
            self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}"
        )
        if self._refuse():
            return
        if "max_completion_tokens" in corps:  # nom que LiteLLM emploie pour OpenAI
            corps["max_tokens"] = corps["max_completion_tokens"]
        texte = json.dumps(corps.get("messages", []))
        if attente := re.search(r"attendre-(\d+)", texte):
            time.sleep(int(attente.group(1)))
        reponse = completion(corps, len(self.recues) + 1)
        if mille := re.search(r"mille-(\d+)", texte):
            reponse["usage"]["prompt_tokens"] = int(mille.group(1)) * 1000
        self.recues.append(
            {
                "hote": self.headers.get("Host", ""),
                "chemin": self.path,
                "modele": corps.get("model"),
                "authorization": self.headers.get("Authorization", ""),
                "entetes": {
                    n.lower(): v for n, v in self.headers.items() if n.lower() != "authorization"
                },
                "champs": sorted(corps),
            }
        )
        if corps.get("stream"):
            self._diffuser(morceaux(corps, len(self.recues)))
        else:
            self._repondre(200, reponse)


if __name__ == "__main__":  # pragma: no cover - lancé dans un conteneur par les tests
    serveur = ThreadingHTTPServer(("0.0.0.0", int(sys.argv[1])), Fournisseurs)  # noqa: S104
    if len(sys.argv) > 2:
        contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contexte.load_cert_chain(sys.argv[2], sys.argv[3])
        serveur.socket = contexte.wrap_socket(serveur.socket, server_side=True)
    serveur.serve_forever()
