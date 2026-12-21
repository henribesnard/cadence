"""Identifiants UUID version 7 (RFC 9562, § 5.7), générés côté application.

Python 3.12 et PostgreSQL 16 ne fournissent pas de générateur UUID v7 (`uuid.uuid7` arrive
avec Python 3.14, `uuidv7()` avec PostgreSQL 18) : on l'écrit ici, d'après la RFC.

Disposition des 128 bits : 48 bits d'horodatage Unix en millisecondes, 4 bits de version
(0111), 12 bits `rand_a`, 2 bits de variante (10), 62 bits `rand_b`. Pour que deux
identifiants créés dans la même milliseconde restent croissants, `rand_a` sert de compteur
(méthode 1 de la RFC, § 6.2) : il repart d'une valeur aléatoire à chaque nouvelle
milliseconde et s'incrémente sinon.
"""

import hashlib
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
    return uuid7_depuis(ms, rand_a, secrets.randbits(62))


def horodatage_uuid7(identifiant: uuid.UUID) -> int:
    """Horodatage Unix en millisecondes contenu dans un UUID v7."""
    return identifiant.int >> 80


def uuid7_depuis(ms: int, rand_a: int, rand_b: int) -> uuid.UUID:
    """UUID v7 calculé à partir de ses champs, sans horloge ni aléa propres.

    Sert aux workflows Temporal, qui doivent rester déterministes : ils fournissent
    l'horodatage (`workflow.now()`) et l'aléa (`workflow.random()`) ; un rejeu de
    l'historique redonne le même identifiant, ce qui rend les écritures idempotentes.
    """
    valeur = (ms & ((1 << 48) - 1)) << 80
    valeur |= 0x7 << 76
    valeur |= (rand_a & _MASQUE_12_BITS) << 64
    valeur |= 0b10 << 62
    valeur |= rand_b & ((1 << 62) - 1)
    return uuid.UUID(int=valeur)


def uuid7_derive(base: uuid.UUID, sel: str) -> uuid.UUID:
    """UUID v7 déterministe dérivé d'un autre (même milliseconde, aléa tiré de `sel`).

    Sert aux écritures multiples d'une même activité (une notification par canal) : un
    rejeu redonne les mêmes identifiants, l'écriture reste idempotente.
    """
    empreinte = int.from_bytes(hashlib.sha256(base.bytes + sel.encode()).digest()[:10])
    return uuid7_depuis(horodatage_uuid7(base), empreinte >> 62, empreinte)
