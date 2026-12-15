"""UUID v7 (RFC 9562) : format, horodatage et ordre croissant."""

import time
import uuid

import pytest

from cadence.persistance import identifiants
from cadence.persistance.identifiants import horodatage_uuid7, uuid7, uuid7_depuis


def test_version_et_variante() -> None:
    identifiant = uuid7()
    assert identifiant.version == 7
    assert identifiant.variant == uuid.RFC_4122


def test_horodatage_en_millisecondes() -> None:
    avant = time.time_ns() // 1_000_000
    identifiant = uuid7()
    apres = time.time_ns() // 1_000_000
    assert avant <= horodatage_uuid7(identifiant) <= apres


def test_strictement_croissants_et_uniques() -> None:
    serie = [uuid7() for _ in range(20_000)]
    assert serie == sorted(serie)
    assert len(set(serie)) == len(serie)


def test_horloge_figee_ou_qui_recule(monkeypatch: pytest.MonkeyPatch) -> None:
    horloge = iter([5_000, 5_000, 4_000, 5_000])
    monkeypatch.setattr(identifiants, "_horodatage_ms", lambda: next(horloge))
    monkeypatch.setattr(identifiants, "_derniere_ms", -1)
    serie = [uuid7() for _ in range(4)]
    assert serie == sorted(serie) and len(set(serie)) == 4
    assert {horodatage_uuid7(i) for i in serie} == {5_000}


def test_debordement_du_compteur(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identifiants, "_horodatage_ms", lambda: 7_000)
    monkeypatch.setattr(identifiants, "_derniere_ms", 7_000)
    monkeypatch.setattr(identifiants, "_compteur", 0xFFF)
    suivant = uuid7()
    # Compteur épuisé : on passe à la milliseconde suivante plutôt que de reboucler.
    assert horodatage_uuid7(suivant) == 7_001


def test_uuid7_depuis_est_deterministe_et_ordonne() -> None:
    """Identifiant calculé par un workflow : mêmes champs, même UUID ; compteur croissant."""
    premier = uuid7_depuis(1_700_000_000_000, 1, 12345)
    assert premier == uuid7_depuis(1_700_000_000_000, 1, 12345)
    assert premier.version == 7
    assert premier.variant == uuid.RFC_4122
    assert horodatage_uuid7(premier) == 1_700_000_000_000
    assert premier < uuid7_depuis(1_700_000_000_000, 2, 0) < uuid7_depuis(1_700_000_000_001, 0, 0)
    # Champs trop larges : tronqués à leur taille, sans déborder sur les bits voisins.
    debordement = uuid7_depuis(1_700_000_000_000, 0x1FFF, (1 << 70) - 1)
    assert debordement.version == 7 and debordement.variant == uuid.RFC_4122


def test_uuid7_derive_est_deterministe_et_distinct() -> None:
    """Session 25 : un identifiant d'événement par canal, stable d'un rejeu à l'autre."""
    from cadence.persistance.identifiants import horodatage_uuid7, uuid7, uuid7_derive

    base = uuid7()
    mobile, webhook = uuid7_derive(base, "MOBILE"), uuid7_derive(base, "WEBHOOK")
    assert mobile == uuid7_derive(base, "MOBILE")
    assert len({base, mobile, webhook}) == 3
    assert mobile.version == 7 and webhook.variant == base.variant
    assert horodatage_uuid7(mobile) == horodatage_uuid7(base)
