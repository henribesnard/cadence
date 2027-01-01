"""Un serveur en service dont les actions sont coupées à chaque étape longue (session 41, ADR 0035).

cd backend && uv run pytest tests/serveur/test_coupures.py --no-cov -v

Trois façons de couper, toutes réelles : la connexion SSH du porteur, le programme lui-même
(`kill -9`), la machine. À chaque fois, Cadence finit en marche, dans une version entière, et ce qui
est affiché est vrai. Les essais se suivent.
"""

import subprocess
from collections.abc import Iterator

import pytest

from serveur.banc import LONG, RACINE, Site, sain
from serveur.machine import attendre, executer
from serveur.navigateur import Navigateur, demander, installer

pytestmark = LONG

PUBLIC, PRIVE = f"{RACINE}/gestion/public", f"{RACINE}/gestion/prive"
ETAPES = (
    "Construction de la version",
    "Images des agents",
    "Copie des données",
    "Mise à jour des données",
    "Démarrage",
    "Dernier contrôle",
)
CADENCE_TOURNE = ETAPES[:2]
"""Étapes pendant lesquelles rien n'est encore arrêté."""


@pytest.fixture(scope="module")
def porteur(site: Site) -> Iterator[Navigateur]:
    yield Navigateur(site)


@pytest.fixture(autouse=True)
def _journal_si_echec(site: Site, request: pytest.FixtureRequest) -> Iterator[None]:
    yield
    print(site.serveur.lancer(f"tail -n 5 {PUBLIC}/historique; cat {PRIVE}/operation").texte)


def _guetter(site: Site, etape: str) -> None:
    """Rend la main à l'instant où l'action en cours en est là."""
    site.serveur.reussir(
        f"for _ in $(seq 6000); do grep -qs '^resultat=en-cours' {PUBLIC}/action && "
        f"grep -qs '^etape={etape}' {PUBLIC}/action && exit 0; sleep 0.05; done; "
        f"cat {PUBLIC}/action; exit 1"
    )


def _derniere(site: Site) -> dict[str, str]:
    noms = ("id", "action", "demandeur", "debut", "fin", "resultat", "message")
    ligne = site.serveur.reussir(f"tail -n 1 {PUBLIC}/historique").rstrip("\n").split("\t")
    return dict(zip(noms, ligne, strict=True))


