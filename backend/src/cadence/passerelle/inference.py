"""Appel d'un modèle par la passerelle LiteLLM, réponse au fil de l'eau (session 33, ADR 0027).

Format « Chat Completions » d'OpenAI, celui que LiteLLM expose pour tous les fournisseurs :
aucun fournisseur n'est nommé ici. Les événements SSE sont lus par `httpx-sse`. La clé remise est
une clé virtuelle plafonnée, jamais celle d'un fournisseur ni la clé maîtresse.
"""

import json
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
from httpx_sse import SSEError, aconnect_sse

from cadence.passerelle.client import ErreurPasserelle, PasserelleIndisponible

DELAI_LECTURE_S = 45.0
"""Silence maximal du modèle entre deux fragments."""


@dataclass(frozen=True)
class Texte:
    texte: str


@dataclass(frozen=True)
class AppelOutil:
    nom: str
    arguments: str
    """JSON écrit par le modèle : à valider avant tout usage."""


@dataclass(frozen=True)
class Usage:
    jetons_entree: int
    jetons_sortie: int


Fragment = Texte | AppelOutil | Usage


class Inference(Protocol):
    """Ce que le dialogue demande à un modèle (client réel, ou double des tests)."""

    def repondre(
        self,
        cle: str,
        modele: str,
        messages: Sequence[Mapping[str, Any]],
        outils: Sequence[Mapping[str, Any]] = (),
        jetons_max: int = 800,
    ) -> AsyncIterator[Fragment]: ...


class ClientInference:
    def __init__(self, url: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._url = url.rstrip("/")
        self._transport = transport

    async def repondre(
        self,
        cle: str,
        modele: str,
        messages: Sequence[Mapping[str, Any]],
        outils: Sequence[Mapping[str, Any]] = (),
        jetons_max: int = 800,
    ) -> AsyncIterator[Fragment]:
        """Rend les morceaux de texte, puis les appels d'outils entiers, puis l'usage."""
        corps: dict[str, Any] = {
            "model": modele,
            "messages": list(messages),
            "max_tokens": jetons_max,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if outils:
            corps |= {"tools": list(outils), "tool_choice": "auto"}
        appels: dict[int, dict[str, str]] = {}
        usage: Usage | None = None
        fini = False
        delais = httpx.Timeout(10.0, read=DELAI_LECTURE_S)
        try:
            async with (
                httpx.AsyncClient(
                    base_url=self._url, transport=self._transport, timeout=delais
                ) as client,
                aconnect_sse(
                    client,
                    "POST",
                    "/v1/chat/completions",
                    json=corps,
                    headers={"Authorization": f"Bearer {cle}"},
                ) as source,
            ):
                statut = source.response.status_code
                if statut >= 500 or statut == 429:
                    raise PasserelleIndisponible(f"passerelle LLM : erreur {statut}")
                if statut != 200:
                    raise ErreurPasserelle(f"appel du modèle refusé ({statut})")
                async for evenement in source.aiter_sse():
                    if evenement.data == "[DONE]":
                        fini = True
                        break
                    morceau = json.loads(evenement.data)
                    if "error" in morceau:
                        raise PasserelleIndisponible("le modèle a interrompu sa réponse")
                    if morceau.get("usage"):
                        u = morceau["usage"]
                        usage = Usage(
                            int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
                        )
                    for choix in morceau.get("choices") or ():
                        delta = choix.get("delta") or {}
                        if texte := delta.get("content"):
                            yield Texte(str(texte))
                        for a in delta.get("tool_calls") or ():
                            en_cours = appels.setdefault(
                                int(a.get("index") or 0), {"nom": "", "arguments": ""}
                            )
                            fonction = a.get("function") or {}
                            en_cours["nom"] += fonction.get("name") or ""
                            en_cours["arguments"] += fonction.get("arguments") or ""
        except (httpx.HTTPError, SSEError) as erreur:
            raise PasserelleIndisponible(
                f"passerelle LLM injoignable ({type(erreur).__name__})"
            ) from None
        except (ValueError, TypeError, KeyError, AttributeError):
            raise PasserelleIndisponible("réponse du modèle illisible") from None
        if usage is not None:
            yield usage
        if not fini:
            raise PasserelleIndisponible("la réponse du modèle a été coupée")
        for _, appel in sorted(appels.items()):
            yield AppelOutil(appel["nom"], appel["arguments"])


__all__ = ["AppelOutil", "ClientInference", "Fragment", "Inference", "Texte", "Usage"]
