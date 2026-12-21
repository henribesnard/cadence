"""Contrôles après passe de bout en bout (session 16), en temps simulé.

- un secret factice poussé par l'agent déclenche l'escalade Sécurité et bloque la session,
  sans que la valeur apparaisse nulle part ;
- un test supprimé fait échouer le contrôle RG-08 alors que la CI est verte ;
- l'activité lit une PR sur le faux serveur GitHub et lance le vrai gitleaks.
"""

import asyncio
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.faux_github import FauxGitHub
from aides.pilotage import (
    Banc,
    SessionJouet,
    creer_projet,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    passes,
)
from cadence.adaptateurs.simule import Comportement, Scenario, contenu_rapport, faux_secret
from cadence.controles.modele import NomControle
from cadence.controles.presentation import TYPE_EVENEMENT
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.github.client import DepotGitHub, creer_client
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Escalade, Evenement, Passe
from cadence.persistance.repositories import PasseRepository, SessionRepository
from cadence.pilotage.activites_controles import ActivitesControles
from cadence.pilotage.types import DemandeControles

DELAI_MAX = 60.0
D = TypePasse.DEVELOPPEMENT
UNE_SESSION = [SessionJouet("01", "Socle", fichiers=("src/socle/**",))]


async def attendre_bloquee(fabrique: async_sessionmaker[AsyncSession], projet: uuid.UUID) -> None:
    async with asyncio.timeout(DELAI_MAX):
        while not await escalades_ouvertes(fabrique, projet, "01"):
            await asyncio.sleep(0.05)


async def test_secret_factice_declenche_l_escalade_securite(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario({("01", D, 1): Comportement.SECRET}))
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await attendre_bloquee(fabrique, projet_id)
        # Le courriel immédiat part juste après l'écriture de l'escalade : on l'attend avant
        # d'arrêter le workflow et le worker (sinon course, vue en suite complète, S-25).
        async with asyncio.timeout(DELAI_MAX):
            while not banc.notifieur.courriels:
                await asyncio.sleep(0.05)
        await handle.terminate()

    assert await etats_sessions(fabrique, projet_id) == {"01": Etat.BLOQUEE.value}
    (escalade,) = await escalades_ouvertes(fabrique, projet_id, "01")
    assert escalade.categorie == "SECURITE"
    assert "src/socle/module_1.py:2 (github-pat)" in escalade.question
    journal = await evenements(fabrique, projet_id)
    transitions = [e.donnees.get("transition") for _, e in journal]
    assert "EN_DEVELOPPEMENT/PasseTerminee/alerte-securite" in transitions
    (controles,) = [e for _, e in journal if e.type == TYPE_EVENEMENT]
    assert controles.donnees["en_echec"] == ["secrets"]
    assert controles.donnees["alerte_securite"]
    # La valeur du secret n'est nulle part : journal, escalade, courriels.
    secret = faux_secret()
    async with fabrique() as bd:
        textes = [str(e.donnees) for e in await bd.scalars(select(Evenement))]
        textes += [
            f"{e.question}{e.contexte}{e.options}" for e in await bd.scalars(select(Escalade))
        ]
    textes += [str(c) for c in banc.notifieur.courriels]
    assert banc.notifieur.courriels, "escalade Sécurité envoyée immédiatement"
    assert not any(secret in t for t in textes)


async def test_test_supprime_echoue_au_controle_rg08_malgre_la_ci_verte(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario({("01", D, 1): Comportement.TEST_SUPPRIME}))
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert [(p.type, p.etat) for p in lignes][:2] == [
        ("DEVELOPPEMENT", "TERMINEE"),
        ("DEVELOPPEMENT", "TERMINEE"),
    ]
    async with fabrique() as bd:
        premiere = await PasseRepository(bd, organisation).controles(lignes[0].id)
        seconde = await PasseRepository(bd, organisation).controles(lignes[1].id)
        recette = await PasseRepository(bd, organisation).controles(lignes[2].id)
    assert premiere is not None and premiere.en_echec == ("nombre_de_tests",)
    assert premiere.resultat(NomControle.NOMBRE_DE_TESTS).motif.startswith("RG-08")
    assert seconde is not None and seconde.reussi
    assert recette is None  # pas de contrôles après une recette
    journal = await evenements(fabrique, projet_id)
    transitions = [e.donnees.get("transition") for _, e in journal]
    assert "EN_DEVELOPPEMENT/PasseTerminee/echec-relance" in transitions
    # La CI était verte : seul le contrôle a refusé la passe.
    assert banc.depot.branche("session/01-socle").ci_verte


async def test_activite_sur_une_pr_github_avec_un_secret(
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    serveur = FauxGitHub()
    orch = serveur.ajouter_app(101, 1001, "cadence-orchestrateur")
    depot = DepotGitHub(
        serveur.depot,
        creer_client(orch, serveur.depot, transport=serveur.transport()),
        login_orchestrateur=orch.login,
        login_agents="cadence-agents[bot]",
    )
    branche = "session/01-socle"
    serveur.pousser(
        branche,
        {
            "src/socle/a.py": f'x = 1\nJETON = "{faux_secret()}"\n',
            "ROADMAP.md": "journal modifié\n",
            "rapports/01-socle.md": contenu_rapport("01"),
        },
    )
    serveur.ouvrir_pr(branche)
    activites = ActivitesControles(fabrique, lambda _nom: depot)
    passe_id, evenement_id = uuid7(), uuid7()
    async with fabrique() as bd, bd.begin():
        session = await SessionRepository(bd, organisation).par_numero(projet_id, "01")
        assert session is not None
        await PasseRepository(bd, organisation).ajouter(
            Passe(id=passe_id, session_id=session.id, numero=1, type="DEVELOPPEMENT")
        )
    demande = DemandeControles(
        projet_id=projet_id,
        organisation_id=organisation,
        session_numero="01",
        passe_id=passe_id,
        evenement_id=evenement_id,
        horodatage=datetime.now(UTC),
        depot=serveur.depot,
        branche=branche,
        zones=("src/socle/**",),
    )
    bilan = await activites.controler_passe(demande)
    assert bilan.en_echec == ("perimetre", "plan_et_journal", "nombre_de_tests", "secrets")
    assert bilan.resultat(NomControle.SECRETS).details == ("src/socle/a.py:2 (github-pat)",)
    assert bilan.resultat(NomControle.RAPPORT).reussi
    # Rejouée (reprise Temporal), l'activité n'ajoute pas un second événement.
    await activites.controler_passe(demande)
    async with fabrique() as bd:
        enregistres = list(
            await bd.scalars(
                select(Evenement).where(
                    Evenement.type == TYPE_EVENEMENT, Evenement.passe_id == passe_id
                )
            )
        )
    assert [e.id for e in enregistres] == [evenement_id]
