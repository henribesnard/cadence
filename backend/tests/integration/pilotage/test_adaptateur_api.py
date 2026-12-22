"""Correction transverse « adaptateur de l'API » (défaut trouvé par le pilote S-26, passe 2).

Un projet créé et mené par l'API (création, spécification, planification, approbation du
plan) doit tourner avec les agents du **catalogue de l'organisation** (ADR 0018), jamais
avec les agents simulés. Le pilote `PiloteTemporal` est celui de la production, sans aucune
substitution : seules les durées d'observation sont raccourcies.

Le catalogue est « réel » au sens de la sélection : deux modèles servis par l'adaptateur
`moteur_neutre`, rattachés chacun à un accès du projet. Le moteur neutre lui-même (OpenHands
dans un conteneur) est remplacé par un espion du même nom, qui note chaque ordre reçu puis
confie le travail à l'agent simulé (seul moyen d'aller au bout sans fournisseur).

Contre-épreuve : avec l'ancien code (l'API ne transmettait pas l'adaptateur, défaut
`simule`), la planification retient `simule-planificateur`, l'espion ne reçoit rien et
l'essai échoue.
"""

import asyncio
import dataclasses
import shutil
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import WorkflowExecutionStatus
from temporalio.service import RPCError
from temporalio.testing import WorkflowEnvironment

from aides.api import FausseIdentite, client_http, configuration_api, connecter
from aides.pilotage import (
    REGLAGES_ESSAI,
    SPECIFICATION_EXEMPLE,
    Banc,
    evenements,
    plan_propose_et_validation_ouverte,
)
from cadence.adaptateurs.interface import EtatPasse, OrdreDePasse, PoigneePasse, ResultatPasse
from cadence.adaptateurs.simule import AdaptateurSimule
from cadence.api.application import creer_application
from cadence.api.pilote import PiloteTemporal
from cadence.controles.outils import Outils
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, Agent, Passe, Plan, Session, Utilisateur
from cadence.persistance.repositories import AgentRepository
from cadence.pilotage.regles import id_planification, id_projet
from cadence.pilotage.types import (
    ADAPTATEUR_SIMULE,
    CATALOGUE_ORGANISATION,
    EntreePlanification,
    EntreeProjet,
)
from integration.conftest import environnement_integration

DELAI_MAX = 60.0
ADAPTATEUR_REEL = "moteur_neutre"
CATALOGUE_REEL = (("devstral-essai", "mistral"), ("large-essai", "fournisseur-b"))
NIVEAU_3 = {"developpement": 3, "recette": 3, "planification": 3}


class AgentEspion:
    """Tient la place du moteur neutre (même nom) : note les ordres, délègue à l'agent
    simulé. Les poignées portent son nom, comme celles d'un vrai moteur neutre."""

    nom = ADAPTATEUR_REEL

    def __init__(self, simule: AdaptateurSimule) -> None:
        self.simule = simule
        self.capacites = simule.capacites
        self.ordres: list[OrdreDePasse] = []

    def _simule(self, poignee: PoigneePasse) -> PoigneePasse:
        return dataclasses.replace(poignee, adaptateur=AdaptateurSimule.nom)

    async def demarrer(self, ordre: OrdreDePasse) -> PoigneePasse:
        if all(o.passe_id != ordre.passe_id for o in self.ordres):
            self.ordres.append(ordre)
        poignee = await self.simule.demarrer(ordre)
        return dataclasses.replace(poignee, adaptateur=self.nom)

    async def etat(self, poignee: PoigneePasse) -> EtatPasse:
        return await self.simule.etat(self._simule(poignee))

    async def annuler(self, poignee: PoigneePasse) -> None:
        await self.simule.annuler(self._simule(poignee))

    async def resultat(self, poignee: PoigneePasse) -> ResultatPasse:
        return await self.simule.resultat(self._simule(poignee))

    async def cout_courant(self, poignee: PoigneePasse) -> Decimal:
        return await self.simule.cout_courant(self._simule(poignee))


