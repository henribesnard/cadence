"""Modèles servis lus pour un écran (V3) : une passerelle gelée ne le fait pas attendre."""

import asyncio
import time
from typing import cast

from cadence.passerelle.client import Passerelle, PasserelleIndisponible
from cadence.passerelle.servis import DerniersServis


class _Passerelle:
    def __init__(self) -> None:
        self.reponse: frozenset[str] | None = frozenset({"studio/a"})
        self.libre = asyncio.Event()
        self.libre.set()
        self.lectures = 0

    async def modeles_servis(self) -> frozenset[str]:
        self.lectures += 1
        await self.libre.wait()
        if self.reponse is None:
            raise PasserelleIndisponible("arrêtée")
        return self.reponse


async def test_la_derniere_reponse_vaut_tant_que_la_passerelle_est_gelee() -> None:
    fausse, servis = _Passerelle(), DerniersServis()
    passerelle = cast(Passerelle, fausse)
    assert await servis.lire(None) is None
    assert await servis.lire(passerelle) == {"studio/a"}
    fausse.libre.clear()
    fausse.reponse = frozenset({"studio/a", "studio/b"})
    debut = time.monotonic()
    assert await servis.lire(passerelle) == {"studio/a"}
    assert await servis.lire(passerelle) == {"studio/a"}
    assert time.monotonic() - debut < 3  # le délai de la passerelle est de 5 s
    assert fausse.lectures == 2  # une seule lecture en attente, partagée
    fausse.libre.set()
    await asyncio.sleep(0)
    assert await servis.lire(passerelle) == {"studio/a", "studio/b"}
    fausse.reponse = None  # arrêtée, et elle le dit : constaté, jamais supposé
    assert await servis.lire(passerelle) is None


async def test_gelee_des_le_depart_rien_n_est_dit_absent() -> None:
    fausse = _Passerelle()
    fausse.libre.clear()
    assert await DerniersServis().lire(cast(Passerelle, fausse)) is None
    fausse.libre.set()
