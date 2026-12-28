"""Quotas par accès et par modèle dans les workflows, en temps simulé (session 30)."""

import asyncio
import json
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import Client
from temporalio.testing import WorkflowEnvironment

from aides.faux_runner import FauxRunner
from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    SessionJouet,
    creer_projet,
    etats_sessions,
    evenements,
    passes,
)
from cadence.adaptateurs.claude_code import AdaptateurClaudeCode
from cadence.adaptateurs.cli_abonnement import JetonAbonnement, ParametresCli
from cadence.adaptateurs.conteneur import AccesDepot
from cadence.adaptateurs.simule import Scenario
from cadence.bac_a_sable.runner import ResultatExecution, Runner
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    Acces,
    Agent,
    Cout,
    Evenement,
    ListeModeles,
    Passe,
    ReleveForfait,
)
from cadence.pilotage.essai_acces import EssaiAccesWorkflow
from cadence.pilotage.types import EntreeEssaiAcces
from integration.pilotage.test_budgets import (
    DEUX_SESSIONS,
    GRILLE_GRATUITE,
    attendre,
    laisser_tourner,
    regler_budget,
)
from unitaires.adaptateurs.test_forfait import journaux

D = Decimal
RECETTES = ["simule-recette-a", "simule-recette-b", "simule-recette-c"]
UNE_REQUETE = Scenario(quota_par_passe=(D(1), "requetes"))
GARDE_ESPACEE = replace(REGLAGES_ESSAI, intervalle_ordonnancement=timedelta(hours=3))
"""Tours de garde 3 h et 6 h après l'arrêt, donc loin d'une reprise à 5 h : seule l'heure
annoncée peut faire repartir le projet à temps."""


def abonnement(quotas: list[dict[str, Any]], modeles: list[str]) -> dict[str, Any]:
    return {
        "nom": "vibe",
        "fournisseur": "mistral",
        "type_acces": "abonnement",
        "modeles": modeles,
        "quotas": quotas,
    }


async def du_type(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID, type_: str
) -> list[Evenement]:
    return [e for _, e in await evenements(fabrique, projet_id) if e.type == type_]


async def test_arret_a_80_pour_cent_puis_reprise_seule_a_l_heure_annoncee(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Critère 1. Limite de 1,25 requête sur 5 h, arrêt à
    80 % : la première recette l'atteint, la seconde attend ; les développements (autre accès)
    ne sont pas gênés ; tout repart à l'heure journalisée, sans action du porteur."""
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    quota = {"unite": "requetes", "limite": "1.25", "fenetre": "HEURE", "nb": 5, "arret": "80"}
    await regler_budget(fabrique, projet_id, organisation, acces=(abonnement([quota], RECETTES),))
    banc = Banc(env.client, fabrique, scenario=UNE_REQUETE, grille=GRILLE_GRATUITE)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, GARDE_ESPACEE, parallelisme_max=1)

        async def arrete() -> bool:
            etats = await etats_sessions(fabrique, projet_id)
            return sorted(etats.values()) == ["EN_RECETTE", "FUSIONNEE"] and bool(
                await du_type(fabrique, projet_id, "acces.arrete")
            )

        await attendre(arrete)
        await laisser_tourner(env, heures=2)
        [arret] = await du_type(fabrique, projet_id, "acces.arrete")
        nb_pendant = len(await passes(fabrique, projet_id))
        assert await du_type(fabrique, projet_id, "acces.repris") == []
        await laisser_tourner(env, heures=4)
        await asyncio.wait_for(handle.result(), 60)

    assert nb_pendant == 3
    assert arret.donnees["acces"] == "vibe" and arret.donnees["source"] == "MESURE"
    assert (arret.donnees["consomme"], arret.donnees["arret"]) == ("1.0000", "80")
    reprise = datetime.fromisoformat(arret.donnees["reprise"])
    assert len(await du_type(fabrique, projet_id, "acces.repris")) >= 1
    liste = [p for _, p in await passes(fabrique, projet_id) if p.type == "RECETTE"]
    premiere, seconde = sorted(liste, key=lambda p: p.debut or datetime.max.replace(tzinfo=UTC))
    assert premiere.fin is not None and seconde.debut is not None
    # La fenêtre glissante se libère 5 h après la dépense ; la passe repart dans la minute
    # suivante, pas au tour de garde (une heure plus tard, `GARDE_ESPACEE`).
    assert timedelta(0) <= seconde.debut - reprise < timedelta(minutes=1)
    assert sorted((await etats_sessions(fabrique, projet_id)).values()) == ["FUSIONNEE"] * 2


