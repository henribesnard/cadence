"""Un serveur en service dont la connexion SSH est coupée à chaque étape longue (session 41).

cd backend && uv run pytest tests/serveur/test_coupures.py --no-cov -v

La mise à jour continue seule, Cadence finit en marche dans une version entière, et ce qui est
affiché est vrai. Les essais se suivent.
"""

from collections.abc import Iterator

import pytest

from serveur.banc import LONG, RACINE, Site
from serveur.coupures import ETAPES, PRIVE, PUBLIC, au_repos, coherente, derniere, guetter
from serveur.machine import attendre
from serveur.navigateur import Navigateur, connexion_ssh, installer

pytestmark = LONG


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
def test_connexion_ssh_coupee(site: Site, porteur: Navigateur, etape: str) -> None:
    """La mise à jour continue seule, et se suit de nouveau."""
    avant = site.version()
    site.poser_code(f"ssh, {etape}")
    connexion = connexion_ssh(site, "mettre-a-jour")
    guetter(site, etape)
    connexion.kill()
    connexion.wait(30)
    attendre(
        lambda: site.serveur.lancer("pgrep -f '[c]adence mettre-a-jour'").code != 0,
        "la session SSH a vraiment disparu",
    )
    assert "CADENCE EST À JOUR" in site.serveur.reussir("cadence suivre")
    assert derniere(site)["resultat"] == "reussie"
    assert derniere(site)["demandeur"] == "cadence (SSH)"
    assert site.version() != avant and coherente(site)
    attendre(lambda: au_repos(site), "Cadence en marche, rien en suspens")


def test_une_action_qui_finit_n_est_jamais_dite_coupee(site: Site) -> None:
    """Le contrôle de chaque minute tombe à l'instant où l'action écrit son résultat."""
    avant = site.serveur.reussir(f"cat {PUBLIC}/historique")
    for centiemes in range(2, 40, 2):
        site.serveur.reussir(
            f"""
cp -p {PUBLIC}/action /root/action-finie
(
  flock 9
  sed 's/^resultat=.*/resultat=en-cours/' /root/action-finie > {PUBLIC}/action
  {PRIVE}/cadence.sh _solder 9>&- &
  sleep 0.{centiemes:02d}
  cp -p /root/action-finie {PUBLIC}/action
) 9>>{RACINE}/.verrou
while pgrep -f '[c]adence.sh _solder' > /dev/null; do sleep 0.02; done
"""
        )
    assert site.serveur.reussir(f"cat {PUBLIC}/historique") == avant
