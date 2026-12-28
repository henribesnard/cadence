"""Faux fournisseurs (API Mistral, API Anthropic) et faux dépôt git, en HTTPS, pour les tests
des adaptateurs de CLI d'abonnement (session 20).

Usage : python serveur_fournisseurs.py <dossier>

Lancé dans l'image de passe Vibe (Python, git et `cryptography` présents), sur le réseau
« externe » des tests sous les alias `api.mistral.ai`, `api.anthropic.com` et `depot.test` :
le proxy de sortie, qui résout les noms par le DNS de Docker, joint ce serveur à la place des
vrais fournisseurs. Certificat signé par l'autorité de test (`<dossier>/ca-amont.pem`).

- `api.mistral.ai` et `api.anthropic.com` : toute requête est gardée dans
  `<dossier>/requetes.jsonl` avec l'hôte, le chemin et l'en-tête `Authorization` **tel que
  reçu** (le test vérifie que c'est le vrai jeton, posé par le proxy). Le jeton attendu par
  hôte est lu dans `<dossier>/jetons.json` ; sinon 401. Un chemin finissant par `/quota`
  répond 429 (quota épuisé simulé), le catalogue de l'abonnement Vibe (`model-catalog`) deux
  modèles dont un hors forfait, tout autre 200.
- `depot.test` : dépôts git du faux serveur du moteur neutre (`serveur_faux.py`, S-19).

Double de test (bibliothèque standard), pas un composant du service.
"""

import json
import ssl
import sys
import threading
from pathlib import Path
from typing import Any

sys.path.insert(0, "/srv/echo")
sys.path.insert(0, "/srv/moteur")
import serveur_faux  # type: ignore[import-not-found]
from serveur_echo import certificats  # type: ignore[import-not-found]

NOMS = ["api.mistral.ai", "api.anthropic.com", "depot.test"]
DOSSIER = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/srv/faux")
serveur_faux.DOSSIER = DOSSIER
VERROU = threading.Lock()
CAPACITES = {"completion_chat": True, "function_calling": True}
CATALOGUE = {
    "models": [
        {
            "id": "vibe-nouveau",
            "label": "Vibe Nouveau",
            "aliases": ["vn"],
            "recommended": True,
            "capabilities": CAPACITES,
        },
        {
            "id": "vibe-hors-forfait",
            "label": "Hors forfait",
            "requires": {"plan": "autre"},
            "capabilities": CAPACITES,
        },
    ]
}


class Gestionnaire(serveur_faux.Gestionnaire):  # type: ignore[misc]
    def _traiter(self) -> None:
        corps = self._corps()
        hote = (self.headers.get("Host") or "").split(":")[0]
        if hote == "depot.test":
            self._depot(corps)
            return
        jetons: dict[str, Any] = json.loads((DOSSIER / "jetons.json").read_text())
        entete = self.headers.get("Authorization", "")
        with VERROU, (DOSSIER / "requetes.jsonl").open("a") as journal:
            journal.write(
                json.dumps({"hote": hote, "chemin": self.path, "authorization": entete}) + "\n"
            )
        if entete != f"Bearer {jetons.get(hote)}":
            self._envoyer(401, b'{"error": "authentification"}')
        elif self.path.endswith("/quota"):
            self._envoyer(429, b'{"error": {"type": "rate_limit_error"}}')
        elif "model-catalog" in self.path:
            self._envoyer(200, json.dumps(CATALOGUE).encode())
        else:
            self._envoyer(200, b'{"ok": true}')

    do_GET = do_POST = _traiter


def main() -> None:
    pem, _ = certificats(DOSSIER, NOMS)
    contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexte.load_cert_chain(pem)
    serveur = serveur_faux.http.server.ThreadingHTTPServer(("0.0.0.0", 443), Gestionnaire)  # noqa: S104
    serveur.socket = contexte.wrap_socket(serveur.socket, server_side=True)
    serveur.serve_forever()


if __name__ == "__main__":
    main()
