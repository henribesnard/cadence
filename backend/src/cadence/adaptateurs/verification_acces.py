"""Test de validité d'une clé d'API ou d'un jeton d'abonnement (session 13).

L'adresse de chaque lecture vient du registre des fournisseurs (`catalogue.fournisseurs`,
session 34). Le test fait une **lecture** qui ne consomme aucun jeton de modèle :

- Mistral (`cle_api`) : `GET https://api.mistral.ai/v1/models` (« List Models »,
  docs.mistral.ai/api/endpoint/models, en-tête `Authorization: Bearer`) ;
- OpenRouter (`cle_api`) : `GET https://openrouter.ai/api/v1/key` (« Get current API key »,
  openrouter.ai/docs/api-reference/api-keys/get-current-key, 401 si l'authentification
  échoue) ;
- OpenAI, DeepSeek, Moonshot et services compatibles : `GET …/models` ; 401 constaté sans clé
  valide chez les trois premiers le 2026-12-28.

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

from cadence.catalogue.commande import DELAI_S, telecharger
from cadence.catalogue.fournisseurs import REGISTRE, FournisseurCle
from cadence.catalogue.sources import ModeleDecouvert
from cadence.passerelle.sortie_sure import AdresseRefusee, client_public

DELAI = 10.0
"""Secondes laissées au fournisseur pour répondre."""


ADRESSE_INTERNE = (
    "Cette adresse mène à un réseau interne ou réservé : Cadence refuse de s'y connecter."
)
REDIRECTION = (
    "Ce service renvoie vers une autre adresse, que Cadence ne suit pas : indiquez l'adresse "
    "finale de son API."
)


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


POINTS_DE_TEST: dict[str, PointDeTest] = {n: PointDeTest(f.url_test) for n, f in REGISTRE.items()}
"""Fournisseurs testables par clé d'API (`type_acces = cle_api`)."""


def client_vers(
    libre: bool, delai: float, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    """Client de lecture chez un fournisseur. Une adresse libre n'est jointe que par la garde de
    sortie ; `transport` ne sert qu'aux tests."""
    if transport is not None or not libre:
        return httpx.AsyncClient(transport=transport, timeout=delai)
    return client_public(delai)


class VerificateurAcces(Protocol):
    async def verifier(
        self, fournisseur: str | FournisseurCle, type_acces: str, valeur: str
    ) -> Verification:
        """Teste une clé ou un jeton auprès de son fournisseur."""
        ...

    async def modeles(
        self, fournisseur: FournisseurCle, valeur: str
    ) -> tuple[ModeleDecouvert, ...]:
        """Modèles que cette clé permet, sans appel facturé ; lève `ListeInvalide` ou une erreur
        `httpx`."""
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

    async def verifier(
        self, fournisseur: str | FournisseurCle, type_acces: str, valeur: str
    ) -> Verification:
        if isinstance(fournisseur, FournisseurCle):
            point: PointDeTest | None = PointDeTest(fournisseur.url_test)
            nom, libre = fournisseur.nom, fournisseur.libre
        else:
            point = self.points.get(fournisseur.lower()) if type_acces == "cle_api" else None
            nom, libre = fournisseur, False
        if point is None:
            return Verification(
                ResultatVerification.NON_TESTABLE,
                "Jeton enregistré, sans appel au fournisseur : les prochaines passes s'en "
                "serviront. « Tester l'abonnement » l'éprouve par un appel minimal."
                if type_acces == "abonnement"
                else "Ce fournisseur n'a pas de test documenté : la clé est enregistrée sans "
                "test. Elle sera éprouvée à la première passe.",
            )
        try:
            async with client_vers(libre, DELAI, self.transport) as client:
                reponse = await client.get(point.url, headers={"Authorization": f"Bearer {valeur}"})
        except httpx.HTTPError as erreur:
            if isinstance(erreur.__cause__, AdresseRefusee):
                return Verification(ResultatVerification.INJOIGNABLE, ADRESSE_INTERNE)
            return Verification(
                ResultatVerification.INJOIGNABLE,
                f"Le fournisseur « {nom} » ne répond pas : réessayez plus tard.",
            )
        if reponse.status_code == httpx.codes.OK:
            return Verification(ResultatVerification.VALIDE, "Clé acceptée par le fournisseur.")
        if reponse.status_code in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
            return Verification(
                ResultatVerification.INVALIDE,
                f"Clé refusée par le fournisseur (code {reponse.status_code}) : remplacez-la.",
            )
        if libre and reponse.is_redirect:
            return Verification(ResultatVerification.INJOIGNABLE, REDIRECTION)
        return Verification(
            ResultatVerification.INJOIGNABLE,
            f"Réponse inattendue du fournisseur (code {reponse.status_code}) : réessayez "
            "plus tard.",
        )

    async def modeles(
        self, fournisseur: FournisseurCle, valeur: str
    ) -> tuple[ModeleDecouvert, ...]:
        async with client_vers(fournisseur.libre, DELAI_S, self.transport) as client:
            return await telecharger(fournisseur, valeur, client)
