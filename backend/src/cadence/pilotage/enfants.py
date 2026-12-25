"""Workflows enfants d'un parent qui renouvelle son historique (`continue_as_new`, ADR 0025).

Un enfant ne suit pas son parent : Temporal considère l'exécution renouvelée comme fermée,
applique la politique de fermeture de l'enfant et ne transmettra pas son résultat à la suivante
(https://docs.temporal.io/child-workflows). Avant de se renouveler, le parent **détache** donc
ses enfants (signal `detacher`) :

- l'enfant ignore la demande d'annulation que Temporal lui envoie à la fermeture du parent
  (politique `REQUEST_CANCEL`) et continue ;
- à sa fin, il prévient son parent par signal (`enfant_clos`), quelle que soit l'exécution en
  cours : l'identifiant du parent ne change pas.

`Detachable` donne ce comportement à un enfant ; `Enfant` est la poignée qu'en garde le parent,
la même avant et après.
"""

import asyncio
import contextlib
from collections.abc import Coroutine, Generator, Iterable
from typing import Any

from temporalio import workflow
from temporalio.exceptions import FailureError
from temporalio.workflow import ChildWorkflowHandle, ContinueAsNewError


class Detachable:
    """Enfant qui peut survivre au renouvellement de son parent."""

    _detache = False
    """Le parent s'est renouvelé, ou va le faire : la fin se dit par signal."""
    _annulation_a_ignorer = False
    """L'annulation envoyée à la fermeture du parent n'est pas encore arrivée. Une seule est
    ignorée : une annulation demandée ensuite est appliquée."""

    @workflow.signal(name="detacher")
    def detacher(self) -> None:
        self._detache = self._annulation_a_ignorer = True

    async def _abriter[T](self, deroule: Coroutine[Any, Any, T]) -> T:
        """Mène `deroule` à son terme sans se laisser interrompre par la fermeture du parent."""
        tache = asyncio.create_task(deroule)
        try:
            while True:
                try:
                    resultat = await asyncio.shield(tache)
                except asyncio.CancelledError:
                    if self._annulation_a_ignorer and not tache.done():
                        self._annulation_a_ignorer = False
                        continue
                    tache.cancel()
                    resultat = await tache
                break
        except ContinueAsNewError:
            raise
        except (Exception, asyncio.CancelledError):  # pas `GeneratorExit` : éviction du cache
            await self._prevenir_de_la_fin()
            raise
        await self._prevenir_de_la_fin()
        return resultat

    async def _prevenir_de_la_fin(self) -> None:
        parent = workflow.info().parent
        if not self._detache or parent is None:
            return
        with contextlib.suppress(FailureError):  # parent terminé
            await workflow.get_external_workflow_handle(parent.workflow_id).signal(
                "enfant_clos", workflow.info().workflow_id
            )


class Parent:
    """Workflow qui renouvelle son historique alors que ses enfants continuent."""

    def __init__(self) -> None:
        self._clos: set[str] = set()
        """Enfants détachés dont la fin est connue."""

    @workflow.signal(name="enfant_clos")
    def enfant_clos(self, workflow_id: str) -> None:
        self._clos.add(workflow_id)


class Enfant:
    """Poignée d'un enfant : celle du SDK, ou un identifiant une fois l'enfant détaché."""

    def __init__(
        self,
        parent: Parent,
        workflow_id: str,
        poignee: ChildWorkflowHandle[Any, Any] | None = None,
        arret: tuple[Any, ...] = (),
    ) -> None:
        self.id = workflow_id
        self._parent = parent
        self._poignee = poignee
        self._arret = arret
        """Signal, et son argument, qui arrête l'enfant détaché : Temporal n'accepte qu'une
        demande d'annulation par exécution, et la fermeture du parent l'a consommée."""
        self._arrets: list[asyncio.Task[None]] = []

    @property
    def detache(self) -> bool:
        return self._poignee is None

    def done(self) -> bool:
        if self.id in self._parent._clos:
            return True
        return self._poignee is not None and self._poignee.done()

    async def signal(self, nom: str, *arguments: Any) -> None:
        if self._poignee is not None:
            await self._poignee.signal(nom, args=arguments)
        else:
            await workflow.get_external_workflow_handle(self.id).signal(nom, args=arguments)

    def cancel(self) -> None:
        if self._poignee is not None:
            self._poignee.cancel()
        elif self._arret:
            self._arrets.append(asyncio.create_task(self._arreter()))

    async def _arreter(self) -> None:
        nom, *arguments = self._arret
        try:
            await self.signal(nom, *arguments)
        except FailureError:  # déjà terminé
            self._parent._clos.add(self.id)

    async def detacher(self) -> None:
        if self._poignee is None or self.done():
            return
        try:
            await self._poignee.signal("detacher")
        except FailureError:  # terminé entre-temps
            self._parent._clos.add(self.id)
        self._poignee = None

    async def _attendre(self) -> Any:
        if self._poignee is not None:
            return await self._poignee
        await workflow.wait_condition(self.done)
        return None

    def __await__(self) -> Generator[Any, None, Any]:
        return self._attendre().__await__()


async def detacher(enfants: Iterable[Enfant]) -> None:
    for enfant in enfants:
        await enfant.detacher()
