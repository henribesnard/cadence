"""Activité des contrôles après passe (`spec` § 3.5, 3.7 ; session 16).

`controler_passe` enchaîne, pour une passe de développement, de correction ou de mise à
jour : lecture du dépôt (`Depot.donnees_controles`), recherche de secrets (gitleaks),
analyse des nouvelles dépendances (osv-scanner), puis les règles pures de
`cadence.controles.regles`. Le bilan est enregistré dans le journal (`passe.controles`) et
rendu au workflow, qui le traduit en événement de la machine à états.

Idempotente : l'événement a un identifiant fixé par le workflow, et un rejeu refait les
mêmes lectures. Les reprises sont celles de Temporal.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity

from cadence.controles.modele import AnalyseDependances, BilanControles, Fuite
from cadence.controles.outils import (
    OutilEnErreur,
    Outils,
    analyser_dependances,
    rechercher_secrets,
)
from cadence.controles.presentation import TYPE_EVENEMENT, en_donnees
from cadence.controles.regles import ARTEFACT_JUNIT_DEFAUT, PLAFOND_DIFF_DEFAUT, evaluer
from cadence.github.depot import Depot
from cadence.pilotage.activites import ActivitesPersistance
from cadence.pilotage.types import ACTEUR_ORCHESTRATEUR, DemandeControles, EcritureEvenement


@dataclass(frozen=True)
class ParametresControles:
    """Réglages des contrôles : outils, plafond de taille du diff et nom de l'artefact JUnit
    (transmis aussi aux prompts de planification, pour que les agents publient le bon)."""

    outils: Outils = field(default_factory=Outils)
    plafond_diff: int = PLAFOND_DIFF_DEFAUT
    artefact_junit: str = ARTEFACT_JUNIT_DEFAUT
    cle_empreintes: bytes = field(default_factory=lambda: os.urandom(32), repr=False)
    """Clé des empreintes de secrets (ADR 0013 § 8). Par défaut, tirée au hasard : une réponse
    « Faux positif vérifié » est alors reposée après un redémarrage du worker."""


class ActivitesControles:
    def __init__(
        self,
        fabrique: async_sessionmaker[AsyncSession],
        depots: Callable[[str], Depot],
        parametres: ParametresControles | None = None,
    ) -> None:
        self.fabrique = fabrique
        self.depots = depots
        self.parametres = parametres or ParametresControles()

    @activity.defn(name="controler_passe")
    async def controler_passe(self, demande: DemandeControles) -> BilanControles:
        outils = self.parametres.outils
        donnees = await self.depots(demande.depot).donnees_controles(
            demande.branche, demande.session_numero
        )
        fuites: tuple[Fuite, ...] | str
        try:
            fuites = await rechercher_secrets(
                [(f.chemin, f.lignes_ajoutees) for f in donnees.fichiers],
                outils,
                self.parametres.cle_empreintes,
            )
        except OutilEnErreur as erreur:
            fuites = str(erreur)
        analyse: AnalyseDependances | str = AnalyseDependances(frozenset(), frozenset())
        if donnees.manifestes:
            try:
                analyse = await analyser_dependances(donnees.manifestes, outils)
            except OutilEnErreur as erreur:
                analyse = str(erreur)
        bilan = evaluer(
            donnees,
            demande.zones,
            demande.session_numero,
            fuites,
            analyse,
            self.parametres.plafond_diff,
            demande.alertes_ecartees,
            demande.fichiers_autorises,
        )
        await self._enregistrer(demande, bilan)
        return bilan

    async def _enregistrer(self, demande: DemandeControles, bilan: BilanControles) -> None:
        """Événement `passe.controles` du journal (ajout seul ; sans effet s'il existe)."""
        ecriture = EcritureEvenement(
            id=demande.evenement_id,
            projet_id=demande.projet_id,
            organisation_id=demande.organisation_id,
            type=TYPE_EVENEMENT,
            acteur=ACTEUR_ORCHESTRATEUR,
            horodatage=demande.horodatage,
            donnees=en_donnees(bilan),
            session_numero=demande.session_numero,
            passe_id=demande.passe_id,
        )
        async with self.fabrique() as bd, bd.begin():
            session_id = await ActivitesPersistance._session_id(
                bd, demande.organisation_id, demande.projet_id, demande.session_numero
            )
            await ActivitesPersistance._inserer_evenement(bd, ecriture, session_id)

    def toutes(self) -> list[Any]:
        return [self.controler_passe]
