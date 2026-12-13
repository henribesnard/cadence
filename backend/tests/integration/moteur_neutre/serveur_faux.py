"""Faux fournisseur scripté et faux dépôt git, en HTTPS, pour les tests du moteur neutre.

Usage : python serveur_faux.py <dossier>

Lancé dans l'image de passe OpenHands (Python, git et `cryptography` présents). Il répond
sur le port 443 sous les noms `passerelle.test` et `depot.test`, avec un certificat signé
par une autorité de test (`serveur_echo.certificats`, session 15) dont le certificat est
écrit dans `<dossier>/ca-amont.pem` : le proxy de sortie le reçoit en `ca_amont`.

- `passerelle.test` joue la passerelle LLM : `POST …/chat/completions` (format OpenAI).
  L'en-tête `Authorization` doit valoir `Bearer <clé>` pour une clé déclarée dans
  `<dossier>/scripts/<empreinte de la clé>.json`, ou de `scripts/defaut.json` s'il existe
  (sinon 401, comme LiteLLM). Le fichier
  donne les réponses de l'agent : `{"premiere": [...], "relance": [...]}`, une étape par
  appel de modèle, choisie par le nombre de réponses déjà présentes dans la conversation
  (déterministe, quel que soit le nombre de conversations). La liste `relance` sert quand
  le premier message contient le rappel du compte rendu (`# Compte rendu à reprendre`).
  Une étape est `{"outil": <nom>, "arguments": {...}}` ou `{"texte": "..."}`. Toute
  requête est gardée dans `<dossier>/requetes.jsonl` (sans l'en-tête `Authorization`).
- `depot.test` sert les dépôts git nus de `<dossier>/depots` par `git http-backend`
  (protocole « smart HTTP », lecture et écriture). L'en-tête `Authorization` doit valoir
  `Basic base64(x-access-token:<jeton>)`, `<jeton>` étant le contenu de `<dossier>/jeton`.

C'est un double de test (bibliothèque standard, `cryptography` pour le certificat), pas un
composant du service.
"""

import base64
import hashlib
import http.server
import json
import os
import ssl
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

sys.path.insert(0, "/srv/echo")
from serveur_echo import certificats  # type: ignore[import-not-found]

NOMS = ["passerelle.test", "depot.test"]
RAPPEL = "# Compte rendu à reprendre"
DOSSIER = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/srv/faux")
VERROU = threading.Lock()


def empreinte(cle: str) -> str:
    return hashlib.sha256(cle.encode()).hexdigest()


def _texte(contenu: Any) -> str:
    if isinstance(contenu, str):
        return contenu
    if isinstance(contenu, list):
        return "".join(str(p.get("text", "")) for p in contenu if isinstance(p, dict))
    return ""


