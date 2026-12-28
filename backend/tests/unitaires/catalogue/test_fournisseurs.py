"""Registre des fournisseurs par clé d'API (session 34)."""

from datetime import date
from decimal import Decimal
from urllib.parse import urlsplit

import pytest

from cadence.catalogue.fournisseurs import (
    DEEPSEEK,
    OPENAI,
    PREFIXE_SERVICE,
    REGISTRE,
    FournisseurCle,
    lire,
    service_compatible,
)
from cadence.catalogue.sources import ListeInvalide
from cadence.passerelle.regles import ROUTES


def test_fournisseurs_attendus_et_routes_du_fichier() -> None:
    assert set(REGISTRE) == {"mistral", "openrouter", "openai", "deepseek", "moonshot"}
    assert {"mistral", "openrouter"} <= set(ROUTES)
    assert not any(i.startswith(PREFIXE_SERVICE) for i in REGISTRE)


@pytest.mark.parametrize("f", REGISTRE.values(), ids=lambda f: f.identifiant)
def test_chaque_fournisseur_est_complet(f: FournisseurCle) -> None:
    """Sources en HTTPS ; un prix a ses deux valeurs, un tarif long est complet et plus cher."""
    pages = (f.page_cles, f.page_tarifs, f.conditions, f.confidentialite)
    for url in (f.url_test, f.url_modeles, *pages):
        assert url is not None and urlsplit(url).scheme == "https"
    assert not f.libre and f.entrainement and f.nom and f.prefixe
    for nom, m in f.modeles.items():
        assert (m.entree is None) == (m.sortie is None), nom
        assert (m.seuil_long is None) == (m.entree_long is None) == (m.sortie_long is None), nom
        if m.entree and m.entree_long and m.sortie and m.sortie_long:
            assert m.entree_long > m.entree and m.sortie_long > m.sortie, nom


def test_ce_qui_n_est_pas_verifie_est_dit_inconnu() -> None:
    """Lieu de traitement de Kimi : introuvable à la source, jamais deviné."""
    kimi = REGISTRE["moonshot"]
    assert kimi.lieu is None
    assert {n: (m.entree, m.sortie) for n, m in kimi.modeles.items()} == {
        "kimi-k3.1-pro": (Decimal(2), Decimal(10)),
        "kimi-k3.1-pro-highspeed": (Decimal(4), Decimal(20)),
        "kimi-k3": (Decimal(3), Decimal(15)),
    }


def test_liste_openai_completee_par_sa_documentation() -> None:
    reponse = {
        "data": [
            {"id": "gpt-6.2-sol"},
            {"id": "gpt-6.1-terra"},
            {"id": "gpt-6-luna"},
            {"id": "gpt-6.3-astra", "shutdown_date": "2027-06-01"},
            {"id": "whisper-essai"},
            {"id": "nom refusé"},
        ]
    }
    lus = {m.modele: m for m in lire("openai", reponse)}
    assert "nom refusé" not in lus
    sol, terra, luna = lus["gpt-6.2-sol"], lus["gpt-6.1-terra"], lus["gpt-6-luna"]
    assert (sol.appel_outils, sol.outils_inconnus, sol.proposable) == (True, False, True)
    assert (terra.appel_outils, terra.outils_inconnus, terra.proposable) == (True, True, True)
    assert (luna.appel_outils, luna.proposable) == (False, False)
    assert lus["gpt-6.3-astra"].contexte_max == 1_050_000
    assert lus["gpt-6.3-astra"].retrait_le == date(2027, 6, 1)
    # Sa liste ne dit pas à quoi sert un modèle : un inconnu n'est pas proposé d'office.
    assert not lus["whisper-essai"].proposable


def test_liste_deepseek_et_service_libre() -> None:
    [flash] = lire(DEEPSEEK, {"data": [{"id": "deepseek-flash", "context_window": 1000}]})
    assert (flash.contexte_max, flash.outils_inconnus) == (1000, False)
    libre = service_compatible("service-essai", "Essai", "https://llm.exemple.fr/v1")
    assert (libre.hote, libre.libre, libre.lieu, libre.conditions) == (
        "llm.exemple.fr",
        True,
        None,
        None,
    )
    [m] = lire(libre, {"data": [{"id": "m1", "context_length": 2000, "name": "Modèle 1"}]})
    assert (m.fournisseur, m.contexte_max, m.nom, m.outils_inconnus, m.proposable) == (
        "service-essai",
        2000,
        "Modèle 1",
        True,
        True,
    )


@pytest.mark.parametrize("reponse", [{"data": [{"object": "model"}]}, {"data": [], "has_more": 1}])
def test_liste_illisible(reponse: object) -> None:
    with pytest.raises(ListeInvalide):
        lire(OPENAI, reponse)
    with pytest.raises(ListeInvalide, match="sans liste"):
        lire("inconnu", {"data": []})


def test_tarif_long_d_openai() -> None:
    astra = OPENAI.modeles["gpt-6.3-astra"]
    assert (astra.seuil_long, astra.entree_long) == (272_000, Decimal(16))
