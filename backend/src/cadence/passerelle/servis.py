"""Modèles servis par la passerelle, pour un écran qui ne doit pas l'attendre (réserve V3 de S-32).

Une passerelle gelée ne répond qu'au bout de son délai. L'écran s'ouvre alors avec sa dernière
réponse, et la lecture en cours met à jour la suivante : une seule lecture à la fois. Une passerelle
qui se dit indisponible aussitôt, elle, est constatée : rien n'est affiché de ce qu'elle sert.
"""

import asyncio
from collections.abc import Container

from cadence.passerelle.client import Passerelle, lire_servis

ATTENTE_ECRAN_S = 0.5


class DerniersServis:
    def __init__(self) -> None:
        self._connus: Container[str] | None = None
        self._lecture: asyncio.Task[Container[str] | None] | None = None

    async def lire(self, passerelle: Passerelle | None) -> Container[str] | None:
        """`None` : la passerelle n'a encore rien dit ; aucun modèle n'est alors déclaré absent."""
        if passerelle is None:
            return None
        if self._lecture is None or self._lecture.done():
            self._lecture = asyncio.create_task(self._relire(passerelle))
        await asyncio.wait({self._lecture}, timeout=ATTENTE_ECRAN_S)
        if self._lecture.done():
            return self._lecture.result()
        return self._connus

    async def _relire(self, passerelle: Passerelle) -> Container[str] | None:
        servis = await lire_servis(passerelle)
        if servis is not None:
            self._connus = servis
        return servis
