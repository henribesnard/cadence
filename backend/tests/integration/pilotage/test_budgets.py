"""Budgets, coûts et seuils dans les workflows, en temps simulé (session 08).

Critères d'acceptation de `sessions/08-budgets-couts.md` :

- à 100 % d'un plafond, aucune nouvelle passe ne démarre sur le périmètre concerné ;
- une passe qui dépasse son plafond est arrêtée et comptée en échec ;
- chaque seuil franchi crée une seule escalade (pas de doublon à chaque passe) ;
- quotas d'abonnement et budgets en euros coexistent dans le même projet.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from itertools import pairwise
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import Banc, SessionJouet, creer_projet, etats_sessions, evenements, passes
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.budgets import GrilleTarifaire
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, Cout, Escalade, Passe, Projet
from cadence.pilotage.activites_budget import (
    EVENEMENT_QUOTA_EPUISE,
    ActivitesBudget,
    BudgetIncoherent,
)
from cadence.pilotage.regles import id_session
from cadence.pilotage.types import ADAPTATEUR_SIMULE, LectureBudget

D = Decimal
DELAI_MAX = 60.0
DEUX_SESSIONS = [
    SessionJouet("01", "Socle", fichiers=("src/a/**",)),
    SessionJouet("02", "Écrans", fichiers=("src/b/**",)),
]
GRILLE_GRATUITE = GrilleTarifaire(date(2026, 12, 7), D(0))
"""Estimation nulle : seul le critère « à 100 % » peut retenir une passe."""


async def attendre(condition: Callable[[], Awaitable[bool]], delai: float = DELAI_MAX) -> None:
    async with asyncio.timeout(delai):
        while not await condition():
            await asyncio.sleep(0.05)


async def regler_budget(
    fabrique: async_sessionmaker[AsyncSession],
    projet_id: uuid.UUID,
    organisation: uuid.UUID,
    acces: tuple[dict[str, Any], ...] = (),
    **projet: Any,
) -> None:
    async with fabrique() as bd, bd.begin():
        if projet:
            await bd.execute(update(Projet).where(Projet.id == projet_id).values(**projet))
        for valeurs in acces:
            bd.add(Acces(id=uuid7(), organisation_id=organisation, projet_id=projet_id, **valeurs))


async def escalades_budget(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> list[Escalade]:
    async with fabrique() as bd:
        return list(
            await bd.scalars(
                select(Escalade)
                .where(Escalade.projet_id == projet_id, Escalade.categorie == "BUDGET")
                .order_by(Escalade.id)
            )
        )


async def types_journal(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> list[str]:
    return [e.type for _, e in await evenements(fabrique, projet_id)]


async def couts(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> list[tuple[Cout, str | None]]:
    async with fabrique() as bd:
        lignes = await bd.execute(
            select(Cout, Acces.nom)
            .outerjoin(Acces, Acces.id == Cout.acces_id)
            .join(Passe, Passe.id == Cout.passe_id)
            # Coûts des sessions ; la recette finale (session 29) démarre une fois le projet
            # terminé et a ses propres essais (`test_cloture.py`).
            .where(Cout.projet_id == projet_id, Passe.type != "RECETTE_FINALE")
            .order_by(Cout.id)
        )
        return [(c, nom) for c, nom in lignes.all()]


async def laisser_tourner(env: WorkflowEnvironment, heures: int = 2) -> None:
    """Fait passer du temps simulé : la boucle d'ordonnancement tourne toutes les 7 min."""
    for _ in range(heures * 2):
        await env.sleep(timedelta(minutes=30))
        await asyncio.sleep(0.05)


