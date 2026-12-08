"""Client de l'API d'administration de la passerelle LiteLLM.

Seuls les points d'accès utiles à Cadence, vérifiés dans le code source de LiteLLM 1.112.3
(`litellm/proxy/management_endpoints/key_management_endpoints.py`,
`litellm/proxy/spend_tracking/spend_management_endpoints.py`) et par l'essai du
2026-12-08 contre l'image officielle :

- créer la clé d'une passe : `POST /key/generate` (`key`, `key_alias`, `models`,
  `max_budget`, `duration`, `metadata`, `key_type`) ;
- état et dépense d'une clé, même supprimée : `GET /key/info?key=<empreinte>`
  (`info.status`, `info.spend`) ;
- révoquer : `POST /key/delete` (`key_aliases`) ; 404 « No keys found » si déjà supprimée ;
- jetons de chaque appel : `GET /spend/logs/v2` (`api_key=<empreinte>`, `start_date`,
  `end_date`, `page`, `page_size`).

Le client HTTP est `httpx` (déjà présent par githubkit) ; les relances sont celles de
Temporal (les activités appelantes), aucune ici.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Protocol

import httpx

from cadence.passerelle.regles import Appel

TAILLE_PAGE = 1000
"""Taille de page maximale de `/spend/logs/v2` (LiteLLM 1.112.3 : `le=1000`)."""


class ErreurPasserelle(Exception):
    """La passerelle a refusé la demande ; relancer n'y changerait rien."""


class PasserelleIndisponible(Exception):
    """La passerelle ne répond pas ou pas encore (erreur réseau, 5xx) : à relancer."""


@dataclass(frozen=True)
class EtatCle:
    """État d'une clé virtuelle vu par la passerelle."""

    statut: str
    """`active`, `expired`, `revoked` (bloquée) ou `deleted` (LiteLLM 1.112.3)."""
    depense: Decimal
    budget: Decimal | None


class Passerelle(Protocol):
    """Ce que Cadence demande à la passerelle (client réel, ou faux client des tests)."""

    async def creer_cle(
        self,
        cle: str,
        alias: str,
        modele: str,
        budget_eur: Decimal | None,
        duree: str,
        metadonnees: Mapping[str, str],
    ) -> None: ...

    async def etat_cle(self, empreinte: str) -> EtatCle | None: ...

    async def revoquer_cle(self, alias: str) -> bool: ...

    async def appels(self, empreinte: str, debut: datetime, fin: datetime) -> list[Appel]: ...


def _decimal(valeur: Any) -> Decimal:
    return Decimal(str(valeur)) if valeur is not None else Decimal(0)


def _date(instant: datetime) -> str:
    return instant.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


class ClientPasserelle:
    """Client réel : API d'administration de LiteLLM, authentifiée par la clé maîtresse."""

    def __init__(
        self,
        url: str,
        cle_maitre: str,
        transport: httpx.AsyncBaseTransport | None = None,
        delai: float = 30.0,
    ) -> None:
        self._url = url.rstrip("/")
        self._cle_maitre = cle_maitre
        self._transport = transport
        self._delai = delai

    async def _requete(
        self,
        methode: str,
        chemin: str,
        *,
        json: Mapping[str, Any] | None = None,
        params: Mapping[str, Any] | None = None,
    ) -> httpx.Response:
        try:
            async with httpx.AsyncClient(
                base_url=self._url, transport=self._transport, timeout=self._delai
            ) as client:
                reponse = await client.request(
                    methode,
                    chemin,
                    json=json,
                    params=params,
                    headers={"Authorization": f"Bearer {self._cle_maitre}"},
                )
        except httpx.HTTPError as erreur:
            raise PasserelleIndisponible(
                f"passerelle LLM injoignable ({type(erreur).__name__})"
            ) from None
        if reponse.status_code >= 500:
            raise PasserelleIndisponible(f"passerelle LLM : erreur {reponse.status_code}")
        return reponse

    @staticmethod
    def _message(reponse: httpx.Response) -> str:
        try:
            corps = reponse.json()
        except ValueError:
            return reponse.text[:200]
        erreur = corps.get("error", corps) if isinstance(corps, dict) else corps
        if isinstance(erreur, dict):
            return str(erreur.get("message", erreur))[:200]
        return str(erreur)[:200]

    async def creer_cle(
        self,
        cle: str,
        alias: str,
        modele: str,
        budget_eur: Decimal | None,
        duree: str,
        metadonnees: Mapping[str, str],
    ) -> None:
        corps: dict[str, Any] = {
            "key": cle,
            "key_alias": alias,
            "models": [modele],
            "duration": duree,
            "metadata": dict(metadonnees),
            "key_type": "llm_api",
        }
        if budget_eur is not None:
            corps["max_budget"] = float(budget_eur)
        reponse = await self._requete("POST", "/key/generate", json=corps)
        if reponse.status_code != 200:
            raise ErreurPasserelle(
                f"création de la clé {alias} refusée ({reponse.status_code}) : "
                f"{self._message(reponse)}"
            )

    async def etat_cle(self, empreinte: str) -> EtatCle | None:
        reponse = await self._requete("GET", "/key/info", params={"key": empreinte})
        if reponse.status_code in (400, 404):
            return None
        if reponse.status_code != 200:
            raise ErreurPasserelle(
                f"lecture de la clé refusée ({reponse.status_code}) : {self._message(reponse)}"
            )
        info = reponse.json().get("info", {})
        budget = info.get("max_budget")
        return EtatCle(
            statut=str(info.get("status", "active")),
            depense=_decimal(info.get("spend")),
            budget=_decimal(budget) if budget is not None else None,
        )

    async def revoquer_cle(self, alias: str) -> bool:
        reponse = await self._requete("POST", "/key/delete", json={"key_aliases": [alias]})
        if reponse.status_code == 200:
            return True
        if reponse.status_code == 404:
            return False  # déjà supprimée : la révocation est idempotente
        raise ErreurPasserelle(
            f"révocation de la clé {alias} refusée ({reponse.status_code}) : "
            f"{self._message(reponse)}"
        )

    async def appels(self, empreinte: str, debut: datetime, fin: datetime) -> list[Appel]:
        appels: list[Appel] = []
        page = 1
        while True:
            reponse = await self._requete(
                "GET",
                "/spend/logs/v2",
                params={
                    "api_key": empreinte,
                    "start_date": _date(debut),
                    "end_date": _date(fin),
                    "page": page,
                    "page_size": TAILLE_PAGE,
                },
            )
            if reponse.status_code != 200:
                raise ErreurPasserelle(
                    f"journal des dépenses refusé ({reponse.status_code}) : "
                    f"{self._message(reponse)}"
                )
            corps = reponse.json()
            for ligne in corps.get("data", []):
                appels.append(
                    Appel(
                        modele=str(ligne.get("model_group") or ligne.get("model") or ""),
                        jetons_entree=int(ligne.get("prompt_tokens") or 0),
                        jetons_sortie=int(ligne.get("completion_tokens") or 0),
                        depense=_decimal(ligne.get("spend")),
                    )
                )
            if page >= int(corps.get("total_pages") or 1):
                return appels
            page += 1
