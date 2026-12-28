"""Modèles annoncés par Claude Code, sans aucun message envoyé au modèle.

La demande de contrôle `initialize` est la première qu'envoie l'Agent SDK officiel ; la réponse
porte les modèles qu'il publie par `supportedModels()`. L'entrée est fermée aussitôt après : la
CLI s'arrête sans avoir reçu de tâche.
"""

import base64
import json
import subprocess
import sys

DEMANDE = {
    "type": "control_request",
    "request_id": "modeles",
    "request": {"subtype": "initialize"},
}
COMMANDE = [
    "claude",
    "-p",
    "--input-format",
    "stream-json",
    "--output-format",
    "stream-json",
    "--verbose",
]


def main() -> int:
    print("cadence:debut-agent", flush=True)
    try:
        cli = subprocess.run(  # noqa: S603 (commande fixe)
            COMMANDE, input=json.dumps(DEMANDE) + "\n", stdout=-1, text=True, timeout=60
        )
        code, sortie = cli.returncode, cli.stdout
    except (OSError, subprocess.TimeoutExpired):
        code, sortie = 124, ""
    modeles = None
    for ligne in sortie.splitlines():
        try:
            objet = json.loads(ligne)
        except ValueError:
            continue
        if isinstance(objet, dict) and objet.get("type") == "control_response":
            modeles = ((objet.get("response") or {}).get("response") or {}).get("models")
    print(f"cadence:fin-agent {code}")
    if modeles is not None:
        print("cadence:sortie", base64.b64encode(json.dumps(modeles).encode()).decode())
    return 0 if modeles is not None else 1


if __name__ == "__main__":
    sys.exit(main())