async def test_plafond_total_atteint_aucun_lancement_et_une_escalade_par_seuil(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    await regler_budget(fabrique, projet_id, organisation, budget_total_eur=D("0.20"))
    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, parallelisme_max=1)

        async def deux_passes_closes() -> bool:
            liste = await passes(fabrique, projet_id)
            return len(liste) == 2 and all(p.etat != "EN_COURS" for _, p in liste)

        await attendre(deux_passes_closes)
        await laisser_tourner(env)
        nb_passes_bloque = len(await passes(fabrique, projet_id))
        escalades = await escalades_budget(fabrique, projet_id)
        journal = await types_journal(fabrique, projet_id)
        etats_bloque = await etats_sessions(fabrique, projet_id)

        # Le porteur relève la limite (écran Réglages, session 13) : les lancements reprennent.
        await regler_budget(fabrique, projet_id, organisation, budget_total_eur=D(10))
        await env.sleep(timedelta(minutes=10))
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
        journal_final = await types_journal(fabrique, projet_id)

    # 2 passes à 0,10 € : 100 % de 0,20 € ; plus rien ne démarre pendant 2 h de boucles.
    assert nb_passes_bloque == 2
    assert sorted(etats_bloque.values()) == ["FUSIONNEE", "PRETE"]
    # 80 % puis 100 % : une escalade chacun, malgré les dizaines de tours suivants.
    assert [e.question for e in escalades] == [
        "80\u202f% du plafond total du projet atteint : que faire ?",
        "100\u202f% du plafond total du projet atteint : que faire ?",
    ]
    assert journal.count("budget.seuil_franchi") == 2
    assert "budget.lancements_refuses" in journal
    assert escalades[1].options == [
        "Relever la limite (0,20\u00a0€ aujourd'hui)",
        "Ne rien changer : les lancements restent suspendus sur ce périmètre",
    ]
    # Les escalades Budget ne suspendent pas le projet : la limite relevée suffit.
    assert bilan.etats == {"01": Etat.FUSIONNEE, "02": Etat.FUSIONNEE}
    assert journal_final.count("budget.seuil_retabli") == 2
    assert journal_final.count("budget.seuil_franchi") == 2
    lignes = await couts(fabrique, projet_id)
    assert len(lignes) == 4
    assert {(c.montant_eur, c.source, c.fournisseur) for c, _ in lignes} == {
        (D("0.10"), "ESTIME", "simule")
    }


async def test_priorite_gardee_quand_la_fin_de_passe_arrive_pendant_un_tour(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """§ 2.4 : la fin de passe de 01 arrive pendant un tour ; 01 garde son créneau.

    Cause de l'instabilité de `test_plafond_total_atteint_…` : le tour lit les budgets
    pendant que la passe de développement de 01 est en cours (pas de prévision pour 01),
    puis le signal `session_changee` de fin de passe met 01 `EN_RECETTE` avant la décision.
    Sans estimation de sa recette, 01 ne peut pas partir dans ce tour ; avant la correction,
    l'unique créneau allait alors à 02. Ici, la lecture des budgets est ralentie (temps
    réel) pour rendre cet ordre des événements certain.
    """
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    reelle = ActivitesBudget(fabrique, GRILLE_GRATUITE).etat_budget
    ralentie: list[LectureBudget] = []

    @activity.defn(name="etat_budget")
    async def etat_budget_ralenti(lecture: LectureBudget) -> Any:
        async def passe_01_close() -> bool:
            return any(
                n == "01" and p.etat == "TERMINEE" for n, p in await passes(fabrique, projet_id)
            )

        session_01 = (await etats_sessions(fabrique, projet_id)).get("01")
        sans_prevision = "01" not in {p.numero for p in lecture.previsions}
        if not ralentie and session_01 == "EN_DEVELOPPEMENT" and sans_prevision:
            # Tour lancé pendant la passe de 01 : la fin de passe arrive pendant la lecture.
            ralentie.append(lecture)
            async with asyncio.timeout(DELAI_MAX / 2):
                while not await passe_01_close():
                    await asyncio.sleep(0.05)
            await asyncio.sleep(1)
        return await reelle(lecture)

    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE, remplacements=(etat_budget_ralenti,))
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, parallelisme_max=1)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert ralentie, "le tour pendant la passe de 01 n'a pas eu lieu"
    assert bilan.etats == {"01": Etat.FUSIONNEE, "02": Etat.FUSIONNEE}
    simulees = banc.adaptateur.passes
    ordre = [
        (simulees[i].ordre.session_numero, simulees[i].ordre.type_passe.value)
        for i in dict.fromkeys(banc.adaptateur.demarrages)
    ]
    # Un seul créneau, priorité au numéro : 01 va au bout avant que 02 ne commence.
    assert ordre == [
        ("01", "DEVELOPPEMENT"),
        ("01", "RECETTE"),
        ("02", "DEVELOPPEMENT"),
        ("02", "RECETTE"),
    ]