def reponse_modele(requete: dict[str, Any], script: dict[str, Any]) -> dict[str, Any]:
    messages = requete.get("messages", [])
    rang = sum(1 for m in messages if m.get("role") == "assistant")
    utilisateur = next((_texte(m.get("content")) for m in messages if m["role"] == "user"), "")
    etapes = script["relance" if RAPPEL in utilisateur else "premiere"]
    etape = etapes[min(rang, len(etapes) - 1)]
    message: dict[str, Any] = {"role": "assistant", "content": etape.get("texte")}
    if "outil" in etape and requete.get("tools"):
        message["tool_calls"] = [
            {
                "id": f"appel-{rang}",
                "type": "function",
                "function": {"name": etape["outil"], "arguments": json.dumps(etape["arguments"])},
            }
        ]
    return {
        "id": f"faux-{rang}",
        "object": "chat.completion",
        "created": 0,
        "model": requete.get("model", "faux"),
        "choices": [
            {
                "index": 0,
                "message": message,
                "finish_reason": "tool_calls" if "tool_calls" in message else "stop",
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }


class Gestionnaire(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write(f"{self.headers.get('Host')} {format % args}\n")

    def _corps(self) -> bytes:
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            morceaux = b""
            while True:
                taille = int(self.rfile.readline().strip() or b"0", 16)
                if taille == 0:
                    self.rfile.readline()
                    return morceaux
                morceaux += self.rfile.read(taille)
                self.rfile.readline()
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def _envoyer(self, statut: int, corps: bytes, entetes: dict[str, str] | None = None) -> None:
        self.send_response(statut)
        for nom, valeur in (entetes or {"Content-Type": "application/json"}).items():
            self.send_header(nom, valeur)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def _traiter(self) -> None:
        corps = self._corps()
        hote = (self.headers.get("Host") or "").split(":")[0]
        if hote == "depot.test":
            self._depot(corps)
        else:
            self._modele(corps)

    do_GET = do_POST = _traiter

    def _modele(self, corps: bytes) -> None:
        if not self.path.rstrip("/").endswith("chat/completions"):
            self._envoyer(404, b'{"error": "inconnu"}')
            return
        entete = self.headers.get("Authorization", "")
        cle = entete.removeprefix("Bearer ")
        script_chemin = DOSSIER / "scripts" / f"{empreinte(cle)}.json"
        requete = json.loads(corps or b"{}")
        with VERROU, (DOSSIER / "requetes.jsonl").open("a") as journal:
            journal.write(
                json.dumps(
                    {
                        "empreinte": empreinte(cle),
                        "modele": requete.get("model"),
                        "outils": [t["function"]["name"] for t in requete.get("tools", [])],
                        "messages": requete.get("messages", []),
                    }
                )
                + "\n"
            )
        if not script_chemin.is_file():
            # Script commun, pour une passe dont la clé n'est connue qu'après son lancement
            # (identifiant tiré par le workflow) : le test vérifie ensuite la clé reçue.
            script_chemin = DOSSIER / "scripts" / "defaut.json"
        if not entete.startswith("Bearer ") or not script_chemin.is_file():
            self._envoyer(401, b'{"error": {"message": "Authentication Error"}}')
            return
        script = json.loads(script_chemin.read_text())
        reponse = reponse_modele(requete, script)
        if requete.get("stream"):
            self._flux(reponse)
            return
        self._envoyer(200, json.dumps(reponse).encode())

    def _flux(self, reponse: dict[str, Any]) -> None:
        """Réponse en flux (SSE) : un seul morceau portant tout le message, puis `[DONE]`."""
        choix = reponse["choices"][0]
        message = choix["message"]
        delta: dict[str, Any] = {"role": "assistant", "content": message.get("content")}
        if "tool_calls" in message:
            delta["tool_calls"] = [dict(appel, index=0) for appel in message["tool_calls"]]
        morceau = dict(reponse, object="chat.completion.chunk")
        morceau["choices"] = [{"index": 0, "delta": delta, "finish_reason": choix["finish_reason"]}]
        corps = f"data: {json.dumps(morceau)}\n\ndata: [DONE]\n\n".encode()
        self._envoyer(200, corps, {"Content-Type": "text/event-stream"})

    def _depot(self, corps: bytes) -> None:
        attendu = (
            "Basic "
            + base64.b64encode(
                f"x-access-token:{(DOSSIER / 'jeton').read_text().strip()}".encode()
            ).decode()
        )
        if self.headers.get("Authorization") != attendu:
            self._envoyer(401, b"", {"WWW-Authenticate": 'Basic realm="depot"'})
            return
        chemin, _, requete = self.path.partition("?")
        environnement = {
            "PATH": os.environ["PATH"],
            "GIT_PROJECT_ROOT": str(DOSSIER / "depots"),
            "GIT_HTTP_EXPORT_ALL": "1",
            "REMOTE_USER": "agent",
            "REQUEST_METHOD": self.command,
            "PATH_INFO": chemin,
            "QUERY_STRING": requete,
            "CONTENT_TYPE": self.headers.get("Content-Type", ""),
            "CONTENT_LENGTH": str(len(corps)),
            "HTTP_CONTENT_ENCODING": self.headers.get("Content-Encoding", ""),
            "GIT_PROTOCOL": self.headers.get("Git-Protocol", ""),
        }
        fini = subprocess.run(
            ["git", "http-backend"],  # noqa: S607
            input=corps,
            env=environnement,
            capture_output=True,
            check=False,
        )
        tete, _, contenu = fini.stdout.partition(b"\r\n\r\n")
        entetes: dict[str, str] = {}
        statut = 200
        for ligne in tete.decode().split("\r\n"):
            nom, _, valeur = ligne.partition(":")
            if nom.lower() == "status":
                statut = int(valeur.strip().split()[0])
            elif nom:
                entetes[nom] = valeur.strip()
        self._envoyer(statut, contenu, entetes)


def main() -> None:
    (DOSSIER / "scripts").mkdir(parents=True, exist_ok=True)
    pem, _ = certificats(DOSSIER, NOMS)
    contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexte.load_cert_chain(pem)
    serveur = http.server.ThreadingHTTPServer(("0.0.0.0", 443), Gestionnaire)  # noqa: S104
    serveur.socket = contexte.wrap_socket(serveur.socket, server_side=True)
    serveur.serve_forever()


if __name__ == "__main__":
    main()
