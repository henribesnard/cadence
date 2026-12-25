"""Relever une limite depuis l'escalade elle-même (RP-23, correction « recette sur le poste »,
lot 2). Cas réel : un abonnement à 26,04 sur 25 et un autre à 33,5 M sur 30 M, une session en
attente de sa recette. Le porteur répond à l'écran de l'escalade ; Réglages n'est jamais ouvert.
"""

import asyncio
import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.service import RPCError, RPCStatusCode
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import Banc, SessionJouet, creer_projet, etats_sessions, evenements, passes
from cadence.adaptateurs.simule import Scenario
from cadence.domaine.budgets import GrilleTarifaire
from cadence.domaine.etats.modele import Etat
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    Acces,
    Cout,
    Decision,
    Escalade,
    Projet,
    ReleveForfait,
    Utilisateur,
)
from integration.pilotage.test_api_pilotage import _api
from integration.pilotage.test_budgets import (
    DELAI_MAX,
    GRILLE_GRATUITE,
    attendre,
    escalades_budget,
    laisser_tourner,
    regler_budget,
)

Fabrique = async_sessionmaker[AsyncSession]
D = Decimal
UNE_SESSION = [SessionJouet("01", "Socle", fichiers=("src/**",))]
DEVELOPPEMENT = ["simule-dev-a", "simule-dev-b"]


def abonnement(nom: str, modeles: list[str], unite: str, limite: str) -> dict[str, Any]:
    return {
        "nom": nom,
        "fournisseur": nom,
        "type_acces": "abonnement",
        "modeles": modeles,
        "quotas": [{"unite": unite, "limite": limite, "fenetre": "MOIS"}],
    }


LES_DEUX_ACCES = (
    abonnement("claude-abonnement", ["simule-recette-a", "simule-recette-b"], "usd_cli", "25"),
    abonnement("mistral-vibe", ["simule-recette-c"], "jetons", "30000000"),
    abonnement("libre", DEVELOPPEMENT, "requetes", "1000"),
)


async def consommer(
    env: WorkflowEnvironment, fabrique: Fabrique, projet_id: uuid.UUID, **quantites: str
) -> None:
    """Dépense déjà faite sur ces accès, dans l'unité de leur limite."""
    instant = await env.get_current_time()
    async with fabrique() as bd, bd.begin():
        for acces in await bd.scalars(select(Acces).where(Acces.projet_id == projet_id)):
            cle = acces.nom.replace("-", "_")
            if cle in quantites:
                bd.add(
                    Cout(
                        id=uuid7(),
                        organisation_id=acces.organisation_id,
                        projet_id=projet_id,
                        acces_id=acces.id,
                        fournisseur=acces.fournisseur,
                        montant_eur=D(0),
                        quantite=D(quantites[cle]),
                        unite=acces.quotas[0]["unite"],
                        source="ESTIME",
                        cree_le=instant,
                    )
                )


async def limite_en_base(fabrique: Fabrique, projet_id: uuid.UUID, nom: str) -> Decimal:
    async with fabrique() as bd:
        acces = await bd.scalar(select(Acces).where(Acces.projet_id == projet_id, Acces.nom == nom))
    assert acces is not None
    return D(str(acces.quotas[0]["limite"]))


async def fiche(api: httpx.AsyncClient, escalade: Escalade) -> dict[str, Any]:
    reponse = await api.get(f"/escalades/{escalade.id}")
    assert reponse.status_code == 200, reponse.text
    corps: dict[str, Any] = reponse.json()
    return corps


def relevement(lue: dict[str, Any], montant: str | None = None) -> dict[str, Any]:
    limite = lue["limite"]
    return {
        "choix": limite["option"],
        "nouvelle_limite": montant or limite["proposee"],
        "limite_vue": limite["actuelle"],
    }


