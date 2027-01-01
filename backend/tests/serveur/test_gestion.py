"""Un serveur en service, géré depuis le navigateur seul (session 41, ADR 0035).

cd backend && uv run pytest tests/serveur/test_gestion.py --no-cov -v

Aucune action du porteur ne passe par SSH ; ce que l'essai lance sur la machine sert à attaquer, à
casser ou à vérifier. Les essais se suivent.
"""

import json
import re
import time
from collections.abc import Iterator

import pytest

from serveur.banc import LONG, RACINE, Site, sain
from serveur.machine import attendre
from serveur.navigateur import Navigateur, demander, installer, session

pytestmark = LONG

PUBLIC, PRIVE = f"{RACINE}/gestion/public", f"{RACINE}/gestion/prive"
ATTAQUE = """
import os, socket, sys, time
sys.path.insert(0, "/app/backend/src")
from cadence.config import charger_configuration
from cadence.gestion_serveur import Demande, cle_des_demandes, ecrire_demande
CLE = cle_des_demandes(charger_configuration().api_cle_session.get_secret_value())
def signer(action, age=0, cle=CLE, identifiant=None):
    return ecrire_demande(
        Demande(action, identifiant or os.urandom(16).hex(), int(time.time()) - age, "pirate"), cle)
def envoyer(octets):
    s = socket.socket(socket.AF_UNIX); s.settimeout(90)
    s.connect("/run/cadence-gestion/demande.sock")
    try:
        s.sendall(octets); s.shutdown(socket.SHUT_WR)
    except OSError:
        pass
    recu = b""
    try:
        while (m := s.recv(65536)): recu += m
    except OSError:
        pass
    return recu.decode().replace("\\n", " ").strip()
"""


@pytest.fixture(scope="module")
def porteur(site: Site) -> Iterator[Navigateur]:
    yield Navigateur(site)


def _attaquer(site: Site, suite: str, conteneur: str = "api") -> list[str]:
    """Le pirate tient ce conteneur, avec tout ce qu'il contient."""
    dit = site.serveur.reussir(f"docker exec -i cadence-{conteneur}-1 python -", ATTAQUE + suite)
    return dit.splitlines()


def _faites(site: Site) -> str:
    """Actions que le serveur a lancées, quel qu'en soit le résultat."""
    return site.serveur.reussir(f"cat {PUBLIC}/historique {PUBLIC}/action 2>/dev/null || true")


def test_l_ecran_dit_l_etat_du_serveur(site: Site, porteur: Navigateur) -> None:
    installer(site)
    porteur.ouvrir(projet="Essai")
    # Aucune action encore : la commande le dit, au lieu de s'arrêter sans un mot.
    assert "aucune action à suivre" in site.serveur.refuser("cadence suivre")
    site.serveur.reussir("cadence surveiller")
    lu = porteur.lire()
    assert lu is not None and lu["gere"]
    assert lu["version"] == lu["disponible"] == site.version()[:12]
    assert {s["nom"] for s in lu["services"]} >= {"api", "worker", "postgres", "pare-feu"}
    assert all(s["en_marche"] for s in lu["services"])
    assert 0 < lu["disque_libre"] < lu["disque_total"]
    assert lu["sauvegarde"]["reglee"] is False and lu["operation_coupee"] is None
    # Aucun droit ni port nouveau : un dossier en lecture, dans l'API seule.
    montages = site.serveur.reussir(
        "docker inspect $(docker ps -q --filter name=cadence-) --format "
        "'{{.Name}} {{range .Mounts}}{{.Source}}={{.RW}} {{end}}{{.HostConfig.Privileged}}'"
    )
    avec = [x for x in montages.splitlines() if "/gestion" in x]
    assert len(avec) == 1 and avec[0].startswith("/cadence-api-1 ")
    assert f"{PUBLIC}=false" in avec[0] and "docker.sock=" not in avec[0]
    assert "true" not in {x.split()[-1] for x in montages.splitlines()}


