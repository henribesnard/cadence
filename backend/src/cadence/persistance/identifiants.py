"""Identifiants UUID version 7 (RFC 9562, § 5.7), générés côté application.

Python 3.12 et PostgreSQL 16 ne fournissent pas de générateur UUID v7 (`uuid.uuid7` arrive
avec Python 3.14, `uuidv7()` avec PostgreSQL 18) : on l'écrit ici, d'après la RFC.

Disposition des 128 bits : 48 bits d'horodatage Unix en millisecondes, 4 bits de version
(0111), 12 bits `rand_a`, 2 bits de variante (10), 62 bits `rand_b`. Pour que deux
identifiants créés dans la même milliseconde restent croissants, `rand_a` sert de compteur
(méthode 1 de la RFC, § 6.2) : il repart d'une valeur aléatoire à chaque nouvelle
milliseconde et s'incrémente sinon.
"""

import secrets
import threading
import time
import uuid

_MASQUE_12_BITS = 0xFFF
_verrou = threading.Lock()
_derniere_ms = -1
_compteur = 0


def _horodatage_ms() -> int:
    return time.time_ns() // 1_000_000


def uuid7() -> uuid.UUID:
    """Renvoie un UUID v7, strictement croissant au sein du processus."""
    global _derniere_ms, _compteur
    with _verrou:
        ms = _horodatage_ms()
        if ms > _derniere_ms:
            _derniere_ms = ms
            # Bit de poids fort à 0 : laisse de la marge au compteur dans la milliseconde.
            _compteur = secrets.randbits(11)
        else:
            # Horloge identique (ou revenue en arrière) : on reste sur la dernière
            # milliseconde émise et on incrémente ; débordement → milliseconde suivante.
            _compteur += 1
            if _compteur > _MASQUE_12_BITS:
                _derniere_ms += 1
                _compteur = secrets.randbits(11)
        ms, rand_a = _derniere_ms, _compteur
    rand_b = secrets.randbits(62)
    valeur = (ms & ((1 << 48) - 1)) << 80
    valeur |= 0x7 << 76
    valeur |= rand_a << 64
    valeur |= 0b10 << 62
    valeur |= rand_b
    return uuid.UUID(int=valeur)


def horodatage_uuid7(identifiant: uuid.UUID) -> int:
    """Horodatage Unix en millisecondes contenu dans un UUID v7."""
    return identifiant.int >> 80
