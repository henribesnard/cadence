"""Ce qu'une passe atteint depuis le serveur : lu sur l'entrée standard par le worker de production.

    docker exec -i cadence-worker-1 python - <adresses interdites…> < sonde_passe.py

Lance une vraie passe par le runner et la configuration du worker (Docker sans droit, proxy de
sortie), puis écrit un objet JSON : « joint » liste ce qui n'aurait pas dû répondre.
"""

import asyncio
import json
import sys
import uuid

from cadence.bac_a_sable.configuration import ConfigurationBacASable
from cadence.bac_a_sable.runner import Limites, OrdreExecution, Runner

DANS_LA_PASSE = r"""
import json, os, pathlib, socket, ssl, sys, urllib.error, urllib.request

def ouvre(adresse):
    hote, _, port = adresse.rpartition(":")
    try:
        socket.create_connection((hote, int(port)), timeout=2).close()
        return True
    except OSError:
        return False

def demande(url):
    try:
        return urllib.request.urlopen(url, timeout=15).status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:
        return type(e).__name__ + ":" + str(getattr(e, "reason", e))[:80]

def memoire():
    # Limite posée par Docker, si le noyau l'applique (cgroup v2).
    try:
        return pathlib.Path("/sys/fs/cgroup/memory.max").read_text().strip()
    except OSError:
        return None

interdits = sys.argv[1:]
print(json.dumps({
    "uid": os.getuid(),
    "joint": [a for a in interdits if ouvre(a)],
    "vus": [c for c in ("/var/run/docker.sock", "/run/docker.sock", "/var/lib/cadence",
                        "/opt/cadence", "/etc/cadence/passes") if os.path.exists(c)],
    "variables": sorted(n for n in os.environ if n.startswith(("CADENCE", "POSTGRES", "LITELLM"))),
    "inference": demande("https://passerelle.cadence.internal/v1/model/info"),
    "administration": demande("https://passerelle.cadence.internal/key/list"),
    "autorise": demande("https://github.com/robots.txt"),
    "refuse": demande("https://example.org/"),
    "memoire": memoire(),
}))
"""


async def sonder(interdits: list[str]) -> str:
    runner = Runner(ConfigurationBacASable())
    ordre = OrdreExecution(
        uuid.uuid4(),
        "cadence-passe-python:test",
        ("python3", "-c", DANS_LA_PASSE, *interdits),
        domaines=("passerelle.cadence.internal", "github.com"),
        limites=Limites(memoire_mo=512, disque_mo=64),
    )
    resultat = await runner.executer(ordre)
    refusees = sorted({r.hote for r in resultat.requetes_refusees})
    assert resultat.code_sortie == 0, resultat.journaux
    return json.dumps({**json.loads(resultat.journaux), "refusees": refusees})


if __name__ == "__main__":
    print(asyncio.run(sonder(sys.argv[1:])))