def test_sans_droit_ou_sans_code_rien_ne_part(site: Site, porteur: Navigateur) -> None:
    avant = _faites(site)
    for cookie, attendu in (
        ("", 401),
        (session(site, "relecteur-essai", "RELECTEUR"), 403),
        (session(site, duree=-5), 401),
    ):
        pirate = Navigateur(site, cookie)
        assert pirate.envoyer("sauvegarder")[0] == attendu
        assert pirate.envoyer("mettre-a-jour", "000000")[0] == attendu
        assert demander(site, "/api/serveur", cookie)[0] == attendu
        assert demander(site, "/api/serveur/journaux/api", cookie)[0] == attendu
    for action in ("mettre-a-jour", "revenir", "reprendre", "annuler"):
        assert porteur.envoyer(action)[0] in (403, 409), action
    assert porteur.envoyer("mettre-a-jour", "000000")[0] == 403
    # Un autre site ne peut rien demander à la place du porteur.
    for origine in (
        ("-H", "Referer: https://ailleurs.example.net/piege"),
        ("-H", "Origin: https://ailleurs.example.net"),
    ):
        assert porteur.envoyer("sauvegarder", None, *origine)[0] == 403
    for hors_liste in ("journaux-api", "restaurer", "sauvegarder; id", "regler", "_executer"):
        assert porteur.envoyer(hors_liste)[0] == 422
    assert demander(site, "/api/serveur/journaux/..%2f..%2fetc", porteur.cookie)[0] in (404, 422)
    assert _faites(site) == avant


def test_un_pirate_dans_l_api_n_obtient_rien_de_plus(site: Site, porteur: Navigateur) -> None:
    serveur, avant = site.serveur, _faites(site)
    lignes = _attaquer(
        site,
        """
ancienne = signer("essayer-courriel", age=3600)
for cas in (b"", b"\\n", b"mettre-a-jour\\n", os.urandom(900), b"A" * 5_000_000,
            signer("restaurer"), signer("journaux-../../etc"), signer("_executer"),
            signer("sauvegarder", cle=b"x" * 32), ancienne, signer("sauvegarder") + b"id\\n",
            signer("sauvegarder").replace(b"sauvegarder", b"mettre-a-jour"),
            signer("sauvegarder").replace(b" pirate ", b" $(id>/p) ")):
    print(envoyer(cas))
""",
    )
    assert len(lignes) == 13
    assert all(x == "" or x.startswith("NON ") for x in lignes), lignes
    assert sum(x.startswith("NON ") for x in lignes) >= 11, lignes
    assert _faites(site) == avant
    journal = serveur.reussir("journalctl -u 'cadence-gestion@*' -o cat")
    assert journal.count("demande refusée") >= 11 and "pirate" not in journal
    assert int(serveur.reussir(f"wc -l < {PRIVE}/refusees")) >= 9

    # Le dossier est en lecture seule : ni lien symbolique, ni fichier, ni socket remplacé.
    dit = _attaquer(
        site,
        """
for essai in (lambda: os.symlink("/etc/shadow", "/run/cadence-gestion/etat2"),
              lambda: open("/run/cadence-gestion/etat", "w"),
              lambda: os.unlink("/run/cadence-gestion/demande.sock")):
    try: essai(); print("PASSÉ")
    except OSError as e: print(type(e).__name__)
""",
    )
    assert "PASSÉ" not in dit and len(dit) == 3
    # Un autre conteneur n'a ni le socket, ni la clé.
    for autre in ("worker", "passerelle-llm"):
        serveur.refuser(f"docker exec cadence-{autre}-1 ls /run/cadence-gestion")
    assert "ABSENT" in serveur.reussir(
        "docker exec cadence-worker-1 python -c 'import os; "
        'print("ABSENT" if "CADENCE_API_CLE_SESSION" not in os.environ else "LA")\''
    )


def test_rejeu_et_rafale(site: Site, porteur: Navigateur) -> None:
    """Une demande valable ne sert qu'une fois ; une rafale ne bloque pas le serveur."""
    time.sleep(31)
    premiere, rejouee = _attaquer(
        site, "d = signer('journaux-web'); print(envoyer(d)[:3]); print(envoyer(d))"
    )
    assert premiere == "OUI" and rejouee == "NON demande déjà reçue"
    # Le rythme est tenu par le serveur : au bout de douze actions, plus aucune pendant une heure.
    site.serveur.reussir(
        f"for i in $(seq 10 21); do printf '%s\\tsauvegarder\\t%032d\\n' $(date +%s) $i; done "
        f">> {PRIVE}/acceptees"
    )
    avant = _faites(site)
    [trop] = _attaquer(site, "print(envoyer(signer('sauvegarder')))")
    assert "trop de demandes" in trop and _faites(site) == avant
    statut, corps = porteur.envoyer("sauvegarder")
    assert statut == 409 and "trop de demandes" in corps.lower()
    site.serveur.reussir(f"rm {PRIVE}/acceptees")

    _attaquer(
        site,
        """
import threading
def jeter():
    s = socket.socket(socket.AF_UNIX); s.settimeout(20)
    try: s.connect("/run/cadence-gestion/demande.sock"); s.sendall(b"x\\n"); s.close()
    except OSError: pass
fils = [threading.Thread(target=jeter) for _ in range(300)]
[f.start() for f in fils]; [f.join() for f in fils]
""",
    )
    assert site.serveur.reussir("systemctl is-active cadence-gestion.socket").strip() == "active"
    attendre(
        lambda: demander(site, "/api/serveur/journaux/web", porteur.cookie)[0] == 200,
        "le serveur écoute de nouveau après la rafale",
        300,
    )
    assert _faites(site) == avant


