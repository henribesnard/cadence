"""Serveur en service, installé depuis la version publiée (`origin/main`), mis à jour vers ce code
puis ramené en arrière, par les seules commandes du porteur (session 40, ADR 0034).

cd backend && git fetch origin main && uv run pytest tests/serveur/test_mise_a_jour.py --no-cov -v
"""

import json
import re
from pathlib import Path

from serveur.banc import ADRESSE, LONG, PREPARER, RACINE, Site, empaqueter, sain
from serveur.machine import DEPOT, attendre, executer

pytestmark = LONG

WORKFLOW = "projet-essai"
API = "/temporal/api/v1/namespaces/default"
TEMPORAL = "docker exec cadence-temporal-1 temporal workflow"
CONNECTER = """
import asyncio, base64, json, time
import itsdangerous
from sqlalchemy import select
from cadence.api.contexte import ETAPE_CONNECTE
from cadence.config import charger_configuration
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.modeles import Projet, Utilisateur
async def main():
    reglages = charger_configuration()
    async with fabrique_de_sessions(creer_moteur(reglages))() as bd, bd.begin():
        compte = await bd.scalar(select(Utilisateur).where(Utilisateur.login == "porteur-essai"))
        if CREER:
            bd.add(Projet(organisation_id=compte.organisation_id, nom="Essai", depot="a/b"))
        donnees = {"uid": str(compte.id), "gen": compte.generation_session, "login": compte.login,
                   "etape": ETAPE_CONNECTE, "expire": int(time.time()) + 1500}
    signeur = itsdangerous.TimestampSigner(reglages.api_cle_session.get_secret_value())
    print(signeur.sign(base64.b64encode(json.dumps(donnees).encode())).decode())
asyncio.run(main())
"""


def _publier(site: Site, archive: Path, message: str) -> None:
    """Pose exactement ce code sur le faux GitHub du serveur."""
    site.serveur.deposer(archive, "/root/version.tgz")
    site.poser_code(message, "git rm -rqf . && tar -xzf /root/version.tgz")


def _session(site: Site, creer: bool = False) -> str:
    """Cookie d'un administrateur, second facteur passé (GitHub n'est pas joint par l'essai)."""
    return site.serveur.reussir(
        "docker exec -i cadence-api-1 python -", entree=CONNECTER.replace("CREER", str(creer))
    ).split()[-1]


def _demander(site: Site, chemin: str, cookie: str = "", *options: str) -> tuple[int, str]:
    """Code et corps, vus de l'extérieur ; rien n'est suivi ni corrigé."""
    recu = executer(
        *("curl", "-sk", "--noproxy", "*", "--path-as-is", "-w", "\n%{http_code}"),
        *("--resolve", f"cadence.example.org:443:{site.serveur.adresse()}"),
        *(("-b", f"cadence_session={cookie}") if cookie else ()),
        *options,
        f"{ADRESSE}{chemin}",
    )
    corps, _, code = recu.rpartition("\n")
    return int(code), corps


def _workflow_intact(site: Site) -> bool:
    lu = json.loads(site.serveur.reussir(f"{TEMPORAL} describe -w {WORKFLOW} -o json"))
    return str(lu["workflowExecutionInfo"]["status"]).endswith("RUNNING")


