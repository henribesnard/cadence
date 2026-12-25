"""Attente d'un accès arrêté, hors des sessions (session 30, recette n° 1 : D1 et D2).

Les sessions attendent leur créneau de `ProjetWorkflow`. La planification et la vérification
finale choisissent leur modèle elles-mêmes : elles attendent ici, avec les minuteries et les
signaux de Temporal, l'heure de reprise ou un changement dans Réglages.
"""

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from temporalio import workflow
from temporalio.exceptions import ActivityError, is_cancelled_exception

with workflow.unsafe.imports_passed_through():
    from cadence.pilotage.commandes import RELECTURE
    from cadence.pilotage.passe import COURTE, RELANCES
    from cadence.pilotage.types import AnnonceAttente, AttenteAcces

PATCH_ATTENTE = "attente-acces-arrete"
"""Version (`workflow.patched`) : aucune passe hors session sur un accès arrêté. Demandée
seulement quand l'activité rend une `attente`, absente des historiques antérieurs : une
planification déjà commencée respecte donc l'arrêt dès sa passe suivante."""
PATCH_QUOTA_EN_COURS = "quota-epuise-en-cours-de-passe"
"""Quota épuisé pendant une passe hors session : relancée à la reprise, sans question.
Suffixée du numéro de passe : une réponse lue pendant un rejeu ne vaut que pour elle."""

PATCH_VEILLE = "veille-en-base"
"""Suffixé du rang de l'attente : la base est relue pendant l'attente (RP-22, ADR 0025)."""

GARDE = timedelta(hours=1)
"""Nouvelle lecture des limites au moins toutes les heures : l'attente peut durer un mois, et
chaque lecture allonge l'historique du workflow (une quinzaine d'événements)."""
GARDE_VEILLEE = timedelta(hours=6)
"""La même, quand une veille guette déjà les réglages : moins de 90 événements par jour au
lieu de 360, soit environ un an et sept mois d'attente avant la limite de Temporal."""
ATTENTE_MIN = timedelta(seconds=1)

ATTENTE_LONGUE = timedelta(minutes=30)
"""Au-delà, le porteur est prévenu, une seule fois par attente (RP-24)."""
PATCH_ANNONCE = "annonce-attente"
"""Suffixé du rang de l'attente : une attente longue déjà rejouée n'annonce rien."""
ANNONCE_MAX = timedelta(minutes=5)


class Annonce:
    """L'avertissement d'une attente hors session : au plus un, quand elle dure."""

    def __init__(self, projet_id: UUID, organisation_id: UUID, fuseau: str, quoi: str) -> None:
        self._ref = (projet_id, organisation_id)
        self._fuseau = fuseau
        self._quoi = quoi
        self._depuis = workflow.now()
        self._faite = False

    def pendant(
        self, attente: AttenteAcces, rang: int, nouvel_id: Callable[[], UUID]
    ) -> tuple[timedelta, Callable[[], Awaitable[bool]]] | None:
        """Quand et comment prévenir pendant `attendre` ; rien si c'est fait."""
        if self._faite:
            return None
        reste = max(self._depuis + ATTENTE_LONGUE - workflow.now(), ATTENTE_MIN)
        return reste, lambda: self.dire(attente, rang, nouvel_id)

    async def dire(self, attente: AttenteAcces, rang: int, nouvel_id: Callable[[], UUID]) -> bool:
        """Prévient. Faux dans un historique antérieur : l'attente s'arrête alors là où elle
        s'arrêtait, pour rejouer les mêmes commandes."""
        self._faite = True
        if not workflow.patched(f"{PATCH_ANNONCE}-{rang}"):
            return False
        try:
            await workflow.execute_activity(
                "annoncer_attente",
                AnnonceAttente(
                    *self._ref,
                    nouvel_id(),
                    (f"{self._quoi} : {attente.texte}",),
                    self._depuis,
                    attente.reprise,
                    workflow.now(),
                    self._fuseau,
                ),
                start_to_close_timeout=COURTE,
                schedule_to_close_timeout=ANNONCE_MAX,
                retry_policy=RELANCES,
            )
        except ActivityError as erreur:
            if is_cancelled_exception(erreur):
                raise
            # Une messagerie en panne ne retient pas le travail ; l'échec est au journal.
        return True


def delai(attente: AttenteAcces, maintenant: datetime, veille: bool = False) -> timedelta:
    """Durée jusqu'à la prochaine lecture des limites : l'heure de reprise, ou la garde."""
    garde = GARDE_VEILLEE if veille else GARDE
    if attente.reprise is None:
        return garde
    return max(min(garde, attente.reprise - maintenant), ATTENTE_MIN)


async def attendre(
    condition: Callable[[], bool],
    veille: tuple[str, Any] | None,
    limite: timedelta | None = None,
    prevenir: tuple[timedelta, Callable[[], Awaitable[bool]]] | None = None,
) -> bool:
    """Attend `condition`, posée par un signal, au plus `limite`. Vrai si c'est la `veille`
    (nom et entrée d'une activité de `commandes`) qui a vu le changement en base : le signal
    s'est perdu pendant une panne de Temporal.

    `prevenir` (échéance, annonce) : le porteur est averti pendant la même attente. Ni la veille
    ni la lecture des limites ne sont relancées pour cela : l'historique s'allonge à peine."""
    activite = None
    if veille is not None:
        nom, entree = veille
        activite = workflow.start_activity(
            nom, entree, start_to_close_timeout=COURTE, retry_policy=RELECTURE
        )

    def vue() -> bool:
        return activite is not None and activite.done()

    async def finie(duree: timedelta | None) -> bool:
        with contextlib.suppress(TimeoutError):
            await workflow.wait_condition(lambda: condition() or vue(), timeout=duree)
            return True
        return False

    try:
        if prevenir is not None and (limite is None or prevenir[0] < limite):
            echeance, annoncer = prevenir
            fin = workflow.now() + limite if limite is not None else None
            if await finie(echeance) or not await annoncer():
                return vue()
            if fin is not None:
                limite = fin - workflow.now()
                if limite <= timedelta(0):
                    return vue()
        await finie(limite)
        return vue()
    finally:
        if activite is not None:
            activite.cancel()
            await asyncio.gather(activite, return_exceptions=True)