def test_journaux_lisibles_et_sans_secret(site: Site, porteur: Navigateur) -> None:
    serveur = site.serveur
    vrais = dict(
        x.split("=", 1)
        for x in serveur.reussir(
            f"grep -E '^CADENCE_(API_CLE_SESSION|COFFRE_CLE|DATABASE_URL|PASSERELLE_CLE_MAITRE|"
            f"GITHUB_OAUTH_CLIENT_SECRET)=.' {RACINE}/.env"
        ).splitlines()
    )
    assert len(vrais) >= 3
    faux = {
        "github": "ghp_" + "a1B2" * 9,
        "anthropic": "sk-ant-api03-" + "x9Y8" * 12,
        "jwt": "eyJhbGciOiJIUzI1NiJ9." + "a8Kd" * 9 + "." + "b7Lq" * 9,
        "url": "motdepasse-" + "q" * 9,
        "porteur": "jetonopaque" + "z3" * 12,
    }
    texte = [f"valeur {nom} {v}" for nom, v in vrais.items()]
    texte += [
        f"jeton {faux['github']}",
        f"cle={faux['anthropic']}",
        f"Authorization: Bearer {faux['porteur']}",
        f"jwt {faux['jwt']}",
        f"postgresql://cadence:{faux['url']}@postgres/cadence",
        "LIGNE-ORDINAIRE visible",
    ]
    serveur.reussir(
        "docker exec -i cadence-api-1 sh -c 'cat > /proc/1/fd/1'", entree="\n".join(texte) + "\n"
    )
    statut, corps = demander(site, "/api/serveur/journaux/api", porteur.cookie)
    assert statut == 200, corps
    lu = json.loads(corps)["texte"]
    assert "LIGNE-ORDINAIRE visible" in lu
    assert [n for n, v in {**vrais, **faux}.items() if v in corps or v in lu] == []
    # Bornés, quelle que soit la quantité écrite.
    serveur.reussir(
        "docker exec -i cadence-api-1 sh -c "
        "'head -c 20000000 /dev/zero | tr \"\\\\0\" z | fold -w 9000 > /proc/1/fd/1'"
    )
    statut, corps = demander(site, "/api/serveur/journaux/api", porteur.cookie)
    assert statut == 200 and len(corps) < 250_000
    for service in ("worker", "postgres", "temporal", "caddy"):
        assert demander(site, f"/api/serveur/journaux/{service}", porteur.cookie)[0] == 200


def test_mise_a_jour_depuis_le_navigateur(site: Site, porteur: Navigateur) -> None:
    avant = site.version()
    site.poser_code("version suivante")
    site.serveur.reussir(f"rm -f {PRIVE}/disponible; cadence surveiller")
    lu = porteur.lire()
    assert lu is not None and lu["disponible"] != lu["version"] == avant[:12]

    identifiant = porteur.agir("mettre-a-jour", avec_code=True)
    # Une seule action à la fois, d'où qu'elle vienne, et la raison est dite.
    statut, corps = porteur.envoyer("sauvegarder")
    assert statut == 409 and "en cours" in corps
    assert "est en cours" in site.serveur.refuser("cadence mettre-a-jour")
    fin = porteur.attendre_fin(identifiant)
    assert fin["resultat"] == "reussie" and fin["demandeur"] == "porteur-essai", fin
    assert site.version() != avant and site.version()[:12] in fin["message"]
    assert porteur.muet and any("Construction" in e for e in porteur.vues), porteur.vues
    lu = porteur.lire()
    assert lu is not None and lu["precedente"] == avant[:12] and lu["operation_coupee"] is None
    assert json.loads(demander(site, "/api/projets", porteur.cookie)[1])[0]["nom"] == "Essai"
    attendre(lambda: sain(site), "tous les services en marche")


