"""Planification menée par un adaptateur réel (défauts D-P3-4 et D-P3-3 du pilote réel).

Le pilote réel (S-26, passe 3) a montré deux défauts que l'agent simulé masquait :

- **D-P3-4** : les adaptateurs réels (CLI d'abonnement, moteur neutre) traduisaient le
  compte rendu de l'agent par `vers_interface`, qui refusait `type_passe: planification` :
  la critique, pourtant poussée, finissait en `ECHEC`. Ici, l'agent simulé fait le travail
  sur le faux dépôt, mais sa conclusion passe par le chemin des adaptateurs réels : bloc JSON
  entre marqueurs, puis `conclure_cli` (la même fonction que Claude Code et Vibe).
- **D-P3-3** : un refus permanent de GitHub au démarrage (422 : dépôt hors de l'installation
  de l'App « Agents ») était relancé par Temporal une fois par minute, sans fin et sans
  escalade. Ici, le vrai `AdaptateurClaudeCode` reçoit ce refus : la passe se clôt en échec
  et l'escalade Technique nomme la cause et l'action du porteur.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from typing import Any, cast

from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.faux_runner import FauxRunner, execution
from aides.pilotage import Banc, creer_projet_a_planifier, escalades_ouvertes
from cadence.adaptateurs.claude_code import AdaptateurClaudeCode
from cadence.adaptateurs.cli_abonnement import (
    UNITE_COUT_CLI,
    JetonAbonnement,
    Marqueurs,
    ParametresCli,
    SortieCli,
    conclure_cli,
)
from cadence.adaptateurs.compte_rendu import en_bloc, valider
from cadence.adaptateurs.conteneur import AccesDepot
from cadence.adaptateurs.interface import (
    AccesDepotRefuse,
    Capacites,
    EtatPasse,
    OrdreDePasse,
    PoigneePasse,
    ResultatPasse,
)
from cadence.adaptateurs.simule import AdaptateurSimule
from cadence.bac_a_sable.runner import Runner
from cadence.domaine.etats.modele import CategorieEscalade, EtatCompteRendu, TypePasse
from cadence.github.client import message_acces_refuse
from cadence.persistance.modeles import Passe, Plan

DELAI_MAX = 60.0
_ETATS_AGENT = {EtatCompteRendu.TERMINEE: "terminée", EtatCompteRendu.BLOQUEE: "bloquée"}


async def attendre(condition: Callable[[], Awaitable[bool]], delai: float = DELAI_MAX) -> None:
    async with asyncio.timeout(delai):
        while not await condition():
            await asyncio.sleep(0.02)


async def _passes(fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID) -> list[Passe]:
    async with fabrique() as bd:
        plans = select(Plan.id).where(Plan.projet_id == projet_id)
        return list(
            await bd.scalars(select(Passe).where(Passe.plan_id.in_(plans)).order_by(Passe.id))
        )


async def _plan_etat(fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID) -> str:
    async with fabrique() as bd:
        etat = await bd.scalar(
            select(Plan.etat).where(Plan.projet_id == projet_id).order_by(Plan.version.desc())
        )
        return etat or ""


class AgentConclusionCli:
    """Agent simulé pour le travail sur le dépôt, conclusion des adaptateurs réels.

    `resultat` réécrit le compte rendu de l'agent simulé en bloc JSON entre marqueurs (ce que
    rend un agent réel), puis le fait conclure par `conclure_cli`, comme Claude Code et Vibe.
    """

    nom = AdaptateurSimule.nom

    def __init__(self, simule: AdaptateurSimule) -> None:
        self.simule = simule
        self.capacites: Capacites = simule.capacites
        self.types: dict[str, TypePasse] = {}

    async def demarrer(self, ordre: OrdreDePasse) -> PoigneePasse:
        poignee = await self.simule.demarrer(ordre)
        self.types[poignee.reference] = ordre.type_passe
        return poignee

    async def etat(self, poignee: PoigneePasse) -> EtatPasse:
        return await self.simule.etat(poignee)

    async def annuler(self, poignee: PoigneePasse) -> None:
        await self.simule.annuler(poignee)

    async def resultat(self, poignee: PoigneePasse) -> ResultatPasse:
        simule = await self.simule.resultat(poignee)
        cr = simule.compte_rendu
        assert cr is not None
        bloc = en_bloc(
            valider(
                {
                    "type_passe": cr.type_passe.value.lower(),
                    "etat": _ETATS_AGENT[cr.etat],
                    "criteres": [
                        {"code": c, "atteint": True, "preuve": "simulé"}
                        for c in cr.criteres_atteints
                    ],
                    "commits": [c[:40] for c in cr.commits if len(c) >= 7],
                }
            )
        )
        sortie = SortieCli(textes=(f"Fini.\n{bloc}",), quantite=None, unite=UNITE_COUT_CLI)
        issue = conclure_cli(
            "claude_code",
            self.types.get(poignee.reference),
            execution(""),
            0,
            sortie,
            Marqueurs(0),
        )
        assert isinstance(issue, ResultatPasse)
        return issue


async def test_planificateur_reel_conclut_critique_puis_plan(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """D-P3-4 : critique puis plan conclus par le chemin des adaptateurs réels, jusqu'au plan
    proposé. Sur l'ancien code, la passe de critique finissait en `ECHEC` (« type de passe
    « planification » hors de la machine à états ») et une escalade Technique s'ouvrait."""
    banc = Banc(env.client, fabrique)
    banc.agent = cast(Any, AgentConclusionCli(banc.adaptateur))
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: _a_l_etat(fabrique, projet_id, "PROPOSE"))

        # Le workflow ouvre l'escalade de validation *après* avoir proposé le plan, et
        # l'annulation ferme les escalades : on relève l'état avant d'annuler (B1).
        async def validation_ouverte() -> bool:
            return bool(await escalades_ouvertes(fabrique, projet_id))

        await attendre(validation_ouverte)
        escalades = await escalades_ouvertes(fabrique, projet_id)
        await banc.annuler(handle)
    passes = await _passes(fabrique, projet_id)
    assert [p.etat for p in passes] == ["TERMINEE", "TERMINEE"]
    assert [e.categorie for e in escalades] == [CategorieEscalade.VALIDATION_PLAN.value]
    assert "sessions/critique.yaml" in banc.depot.lire_dossier("plan/v1", "sessions")