@pytest.mark.parametrize("reprise_pendant_l_arret", [False, True])
async def test_worker_redemarre_pendant_l_attente(
    client: Client,
    fabrique: async_sessionmaker[AsyncSession],
    reprise_pendant_l_arret: bool,
) -> None:
    """Serveur Temporal réel : le worker s'arrête pendant l'attente d'une reprise publiée par
    le fournisseur, puis revient, avant ou après l'heure. L'arrêt et la reprise ne sont
    journalisés qu'une fois et le projet va à son terme (tour de garde : 7 min)."""
    projet_id, organisation = await creer_projet(
        fabrique, [SessionJouet("01", "Socle", fichiers=("src/a/**",))]
    )
    quota = {"mode": "FORFAIT", "fenetre": "HEURE", "nb": 5, "arret": "80"}
    acces = abonnement([quota], ["simule-dev-a", "simule-dev-b", "simule-dev-c"])
    await regler_budget(fabrique, projet_id, organisation, acces=(acces,))
    reprise = datetime.now(UTC) + timedelta(seconds=8)
    async with fabrique() as bd, bd.begin():
        acces_id = await bd.scalar(select(Acces.id).where(Acces.projet_id == projet_id))
        bd.add(
            ReleveForfait(
                organisation_id=organisation,
                projet_id=projet_id,
                acces_id=acces_id,
                fenetre="HEURE",
                nb=5,
                taux=D(85),
                reinitialisation=reprise,
                releve_le=datetime.now(UTC),
                source="claude_code",
            )
        )
    banc = Banc(client, fabrique, grille=GRILLE_GRATUITE)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def arrete() -> bool:
            return bool(await du_type(fabrique, projet_id, "acces.arrete"))

        await attendre(arrete)
        assert await passes(fabrique, projet_id) == []
    if reprise_pendant_l_arret:
        await asyncio.sleep(max(0.0, (reprise - datetime.now(UTC)).total_seconds()) + 1)
    async with banc.worker():
        await asyncio.wait_for(handle.result(), 60)
    [arret] = await du_type(fabrique, projet_id, "acces.arrete")
    assert (arret.donnees["source"], arret.donnees["consomme"]) == ("PUBLIE", "85.00")
    assert datetime.fromisoformat(arret.donnees["reprise"]) == reprise
    assert len(await du_type(fabrique, projet_id, "acces.repris")) == 1
    premiere = min(p.debut for _, p in await passes(fabrique, projet_id) if p.debut is not None)
    assert premiere >= reprise


async def test_une_limite_sur_un_modele_laisse_les_autres_modeles(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Critère 3 : le modèle à sa limite est arrêté, l'accès continue avec les autres."""
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    quotas = [
        {"unite": "requetes", "limite": "1", "fenetre": "MOIS", "modele": "simule-recette-a"},
    ]
    await regler_budget(fabrique, projet_id, organisation, acces=(abonnement(quotas, RECETTES),))
    banc = Banc(env.client, fabrique, scenario=UNE_REQUETE, grille=GRILLE_GRATUITE)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, parallelisme_max=1)
        await asyncio.wait_for(handle.result(), 60)
    recettes = [
        (p.compte_rendu or {}).get("agent")
        for _, p in await passes(fabrique, projet_id)
        if p.type == "RECETTE"
    ]
    assert recettes.count("simule-recette-a") <= 1 and len(recettes) == 2
    arretes = await du_type(fabrique, projet_id, "acces.arrete")
    assert {e.donnees["modele"] for e in arretes} <= {"simule-recette-a"}