def test_mise_a_jour_ratee_navigateur_ferme(site: Site, porteur: Navigateur) -> None:
    """Personne ne regarde : le serveur revient seul, et le dit à la prochaine visite."""
    avant = site.version()
    panne = 's/^def main() -> int:$/def main() -> int:\\n    raise SystemExit("panne")/'
    site.poser_code("en panne", f"sed -i '{panne}' backend/src/cadence/pilotage/worker.py")
    identifiant = porteur.agir("mettre-a-jour", avec_code=True)
    attendre(
        lambda: identifiant in site.serveur.reussir(f"cat {PUBLIC}/historique"), "fin, seul", 900
    )
    fin = porteur.attendre_fin(identifiant, 60)
    assert fin["resultat"] == "echouee" and "version d'avant" in fin["message"], fin
    assert site.version() == avant
    attendre(lambda: sain(site), "version d'avant en marche")
    lu = porteur.lire()
    assert lu is not None and lu["operation_coupee"] is None
    site.poser_code("réparée", f"git checkout {avant} -- backend")


def test_retour_depuis_le_navigateur(site: Site, porteur: Navigateur) -> None:
    lu = porteur.lire()
    assert lu is not None and lu["precedente_le"]
    avant = site.version()
    porteur.ouvrir(projet="Créé depuis")
    fin = porteur.attendre_fin(porteur.agir("revenir", avec_code=True))
    assert fin["resultat"] == "reussie", fin
    assert site.version() != avant and site.version()[:12] == lu["precedente"]
    projets = json.loads(demander(site, "/api/projets", porteur.cookie)[1])
    assert [p["nom"] for p in projets] == ["Essai"]
    assert porteur.envoyer("revenir", porteur.code())[0] == 409


def test_refus_avant_de_commencer(site: Site, porteur: Navigateur) -> None:
    """GitHub injoignable, disque presque plein : refusé avec la raison, et rien n'a changé."""
    serveur, avant = site.serveur, site.version()
    for casser, reparer, raison in (
        ("mv /srv/origine.git /srv/ailleurs", "mv /srv/ailleurs /srv/origine.git", "GitHub"),
        (
            f"fallocate -l $(($(df --output=avail -B1 {RACINE} | tail -1) - 2000000000)) "
            f"{RACINE}/plein",
            f"rm -f {RACINE}/plein",
            "Go sur le disque",
        ),
    ):
        serveur.reussir(casser)
        try:
            fin = porteur.attendre_fin(porteur.agir("mettre-a-jour", avec_code=True))
        finally:
            serveur.reussir(reparer)
        assert fin["resultat"] == "echouee" and raison in fin["message"], fin
        assert "Rien n'a changé" in fin["message"] and site.version() == avant
    assert sain(site)


def test_sauvegarde_restauration_et_courriel(site: Site, porteur: Navigateur) -> None:
    """Sans réglage extérieur : chaque action dit ce qui manque, au lieu de réussir à moitié."""
    fin = porteur.attendre_fin(porteur.agir("sauvegarder"))
    assert fin["resultat"] == "reussie" and "seulement sur ce serveur" in fin["message"]
    fin = porteur.attendre_fin(porteur.agir("essayer-restauration"))
    assert fin["resultat"] == "echouee" and "pas encore réglée" in fin["message"]
    fin = porteur.attendre_fin(porteur.agir("essayer-courriel"))
    assert fin["resultat"] == "echouee", fin
    attendre(lambda: sain(site), "Cadence relancé")


def test_tout_est_consigne(site: Site, porteur: Navigateur) -> None:
    lu = porteur.lire()
    assert lu is not None
    faites = [a["action"] for a in lu["historique"]]
    # Gardé par le serveur : un retour en arrière de la base n'efface rien.
    assert faites.count("mettre-a-jour") == 4 and "revenir" in faites and "sauvegarder" in faites
    assert all(a["fin"] and a["message"] for a in lu["historique"])
    dit = site.serveur.reussir("journalctl -u 'cadence-gestion@*' -o cat")
    assert re.search(r"demande acceptée : mettre-a-jour, par porteur-essai", dit)
    arguments = site.serveur.reussir("cat /root/arguments.log")
    cle = site.serveur.reussir(f"cat {PRIVE}/cle").strip()
    assert len(cle) == 64 and cle not in arguments
