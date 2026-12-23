"""Test de validité d'une clé d'API ou d'un jeton d'abonnement (session 13).

Seul endroit du code qui connaît l'adresse des fournisseurs pour ce test (`spec` § 3.5 :
aucun code applicatif ne dépend d'un fournisseur hors des adaptateurs). Le test fait une
**lecture** qui ne consomme aucun jeton de modèle :

- Mistral (`cle_api`) : `GET https://api.mistral.ai/v1/models` (« List Models »,
  docs.mistral.ai/api/endpoint/models, en-tête `Authorization: Bearer`) ;
- OpenRouter (`cle_api`) : `GET https://openrouter.ai/api/v1/key` (« Get current API key »,
  openrouter.ai/docs/api-reference/api-keys/get-current-key, 401 si l'authentification
  échoue).

Sources lues le 2026-12-14. **Non vérifié** : le code de refus de Mistral pour une clé
invalide (la documentation ne publie que 200) ; 401 et 403 sont lus comme « invalide ».

Les abonnements (jetons des CLI Vibe et Claude Code) n'ont pas de point de lecture documenté
pour ce test : `NON_TESTABLE`, jamais une réponse devinée. La valeur testée n'apparaît ni
dans le résultat, ni dans les messages, ni dans les journaux.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

import httpx

DELAI = 10.0
"""Secondes laissées au fournisseur pour répondre."""


class ResultatVerification(StrEnum):
    VALIDE = "VALIDE"
    INVALIDE = "INVALIDE"
    NON_TESTABLE = "NON_TESTABLE"
    INJOIGNABLE = "INJOIGNABLE"


@dataclass(frozen=True)
class Verification:
    resultat: ResultatVerification
    message: str
    """Explication en français, sans la valeur testée."""


@dataclass(frozen=True)
class PointDeTest:
    url: str


POINTS_DE_TEST: dict[str, PointDeTest] = {
    "mistral": PointDeTest("https://api.mistral.ai/v1/models"),
    "openrouter": PointDeTest("https://openrouter.ai/api/v1/key"),
}
"""Fournisseurs testables par clé d'API (`type_acces = cle_api`)."""


class VerificateurAcces(Protocol):
    async def verifier(self, fournisseur: str, type_acces: str, valeur: str) -> Verification:
        """Teste une clé ou un jeton auprès de son fournisseur."""
        ...


class VerificateurHttp:
    """`VerificateurAcces` par une requête HTTPS en lecture vers le fournisseur."""

    def __init__(
        self,
        points: dict[str, PointDeTest] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.points = POINTS_DE_TEST if points is None else points
        self.transport = transport

    async def verifier(self, fournisseur: str, type_acces: str, valeur: str) -> Verification:
        point = self.points.get(fournisseur.lower()) if type_acces == "cle_api" else None
        if point is None:
            return Verification(
                ResultatVerification.NON_TESTABLE,
                "Jeton enregistré, sans appel au fournisseur. « Tester l'abonnement » éprouve "
                "celui du serveur de Cadence, le seul que les passes utilisent."
                if type_acces == "abonnement"
                else "Ce fournisseur n'a pas de test documenté : la clé est enregistrée sans "
                "test. Elle sera éprouvée à la première passe.",
            )
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=DELAI) as client:
                reponse = await client.get(point.url, headers={"Authorization": f"Bearer {valeur}"})
        except httpx.HTTPError:
            return Verification(
                ResultatVerification.INJOIGNABLE,
                f"Le fournisseur « {fournisseur} » ne répond pas : réessayez plus tard.",
            )
        if reponse.status_code == httpx.codes.OK:
            return Verification(ResultatVerification.VALIDE, "Clé acceptée par le fournisseur.")
        if reponse.status_code in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
            return Verification(
                ResultatVerification.INVALIDE,
                f"Clé refusée par le fournisseur (code {reponse.status_code}) : remplacez-la.",
            )
        return Verification(
            ResultatVerification.INJOIGNABLE,
            f"Réponse inattendue du fournisseur (code {reponse.status_code}) : réessayez "
            "plus tard.",
        )
