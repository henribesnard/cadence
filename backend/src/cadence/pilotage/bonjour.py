"""Workflow de démonstration : une minuterie durable, puis un message.

Il sert à prouver que l'infrastructure Temporal fonctionne et qu'un workflow démarré
avant l'arrêt du worker se termine après sa relance (session 02). Les workflows
métier arrivent avec la session 06.
"""

from dataclasses import dataclass
from datetime import timedelta

from temporalio import workflow


@dataclass(frozen=True)
class BonjourEntree:
    """Paramètres du workflow : à qui dire bonjour, et après combien de secondes."""

    nom: str
    attente_secondes: float


@workflow.defn(name="BonjourWorkflow")
class BonjourWorkflow:
    """Attend `attente_secondes` (minuterie Temporal), puis renvoie un message."""

    @workflow.run
    async def run(self, entree: BonjourEntree) -> str:
        await workflow.sleep(timedelta(seconds=entree.attente_secondes))
        return f"Bonjour, {entree.nom} !"
