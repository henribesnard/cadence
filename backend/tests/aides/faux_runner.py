"""Faux runner en mémoire pour les tests unitaires des adaptateurs à conteneur."""

import uuid
from dataclasses import dataclass, field

from cadence.bac_a_sable.proxy.regles import RequeteRefusee
from cadence.bac_a_sable.runner import (
    CapaciteAtteinte,
    EtatExecution,
    OrdreExecution,
    ResultatExecution,
)


def execution(
    texte: str, code: int | None = 0, refus: tuple[RequeteRefusee, ...] = ()
) -> ResultatExecution:
    return ResultatExecution(
        passe_id=uuid.uuid4(),
        code_sortie=code,
        delai_depasse=False,
        memoire_depassee=False,
        journaux=texte,
        requetes_refusees=refus,
    )


@dataclass
class FauxRunner:
    """Runner en mémoire : un conteneur par passe, sortie fixée par le test."""

    sorties: list[str] = field(default_factory=list)
    """Journaux rendus par les exécutions successives (une par lancement)."""
    lances: list[OrdreExecution] = field(default_factory=list)
    actifs: dict[uuid.UUID, str] = field(default_factory=dict)
    """Passe → journaux de son conteneur (absent : supprimé)."""
    finis: set[uuid.UUID] = field(default_factory=set)
    capacite_atteinte: int = 0
    supprimes: list[uuid.UUID] = field(default_factory=list)

    async def demarrer(self, ex: OrdreExecution) -> str:
        if ex.passe_id in self.actifs:
            return "existant"
        if self.capacite_atteinte:
            self.capacite_atteinte -= 1
            raise CapaciteAtteinte("plein")
        self.lances.append(ex)
        self.actifs[ex.passe_id] = self.sorties[len(self.lances) - 1]
        return "nouveau"

    def finir(self, passe_id: uuid.UUID) -> None:
        self.finis.add(passe_id)

    async def etat(self, passe_id: uuid.UUID) -> EtatExecution:
        if passe_id not in self.actifs:
            return EtatExecution.ABSENTE
        return EtatExecution.TERMINEE if passe_id in self.finis else EtatExecution.EN_COURS

    async def resultat(self, passe_id: uuid.UUID) -> ResultatExecution:
        return execution(self.actifs[passe_id])

    async def supprimer(self, passe_id: uuid.UUID) -> None:
        self.actifs.pop(passe_id, None)
        self.finis.discard(passe_id)
        self.supprimes.append(passe_id)
