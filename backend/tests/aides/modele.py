"""Double d'un modèle de langue pour le dialogue (session 33) : il répond ce qu'on lui dicte,
y compris n'importe quoi, et garde tout ce qu'il a reçu."""

import asyncio
import json
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from cadence.passerelle.inference import AppelOutil, Fragment, Texte, Usage

USAGE = Usage(1000, 100)


def outil(nom: str, **arguments: Any) -> list[Any]:
    return [AppelOutil(nom, json.dumps(arguments)), USAGE]


def texte(*morceaux: str) -> list[Any]:
    return [*(Texte(m) for m in morceaux), USAGE]


@dataclass
class Appel:
    cle: str
    modele: str
    messages: list[dict[str, Any]]
    outils: list[dict[str, Any]]

    @property
    def tout(self) -> str:
        return json.dumps([self.messages, self.outils], ensure_ascii=False)

    @property
    def noms_d_outils(self) -> list[str]:
        return [o["function"]["name"] for o in self.outils]


@dataclass
class FauxModele:
    """Une liste par appel : fragments, exception à lever ou `asyncio.Event` à attendre."""

    scenario: list[list[Any]] = field(default_factory=list)
    appels: list[Appel] = field(default_factory=list)

    async def repondre(
        self,
        cle: str,
        modele: str,
        messages: Sequence[Mapping[str, Any]],
        outils: Sequence[Mapping[str, Any]] = (),
        jetons_max: int = 800,
    ) -> AsyncIterator[Fragment]:
        self.appels.append(
            Appel(cle, modele, [dict(m) for m in messages], [dict(o) for o in outils])
        )
        for etape in self.scenario.pop(0):
            if isinstance(etape, BaseException):
                raise etape
            if isinstance(etape, asyncio.Event):
                await etape.wait()
            else:
                yield etape