def test_mise_a_jour_en_service_puis_retour(site: Site, tmp_path: Path) -> None:
    serveur, reglages = site.serveur, site.poste.reglages
    publiee, nouvelle = tmp_path / "publiee.tgz", tmp_path / "nouvelle.tgz"
    executer(
        *("git", "-C", str(DEPOT), "archive", "--format=tar.gz", "-o", str(publiee)), "origin/main"
    )
    empaqueter(nouvelle)
    _publier(site, publiee, "version publiée")
    serveur.reussir(f"git -C {RACINE}/depot pull -q origin main")

    serveur.crochet("avant")
    assert "SERVEUR PRÊT." in serveur.reussir(PREPARER)
    serveur.crochet("apres")
    serveur.refuser(f"cadence installer {ADRESSE}")
    saisis = [n for n in reglages if n.startswith("CADENCE_GITHUB_")]
    serveur.reussir(
        f"sed -i /^CADENCE_GITHUB_/d {RACINE}/.env && cat >> {RACINE}/.env",
        entree="".join(f"{n}={reglages[n]}\n" for n in saisis),
    )
    assert "CADENCE EST INSTALLÉ" in serveur.reussir("cadence installer", delai=1500)
    attendre(lambda: sain(site), "tous les services en marche")
    serveur.reussir("cadence utilisateur ajouter porteur-essai")
    cookie = _session(site, creer=True)
    serveur.reussir(f"{TEMPORAL} start --type Attente -t personne -w {WORKFLOW}")
    avant = site.version()
    reglages_avant = serveur.reussir(f"grep -v ^CADENCE_VERSION= {RACINE}/.env")

    def projets() -> list[str]:
        code, corps = _demander(site, "/api/projets", cookie)
        assert code == 200, corps
        return [p["nom"] for p in json.loads(corps)]

    assert projets() == ["Essai"]

    # Une seule commande, sans rien à régler.
    _publier(site, nouvelle, "nouvelle version")
    assert "CADENCE EST À JOUR" in serveur.reussir("cadence mettre-a-jour", delai=1500)
    attendre(lambda: sain(site), "tous les services en marche, interface de Temporal comprise")
    assert "en marche   temporal-ui" in serveur.reussir("cadence etat")
    assert serveur.reussir(f"grep -v ^CADENCE_VERSION= {RACINE}/.env") == reglages_avant
    assert projets() == ["Essai"] and _workflow_intact(site)

    code, _ = _demander(site, "/temporal", "", "-H", "Sec-Fetch-Mode: navigate")
    assert code == 303
    assert _demander(site, f"{API}/workflows")[0] == 401
    code, corps = _demander(site, f"{API}/workflows", cookie)
    assert code == 200 and WORKFLOW in corps
    code, corps = _demander(site, "/temporal", cookie)
    assert code == 200 and "/temporal/_app/" in corps
    code, _ = _demander(
        *(site, f"{API}/workflows/{WORKFLOW}/terminate", cookie),
        *("-X", "POST", "-H", "Sec-Fetch-Site: same-origin", "--json", '{"reason":"essai"}'),
    )
    assert code == 405 and _workflow_intact(site)
    ports = serveur.reussir("docker ps --format '{{.Names}} {{.Ports}}'")
    assert [x for x in ports.splitlines() if "0.0.0.0:" in x and "cadence-caddy-1" not in x] == []

    # Temporal arrêté, sans simulacre : un message clair, en français.
    serveur.reussir("docker stop -t 5 cadence-temporal-1")
    page = ("-H", "Sec-Fetch-Mode: navigate")
    attendre(lambda: _demander(site, "/temporal", cookie, *page)[0] == 503, "panne dite")
    assert "Le suivi technique ne répond pas" in _demander(site, "/temporal", cookie, *page)[1]
    serveur.reussir("docker start cadence-temporal-1")
    attendre(lambda: _demander(site, "/temporal", cookie, *page)[0] == 200, "reprise seule")
    memoire = serveur.reussir("docker stats --no-stream --format '{{.Name}} {{.MemUsage}}'")
    print(memoire)  # relevé du rapport de session
    assert re.search(r"^cadence-temporal-ui-1 [\d.]+MiB / 128MiB$", memoire, re.M)
    attendre(lambda: sain(site), "tous les services en marche")

    # Retour à la version d'avant : rien de perdu, et plus d'interface.
    serveur.reussir("cadence revenir", entree="oui\n", delai=1500)
    attendre(lambda: sain(site), "version d'avant en marche")
    assert site.version() == avant
    assert projets() == ["Essai"] and _workflow_intact(site)
