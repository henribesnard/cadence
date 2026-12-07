"""Fabriques de sessions et d'événements pour les tests du domaine."""

from dataclasses import replace
from decimal import Decimal

from cadence.domaine.etats.evenements import (
    ConditionsFusionEvaluees,
    CreneauLibre,
    PasseTerminee,
    VerdictRendu,
)
from cadence.domaine.etats.modele import Etat, EtatCompteRendu, Session, TypePasse, Verdict

NUMERO = "04"
RAPPORT = "rapports/04-machine-etats.md"
RAPPORT_RECETTE = "rapports/04-machine-etats.recette.md"


def session(etat: Etat, **champs: object) -> Session:
    return replace(Session(NUMERO, etat), **champs)  # type: ignore[arg-type]


def en_developpement(type_passe: TypePasse = TypePasse.DEVELOPPEMENT, **champs: object) -> Session:
    return session(
        Etat.EN_DEVELOPPEMENT, passe_en_cours=type_passe, derniere_passe=type_passe, **champs
    )


def en_recette(**champs: object) -> Session:
    return session(
        Etat.EN_RECETTE,
        passe_en_cours=TypePasse.RECETTE,
        derniere_passe=TypePasse.RECETTE,
        **champs,
    )


def creneau(
    budget: str = "100",
    engage: str = "0",
    estime: str = "10",
    arret: bool = False,
    ci_main_verte: bool = True,
) -> CreneauLibre:
    return CreneauLibre(Decimal(budget), Decimal(engage), Decimal(estime), arret, ci_main_verte)


def fin_passe(**champs: object) -> PasseTerminee:
    base = PasseTerminee(
        compte_rendu=EtatCompteRendu.TERMINEE,
        pr_presente=True,
        ci_verte=True,
        rapport_present=True,
        fichiers_modifies=("backend/src/cadence/domaine/x.py", RAPPORT),
        nb_tests_avant=10,
        nb_tests_apres=12,
    )
    return replace(base, **champs)  # type: ignore[arg-type]


def verdict(valeur: Verdict = Verdict.VALIDEE, **champs: object) -> VerdictRendu:
    base = VerdictRendu(
        valeur=valeur,
        criteres_bloquants_en_echec=0,
        agent_recette="agent-recette",
        agents_ayant_touche=frozenset({"agent-dev"}),
        fichiers_modifies=(RAPPORT_RECETTE,),
    )
    return replace(base, **champs)  # type: ignore[arg-type]


def fusion(**champs: object) -> ConditionsFusionEvaluees:
    base = ConditionsFusionEvaluees(
        ci_verte=True,
        verdict_sur_dernier_commit_de_code=True,
        rapports_presents=True,
        conflit=False,
    )
    return replace(base, **champs)  # type: ignore[arg-type]
