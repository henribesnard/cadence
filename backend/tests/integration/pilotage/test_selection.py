"""Sélection automatique du modèle dans les workflows et en base (session 21).

- Essai négatif de la recette : un seul modèle disponible et une recette à lancer →
  session `BLOQUEE`, escalade qui explique pourquoi ; jamais de recette par le même modèle.
  Après l'ajout d'un second modèle et la réponse du porteur, la recette reprend avec lui.
- L'activité `choisir_modele` lit le catalogue (table `agent`), le modèle imposé, les
  enveloppes du budget et les quotas épuisés ; un modèle hors de tout accès n'est jamais
  pris (réserve R2 de la recette S-20).
- La justification est journalisée et lisible par l'API ; les niveaux sont mis à jour par
  les résultats réels après le verdict.
"""

import asyncio
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import (
    Banc,
    SessionJouet,
    creer_projet,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    passes,
    repondre_a_la_session,
)
from cadence.api.routes.sessions import choix_lu
from cadence.domaine.budgets import GrilleTarifaire, TarifModele
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, Agent, Evenement, Session
from cadence.persistance.repositories import AgentRepository
from cadence.pilotage.activites_budget import ActivitesBudget
from cadence.pilotage.activites_selection import ActivitesSelection
from cadence.pilotage.types import DemandeSelection, ReponseEscalade

DELAI_MAX = 60.0
UNE_SESSION = [SessionJouet("01", "Socle", fichiers=("src/**",))]
NIVEAU_3 = {"developpement": 3, "recette": 3, "planification": 3}


async def attendre(condition: object, delai: float = DELAI_MAX) -> None:
    async with asyncio.timeout(delai):
        while not await condition():  # type: ignore[operator]
            await asyncio.sleep(0.02)


async def ajouter_agent(
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    modele: str,
    fournisseur: str,
    adaptateur: str = "simule",
    **champs: object,
) -> None:
    async with fabrique() as bd, bd.begin():
        await AgentRepository(bd, organisation).ajouter(
            Agent(
                adaptateur=adaptateur,
                fournisseur=fournisseur,
                modele=modele,
                type_acces="cle_api",
                appel_outils=True,
                niveau_par_role=dict(NIVEAU_3),
                **champs,
            )
        )


async def test_un_seul_modele_pour_la_recette_escalade_puis_reprise(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    # Catalogue de l'organisation : un seul modèle (servi par l'agent simulé, sans accès).
    await ajouter_agent(fabrique, organisation, "modele-unique", "fournisseur-a")
    banc = Banc(env.client, fabrique)

    async def bloquee() -> bool:
        return bool(await escalades_ouvertes(fabrique, projet_id, "01"))

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, adaptateur="catalogue")
        await attendre(bloquee)
        assert (await etats_sessions(fabrique, projet_id))["01"] == "BLOQUEE"
        escalade = (await escalades_ouvertes(fabrique, projet_id, "01"))[0]
        assert escalade.categorie == "TECHNIQUE"
        assert escalade.question.startswith("Aucun modèle disponible pour la passe de recette")
        assert escalade.contexte is not None and "RG-02" in escalade.contexte
        assert any("Ajouter une clé" in str(o) for o in escalade.options)
        # Aucune recette n'a été lancée par le modèle qui a développé.
        assert [(p.type, p.modele) for _, p in await passes(fabrique, projet_id)] == [
            ("DEVELOPPEMENT", "modele-unique")
        ]
        # Le porteur ajoute un second modèle, d'un autre fournisseur, et répond.
        await ajouter_agent(fabrique, organisation, "modele-recette", "fournisseur-b")
        await repondre_a_la_session(
            env.client,
            fabrique,
            projet_id,
            "01",
            ReponseEscalade(commentaire="Second modèle ajouté au catalogue."),
        )
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert [(p.type, p.modele) for p in lignes] == [
        ("DEVELOPPEMENT", "modele-unique"),
        ("RECETTE", "modele-recette"),
    ]
    journal = [e for _, e in await evenements(fabrique, projet_id)]
    choix = [e for e in journal if e.type in ("modele.choisi", "modele.aucun_candidat")]
    assert [(e.type, e.donnees["modele"]) for e in choix] == [
        ("modele.choisi", "modele-unique"),
        ("modele.aucun_candidat", None),
        ("modele.choisi", "modele-recette"),
    ]
    dernier = choix_lu(choix[-1])
    assert dernier is not None
    assert dernier.justification.startswith("Modèle retenu : modele-recette")
    assert "Distinct des modèles qui ont développé la session : modele-unique" in (
        dernier.justification
    )
    assert any(e.modele == "modele-unique" and e.motif == "A_DEVELOPPE" for e in dernier.ecartes)
    # Mise à jour continue : la première recette a validé le travail de modele-unique.
    async with fabrique() as bd:
        agents = {
            a.modele: a
            for a in await bd.scalars(select(Agent).where(Agent.organisation_id == organisation))
        }
    assert agents["modele-unique"].taux_validation == Decimal("1.0000")
    assert agents["modele-recette"].taux_validation is None