class PiloteDeProduction(PiloteTemporal):
    """`PiloteTemporal` tel quel ; seules les durées d'observation sont celles des essais.
    Il ne touche **pas** à l'adaptateur : c'est l'API qui le choisit."""

    def __init__(self, *arguments: object) -> None:
        super().__init__(*arguments)  # type: ignore[arg-type]
        self.planifications: list[EntreePlanification] = []
        self.projets: list[EntreeProjet] = []

    async def demarrer_planification(self, entree: EntreePlanification) -> bool:
        self.planifications.append(entree)
        return await super().demarrer_planification(
            dataclasses.replace(entree, reglages=REGLAGES_ESSAI)
        )

    async def demarrer_projet(self, entree: EntreeProjet) -> bool:
        self.projets.append(entree)
        return await super().demarrer_projet(dataclasses.replace(entree, reglages=REGLAGES_ESSAI))


def outils_absents() -> list[str]:
    """Outils des contrôles après passe introuvables sur le `PATH` (défaut R4 du pilote)."""
    outils = Outils()
    return [nom for nom in (outils.gitleaks, outils.osv_scanner) if shutil.which(nom) is None]


def exiger_outils_des_controles() -> None:
    """Sans gitleaks ni osv-scanner, les contrôles sont relancés jusqu'au délai de l'essai :
    on échoue tout de suite en nommant l'outil manquant (jamais un saut de test)."""
    if absents := outils_absents():
        pytest.fail(
            f"outil(s) des contrôles introuvable(s) sur le PATH : {', '.join(absents)} "
            "(installez-les aux versions de la CI, voir docs/DEVELOPPEMENT.md)",
            pytrace=False,
        )


