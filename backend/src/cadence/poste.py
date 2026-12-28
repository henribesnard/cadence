"""`make poste` ne démarre rien si Cadence tourne déjà dans un autre terminal (D5).

Le port de l'API et celui de l'interface suffisent à reconnaître un autre `make poste`, même d'une
version antérieure ; le worker a en plus son propre verrou (`pilotage.worker.worker_unique`).
`--api` : dit seulement si l'API répond, pour `infra/sauvegarde.sh`.
"""

import socket
import sys
from collections.abc import Mapping

PORTS = {"l'API": 8000, "l'interface": 5173}


def occupes(ports: Mapping[str, int]) -> list[str]:
    """Programmes de `ports` qui répondent déjà sur ce poste."""
    trouves: list[str] = []
    for nom, port in ports.items():
        for adresse in ("127.0.0.1", "::1"):  # Vite écoute sur `localhost`, l'un ou l'autre
            try:
                socket.create_connection((adresse, port), timeout=1).close()
            except OSError:
                continue
            trouves.append(f"{nom} (port {port})")
            break
    return trouves


def main() -> int:
    if sys.argv[1:] == ["--api"]:
        print(*occupes({"l'API": PORTS["l'API"]}))
        return 0
    trouves = occupes(PORTS)
    if not trouves:
        return 0
    print(
        f"Cadence tourne déjà dans un autre terminal : {' et '.join(trouves)} "
        f"{'répondent' if len(trouves) > 1 else 'répond'}. Arrêtez-le par Ctrl+C, puis relancez "
        "make poste. Rien n'a été démarré.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