async def test_passe_au_dela_de_son_plafond_arretee_et_en_echec(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    await regler_budget(fabrique, projet_id, organisation, plafond_passe_eur=D("0.50"))
    scenario = Scenario(
        comportements={("01", TypePasse.DEVELOPPEMENT, 1): Comportement.DELAI},
        couts={
            # Session 01 : passe qui ne finit pas et dépense 2 € → arrêtée net en cours.
            ("01", TypePasse.DEVELOPPEMENT, 1): D(2),
            # Session 02 : passe qui finit, mais à 0,80 € → en échec à sa fin.
            ("02", TypePasse.DEVELOPPEMENT, 1): D("0.80"),
        },
    )
    banc = Banc(env.client, fabrique, scenario=scenario)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    liste = await passes(fabrique, projet_id)
    premieres = {n: p for n, p in liste if p.numero == 1}
    for numero, cout in (("01", D(2)), ("02", D("0.80"))):
        passe: Passe = premieres[numero]
        assert passe.etat == "ECHEC"
        assert passe.motif_echec is not None
        assert passe.motif_echec.startswith("plafond de la passe dépassé")
        assert passe.cout_eur == cout
    # Arrêtée net : l'agent a été annulé avant d'avoir fini (la passe DELAI ne finit jamais).
    assert banc.adaptateur.passes[premieres["01"].id].annulee
    # Comptée en échec technique (RG-06) : relancée, puis la session aboutit.
    assert bilan.etats == {"01": Etat.FUSIONNEE, "02": Etat.FUSIONNEE}
    assert premieres["01"].id in {c.passe_id for c, _ in await couts(fabrique, projet_id)}
    journal = await evenements(fabrique, projet_id)
    relances = [
        e.donnees.get("transition", "")
        for _, e in journal
        if e.type == "session.transition"
        and str(e.donnees.get("transition", "")).endswith("/echec-relance")
    ]
    assert len(relances) == 2
    # La passe porte son plafond (budget maximal de l'ordre de passe).
    assert {p.ordre.budget_max_eur for p in banc.adaptateur.passes.values()} == {D("0.50")}


async def test_quota_d_abonnement_et_budget_en_euros_coexistent(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    await regler_budget(
        fabrique,
        projet_id,
        organisation,
        acces=(
            {
                "nom": "studio",
                "fournisseur": "mistral",
                "type_acces": "cle_api",
                "modeles": ["simule-dev-a", "simule-dev-b"],
                "plafond_mensuel_eur": D(10),
            },
            {
                "nom": "vibe",
                "fournisseur": "mistral",
                "type_acces": "abonnement",
                "modeles": ["simule-recette-a", "simule-recette-b", "simule-recette-c"],
                "quotas": [{"unite": "requetes", "limite": "1", "fenetre": "MOIS"}],
            },
        ),
    )
    scenario = Scenario(quota_par_passe=(D(1), "requetes"))
    banc = Banc(env.client, fabrique, scenario=scenario)
    async with banc.worker():
        # Une passe à la fois : la consommation d'un quota n'est pas estimée avant lancement
        # (seule la règle des 100 % s'applique), deux recettes simultanées le dépasseraient.
        await banc.demarrer(projet_id, organisation, parallelisme_max=1)

        async def une_fusionnee_l_autre_en_recette() -> bool:
            etats = await etats_sessions(fabrique, projet_id)
            return sorted(etats.values()) == ["EN_RECETTE", "FUSIONNEE"]

        await attendre(une_fusionnee_l_autre_en_recette)
        await laisser_tourner(env)
        etats = await etats_sessions(fabrique, projet_id)
        [attente] = [n for n, e in etats.items() if e == "EN_RECETTE"]
        vue = await env.client.get_workflow_handle(id_session(projet_id, attente)).query("vue")
        escalades = await escalades_budget(fabrique, projet_id)
        lignes = await couts(fabrique, projet_id)
        liste = await passes(fabrique, projet_id)

    # Le quota de l'abonnement est épuisé : la seconde recette attend ; les deux passes de
    # développement (clé d'API, en euros) sont parties sans être gênées.
    assert sorted(etats.values()) == ["EN_RECETTE", "FUSIONNEE"]
    assert vue["passe_en_cours"] is False
    assert len(liste) == 3
    assert sorted((nom, c.quantite, c.unite) for c, nom in lignes) == [
        ("studio", D(1), "requetes"),
        ("studio", D(1), "requetes"),
        ("vibe", D(1), "requetes"),
    ]
    assert {c.fournisseur for c, _ in lignes} == {"mistral"}
    # Le quota passe d'un coup de 0 à 100 % : seuils 80 % et 100 %, une escalade chacun.
    assert [e.question.split(" du ")[0] for e in escalades] == ["80\u202f%", "100\u202f%"]
    escalade = escalades[1]
    assert "quota « requetes » de l'abonnement « vibe »" in escalade.question
    assert (
        "Basculer sur un autre accès (studio) : automatique dès qu'un de ses modèles convient"
        in escalade.options
    )
    assert (escalade.bloque or "").startswith(
        "Aucune nouvelle passe ne démarre sur l'accès « vibe »"
    )


async def test_reglages_incoherents_refuses_sans_relance(
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """Un réglage refusé par le domaine est une erreur non relançable, au message clair."""
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    commun = {"fournisseur": "f", "type_acces": "cle_api", "modeles": ["m"]}
    await regler_budget(
        fabrique, projet_id, organisation, acces=({"nom": "a", **commun}, {"nom": "b", **commun})
    )
    activites = ActivitesBudget(fabrique, GRILLE_GRATUITE)
    lecture = LectureBudget(
        projet_id,
        organisation,
        datetime.now(UTC),
        "Europe/Paris",
        adaptateur_projet=ADAPTATEUR_SIMULE,
    )
    with pytest.raises(BudgetIncoherent, match="rattaché à deux accès") as erreur:
        await activites.etat_budget(lecture)
    assert erreur.value.non_retryable
    with pytest.raises(BudgetIncoherent, match="introuvable"):
        await activites.etat_budget(replace(lecture, projet_id=uuid7()))


async def test_rg07_estimation_par_defaut_superieure_a_la_marge_aucun_lancement(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Correction n° 1, B1 : scénario exact de la recette n° 1.

    Deux sessions indépendantes deviennent `PRETE` pendant le premier tour ; plafond total
    1 €, aucun modèle dans la grille et estimation par défaut 2 €. Aucune passe ne doit
    partir (0 + 2 € > 1 €), et le porteur reçoit une escalade Budget, une seule.
    """
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    await regler_budget(fabrique, projet_id, organisation, budget_total_eur=D(1))
    banc = Banc(env.client, fabrique, grille=GrilleTarifaire(date(2026, 12, 7), D(2)))
    async with banc.worker():
        await banc.demarrer(projet_id, organisation)

        async def deux_pretes() -> bool:
            return sorted((await etats_sessions(fabrique, projet_id)).values()) == [
                "PRETE",
                "PRETE",
            ]

        await attendre(deux_pretes)
        await laisser_tourner(env, heures=1)
        liste = await passes(fabrique, projet_id)
        escalades = await escalades_budget(fabrique, projet_id)
        journal = await evenements(fabrique, projet_id)
        creneaux = [
            e
            for _, e in journal
            if e.type == "session.transition"
            and (e.donnees.get("evenement") or {}).get("type") == "CreneauLibre"
        ]

    assert liste == []
    assert banc.adaptateur.lancements() == []
    # Aucun créneau n'a même été accordé : l'ordonnancement a tout refusé en amont.
    assert creneaux == []
    refus = [e.donnees for _, e in journal if e.type == "budget.lancements_refuses"]
    assert refus
    assert {s for r in refus for s in r["sessions"]} == {"01", "02"}
    # R5 (session 30) : une heure de tours identiques, aucun refus répété.
    assert all(a != b for a, b in pairwise(refus)) and len(refus) <= 3
    # R2 : la source de l'estimation est dite (valeur par défaut de la grille).
    assert {
        (n, d["montant_eur"], d["source"]) for r in refus for n, d in r["estimations"].items()
    } == {("01", "2", "DEFAUT_GRILLE"), ("02", "2", "DEFAUT_GRILLE")}
    [escalade] = escalades
    assert escalade.question == (
        "Marge du plafond total du projet insuffisante pour lancer une passe : que faire ?"
    )
    assert "Il reste 1,00\u00a0€ sur 1,00\u00a0€" in (escalade.contexte or "")
    # La 02, devenue PRETE pendant le premier tour, n'est estimée qu'au tour suivant : la marge
    # de cette enveloppe est déjà signalée, pas de seconde escalade.
    assert "Prochaine passe estimée jusqu'à 2,00\u00a0€ (session(s) 01" in (escalade.contexte or "")
    franchis = [e.donnees for _, e in journal if e.type == "budget.seuil_franchi"]
    assert [d["seuil"] for d in franchis] == ["marge"]


async def test_estimation_par_defaut_journalisee_au_lancement(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """R2 : une passe lancée sur l'estimation par défaut le dit dans le journal."""
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS[:1])
    banc = Banc(env.client, fabrique)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await asyncio.wait_for(handle.result(), DELAI_MAX)
    journal = [e.donnees for _, e in await evenements(fabrique, projet_id)]
    par_defaut = [
        d
        for (_, e), d in zip(await evenements(fabrique, projet_id), journal, strict=True)
        if e.type == "budget.estimation_par_defaut"
    ]
    # Développement puis recette : deux agents jamais vus, estimés par la grille.
    assert [(d["session"], d["type_passe"], d["source"]) for d in par_defaut] == [
        ("01", "DEVELOPPEMENT", "DEFAUT_GRILLE"),
        ("01", "RECETTE", "DEFAUT_GRILLE"),
    ]


async def test_quota_epuise_signale_par_la_cli_bloque_l_acces_jusqu_a_la_reprise(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Session 20 : un quota épuisé, signalé par la CLI d'une passe, est consigné au journal
    (`acces.quota_epuise`) ; le budget tient l'accès pour épuisé (une escalade, aucune passe
    sur cet accès) jusqu'à la reprise, puis les passes repartent."""
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    await regler_budget(
        fabrique,
        projet_id,
        organisation,
        acces=(
            {
                "nom": "abonnement-cli",
                "fournisseur": "anthropic",
                "type_acces": "abonnement",
                "modeles": ["simule-dev-a", "simule-dev-b", "simule-recette-a"],
            },
            {
                "nom": "studio",
                "fournisseur": "mistral",
                "type_acces": "cle_api",
                "modeles": ["simule-recette-b"],
            },
        ),
    )
    scenario = Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.QUOTA_EPUISE})
    banc = Banc(env.client, fabrique, scenario=scenario, grille=GRILLE_GRATUITE)
    async with banc.worker():
        await banc.demarrer(projet_id, organisation, parallelisme_max=1)

        async def quota_signale() -> bool:
            return EVENEMENT_QUOTA_EPUISE in await types_journal(fabrique, projet_id)

        await attendre(quota_signale)
        # Moins d'une heure (délai par défaut sans reprise annoncée) : rien ne repart.
        for _ in range(4):
            await env.sleep(timedelta(minutes=10))
            await asyncio.sleep(0.05)
        pendant = await passes(fabrique, projet_id)
        escalades = await escalades_budget(fabrique, projet_id)
        journal = await evenements(fabrique, projet_id)
        # Après la reprise : les passes repartent sur l'accès.
        await laisser_tourner(env, heures=3)
        apres = await passes(fabrique, projet_id)
        types = await types_journal(fabrique, projet_id)

    [signal] = [e for _, e in journal if e.type == EVENEMENT_QUOTA_EPUISE]
    assert signal.donnees["acces"] == "abonnement-cli"
    assert signal.donnees["message"] == "You've hit your session limit (simulé)"
    assert signal.donnees["reprise"] is None
    assert signal.passe_id == pendant[0][1].id
    assert [(n, p.etat) for n, p in pendant] == [("01", "ECHEC")]
    assert pendant[0][1].motif_echec == "quota de l'abonnement épuisé (simulé)"
    [escalade] = escalades
    assert escalade.question == "Quota de l'abonnement « abonnement-cli » épuisé : que faire ?"
    assert escalade.options[0].startswith("Attendre la reprise de l'abonnement (jusqu'au ")
    assert (
        "Basculer sur un autre accès (studio) : automatique dès qu'un de ses modèles convient"
        in escalade.options
    )
    assert len(apres) > len(pendant)
    assert "budget.seuil_retabli" in types


async def test_pas_d_alerte_quand_il_ne_reste_rien_a_lancer(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """RL-11 : la dernière recette atteint le plafond pendant que la fusion attend encore la CI.
    Rien ne reste à lancer : aucune question, donc ni annulation ni courriel inutile."""
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS[:1])
    await regler_budget(fabrique, projet_id, organisation, budget_total_eur=D("0.20"))
    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE)
    banc.depot.lenteur_ci = 8
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert await escalades_budget(fabrique, projet_id) == []
    assert "budget.seuil_franchi" not in await types_journal(fabrique, projet_id)