async def test_une_passe_en_cours_au_seuil_va_a_son_terme(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    quota = {"unite": "requetes", "limite": "1", "fenetre": "MOIS"}
    acces = abonnement([quota], ["simule-dev-a", "simule-dev-b", "simule-dev-c"])
    await regler_budget(fabrique, projet_id, organisation, acces=(acces,))
    banc = Banc(env.client, fabrique, scenario=UNE_REQUETE, grille=GRILLE_GRATUITE)
    async with banc.worker():
        await banc.demarrer(projet_id, organisation, parallelisme_max=2)

        async def deux_developpements() -> bool:
            liste = [p for _, p in await passes(fabrique, projet_id) if p.type == "DEVELOPPEMENT"]
            return len(liste) == 2 and all(p.etat != "EN_COURS" for p in liste)

        await attendre(deux_developpements)
        liste = [p for _, p in await passes(fabrique, projet_id) if p.type == "DEVELOPPEMENT"]
    assert [p.etat for p in liste] == ["TERMINEE", "TERMINEE"]


# --- Essai d'un accès ----------------------------------------------------------------------

JETON = "jeton-fictif-S30-jamais-visible"


class RunnerEssai(FauxRunner):
    async def executer(self, ordre: Any) -> ResultatExecution:
        await self.demarrer(ordre)
        fini = await self.resultat(ordre.passe_id)
        await self.supprimer(ordre.passe_id)
        return fini


async def _aucun_depot(_: str) -> AccesDepot:
    raise AssertionError("un essai ne demande aucun accès au dépôt")


def _sortie(*objets: dict[str, Any]) -> str:
    return journaux("\n".join(json.dumps(o) for o in objets).encode())


REUSSI = _sortie(
    {
        "type": "rate_limit_event",
        "rate_limit_info": {
            "status": "allowed_warning",
            "rateLimitType": "five_hour",
            "utilization": 0.42,
            "resetsAt": 4102444800,
        },
    },
    {"type": "result", "is_error": False, "result": "OK", "total_cost_usd": 0.0245},
)
EPUISE = _sortie(
    {
        "type": "result",
        "is_error": True,
        "api_error_status": 429,
        "total_cost_usd": 0,
        "result": "You've hit your weekly limit · resets 3pm (UTC)",
    }
)
REFUSE = _sortie(
    {
        "type": "result",
        "is_error": True,
        "api_error_status": 401,
        "total_cost_usd": 0,
        "result": f"Failed to authenticate. API Error: 401 {JETON}",
    }
)


@pytest.mark.parametrize(
    ("sortie", "issue", "nb_couts"),
    [(REUSSI, "VALIDE", 1), (EPUISE, "QUOTA_EPUISE", 0), (REFUSE, "INVALIDE", 0)],
)
async def test_essai_d_un_abonnement_range_et_sans_secret(
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
    sortie: str,
    issue: str,
    nb_couts: int,
) -> None:
    projet_id, organisation = await creer_projet(fabrique, [SessionJouet("01", "Socle")])
    acces_id = uuid7()
    async with fabrique() as bd, bd.begin():
        bd.add(
            Acces(
                id=acces_id,
                organisation_id=organisation,
                projet_id=projet_id,
                nom="claude",
                fournisseur="anthropic",
                type_acces="abonnement",
                modeles=["modele-abo"],
            )
        )
        bd.add(
            Agent(
                organisation_id=organisation,
                adaptateur="claude_code",
                fournisseur="anthropic",
                modele="modele-abo",
                type_acces="abonnement",
            )
        )
    runner = RunnerEssai(sorties=[sortie])
    cli = AdaptateurClaudeCode(
        cast(Runner, runner),
        ParametresCli(image="image:essai"),
        JetonAbonnement("claude_code", SecretStr(JETON)),
        _aucun_depot,
    )
    banc = Banc(env.client, fabrique, adaptateurs={"claude_code": cli})
    async with banc.worker():
        handle = await env.client.start_workflow(
            EssaiAccesWorkflow.run,
            EntreeEssaiAcces(projet_id, organisation, acces_id),
            id=f"essai-{acces_id}",
            task_queue=banc.file,
        )
        assert await asyncio.wait_for(handle.result(), 60) == issue
    async with fabrique() as bd:
        acces = await bd.get(Acces, acces_id)
        couts = list(await bd.scalars(select(Cout).where(Cout.projet_id == projet_id)))
        releves = list(
            await bd.scalars(select(ReleveForfait).where(ReleveForfait.projet_id == projet_id))
        )
        aucune_passe = await bd.scalar(
            select(Passe.id).where(Passe.organisation_id == organisation)
        )
    assert acces is not None and acces.verification == issue and acces.verifie_le is not None
    assert len(couts) == nb_couts and aucune_passe is None
    if issue == "VALIDE":
        assert (couts[0].quantite, couts[0].unite, couts[0].modele) == (
            D("0.0245"),
            "usd_cli",
            "modele-abo",
        )
        assert [(r.fenetre, r.nb, r.taux) for r in releves] == [("HEURE", 5, D(42))]
        assert runner.lances[0].variables["CADENCE_MODELE"] == "modele-abo"
    [teste] = await du_type(fabrique, projet_id, "acces.teste")
    assert teste.donnees["resultat"] == issue
    signales = await du_type(fabrique, projet_id, "acces.quota_epuise")
    assert len(signales) == (1 if issue == "QUOTA_EPUISE" else 0)
    # Ni l'historique Temporal, ni la base ne portent la valeur du jeton.
    historique = (await handle.fetch_history()).to_json()
    assert JETON not in historique
    assert JETON not in repr([teste.donnees, *(s.donnees for s in signales)])
    assert JETON not in (acces.verification_detail or "")


INCONNU = _sortie(
    {
        "type": "result",
        "is_error": True,
        "api_error_status": 404,
        "total_cost_usd": 0,
        "result": "There's an issue with the selected model",
    }
)


@pytest.mark.parametrize(
    ("sortie", "issue", "acces_verifie", "nb_couts"),
    [
        (REUSSI, "VALIDE", "VALIDE", 1),
        # Un modèle qui ne répond pas ne dit rien de l'abonnement.
        (INCONNU, "INJOIGNABLE", None, 0),
        (REFUSE, "INVALIDE", "INVALIDE", 0),
    ],
)
async def test_essai_d_un_modele_precis(
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
    sortie: str,
    issue: str,
    acces_verifie: str | None,
    nb_couts: int,
) -> None:
    """Session 32 : le modèle nommé par le porteur, inconnu du catalogue, est celui essayé."""
    projet_id, organisation = await creer_projet(fabrique, [SessionJouet("01", "Socle")])
    acces_id = uuid7()
    async with fabrique() as bd, bd.begin():
        bd.add(
            Acces(
                id=acces_id,
                organisation_id=organisation,
                projet_id=projet_id,
                nom="claude",
                fournisseur="anthropic",
                type_acces="abonnement",
                modeles=["modele-abo"],
            )
        )
    runner = RunnerEssai(sorties=[sortie])
    cli = AdaptateurClaudeCode(
        cast(Runner, runner),
        ParametresCli(image="image:essai"),
        JetonAbonnement("claude_code", SecretStr(JETON)),
        _aucun_depot,
    )
    banc = Banc(env.client, fabrique, adaptateurs={"claude_code": cli})
    async with banc.worker():
        await env.client.execute_workflow(
            EssaiAccesWorkflow.run,
            EntreeEssaiAcces(projet_id, organisation, acces_id, modele="modele-voulu"),
            id=f"essai-{acces_id}",
            task_queue=banc.file,
        )
    assert runner.lances[0].variables["CADENCE_MODELE"] == "modele-voulu"
    async with fabrique() as bd:
        acces = await bd.get_one(Acces, acces_id)
        liste = await bd.scalar(
            select(ListeModeles).where(ListeModeles.organisation_id == organisation)
        )
        couts = list(await bd.scalars(select(Cout).where(Cout.projet_id == projet_id)))
    assert liste is not None and liste.essais["modele-voulu"]["resultat"] == issue
    assert acces.verification == acces_verifie
    assert acces.modeles == ["modele-abo"]  # rien n'est ajouté sans l'accord du porteur
    assert [c.modele for c in couts] == ["modele-voulu"] * nb_couts
    assert JETON not in repr(liste.essais)


async def test_essai_sans_cli_configuree(
    client: Client, env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, [SessionJouet("01", "Socle")])
    acces_id = uuid7()
    async with fabrique() as bd, bd.begin():
        bd.add(
            Acces(
                id=acces_id,
                organisation_id=organisation,
                projet_id=projet_id,
                nom="vibe",
                fournisseur="mistral",
                type_acces="abonnement",
                modeles=["inconnu"],
            )
        )
    banc = Banc(env.client, fabrique)
    async with banc.worker():
        issue = await env.client.execute_workflow(
            EssaiAccesWorkflow.run,
            EntreeEssaiAcces(projet_id, organisation, acces_id),
            id=f"essai-{acces_id}",
            task_queue=banc.file,
        )
    assert issue == "NON_TESTABLE"
