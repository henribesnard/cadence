"""Workflows témoins des tests GitHub : ils tiennent l'identifiant d'une session ou d'une
escalade et enregistrent ce qu'ils reçoivent (signaux `ci_changee`, mises à jour `repondre`).
"""

import uuid

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from cadence.pilotage.types import DecisionConsignee, ReponseEscalade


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
