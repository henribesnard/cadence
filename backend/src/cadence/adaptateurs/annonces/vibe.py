"""Modèles annoncés par Vibe, sans aucun message envoyé au modèle.

`vibe-acp`, installé avec Vibe, est le serveur du protocole ACP qu'utilisent les éditeurs. À
l'ouverture d'une session il donne la liste de choix « model », d'abord celle de sa configuration
puis celle du catalogue de l'abonnement, que Vibe range dans `model_catalog_cache.json`. Sans ce
fichier, la liste n'est que celle livrée avec la CLI : elle ne dit rien de l'abonnement.
"""

import base64
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

DELAI_S = 60
DELAI_MISE_A_JOUR_S = 3
"""Attente de la mise à jour des choix une fois le catalogue reçu ; elle peut ne pas venir."""


def options(objet: dict[str, Any]) -> Any:
    """Choix du réglage `model` dans une réponse ou une notification ACP."""
    donnees = objet.get("result") or (objet.get("params") or {}).get("update") or {}
    for reglage in donnees.get("configOptions") or []:
        if isinstance(reglage, dict) and reglage.get("id") == "model":
            return reglage.get("options")
    return None


def catalogue(cache: Path) -> list[dict[str, Any]]:
    """Modèles du catalogue rangé par Vibe, réduits à ce que Cadence en lit."""
    champs = ("id", "aliases", "max_context_length", "capabilities")
    try:
        entrees = json.loads(cache.read_text(encoding="utf-8")).values()
        return [{c: m.get(c) for c in champs} for e in entrees for m in e["payload"]["models"]]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def main() -> int:
    print("cadence:debut-agent", flush=True)
    foyer = Path(os.environ.get("VIBE_HOME") or Path.home() / ".vibe")
    cache = foyer / "model_catalog_cache.json"
    cache.unlink(missing_ok=True)
    dossier = os.getcwd()
    choix = None
    lignes: queue.Queue[str] = queue.Queue()
    try:
        cli = subprocess.Popen(["vibe-acp"], stdin=-1, stdout=-1, text=True)  # noqa: S607
    except OSError:
        print("cadence:fin-agent 127")
        return 1
    entree, flux = cli.stdin, cli.stdout
    assert entree is not None and flux is not None  # noqa: S101 (deux tubes demandés)

    def suivre() -> None:
        for ligne in flux:
            lignes.put(ligne)

    threading.Thread(target=suivre, daemon=True).start()
    ouverture = {"protocolVersion": 1, "clientCapabilities": {}}
    for rang, (methode, valeurs) in enumerate(
        (("initialize", ouverture), ("session/new", {"cwd": dossier, "mcpServers": []})), 1
    ):
        demande = {"jsonrpc": "2.0", "id": rang, "method": methode, "params": valeurs}
        entree.write(json.dumps(demande) + "\n")
        entree.flush()
    fin = time.monotonic() + DELAI_S
    recu = False
    while time.monotonic() < fin and (cli.poll() is None or not lignes.empty()):
        if choix and not recu and cache.exists():
            recu = True
            fin = min(fin, time.monotonic() + DELAI_MISE_A_JOUR_S)
        try:
            objet = json.loads(lignes.get(timeout=0.2))
        except (queue.Empty, ValueError):
            continue
        if isinstance(objet, dict):
            choix = options(objet) or choix
    cli.kill()
    cli.wait()
    print("cadence:fin-agent", 0 if recu else 1)
    if not (choix and recu):
        return 1
    sortie = json.dumps({"options": choix, "catalogue": catalogue(cache)})
    print("cadence:sortie", base64.b64encode(sortie.encode()).decode())
    return 0


if __name__ == "__main__":
    sys.exit(main())
