"""Attente d'un accès arrêté, hors des sessions (session 30, recette n° 1 : D1 et D2).

Les sessions attendent leur créneau de `ProjetWorkflow`. La planification et la vérification
finale choisissent leur modèle elles-mêmes : elles attendent ici, avec les minuteries et les
signaux de Temporal, l'heure de reprise ou un changement dans Réglages.
"""

import asyncio
import contextlib
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from cadence.pilotage.commandes import RELECTURE
    from cadence.pilotage.passe import COURTE
    from cadence.pilotage.types import AttenteAcces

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
) -> bool:
    """Attend `condition`, posée par un signal, au plus `limite`. Vrai si c'est la `veille`
    (nom et entrée d'une activité de `commandes`) qui a vu le changement en base : le signal
    s'est perdu pendant une panne de Temporal."""
    if veille is None:
        with contextlib.suppress(TimeoutError):
            await workflow.wait_condition(condition, timeout=limite)
        return False
    nom, entree = veille
    activite = workflow.start_activity(
        nom, entree, start_to_close_timeout=COURTE, retry_policy=RELECTURE
    )
    try:
        with contextlib.suppress(TimeoutError):
            await workflow.wait_condition(lambda: condition() or activite.done(), timeout=limite)
        return activite.done()
    finally:
        activite.cancel()
        await asyncio.gather(activite, return_exceptions=True)
