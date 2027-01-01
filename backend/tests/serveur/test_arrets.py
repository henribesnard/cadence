"""Un serveur en service dont les actions sont arrêtées net à chaque étape longue (session 41).

cd backend && uv run pytest tests/serveur/test_arrets.py --no-cov -v

Deux façons, toutes réelles : le programme lui-même (`kill -9`) et la machine. À chaque fois,
Cadence finit en marche, dans une version entière, et ce qui est affiché est vrai. Les essais se
suivent.
"""

from collections.abc import Iterator

import pytest

from serveur.banc import LONG, Site, sain
from serveur.coupures import (
    ETAPES,
    PRIVE,
    PUBLIC,
    au_repos,
    coherente,
    derniere,
    guetter,
    lancer_sans_attendre,
    tuer,
)
from serveur.machine import attendre, executer
from serveur.navigateur import Navigateur, demander, installer

pytestmark = LONG

CADENCE_TOURNE = ETAPES[:2]
"""Étapes pendant lesquelles rien n'est encore arrêté."""


@pytest.fixture(scope="module")
def porteur(site: Site) -> Iterator[Navigateur]:
    yield Navigateur(site)


@pytest.fixture(autouse=True)
def _journal_si_echec(site: Site, request: pytest.FixtureRequest) -> Iterator[None]:
    yield
    print(site.serveur.lancer(f"tail -n 5 {PUBLIC}/historique; cat {PRIVE}/operation").texte)


def test_installation(site: Site, porteur: Navigateur) -> None:
    installer(site, "CLAUDE_CODE")
    porteur.ouvrir(projet="Essai")


@pytest.mark.parametrize("etape", ETAPES)
def test_mise_a_jour_tuee(site: Site, porteur: Navigateur, etape: str) -> None:
    avant, precedente = site.version(), derniere(site)["id"]
    site.poser_code(f"tuée, {etape}")
    lancer_sans_attendre(site, "mettre-a-jour")
    guetter(site, etape)
    tuer(site)
    if etape in CADENCE_TOURNE:
        attendre(lambda: derniere(site)["resultat"] == "interrompue", "coupure dite", 30)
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
    elif etape == ETAPES[-1]:
        # La nouvelle version tournait déjà : la mise à jour se finit seule, rien n'est oublié.
        attendre(
            lambda: derniere(site)["action"] == "reprendre" and derniere(site)["id"] != precedente,
            "mise à jour finie seule",
            400,
        )
        assert derniere(site)["demandeur"] == "automatique"
        assert derniere(site)["resultat"] == "reussie" and site.version() != avant
    else:
        # Cadence était arrêté : l'écran aussi. Le serveur se remet seul dans la version d'avant.
        attendre(
            lambda: derniere(site)["action"] == "annuler" and derniere(site)["id"] != precedente,
            "réparation seule",
            400,
        )
        assert derniere(site)["demandeur"] == "automatique"
        assert derniere(site)["resultat"] == "reussie" and site.version() == avant
    attendre(lambda: au_repos(site), "Cadence en marche, rien en suspens", 300)
    assert coherente(site)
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
    guetter(site, etape)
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
    attendre(lambda: au_repos(site), "Cadence en marche, rien en suspens", 600)
    assert site.version() == avant and coherente(site)


def test_sauvegarde_et_retour_tues(site: Site, porteur: Navigateur) -> None:
    lancer_sans_attendre(site, "sauvegarder")
    guetter(site, "Copie des données")
    tuer(site)
    attendre(lambda: derniere(site)["action"] == "reprendre", "Cadence relancé seul", 300)
    attendre(lambda: au_repos(site), "Cadence en marche, rien en suspens", 300)

    avant = site.version()
    site.poser_code("à oublier")
    site.serveur.reussir("cadence mettre-a-jour")
    site.serveur.reussir("echo oui | nohup cadence revenir > /root/lancee.log 2>&1 &")
    guetter(site, "Restauration")
    tuer(site)
    attendre(lambda: derniere(site)["action"] == "reprendre", "retour fini seul", 400)
    assert derniere(site)["resultat"] == "reussie"
    attendre(lambda: au_repos(site), "Cadence en marche, rien en suspens", 300)
    assert site.version() == avant and coherente(site)
    assert demander(site, "/api/projets", porteur.cookie)[1].count('"nom":"Essai"') == 1
