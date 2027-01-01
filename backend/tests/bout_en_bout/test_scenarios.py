"""Scénarios d'exception sur la pile complète (session 24).

Chaque scénario part du même projet jouet (`projet_jouet/`), suit le parcours du porteur
par l'API jusqu'à l'approbation du plan, puis laisse le pilotage réel (Temporal, worker de
production) mener les cinq sessions avec l'agent simulé. Les actions humaines passent par
l'API (réponse à une escalade, réglages). Chaque scénario vérifie l'état final publié par
l'API, le faux dépôt et le journal (`verifications`).
"""

import asyncio
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from bout_en_bout.pile import REGLAGES_BOUT_EN_BOUT, Pile, attendre, pile_demarree
from bout_en_bout.verifications import (
    Evenement,
    noms_transitions,
    numeros_par_id,
    passes_lancees,
    types,
    verifier_fusions,
    verifier_historiques,
    verifier_journal,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import TypePasse
from cadence.domaine.etats.table import ETATS_EN_ATTENTE_DE_PASSE

D, R = TypePasse.DEVELOPPEMENT, TypePasse.RECETTE
NOMINAL = ["DEVELOPPEMENT", "RECETTE"]
EN_ATTENTE_DE_PASSE = {e.value for e in ETATS_EN_ATTENTE_DE_PASSE}
TOURS = 3 * REGLAGES_BOUT_EN_BOUT.intervalle_ordonnancement.total_seconds()
"""Durée de trois tours de garde de l'ordonnancement (aucun signal entre-temps)."""


async def fin_verifiee(pile: Pile) -> tuple[list[Evenement], dict[str, dict[str, Any]]]:
    """Attend la fin du projet, puis vérifie fusions et journal ; rend (journal, sessions)."""
    await pile.attendre_fin()
    journal = await pile.journal()
    await verifier_fusions(pile, journal)
    await verifier_journal(pile, journal)
    await verifier_historiques(pile)
    return journal, await pile.sessions()


def nominales(*sauf: str) -> dict[str, list[str]]:
    return {n: NOMINAL for n in ("01", "02", "03", "04", "05") if n not in sauf}


def compter(journal: list[Evenement], type_evenement: str) -> int:
    return sum(1 for e in journal if e["type"] == type_evenement)


# --- Recette refusée puis corrigée --------------------------------------------------------


async def test_recette_refusee_puis_corrigee(url_base: str) -> None:
    scenario = Scenario({("02", R, 1): Comportement.REFUSEE})
    async with pile_demarree(url_base, scenario=scenario) as pile:
        await pile.creer_projet_jouet()
        journal, sessions = await fin_verifiee(pile)

        assert passes_lancees(journal, sessions) == {
            **nominales("02"),
            "02": ["DEVELOPPEMENT", "RECETTE", "CORRECTION", "RECETTE"],
        }
        assert sessions["02"]["nb_recettes_refusees"] == 1
        verdicts = [
            e["donnees"]["verdict"]
            for e in journal
            if e["type"] == "passe.terminee" and e["session_id"] == sessions["02"]["id"]
        ]
        assert verdicts == [None, "REFUSEE", None, "VALIDEE"]
        etapes = noms_transitions(journal, sessions, "02")
        assert "EN_RECETTE/VerdictRendu/refusee" in etapes
        # RG-05 : refus, puis correction lancée sur la même branche, puis nouvelle recette.
        refus = etapes.index("EN_RECETTE/VerdictRendu/refusee")
        assert etapes[refus + 1] == "A_CORRIGER/CreneauLibre/correction"
        # RG-02 : la seconde recette est faite par un agent qui n'a ni développé ni corrigé.
        agents = [
            e["donnees"]["agent"]
            for e in journal
            if e["type"] == "passe.lancee" and e["session_id"] == sessions["02"]["id"]
        ]
        assert agents[3] not in (agents[0], agents[2])


# --- Blocage et réponse du porteur ----------------------------------------------------------


async def test_blocage_puis_reponse_du_porteur(url_base: str) -> None:
    scenario = Scenario({("03", D, 1): Comportement.BLOQUE})
    async with pile_demarree(url_base, scenario=scenario) as pile:
        await pile.creer_projet_jouet()

        async def escalade_de_la_03() -> list[dict[str, Any]]:
            sessions = await pile.sessions()
            return [
                e
                for e in await pile.escalades("OUVERTE")
                if e["session_id"] == sessions["03"]["id"]
            ]

        [escalade] = await attendre(escalade_de_la_03, message="escalade de la session 03")
        assert (await pile.etats())["03"] == "BLOQUEE"
        assert escalade["categorie"] == "DECISION_PRODUIT"
        # Les autres sessions continuent pendant le blocage (RG : une session bloquée ne
        # suspend pas le projet).
        await attendre(lambda: _etat_est(pile, "05", "FUSIONNEE"), message="session 05 fusionnée")
        assert (await pile.etats())["03"] == "BLOQUEE"

        decision = await pile.api(
            "POST",
            f"/escalades/{escalade['id']}/reponse",
            json={"commentaire": "Retenir le comportement A."},
        )
        journal, sessions = await fin_verifiee(pile)

        assert passes_lancees(journal, sessions) == {
            **nominales("03"),
            "03": ["DEVELOPPEMENT", "DEVELOPPEMENT", "RECETTE"],
        }
        repondue = await pile.api("GET", f"/escalades/{escalade['id']}")
        assert repondue["etat"] == "REPONDUE"
        assert repondue["reponse"] == "Retenir le comportement A."
        assert repondue["repondu_par"] == "humain:porteur-e2e"
        # RG-11 : la décision est écrite dans le dépôt, puis remise à la passe suivante.
        fichier = decision["fichier"]
        assert fichier.startswith("decisions/") and fichier.endswith(".md")
        assert fichier in pile.depot.fichiers_main
        [reprise] = [
            p
            for p in pile.simule.passes.values()
            if p.ordre.session_numero == "03" and p.ordre.type_passe is D and p.rang == 2
        ]
        assert fichier in reprise.ordre.fichiers_prioritaires
        assert "Retenir le comportement A." in reprise.ordre.prompt
        assert {"escalade.creee", "decision.consignee"} <= set(types(journal))
        etapes = noms_transitions(journal, sessions, "03")
        assert [e for e in etapes if e.startswith("BLOQUEE/")] == [
            "BLOQUEE/ReponseHumaine/reprise-developpement"
        ]


async def _etat_est(pile: Pile, numero: str, etat: str) -> bool:
    return (await pile.etats()).get(numero) == etat


# --- Conflit avec main ----------------------------------------------------------------------


async def test_conflit_avec_main_puis_mise_a_jour(url_base: str) -> None:
    scenario = Scenario({("04", R, 1): Comportement.VALIDEE_PUIS_CONFLIT})
    async with pile_demarree(url_base, scenario=scenario) as pile:
        await pile.creer_projet_jouet()
        journal, sessions = await fin_verifiee(pile)

        assert passes_lancees(journal, sessions) == {
            **nominales("04"),
            "04": ["DEVELOPPEMENT", "RECETTE", "MISE_A_JOUR"],
        }
        assert noms_transitions(journal, sessions, "04")[-4:] == [
            "A_FUSIONNER/ConditionsFusionEvaluees/conflit",
            "EN_DEVELOPPEMENT/CreneauLibre/mise-a-jour",
            "EN_DEVELOPPEMENT/PasseTerminee/mise-a-jour-sans-code",
            "A_FUSIONNER/ConditionsFusionEvaluees/fusion",
        ]
        assert not pile.depot.branche(sessions["04"]["branche"]).conflit


# --- Budget épuisé --------------------------------------------------------------------------


async def test_budget_epuise_puis_releve(url_base: str) -> None:
    async with pile_demarree(url_base) as pile:
        projet_id = await pile.creer_projet_jouet(budget_total_eur="0.50")

        # Point fixe attendu sur des faits, jamais sur un délai (`_budget_a_l_arret`) ; puis
        # un tour de plus, constaté par son refus journalisé, ne change rien. Un refus n'est
        # journalisé que s'il change (session 30, R5) : baisser le plafond en provoque un.
        journal = await attendre(
            lambda: _budget_a_l_arret(pile), message="toutes les sessions refusées pour budget"
        )
        refus = compter(journal, "budget.lancements_refuses")
        reglages = await pile.api("GET", f"/projets/{projet_id}/reglages")
        await pile.api(
            "PUT", f"/projets/{projet_id}/reglages", json={**reglages, "budget_total_eur": "0.49"}
        )
        suite = await attendre(
            lambda: _apres_refus(pile, refus), message="tour d'ordonnancement suivant"
        )
        # RG-07 : 0,50 € de plafond, 0,10 € par passe (`GRILLE`) : exactement cinq passes,
        # la cinquième portant l'enveloppe à 100 % ; ni une de moins (seuil trop strict) ni une
        # de plus (seuil dépassé). Plus rien ne démarre et le projet n'est pas terminé.
        assert compter(journal, "passe.lancee") == PASSES_DANS_LE_PLAFOND
        assert sum(_couts(journal), Decimal(0)) == Decimal("0.50")
        assert compter(suite, "passe.lancee") == PASSES_DANS_LE_PLAFOND
        assert "projet.termine" not in types(suite)
        journal = suite
        budget = [e for e in await pile.escalades("OUVERTE") if e["categorie"] == "BUDGET"]
        assert sorted(e["question"] for e in budget) == [
            "100\u202f% du plafond total du projet atteint : que faire ?",
            "80\u202f% du plafond total du projet atteint : que faire ?",
        ]
        assert compter(journal, "budget.seuil_franchi") == 2

        # Le porteur relève le plafond dans les réglages : le pilotage repart aussitôt.
        await pile.api(
            "PUT", f"/projets/{projet_id}/reglages", json={**reglages, "budget_total_eur": "10"}
        )
        journal, sessions = await fin_verifiee(pile)

        assert passes_lancees(journal, sessions) == nominales()
        assert compter(journal, "budget.seuil_franchi") == 2
        assert compter(journal, "budget.seuil_retabli") == 2
        assert "humain.reglages.modifies" in types(journal)
        # Coût engagé : jamais au-delà du plafond tant qu'il valait 0,50 €.
        couts = _couts(journal[: _indice(journal, "humain.reglages.modifies")])
        assert sum(couts, Decimal(0)) <= Decimal("0.50")
        escalades = await pile.escalades()
        assert {e["etat"] for e in escalades if e["categorie"] == "BUDGET"} == {"ANNULEE"}


PASSES_DANS_LE_PLAFOND = 5
"""0,50 € de plafond à 0,10 € la passe (`GRILLE`) : la cinquième porte l'enveloppe à 100 %."""


async def _budget_a_l_arret(pile: Pile) -> list[Evenement] | None:
    """Journal, si le pilotage est à l'arrêt pour budget épuisé ; `None` sinon.

    Arrêt constaté sans délai, sur des faits publiés : aucune passe ouverte (chaque
    `passe.lancee` a son `passe.terminee`), et le dernier tour d'ordonnancement, journalisé
    après la dernière passe terminée, a refusé pour budget (`budget.lancements_refuses`)
    **toutes** les sessions qui attendent une passe. Une passe décidée mais pas encore
    journalisée laisse sa session hors de ce refus : la condition reste fausse. Les états
    sont lus avant le journal, pour qu'un lancement entre les deux lectures se voie.
    """
    sessions = await pile.sessions()
    journal = await pile.journal()
    lancees = sorted(e["passe_id"] for e in journal if e["type"] == "passe.lancee")
    terminees = sorted(e["passe_id"] for e in journal if e["type"] == "passe.terminee")
    refus = [i for i, e in enumerate(journal) if e["type"] == "budget.lancements_refuses"]
    # RG-07 : un lancement de trop se signale aussitôt, sans attendre la fin du délai.
    assert len(lancees) <= PASSES_DANS_LE_PLAFOND, f"{len(lancees)} passes lancées pour 0,50 €"
    if not refus or lancees != terminees:
        return None
    fins = [i for i, e in enumerate(journal) if e["type"] == "passe.terminee"]
    if fins and refus[-1] < fins[-1]:
        return None
    en_attente = {n for n, s in sessions.items() if s["etat"] in EN_ATTENTE_DE_PASSE}
    refusees = set(journal[refus[-1]]["donnees"]["sessions"])
    return journal if en_attente and refusees == en_attente else None


async def _apres_refus(pile: Pile, refus: int) -> list[Evenement] | None:
    """Journal dès qu'un nouveau refus pour budget y figure (tour suivant constaté)."""
    journal = await pile.journal()
    return journal if compter(journal, "budget.lancements_refuses") > refus else None


def _couts(journal: list[Evenement]) -> list[Decimal]:
    return [Decimal(e["donnees"]["cout_eur"]) for e in journal if e["type"] == "passe.terminee"]


def _indice(journal: list[Evenement], type_evenement: str) -> int:
    return next(i for i, e in enumerate(journal) if e["type"] == type_evenement)


# --- CI rouge sur main ----------------------------------------------------------------------


async def test_ci_rouge_sur_main_session_de_reparation(url_base: str) -> None:
    """RG-12 (`spec` § 2.4, étape 5) : `main` rouge suspend tout lancement, sauf la session
    de réparation que crée l'Orchestrateur ; sa fusion rend `main` verte, le projet reprend."""
    async with pile_demarree(url_base) as pile:
        # RG-12 : `main` est rouge avant même l'approbation du plan. Le test ne la répare
        # pas lui-même : c'est la fusion de la session de réparation qui la rend verte.
        pile.depot.ci_main_verte = False
        await pile.creer_projet_jouet()
        journal, sessions = await fin_verifiee(pile)

        assert pile.depot.ci_main_verte is True
        assert passes_lancees(journal, sessions) == {**nominales(), "R1": NOMINAL}
        [creation] = [e for e in journal if e["type"] == "reparation.creee"]
        assert creation["donnees"]["session"] == "R1"
        assert sessions["R1"]["nom"] == "Réparation de la CI de main"
        assert pile.depot.branche("session/R1-reparation-de-la-ci-de-main").fusionnee

        # Pendant la suspension, seule R1 reçoit des créneaux : aucune passe d'une session
        # du plan, aucun créneau refusé ni accordé à 01, qui ne fait que passer `PRETE`.
        par_id = numeros_par_id(sessions)
        fusion_r1 = next(
            i
            for i, e in enumerate(journal)
            if e["type"] == "session.fusionnee" and par_id[e["session_id"]] == "R1"
        )
        assert _indice(journal, "reparation.creee") < fusion_r1
        avant = journal[:fusion_r1]
        lancees_avant = {
            par_id[e["session_id"]]
            for e in avant
            if e["type"] == "passe.lancee" and e["session_id"]
        }
        assert lancees_avant == {"R1"}
        assert [
            e["donnees"]["transition"]
            for e in avant
            if e["type"] == "session.transition" and par_id[e["session_id"]] == "01"
        ] == ["PLANIFIEE/DependancesEvaluees/satisfaites"]
        assert "lancement-refuse" not in " ".join(noms_transitions(journal, sessions, "01"))


async def test_main_devient_rouge_pendant_une_passe(url_base: str) -> None:
    """R3 de la recette S-24 : `main` devient rouge en cours de projet. La passe déjà en
    cours se termine normalement ; ensuite, seule la session de réparation part, jusqu'à ce
    que sa fusion rende `main` verte ; le projet se termine."""
    scenario = Scenario(etats_en_cours=5)  # chaque passe dure quelques observations
    async with pile_demarree(url_base, scenario=scenario) as pile:
        await pile.creer_projet_jouet()

        async def passe_01_en_cours() -> str | None:
            journal = await pile.journal()
            terminees = {e["passe_id"] for e in journal if e["type"] == "passe.terminee"}
            sessions = await pile.sessions()
            id_01 = sessions["01"]["id"]
            for e in journal:
                if e["type"] == "passe.lancee" and e["session_id"] == id_01:
                    return None if e["passe_id"] in terminees else str(e["passe_id"])
            return None

        en_cours = await attendre(passe_01_en_cours, message="passe de la session 01 en cours")
        pile.depot.ci_main_verte = False
        journal = await pile.journal()
        assert en_cours not in {e["passe_id"] for e in journal if e["type"] == "passe.terminee"}, (
            "précondition : `main` doit devenir rouge pendant la passe"
        )

        journal, sessions = await fin_verifiee(pile)

        assert pile.depot.ci_main_verte is True
        assert passes_lancees(journal, sessions) == {**nominales(), "R1": NOMINAL}
        [fin] = [e for e in journal if e["type"] == "passe.terminee" and e["passe_id"] == en_cours]
        assert fin["donnees"]["etat"] == "TERMINEE"
        # De la création de R1 à sa fusion, aucune passe d'une session du plan ne part.
        par_id = numeros_par_id(sessions)
        creation = _indice(journal, "reparation.creee")
        fusion_r1 = next(
            i
            for i, e in enumerate(journal)
            if e["type"] == "session.fusionnee" and par_id[e["session_id"]] == "R1"
        )
        assert creation < fusion_r1
        lancees = {
            par_id[e["session_id"]]
            for e in journal[creation:fusion_r1]
            if e["type"] == "passe.lancee" and e["session_id"]
        }
        assert lancees == {"R1"}


# --- Redémarrage du worker en cours de projet -----------------------------------------------


async def test_redemarrage_du_worker_pendant_une_passe(url_base: str) -> None:
    # Chaque passe reste en cours pendant quelques observations (≈ 1 s chacune).
    scenario = Scenario(etats_en_cours=5)
    async with pile_demarree(url_base, scenario=scenario) as pile:
        await pile.creer_projet_jouet()

        async def passe_de_session_en_cours() -> uuid.UUID | None:
            journal = await pile.journal()
            terminees = {e["passe_id"] for e in journal if e["type"] == "passe.terminee"}
            for e in journal:
                if (
                    e["type"] == "passe.lancee"
                    and e["session_id"]
                    and e["passe_id"] not in terminees
                ):
                    return uuid.UUID(e["passe_id"])
            return None

        en_cours = await attendre(passe_de_session_en_cours, message="passe de session en cours")
        await pile.arreter_worker()
        # Sans worker, rien n'avance : la passe reste ouverte, le projet n'est pas terminé.
        await asyncio.sleep(3)
        journal = await pile.journal()
        assert str(en_cours) not in {
            e["passe_id"] for e in journal if e["type"] == "passe.terminee"
        }
        relance = datetime.now(UTC)
        await pile.redemarrer_worker()
        journal, sessions = await fin_verifiee(pile)

        # Aucune passe relancée ni perdue : chaque passe lancée une seule fois par l'agent,
        # la passe interrompue reprise par le nouveau worker et terminée normalement.
        assert passes_lancees(journal, sessions) == nominales()
        lancees = pile.simule.lancements()
        assert len(lancees) == len(set(lancees)) == compter(journal, "passe.lancee")
        [fin] = [
            e for e in journal if e["type"] == "passe.terminee" and e["passe_id"] == str(en_cours)
        ]
        assert fin["donnees"]["etat"] == "TERMINEE"
        assert datetime.fromisoformat(fin["cree_le"]) >= relance
        assert {e["donnees"]["etat"] for e in journal if e["type"] == "passe.terminee"} == {
            "TERMINEE"
        }
        assert pile.redemarrages == 1
