"""Coffre des secrets (session 13) : chiffrement au repos par une clé maître hors base."""

import pytest
from cryptography.fernet import Fernet

from cadence.persistance.coffre import Coffre, CoffreIndisponible

VALEUR = "sk-fictive-coffre-0123456789"


def test_valeur_chiffree_puis_relue() -> None:
    coffre = Coffre(Fernet.generate_key().decode())
    chiffre = coffre.chiffrer(VALEUR)
    assert VALEUR not in chiffre
    assert coffre.chiffrer(VALEUR) != chiffre  # vecteur d'initialisation aléatoire
    assert coffre.dechiffrer(chiffre) == VALEUR


def test_rotation_de_la_cle_maitre() -> None:
    ancienne, nouvelle = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    chiffre = Coffre(ancienne).chiffrer(VALEUR)
    tournant = Coffre(f"{nouvelle}, {ancienne}")
    assert tournant.dechiffrer(chiffre) == VALEUR
    assert Coffre(nouvelle).dechiffrer(tournant.chiffrer(VALEUR)) == VALEUR


def test_autre_cle_ne_dechiffre_pas() -> None:
    chiffre = Coffre(Fernet.generate_key().decode()).chiffrer(VALEUR)
    with pytest.raises(CoffreIndisponible, match="clé maître"):
        Coffre(Fernet.generate_key().decode()).dechiffrer(chiffre)