def _ssh(site: Site, commande: str) -> subprocess.Popen[str]:
    """La connexion du porteur, avec son terminal."""
    return subprocess.Popen(
        [
            *("ssh", "-tt", "-i", str(site.cle_ssh), "-o", "StrictHostKeyChecking=no"),
            *("-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR"),
            *(f"cadence@{site.serveur.adresse()}", commande),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def _lancer_sans_attendre(site: Site, commande: str) -> None:
    site.serveur.reussir(f"nohup cadence {commande} > /root/lancee.log 2>&1 < /dev/null &")


def _tuer(site: Site) -> None:
    site.serveur.reussir("systemctl kill --signal=KILL cadence-action.service")


def _au_repos(site: Site) -> bool:
    """Plus rien en cours, aucune opération coupée, tous les services en marche."""
    etat = site.serveur.lancer("cadence etat").texte
    return (
        sain(site)
        and "COUPÉ" not in etat
        and "EN COURS" not in etat
        and site.serveur.lancer("systemctl is-active cadence-action.service").code != 0
    )


def _coherente(site: Site) -> bool:
    """Code, réglage et conteneurs sont de la même version."""
    version = site.version()[:12]
    images = site.serveur.reussir(
        "docker inspect --format '{{.Config.Image}}' cadence-api-1 cadence-worker-1 cadence-web-1"
    ).split()
    return {i.rsplit(":", 1)[1] for i in images} == {version} and version in site.serveur.reussir(
        "cadence etat"
    )


def test_installation(site: Site, porteur: Navigateur) -> None:
    installer(site, "CLAUDE_CODE")
    porteur.ouvrir(projet="Essai")


@pytest.mark.parametrize("etape", ETAPES)
def test_connexion_ssh_coupee(site: Site, porteur: Navigateur, etape: str) -> None:
    """La mise à jour continue seule, et se suit de nouveau."""
    avant = site.version()
    site.poser_code(f"ssh, {etape}")
    connexion = _ssh(site, "sudo cadence mettre-a-jour")
    _guetter(site, etape)
    connexion.kill()
    connexion.wait(30)
    attendre(
        lambda: site.serveur.lancer("pgrep -f 'sudo cadence mettre-a-jour'").code != 0,
        "la session SSH a vraiment disparu",
    )
    assert "CADENCE EST À JOUR" in site.serveur.reussir("cadence suivre")
    assert _derniere(site)["resultat"] == "reussie"
    assert _derniere(site)["demandeur"] == "cadence (SSH)"
    assert site.version() != avant and _coherente(site)
    attendre(lambda: _au_repos(site), "Cadence en marche, rien en suspens")


@pytest.mark.parametrize("etape", ETAPES)
def test_mise_a_jour_tuee(site: Site, porteur: Navigateur, etape: str) -> None:
    avant = site.version()
    site.poser_code(f"tuée, {etape}")
    _lancer_sans_attendre(site, "mettre-a-jour")
    _guetter(site, etape)
    _tuer(site)
    if etape in CADENCE_TOURNE:
        attendre(lambda: _derniere(site)["resultat"] == "interrompue", "coupure dite", 30)
        etat = site.serveur.reussir("cadence etat")
        assert "MISE À JOUR COUPÉE" in etat and "cadence reprendre" in etat
        attendre(lambda: (porteur.lire() or {})["operation_coupee"] == "mise-a-jour", "à l'écran")
        lu = porteur.lire()
        assert lu is not None and lu["action"]["resultat"] == "interrompue"
        assert sain(site)
        # Rien d'autre ne part par-dessus.
        assert "a été coupée" in site.serveur.refuser("cadence sauvegarder")
        if etape == ETAPES[0]:
            fin = porteur.attendre_fin(porteur.agir("reprendre", avec_code=True))
            assert fin["resultat"] == "reussie" and site.version() != avant
        else:
            assert "MISE À JOUR ANNULÉE" in site.serveur.reussir("cadence annuler")
            assert site.version() == avant
    else:
        # Cadence était arrêté : l'écran aussi. Le serveur se remet seul dans la version d'avant.
        attendre(lambda: _derniere(site)["action"] == "annuler", "réparation seule", 400)
        assert _derniere(site)["demandeur"] == "automatique"
        assert _derniere(site)["resultat"] == "reussie" and site.version() == avant
    attendre(lambda: _au_repos(site), "Cadence en marche, rien en suspens", 300)
    assert _coherente(site)
    assert demander(site, "/api/projets", porteur.cookie)[1].count('"nom":"Essai"') == 1


@pytest.mark.parametrize(
    ("brutal", "etape"), [(False, ETAPES[0]), (True, ETAPES[3]), (False, ETAPES[4])]
)
def test_serveur_redemarre_pendant_l_action(
    site: Site, porteur: Navigateur, brutal: bool, etape: str
) -> None:
    avant = site.version()
    site.poser_code(f"redémarrage, {etape}")
    identifiant = porteur.agir("mettre-a-jour", avec_code=True)
    _guetter(site, etape)
    if brutal:
        executer("docker", "kill", site.serveur.nom)
        executer("docker", "start", site.serveur.nom)
    else:
        executer("docker", "restart", "--time", "60", site.serveur.nom)
    site.serveur.attendre_systeme()
    fin = porteur.attendre_fin(identifiant, 400)
    assert fin["resultat"] == "interrompue" and "Coupée" in fin["message"], fin
    if etape in CADENCE_TOURNE:
        attendre(lambda: sain(site), "Cadence repart", 300)
        lu = porteur.lire()
        assert lu is not None and lu["operation_coupee"] == "mise-a-jour"
        fin = porteur.attendre_fin(porteur.agir("annuler", avec_code=True))
        assert fin["resultat"] == "reussie", fin
    attendre(lambda: _au_repos(site), "Cadence en marche, rien en suspens", 600)
    assert site.version() == avant and _coherente(site)


def test_sauvegarde_et_retour_tues(site: Site, porteur: Navigateur) -> None:
    _lancer_sans_attendre(site, "sauvegarder")
    _guetter(site, "Copie des données")
    _tuer(site)
    attendre(lambda: _derniere(site)["action"] == "reprendre", "Cadence relancé seul", 300)
    attendre(lambda: _au_repos(site), "Cadence en marche, rien en suspens", 300)

    avant = site.version()
    site.poser_code("à oublier")
    site.serveur.reussir("cadence mettre-a-jour")
    site.serveur.reussir("echo oui | nohup cadence revenir > /root/lancee.log 2>&1 &")
    _guetter(site, "Restauration")
    _tuer(site)
    attendre(lambda: _derniere(site)["action"] == "reprendre", "retour fini seul", 400)
    assert _derniere(site)["resultat"] == "reussie"
    attendre(lambda: _au_repos(site), "Cadence en marche, rien en suspens", 300)
    assert site.version() == avant and _coherente(site)
    assert demander(site, "/api/projets", porteur.cookie)[1].count('"nom":"Essai"') == 1