async def test_cas_reel_les_deux_limites_se_relevent_depuis_l_escalade(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    await regler_budget(fabrique, projet_id, organisation, acces=LES_DEUX_ACCES)
    await consommer(env, fabrique, projet_id, claude_abonnement="26.04", mistral_vibe="33518765")
    banc = Banc(
        env.client, fabrique, Scenario(quota_par_passe=(D(1), "requetes")), grille=GRILLE_GRATUITE
    )
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def recette_en_attente() -> bool:
            etats = await etats_sessions(fabrique, projet_id)
            return (
                etats == {"01": "EN_RECETTE"}
                and len(await escalades_budget(fabrique, projet_id)) == 4
            )

        await attendre(recette_en_attente)
        await laisser_tourner(env)
        assert len(await passes(fabrique, projet_id)) == 1  # RG-07 : aucune recette lancée
        atteintes = [
            e for e in await escalades_budget(fabrique, projet_id) if e.question.startswith("100")
        ]
        async for api in _api(banc, fabrique, organisation):
            for escalade in atteintes:
                lue = await fiche(api, escalade)
                assert D(lue["limite"]["proposee"]) > D(lue["limite"]["consomme"])
                rendue = await api.post(f"/escalades/{escalade.id}/reponse", json=relevement(lue))
                assert rendue.status_code == 200, rendue.text
        assert await limite_en_base(fabrique, projet_id, "claude-abonnement") == 40
        assert await limite_en_base(fabrique, projet_id, "mistral-vibe") == 51_000_000
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    # Le projet a repris seul, sans passer par Réglages.
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lues = await escalades_budget(fabrique, projet_id)
    # Les alertes à 80 % des mêmes accès sont devenues sans objet : une seule réponse a suffi.
    assert sorted((e.question[:3].strip("\u202f%"), e.etat) for e in lues) == [
        ("100", "REPONDUE"),
        ("100", "REPONDUE"),
        ("80", "ANNULEE"),
        ("80", "ANNULEE"),
    ]
    [claude] = [e for e in lues if e.etat == "REPONDUE" and "claude" in e.question]
    assert claude.reponse == (
        "Option A : Relever la limite (25,00\u00a0usd_cli aujourd'hui) — nouvelle limite : "
        "40,00\u00a0usd_cli (au lieu de 25,00\u00a0usd_cli)"
    )
    async with fabrique() as bd:
        assert await bd.scalar(select(Decision).where(Decision.escalade_id == claude.id))
    releves = [e for _, e in await evenements(fabrique, projet_id) if e.type == "limite.relevee"]
    assert [(e.donnees["acces"], e.donnees["avant"], e.donnees["apres"]) for e in releves] == [
        ("claude-abonnement", "25", "40"),
        ("mistral-vibe", "30000000", "51000000"),
    ]


async def test_montants_refuses_et_rien_ne_change(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    await regler_budget(fabrique, projet_id, organisation, acces=LES_DEUX_ACCES)
    await consommer(env, fabrique, projet_id, claude_abonnement="26.04", mistral_vibe="33518765")
    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def ouverte() -> bool:
            return len(await escalades_budget(fabrique, projet_id)) == 4

        await attendre(ouverte)
        [escalade] = [
            e
            for e in await escalades_budget(fabrique, projet_id)
            if e.question.startswith("100") and "claude" in e.question
        ]
        chemin = f"/escalades/{escalade.id}/reponse"
        async for api in _api(banc, fabrique, organisation):
            lue = await fiche(api, escalade)
            attendus = {
                "0": 422,
                "-40": 422,
                "beaucoup": 422,
                "1e30": 422,
                "40.123": 422,
                "20": 409,  # sous la limite actuelle
                "26": 409,  # au-dessus de la limite, sous la consommation
                "26.04": 409,  # exactement la consommation : l'accès resterait arrêté
                "900000": 409,  # plus de cent fois la limite : sans doute une faute de frappe
            }
            for montant, statut in attendus.items():
                refus = await api.post(chemin, json=relevement(lue, montant))
                assert refus.status_code == statut, (montant, refus.text)
            assert "26,04" in (await api.post(chemin, json=relevement(lue, "26"))).json()["detail"]
            # Sans montant, et avec un commentaire qui en parle : jamais accepté en silence.
            muet = await api.post(
                chemin,
                json={"choix": "A", "commentaire": "relève les limites à 2 fois plus"},
            )
            assert muet.status_code == 409 and "nouvelle limite" in muet.json()["detail"]
            # Un montant avec une autre option ne serait pas appliqué : refusé.
            ailleurs = await api.post(chemin, json={**relevement(lue), "choix": "B"})
            assert ailleurs.status_code == 409
            assert await limite_en_base(fabrique, projet_id, "claude-abonnement") == 25

            # Limite changée entre-temps dans Réglages : le porteur voit la nouvelle valeur.
            async with fabrique() as bd, bd.begin():
                acces = await bd.scalar(
                    select(Acces).where(
                        Acces.projet_id == projet_id, Acces.nom == "claude-abonnement"
                    )
                )
                assert acces is not None
                acces.quotas = [{**acces.quotas[0], "limite": "26"}]
            perimee = await api.post(chemin, json=relevement(lue, "40"))
            assert perimee.status_code == 409 and "26,00" in perimee.json()["detail"]
            assert await limite_en_base(fabrique, projet_id, "claude-abonnement") == 26

            # Double clic : deux envois identiques, une seule décision.
            lue = await fiche(api, escalade)
            envois = await asyncio.gather(
                *(api.post(chemin, json=relevement(lue, "40")) for _ in range(2))
            )
            assert sorted(r.status_code for r in envois) == [200, 409]
            assert await limite_en_base(fabrique, projet_id, "claude-abonnement") == 40
        await handle.terminate()
    releves = [e for _, e in await evenements(fabrique, projet_id) if e.type == "limite.relevee"]
    assert len(releves) == 1


@pytest.mark.parametrize(
    ("budget", "montant", "champ"),
    [
        ({"budget_total_eur": D("0.10")}, "10", "budget_total_eur"),
        ({"budget_mensuel_eur": D("0.10")}, "10", "budget_mensuel_eur"),
    ],
)
async def test_budget_en_euros_releve_depuis_l_escalade(
    env: WorkflowEnvironment, fabrique: Fabrique, budget: Any, montant: str, champ: str
) -> None:
    """Budget total et budget du mois : la recette repart seule une fois la limite relevée."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    await regler_budget(fabrique, projet_id, organisation, **budget)
    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def atteinte() -> bool:
            return any(
                e.question.startswith("100") for e in await escalades_budget(fabrique, projet_id)
            )

        await attendre(atteinte)
        [escalade] = [
            e for e in await escalades_budget(fabrique, projet_id) if e.question.startswith("100")
        ]
        async for api in _api(banc, fabrique, organisation):
            lue = await fiche(api, escalade)
            rendue = await api.post(
                f"/escalades/{escalade.id}/reponse", json=relevement(lue, montant)
            )
            assert rendue.status_code == 200, rendue.text
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    async with fabrique() as bd:
        assert getattr(await bd.get_one(Projet, projet_id), champ) == D(montant)


async def test_marge_insuffisante_relevee_depuis_l_escalade(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """RG-07 : rien ne part sans marge ; la limite relevée depuis la question, le projet part."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    await regler_budget(fabrique, projet_id, organisation, budget_total_eur=D(1))
    banc = Banc(env.client, fabrique, grille=GrilleTarifaire(date(2026, 12, 7), D(2)))
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def posee() -> bool:
            return bool(await escalades_budget(fabrique, projet_id))

        await attendre(posee)
        assert await passes(fabrique, projet_id) == []
        [escalade] = await escalades_budget(fabrique, projet_id)
        assert escalade.question.startswith("Marge")
        async for api in _api(banc, fabrique, organisation):
            lue = await fiche(api, escalade)
            rendue = await api.post(f"/escalades/{escalade.id}/reponse", json=relevement(lue, "50"))
            assert rendue.status_code == 200, rendue.text
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def test_seuil_d_un_forfait_releve_depuis_l_escalade(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """La limite est celle du fournisseur : c'est le seuil d'arrêt, en pour cent, qui se relève."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    forfait = {
        **abonnement(
            "claude", ["simule-recette-a", "simule-recette-b", "simule-recette-c"], "", ""
        ),
        "quotas": [{"mode": "FORFAIT", "fenetre": "HEURE", "nb": 5, "arret": "80"}],
    }
    libre = abonnement("libre", DEVELOPPEMENT, "requetes", "1000")
    await regler_budget(fabrique, projet_id, organisation, acces=(forfait, libre))
    instant = await env.get_current_time()
    async with fabrique() as bd, bd.begin():
        bd.add(
            ReleveForfait(
                organisation_id=organisation,
                projet_id=projet_id,
                acces_id=await bd.scalar(
                    select(Acces.id).where(Acces.projet_id == projet_id, Acces.nom == "claude")
                ),
                fenetre="HEURE",
                nb=5,
                taux=D(85),
                reinitialisation=instant + timedelta(hours=4),
                releve_le=instant,
                source="claude_code",
            )
        )
    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def relevable() -> bool:
            return any(
                o.startswith("Relever le seuil")
                for e in await escalades_budget(fabrique, projet_id)
                for o in e.options
            )

        await attendre(relevable)
        [escalade] = [
            e
            for e in await escalades_budget(fabrique, projet_id)
            if any(o.startswith("Relever le seuil") for o in e.options)
        ]
        async for api in _api(banc, fabrique, organisation):
            lue = await fiche(api, escalade)
            assert lue["limite"]["seuil"] is True and D(lue["limite"]["actuelle"]) == 80
            chemin = f"/escalades/{escalade.id}/reponse"
            assert (await api.post(chemin, json=relevement(lue, "84"))).status_code == 409
            assert (await api.post(chemin, json=relevement(lue, "95"))).status_code == 200
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def test_relecteur_et_moteur_arrete_ne_changent_rien(
    env: WorkflowEnvironment, fabrique: Fabrique, monkeypatch: pytest.MonkeyPatch
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    await regler_budget(fabrique, projet_id, organisation, budget_total_eur=D(1))
    banc = Banc(env.client, fabrique, grille=GrilleTarifaire(date(2026, 12, 7), D(2)))
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def posee() -> bool:
            return bool(await escalades_budget(fabrique, projet_id))

        await attendre(posee)
        [escalade] = await escalades_budget(fabrique, projet_id)
        chemin = f"/escalades/{escalade.id}/reponse"

        async def intacte() -> bool:
            async with fabrique() as bd:
                projet = await bd.get_one(Projet, projet_id)
                question = await bd.get_one(Escalade, escalade.id)
            return projet.budget_total_eur == 1 and question.etat == "OUVERTE"

        async for api in _api(banc, fabrique, organisation):
            corps = relevement(await fiche(api, escalade), "50")

            async def en_panne(*_: Any, **__: Any) -> None:
                raise RPCError("arrêté", RPCStatusCode.UNAVAILABLE, b"")

            with monkeypatch.context() as panne:
                panne.setattr("cadence.api.pilote.repondre_escalade", en_panne)
                refus = await api.post(chemin, json=corps)
            assert refus.status_code == 503 and await intacte()

            async def role(nom: str) -> None:
                async with fabrique() as bd, bd.begin():
                    await bd.execute(
                        update(Utilisateur)
                        .where(Utilisateur.organisation_id == organisation)
                        .values(role=nom, categories=["BUDGET"])
                    )

            await role("RELECTEUR")
            interdit = await api.post(chemin, json=corps)
            assert interdit.status_code == 403 and await intacte()
            assert "administrateur" in interdit.json()["detail"]
            await role("ADMIN")
            assert (await api.post(chemin, json=corps)).status_code == 200
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def test_une_autre_limite_du_meme_acces_l_arrete_encore(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Deux limites atteintes sur le même accès : la réponse dit que l'autre le retient encore."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    double = abonnement(
        "claude",
        ["simule-recette-a", "simule-recette-b", "simule-recette-c"],
        "requetes",
        "10",
    )
    double["quotas"].append({"unite": "requetes", "limite": "8", "fenetre": "SEMAINE", "nb": 1})
    await regler_budget(
        fabrique,
        projet_id,
        organisation,
        acces=(double, abonnement("libre", DEVELOPPEMENT, "requetes", "1000")),
    )
    await consommer(env, fabrique, projet_id, claude="12")
    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def ouvertes() -> bool:
            return len(await escalades_budget(fabrique, projet_id)) == 4

        await attendre(ouvertes)
        [mensuelle, _] = [
            e for e in await escalades_budget(fabrique, projet_id) if e.question.startswith("100")
        ]
        async for api in _api(banc, fabrique, organisation):
            lue = await fiche(api, mensuelle)
            rendue = await api.post(
                f"/escalades/{mensuelle.id}/reponse", json=relevement(lue, "50")
            )
            assert rendue.status_code == 200, rendue.text
            assert "reste arrêté" in rendue.json()["suite"]
            assert "1 semaine" in rendue.json()["suite"]
        await env.sleep(timedelta(minutes=20))
        assert len([p for _, p in await passes(fabrique, projet_id) if p.type == "RECETTE"]) == 0
        await handle.terminate()
