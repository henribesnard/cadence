"""UUID v7 (RFC 9562) : format, horodatage et ordre croissant."""

import time
import uuid

import pytest

from cadence.persistance import identifiants
from cadence.persistance.identifiants import horodatage_uuid7, uuid7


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