def test_outil_manquant_nomme(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert outils_absents() == ["gitleaks", "osv-scanner"]
    with pytest.raises(pytest.fail.Exception, match="gitleaks, osv-scanner"):
        exiger_outils_des_controles()


async def attendre(condition: Callable[[], Awaitable[bool]], delai: float = DELAI_MAX) -> None:
    async with asyncio.timeout(delai):
        while not await condition():
            await asyncio.sleep(0.05)


async def _catalogue_reel(
    fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID, projet_id: uuid.UUID
) -> None:
    """Catalogue de l'organisation et accès du projet, comme après `cadence-catalogue` et
    l'écran Réglages : deux modèles du moteur neutre, chacun rattaché à une clé."""
    async with fabrique() as bd, bd.begin():
        for modele, fournisseur in CATALOGUE_REEL:
            await AgentRepository(bd, organisation).ajouter(
                Agent(
                    adaptateur=ADAPTATEUR_REEL,
                    fournisseur=fournisseur,
                    modele=modele,
                    type_acces="cle_api",
                    appel_outils=True,
                    niveau_par_role=dict(NIVEAU_3),
                )
            )
            bd.add(
                Acces(
                    id=uuid7(),
                    organisation_id=organisation,
                    projet_id=projet_id,
                    nom=f"cle-{modele}",
                    fournisseur=fournisseur,
                    type_acces="cle_api",
                    modeles=[modele],
                )
            )


@asynccontextmanager
async def _api(
    pilote: PiloteTemporal, fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> AsyncIterator[httpx.AsyncClient]:
    application: FastAPI = creer_application(
        configuration_api(environnement_integration(), organisation),
        pilote=pilote,
        fabrique=fabrique,
        identite=FausseIdentite(),
    )
    async with fabrique() as bd, bd.begin():
        bd.add(Utilisateur(organisation_id=organisation, login="porteur", role="ADMIN"))
    async with client_http(application) as client:
        await connecter(client, "porteur")
        yield client


async def _passes(fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID) -> list[Passe]:
    """Passes de planification (par le plan) et de session du projet."""
    plans = select(Plan.id).where(Plan.projet_id == projet_id)
    sessions = select(Session.id).where(Session.projet_id == projet_id)
    async with fabrique() as bd:
        return list(
            await bd.scalars(
                select(Passe)
                .where(or_(Passe.plan_id.in_(plans), Passe.session_id.in_(sessions)))
                .order_by(Passe.id)
            )
        )


async def _arreter(env: WorkflowEnvironment, *ids: str) -> None:
    for workflow_id in ids:
        handle = env.client.get_workflow_handle(workflow_id)
        try:
            if (await handle.describe()).status == WorkflowExecutionStatus.RUNNING:
                await handle.terminate("fin de l'essai")
        except RPCError:
            pass


async def test_projet_cree_par_l_api_n_utilise_jamais_les_agents_simules(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    exiger_outils_des_controles()
    organisation = uuid7()
    banc = Banc(env.client, fabrique)
    espion = AgentEspion(AdaptateurSimule(banc.depot, banc.scenario))
    banc.adaptateurs = {ADAPTATEUR_REEL: espion}
    banc.depot.ecrire_sur_main(
        "spec/SPECIFICATION.md", SPECIFICATION_EXEMPLE.read_text(encoding="utf-8")
    )
    pilote = PiloteDeProduction(banc.client, banc.file, None)
    projet_id: uuid.UUID | None = None
    async with banc.worker(), _api(pilote, fabrique, organisation) as api:
        # 1. Projet et spécification déclarés par l'API ; catalogue réel de l'organisation.
        cree = await api.post("/projets", json={"nom": "Carnet de notes", "depot": banc.depot.nom})
        assert cree.status_code == 201, cree.text
        projet_id = uuid.UUID(cree.json()["id"])
        await _catalogue_reel(fabrique, organisation, projet_id)
        spec = await api.post(f"/projets/{projet_id}/specification", json={"commit_sha": "a" * 40})
        assert spec.status_code == 201, spec.text

        # 2. Planification lancée par l'API : catalogue de l'organisation.
        lancee = await api.post(f"/projets/{projet_id}/planification")
        assert lancee.json() == {"demarree": True}
        assert [e.adaptateur for e in pilote.planifications] == [CATALOGUE_ORGANISATION]

        async def plan_propose() -> bool:
            reponse = await api.get(f"/projets/{projet_id}/plan")
            return reponse.status_code == 200 and reponse.json()["etat"] == "PROPOSE"

        await attendre(plan_propose)
        # Approuver avant l'ouverture de la validation serait refusé (« Aucun plan proposé »).
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))

        # 3. Approbation par l'API : la planification démarre le pilotage du projet,
        # avec la même source d'agents ; on attend la recette de la première session.
        approuve = await api.post(f"/projets/{projet_id}/plan/approuver")
        assert approuve.status_code == 200, approuve.text
        assert approuve.json()["pilotage_demarre"] is True

        async def recette_lancee() -> bool:
            return any(o.type_passe is TypePasse.RECETTE for o in espion.ordres)

        await attendre(recette_lancee)
        await _arreter(env, id_projet(projet_id), id_planification(projet_id))

    assert projet_id is not None
    # Toutes les passes (planification, développement, recette) ont été confiées à
    # l'adaptateur réel, avec un modèle du catalogue de l'organisation.
    modeles_reels = {m for m, _ in CATALOGUE_REEL}
    types = {o.type_passe for o in espion.ordres}
    assert {TypePasse.PLANIFICATION, TypePasse.DEVELOPPEMENT, TypePasse.RECETTE} <= types
    assert {o.modele for o in espion.ordres} <= modeles_reels
    # L'agent simulé n'a jamais été appelé sous son propre nom (seulement par l'espion).
    passes = await _passes(fabrique, projet_id)
    assert passes and {p.modele for p in passes} <= modeles_reels
    assert {p.id for p in passes} == {o.passe_id for o in espion.ordres}
    # Journal : aucun choix d'un agent `simule-*`, aucun adaptateur `simule`.
    choix = [e for _, e in await evenements(fabrique, projet_id) if e.type == "modele.choisi"]
    assert choix
    for evenement in choix:
        assert not str(evenement.donnees["modele"]).startswith(f"{ADAPTATEUR_SIMULE}-")
        assert evenement.donnees["adaptateur"] == ADAPTATEUR_REEL
    assert all(e.adaptateur == CATALOGUE_ORGANISATION for e in pilote.planifications)
