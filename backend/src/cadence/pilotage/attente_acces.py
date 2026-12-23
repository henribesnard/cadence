"""Attente d'un accès arrêté, hors des sessions (session 30, recette n° 1 : D1 et D2).

Les sessions attendent leur créneau de `ProjetWorkflow`. La planification et la vérification
finale choisissent leur modèle elles-mêmes : elles attendent ici, avec les minuteries et les
signaux de Temporal, l'heure de reprise ou un changement dans Réglages.
"""

from datetime import datetime, timedelta

from cadence.pilotage.types import AttenteAcces

PATCH_ATTENTE = "attente-acces-arrete"
"""Version (`workflow.patched`) : aucune passe hors session sur un accès arrêté. Demandée
seulement quand l'activité rend une `attente`, absente des historiques antérieurs : une
planification déjà commencée respecte donc l'arrêt dès sa passe suivante."""
PATCH_QUOTA_EN_COURS = "quota-epuise-en-cours-de-passe"
"""Quota épuisé pendant une passe hors session : relancée à la reprise, sans question.
Suffixée du numéro de passe : une réponse lue pendant un rejeu ne vaut que pour elle."""

GARDE = timedelta(hours=1)
"""Nouvelle lecture des limites au moins toutes les heures : l'attente peut durer un mois, et
chaque lecture allonge l'historique du workflow."""
ATTENTE_MIN = timedelta(seconds=1)


def delai(attente: AttenteAcces, maintenant: datetime) -> timedelta:
    """Durée jusqu'à la prochaine lecture des limites : l'heure de reprise, ou la garde."""
    if attente.reprise is None:
        return GARDE
    return max(min(GARDE, attente.reprise - maintenant), ATTENTE_MIN)
