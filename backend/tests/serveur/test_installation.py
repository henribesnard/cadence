"""Première installation sur un serveur vierge, sans poste à migrer (docs/EXPLOITATION.md).

cd backend && uv run pytest tests/serveur/test_installation.py --no-cov -v
"""

from serveur.banc import ADRESSE, LONG, PASSES, PREPARER, Site, sain
from serveur.machine import attendre

pytestmark = LONG


def test_installation_depuis_zero_sans_poste(site: Site) -> None:
    serveur, reglages = site.serveur, site.poste.reglages
    assert "SERVEUR PRÊT." in serveur.reussir(PREPARER)
    serveur.crochet("apres")
    dit = serveur.refuser(f"cadence installer {ADRESSE}")
    assert "CADENCE_GITHUB_ORCH_*" in dit and "sudo cadence regler" in dit
    assert serveur.lancer("docker inspect cadence-api-1").code != 0, "rien ne doit démarrer"

    # Le porteur remplit ce qui manque ; les clés propres au serveur sont déjà tirées.
    saisis = [n for n in reglages if n.startswith("CADENCE_GITHUB_")]
    serveur.reussir("cat > /root/saisie", entree="".join(f"{n}={reglages[n]}\n" for n in saisis))
    serveur.reussir(
        'printf \'#!/bin/sh\\nsed -i /^CADENCE_GITHUB_/d "$1"; cat /root/saisie >> "$1"\' '
        "> /root/editeur && chmod +x /root/editeur && EDITOR=/root/editeur cadence regler"
    )
    assert "CADENCE EST INSTALLÉ" in serveur.reussir("cadence installer", delai=1500)
    attendre(lambda: sain(site), "tous les services en marche")
    images = serveur.reussir(f"{PASSES} images --format '{{{{.Repository}}}}'").split()
    assert {
        "cadence-passe-vibe",
        "cadence-passe-claude-code",
        "cadence-passe-openhands",
    } <= set(images)
    serveur.reussir("cadence utilisateur ajouter compte-d-essai")
    assert "compte-d-essai" in serveur.reussir("cadence utilisateur lister")
    assert "déjà installé" in serveur.refuser(f"cadence installer {ADRESSE}")
