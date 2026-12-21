"""Workflows témoins des tests GitHub : ils tiennent l'identifiant d'une session ou d'une
escalade et enregistrent ce qu'ils reçoivent (signaux `ci_changee`, mises à jour `repondre`).
"""

import uuid

from temporalio import workflow
from temporalio.exceptions import ApplicationError

with workflow.unsafe.imports_passed_through():
    from cadence.pilotage.types import (
        DecisionConsignee,
        DemandeApprobation,
        PlanApprouveResultat,
        ReponseEscalade,
    )


@workflow.defn(name="TemoinSession")
class TemoinSession:
    """Tient l'identifiant d'une session et compte les signaux `ci_changee` reçus."""

    def __init__(self) -> None:
        self.recus = 0
        self.fin = False

    @workflow.signal(name="ci_changee")
    def ci_changee(self) -> None:
        self.recus += 1

    @workflow.signal(name="finir")
    def finir(self) -> None:
        self.fin = True

    @workflow.query(name="recus")
    def nombre(self) -> int:
        return self.recus

    @workflow.run
    async def run(self) -> None:
        await workflow.wait_condition(lambda: self.fin)


@workflow.defn(name="TemoinEscalade")
class TemoinEscalade:
    """Tient l'identifiant d'une escalade et garde les réponses reçues par `repondre`."""

    def __init__(self) -> None:
        self.reponses: list[ReponseEscalade] = []

    @workflow.update(name="repondre")
    async def repondre(self, reponse: ReponseEscalade) -> DecisionConsignee:
        self.reponses.append(reponse)
        return DecisionConsignee(
            uuid.UUID(int=1), "decisions/2026-12-08-x.md", "abc", "B", reponse.auteur
        )

    @workflow.query(name="reponses")
    def lues(self) -> list[ReponseEscalade]:
        return self.reponses

    @workflow.run
    async def run(self) -> None:
        await workflow.wait_condition(lambda: False)


@workflow.defn(name="TemoinPlanification")
class TemoinPlanification:
    """Tient l'identifiant d'une planification ; `approuver` accepte puis refuse."""

    def __init__(self) -> None:
        self.demandes: list[DemandeApprobation] = []
        self.specifications: list[int] = []

    @workflow.signal(name="specification_modifiee")
    def specification_modifiee(self, version: int) -> None:
        self.specifications.append(version)

    @workflow.query(name="specifications")
    def specifications_recues(self) -> list[int]:
        return self.specifications

    @workflow.update(name="approuver")
    async def approuver(self, demande: DemandeApprobation) -> PlanApprouveResultat:
        self.demandes.append(demande)
        if len(self.demandes) > 1:
            raise ApplicationError("Approbation refusée : cycle de dépendances 01 → 02 → 01")
        return PlanApprouveResultat(1, 9, "f" * 40, True)

    @workflow.query(name="demandes")
    def lues(self) -> list[DemandeApprobation]:
        return self.demandes

    @workflow.run
    async def run(self) -> None:
        await workflow.wait_condition(lambda: False)