async def _a_l_etat(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID, etat: str
) -> bool:
    return await _plan_etat(fabrique, projet_id) == etat


async def test_depot_hors_installation_echec_et_escalade_sans_relance_sans_fin(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """D-P3-3 : le vrai `AdaptateurClaudeCode` ne reçoit pas de jeton pour le dépôt (422).
    La passe se clôt en `ECHEC` sans conteneur, une seule demande de jeton est faite, et
    l'escalade Technique dit la cause et l'action du porteur."""
    demandes: list[str] = []

    async def acces_refuse(depot: str) -> AccesDepot:
        demandes.append(depot)
        raise AccesDepotRefuse(message_acces_refuse(depot, 422))

    runner = FauxRunner()
    claude = AdaptateurClaudeCode(
        cast(Runner, runner),
        ParametresCli(image="cadence-passe-claude-code:essai"),
        JetonAbonnement("claude_code", SecretStr("valeur-de-test-claude")),
        acces_refuse,
    )
    claude.nom = AdaptateurSimule.nom  # sous le nom de l'agent choisi par le banc
    banc = Banc(env.client, fabrique, agent=claude)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)

        async def escalade_ouverte() -> bool:
            return bool(await escalades_ouvertes(fabrique, projet_id))

        await attendre(escalade_ouverte)
        # Relevée avant l'annulation, qui ferme les escalades (même course que B1).
        [technique] = await escalades_ouvertes(fabrique, projet_id)
        await banc.annuler(handle)
    assert technique.categorie == CategorieEscalade.TECHNIQUE.value
    assert technique.contexte is not None
    assert "GitHub 422" in technique.contexte
    assert "Action du porteur : ajoutez ce dépôt à l'installation" in technique.contexte
    [passe] = await _passes(fabrique, projet_id)
    assert passe.etat == "ECHEC"
    assert demandes == [banc.depot.nom]
    assert runner.lances == []
