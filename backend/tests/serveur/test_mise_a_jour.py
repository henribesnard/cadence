"""Serveur en service, installé depuis la version publiée (`origin/main`), mis à jour vers ce code
puis ramené en arrière, par les seules commandes du porteur (session 40, ADR 0034).

cd backend && git fetch origin main && uv run pytest tests/serveur/test_mise_a_jour.py --no-cov -v
"""

import json
import re
from pathlib import Path

from serveur.banc import ADRESSE, LONG, PREPARER, RACINE, Site, empaqueter, sain
from serveur.machine import DEPOT, attendre, executer
from serveur.navigateur import connexion_ssh, demander, session

pytestmark = LONG

WORKFLOW = "projet-essai"
API = "/temporal/api/v1/namespaces/default"
TEMPORAL = "docker exec cadence-temporal-1 temporal workflow"


def _publier(site: Site, archive: Path, message: str) -> None:
    """Pose exactement ce code sur le faux GitHub du serveur."""
    site.serveur.deposer(archive, "/root/version.tgz")
    site.poser_code(message, "git rm -rqf . && tar -xzf /root/version.tgz")


def _reglages(texte: str) -> dict[str, str]:
    lignes = [x.split("=", 1) for x in texte.splitlines() if "=" in x and not x.startswith("#")]
    return {nom: valeur for nom, valeur in lignes}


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
    cookie = session(site, projet="Essai")
    serveur.reussir(f"{TEMPORAL} start --type Attente -t personne -w {WORKFLOW}")
    avant = site.version()
    reglages_avant = serveur.reussir(f"grep -v ^CADENCE_VERSION= {RACINE}/.env")

    def projets() -> list[str]:
        code, corps = demander(site, "/api/projets", cookie)
        assert code == 200, corps
        return [p["nom"] for p in json.loads(corps)]

    assert projets() == ["Essai"]

    # Une seule commande, sans rien à régler.
    _publier(site, nouvelle, "nouvelle version")
    assert "CADENCE EST À JOUR" in serveur.reussir("cadence mettre-a-jour", delai=1500)
    attendre(lambda: sain(site), "tous les services en marche, interface de Temporal comprise")
    assert "en marche   temporal-ui" in serveur.reussir("cadence etat")
    intacts = serveur.reussir(f"grep -v ^CADENCE_VERSION= {RACINE}/.env") == reglages_avant
    assert intacts, "le fichier des réglages a changé"  # sans l'imprimer : il porte des clés
    assert projets() == ["Essai"] and _workflow_intact(site)

    code, _ = demander(site, "/temporal", "", "-H", "Sec-Fetch-Mode: navigate")
    assert code == 303
    assert demander(site, f"{API}/workflows")[0] == 401
    code, corps = demander(site, f"{API}/workflows", cookie)
    assert code == 200 and WORKFLOW in corps
    code, corps = demander(site, "/temporal", cookie)
    assert code == 200 and "/temporal/_app/" in corps
    code, _ = demander(
        *(site, f"{API}/workflows/{WORKFLOW}/terminate", cookie),
        *("-X", "POST", "-H", "Sec-Fetch-Site: same-origin", "--json", '{"reason":"essai"}'),
    )
    assert code == 405 and _workflow_intact(site)
    ports = serveur.reussir("docker ps --format '{{.Names}} {{.Ports}}'")
    assert [x for x in ports.splitlines() if "0.0.0.0:" in x and "cadence-caddy-1" not in x] == []

    # Temporal arrêté, sans simulacre : un message clair, en français.
    serveur.reussir("docker stop -t 5 cadence-temporal-1")
    page = ("-H", "Sec-Fetch-Mode: navigate")
    attendre(lambda: demander(site, "/temporal", cookie, *page)[0] == 503, "panne dite")
    assert "Le suivi technique ne répond pas" in demander(site, "/temporal", cookie, *page)[1]
    serveur.reussir("docker start cadence-temporal-1")
    attendre(lambda: demander(site, "/temporal", cookie, *page)[0] == 200, "reprise seule")
    memoire = serveur.reussir("docker stats --no-stream --format '{{.Name}} {{.MemUsage}}'")
    print(memoire)  # relevé du rapport de session
    assert re.search(r"^cadence-temporal-ui-1 [\d.]+MiB / 128MiB$", memoire, re.M)
    attendre(lambda: sain(site), "tous les services en marche")

    # Retour à la version d'avant : rien de perdu, et plus d'interface.
    serveur.reussir("cadence revenir", entree="oui\n", delai=1500)
    attendre(lambda: sain(site), "version d'avant en marche")
    assert site.version() == avant
    assert projets() == ["Essai"] and _workflow_intact(site)

    # De nouveau la première mise à jour, lancée par l'ancienne commande : cette fois la connexion
    # tombe pendant la construction. L'action finit seule, et le projet est toujours là.
    connexion = connexion_ssh(site, "mettre-a-jour")
    serveur.reussir(
        f"for _ in $(seq 6000); do grep -qs '^resultat=en-cours' {RACINE}/gestion/public/action && "
        f"grep -qs '^etape=Construction' {RACINE}/gestion/public/action && exit 0; sleep 0.05; "
        "done; exit 1"
    )
    connexion.kill()
    connexion.wait(30)
    attendre(
        lambda: serveur.lancer("cadence suivre").code == 0 and site.version() != avant,
        "la mise à jour finit seule",
        900,
    )
    attendre(lambda: sain(site), "nouvelle version en marche")
    # Le retour a remis les réglages sans leurs commentaires : chaque valeur est la même.
    lus, avant_tout = (
        _reglages(serveur.reussir(f"cat {RACINE}/.env")),
        _reglages(reglages_avant),
    )
    changes = sorted(n for n in lus.keys() | avant_tout.keys() if lus.get(n) != avant_tout.get(n))
    assert changes == ["CADENCE_VERSION"]
    assert projets() == ["Essai"] and _workflow_intact(site)
    assert json.loads(demander(site, "/api/serveur", cookie)[1])["action"]["resultat"] == "reussie"