GRILLE = GrilleTarifaire(
    date(2026, 12, 14),
    Decimal("1.00"),
    {
        "modele-a": TarifModele("mistral", cout_defaut_passe_eur=Decimal("0.50")),
        "modele-b": TarifModele("openrouter", cout_defaut_passe_eur=Decimal("2.00")),
    },
)


async def preparer(
    fabrique: async_sessionmaker[AsyncSession], plafond_a: Decimal | None
) -> tuple[uuid.UUID, uuid.UUID, ActivitesSelection]:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    for modele, fournisseur in (("modele-a", "mistral"), ("modele-b", "openrouter")):
        await ajouter_agent(fabrique, organisation, modele, fournisseur, "moteur_neutre")
    await ajouter_agent(fabrique, organisation, "modele-orphelin", "mistral", "moteur_neutre")
    async with fabrique() as bd, bd.begin():
        for nom, fournisseur, modele, plafond in (
            ("cle-a", "mistral", "modele-a", plafond_a),
            ("cle-b", "openrouter", "modele-b", None),
        ):
            bd.add(
                Acces(
                    id=uuid7(),
                    organisation_id=organisation,
                    projet_id=projet_id,
                    nom=nom,
                    fournisseur=fournisseur,
                    type_acces="cle_api",
                    modeles=[modele],
                    plafond_mensuel_eur=plafond,
                )
            )
    budget = ActivitesBudget(fabrique, GRILLE)
    return projet_id, organisation, ActivitesSelection(fabrique, GRILLE, budget)


def demande(projet_id: uuid.UUID, organisation: uuid.UUID) -> DemandeSelection:
    return DemandeSelection(
        projet_id=projet_id,
        organisation_id=organisation,
        session_numero="01",
        type_passe=TypePasse.DEVELOPPEMENT,
        instant=datetime(2026, 12, 14, 12, tzinfo=UTC),
        adaptateur_projet="catalogue",
    )


async def test_activite_choisir_modele_catalogue_et_budget(
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    projet_id, organisation, activites = await preparer(fabrique, plafond_a=None)
    choix = await activites.choisir_modele(demande(projet_id, organisation))
    assert (choix.modele, choix.adaptateur, choix.acces) == ("modele-a", "moteur_neutre", "cle-a")
    assert not choix.en_attente_budget
    # R2 (S-20) : un modèle du catalogue rattaché à aucun accès n'est jamais pris.
    assert any(e.modele == "modele-orphelin" and e.motif == "SANS_ACCES" for e in choix.ecartes)

    # Quota épuisé signalé par une CLI sur l'accès de modele-a : bascule sur modele-b.
    async with fabrique() as bd, bd.begin():
        bd.add(
            Evenement(
                id=uuid7(),
                organisation_id=organisation,
                projet_id=projet_id,
                type="acces.quota_epuise",
                acteur="vibe",
                donnees={"acces": "cle-a", "horodatage": "2026-12-14T11:30:00+00:00"},
            )
        )
    bascule = await activites.choisir_modele(demande(projet_id, organisation))
    assert bascule.modele == "modele-b"
    assert any(e.motif == "QUOTA_EPUISE" for e in bascule.ecartes)


async def test_activite_choisir_modele_impose_et_budget_epuise(
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    projet_id, organisation, activites = await preparer(fabrique, plafond_a=Decimal("0"))
    # Plafond nul sur cle-a : seul modele-b reste candidat.
    assert (await activites.choisir_modele(demande(projet_id, organisation))).modele == "modele-b"

    # Le porteur impose modele-a : son accès est épuisé, la passe attend le budget (RG-07)
    # au lieu de bloquer la session (escalade Budget du projet, session 08).
    async with fabrique() as bd, bd.begin():
        agent_a = await bd.scalar(
            select(Agent).where(Agent.organisation_id == organisation, Agent.modele == "modele-a")
        )
        session = await bd.scalar(
            select(Session).where(Session.projet_id == projet_id, Session.numero == "01")
        )
        assert agent_a is not None and session is not None
        session.modele_impose = agent_a.id
    impose = await activites.choisir_modele(demande(projet_id, organisation))
    assert impose.modele == "modele-a"
    assert impose.en_attente_budget
    assert "Imposé par le porteur" in impose.justification
