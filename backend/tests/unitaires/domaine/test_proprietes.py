"""Tests par propriétés (Hypothesis) de la machine à états.

Des séquences d'événements aléatoires (faits aléatoires compris) sont appliquées à une
session ; les événements refusés (`TransitionInterdite`) laissent la session inchangée.
Propriétés vérifiées à chaque pas :

- aucune séquence ne fait sortir d'un état final ;
- RG-05 : jamais de passe de correction une fois le plafond de recettes refusées atteint ;
- RG-06 : jamais plus de trois échecs consécutifs, jamais de relance après le troisième,
  changement d'agent dès le deuxième ;
- RG-07 : aucune passe lancée sans budget ; RG-12 : aucune hors réparation si `main` est rouge ;
- déterminisme : au plus une ligne de la table s'applique à tout couple (session, événement).
"""

from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from cadence.domaine.etats.actions import Action, Fusionner, LancerPasse, RelancerPasse
from cadence.domaine.etats.evenements import (
    Abandon,
    AucunModele,
    BlocageDemande,
    ConditionsFusionEvaluees,
    CreneauLibre,
    DelaiDepasse,
    DependancesEvaluees,
    Evenement,
    PasseEchouee,
    PasseTerminee,
    ReponseHumaine,
    VerdictPerime,
    VerdictRendu,
)
from cadence.domaine.etats.modele import (
    ETATS_FINAUX,
    Etat,
    EtatCompteRendu,
    Session,
    TransitionInterdite,
    TypePasse,
    Verdict,
)
from cadence.domaine.etats.table import TABLE, appliquer, transitions_applicables

FICHIERS = st.sampled_from(
    ["backend/src/a.py", "rapports/04-machine-etats.md"] * 6
    + [
        "rapports/04-machine-etats.recette.md",
        "ROADMAP.md",
        "sessions/04-machine-etats.md",
        "rapports/05-format-plan.md",
    ]
)
AGENTS = st.sampled_from(["a", "b", "c"])
MONTANTS = st.decimals(min_value=0, max_value=200, places=2)
# Faits biaisés vers le cas nominal pour que les séquences atteignent les états profonds.
SOUVENT_VRAI = st.sampled_from([True] * 9 + [False])
SOUVENT_FAUX = st.sampled_from([False] * 9 + [True])

PAR_TYPE: dict[type, st.SearchStrategy[Evenement]] = {
    DependancesEvaluees: st.builds(
        DependancesEvaluees,
        st.lists(st.sampled_from([Etat.FUSIONNEE] * 4 + list(Etat)), max_size=3).map(tuple),
        st.lists(SOUVENT_VRAI, max_size=2).map(tuple),
    ),
    CreneauLibre: st.builds(
        CreneauLibre,
        st.sampled_from([Decimal(1000)] * 4) | MONTANTS,
        MONTANTS,
        MONTANTS,
        SOUVENT_FAUX,
        SOUVENT_VRAI,
    ),
    PasseTerminee: st.builds(
        PasseTerminee,
        st.sampled_from([EtatCompteRendu.TERMINEE] * 4 + [EtatCompteRendu.BLOQUEE]),
        SOUVENT_VRAI,
        SOUVENT_VRAI,
        SOUVENT_VRAI,
        st.lists(FICHIERS, max_size=2).map(tuple),
        st.integers(0, 3),
        st.integers(2, 5),
        st.lists(st.sampled_from(["x", "y"]), max_size=1).map(tuple),
        st.lists(st.sampled_from(["x", "y"]), min_size=1, max_size=2).map(tuple),
        st.booleans(),
    ),
    PasseEchouee: st.builds(PasseEchouee, st.just("plantage")),
    DelaiDepasse: st.builds(DelaiDepasse),
    VerdictRendu: st.builds(
        VerdictRendu,
        st.sampled_from([Verdict.REFUSEE] * 6 + list(Verdict)),
        st.sampled_from([0, 0, 0, 1]),
        AGENTS,
        st.frozensets(st.sampled_from(["a", "d"]), max_size=1),
        st.lists(
            st.sampled_from(["rapports/04-machine-etats.recette.md"] * 4 + ["backend/src/a.py"]),
            max_size=1,
        ).map(tuple),
    ),
    ConditionsFusionEvaluees: st.builds(
        ConditionsFusionEvaluees,
        SOUVENT_VRAI,
        SOUVENT_VRAI,
        SOUVENT_VRAI,
        SOUVENT_FAUX,
        alertes_sans_reponse=st.sampled_from([(), (), (), ("a.py:2",)]),
        alertes_retablies=st.sampled_from([(), (), (), ("a.py:2",)]),
    ),
    VerdictPerime: st.builds(VerdictPerime),
    ReponseHumaine: st.builds(ReponseHumaine, SOUVENT_VRAI),
    BlocageDemande: st.builds(BlocageDemande, st.just("spec")),
    AucunModele: st.builds(AucunModele, st.just("aucun candidat")),
    Abandon: st.builds(Abandon),
}
evenements: st.SearchStrategy[Evenement] = st.one_of(*PAR_TYPE.values())


RARES = {PasseEchouee, DelaiDepasse}


def _types_pertinents(etat: Etat) -> list[type]:
    """Types d'événement prévus par la table pour cet état, pondérés.

    L'abandon et le blocage sont tirés à part ; les échecs techniques sont moins fréquents.
    """
    types = {t.evenement for t in TABLE if t.source is etat} - {Abandon, BlocageDemande}
    return [
        t for t in sorted(types, key=lambda t: t.__name__) for _ in range(1 if t in RARES else 4)
    ]


sessions_initiales = st.builds(
    Session,
    numero=st.just("04"),
    etat=st.sampled_from([Etat.PLANIFIEE, Etat.PRETE]),
    recettes_max=st.integers(1, 3),
    reparation=st.booleans(),
)

Pas = tuple[Session, Evenement, Session, tuple[Action, ...]]


def _derouler(data: st.DataObject, depart: Session, longueur: int = 80) -> list[Pas]:
    """Tire à chaque pas un événement, le plus souvent prévu pour l'état courant.

    Sept tirages sur cent sont un événement quelconque (souvent interdit, ce qui vérifie
    que l'erreur laisse la session intacte), deux un blocage et un un abandon.
    """
    pas: list[Pas] = []
    courante = depart
    for _ in range(longueur):
        if courante.est_finale and pas and pas[-1][0].est_finale:
            break
        tirage = data.draw(st.integers(0, 99))
        pertinents = _types_pertinents(courante.etat)
        if tirage == 0:
            evenement = data.draw(PAR_TYPE[Abandon])
        elif tirage < 3:
            evenement = data.draw(PAR_TYPE[BlocageDemande])
        elif tirage < 10 or not pertinents:
            evenement = data.draw(evenements)
        else:
            evenement = data.draw(PAR_TYPE[data.draw(st.sampled_from(pertinents))])
        try:
            resultat = appliquer(courante, evenement)
        except TransitionInterdite:
            pas.append((courante, evenement, courante, ()))
            continue
        pas.append((courante, evenement, resultat.session, resultat.actions))
        courante = resultat.session
    return pas


@given(st.data(), sessions_initiales)
def test_aucune_sequence_ne_sort_d_un_etat_final(data: st.DataObject, depart: Session) -> None:
    for avant, _e, apres, actions in _derouler(data, depart):
        if avant.est_finale:
            assert apres == avant
            assert actions == ()


@given(st.data(), sessions_initiales)
def test_rg05_plafond_de_recettes_refusees(data: st.DataObject, depart: Session) -> None:
    """RG-05 : aucune correction une fois le plafond atteint ; la session est alors bloquée."""
    for _avant, _e, apres, actions in _derouler(data, depart):
        if LancerPasse(TypePasse.CORRECTION) in actions:
            assert apres.nb_recettes_refusees < apres.recettes_max
        assert apres.nb_recettes_refusees <= apres.recettes_max
        assert not (apres.etat is Etat.A_CORRIGER and apres.plafond_recettes_atteint)
        if apres.plafond_recettes_atteint:
            assert apres.etat in (Etat.BLOQUEE, *ETATS_FINAUX)


@given(st.data(), sessions_initiales)
def test_rg06_echecs_techniques_bornes(data: st.DataObject, depart: Session) -> None:
    """RG-06 : au plus trois échecs consécutifs ; changement d'agent au deuxième."""
    for avant, _e, apres, actions in _derouler(data, depart):
        assert apres.echecs_consecutifs <= 3
        if apres.echecs_consecutifs == 3:
            assert apres.etat in (Etat.BLOQUEE, *ETATS_FINAUX)
        for action in actions:
            if isinstance(action, RelancerPasse):
                assert 1 <= avant.echecs_consecutifs <= 2
                assert action.changer_agent is (avant.echecs_consecutifs == 2)


@given(st.data(), sessions_initiales)
def test_rg07_rg12_aucun_lancement_interdit(data: st.DataObject, depart: Session) -> None:
    """RG-07 (budget), RG-12 (CI de main) et interrupteur d'arrêt respectés à chaque lancement."""
    for avant, evenement, _apres, actions in _derouler(data, depart):
        if any(isinstance(a, LancerPasse | RelancerPasse) for a in actions):
            assert isinstance(evenement, CreneauLibre)
            budget = evenement.budget_eur
            assert budget is None or (
                evenement.cout_engage_eur < budget
                and evenement.cout_engage_eur + evenement.cout_estime_passe_eur <= budget
            )
            assert evenement.ci_main_verte or avant.reparation
            assert not evenement.interrupteur_arret


@given(st.data(), sessions_initiales)
def test_une_seule_passe_a_la_fois(data: st.DataObject, depart: Session) -> None:
    """`spec` § 2.4 : une passe au plus par session ; on ne lance pas sur une passe en cours."""
    for avant, _e, _apres, actions in _derouler(data, depart):
        if any(isinstance(a, LancerPasse | RelancerPasse) for a in actions):
            assert avant.passe_en_cours is None


@given(st.data(), sessions_initiales)
def test_rg04_fusion_seulement_depuis_a_fusionner(data: st.DataObject, depart: Session) -> None:
    """RG-04 : `Fusionner` n'est émis que depuis A_FUSIONNER avec des conditions réunies."""
    for avant, evenement, apres, actions in _derouler(data, depart):
        if Fusionner() in actions:
            assert avant.etat is Etat.A_FUSIONNER
            assert isinstance(evenement, ConditionsFusionEvaluees)
            assert not evenement.alertes_sans_reponse and not evenement.alertes_retablies
            assert apres.etat is Etat.FUSIONNEE


@given(
    st.builds(
        Session,
        numero=st.just("04"),
        etat=st.sampled_from(list(Etat)),
        nb_recettes_refusees=st.integers(0, 5),
        recettes_max=st.integers(1, 4),
        echecs_consecutifs=st.integers(0, 3),
        passe_en_cours=st.none() | st.sampled_from(list(TypePasse)),
        derniere_passe=st.none() | st.sampled_from(list(TypePasse)),
        etat_avant_blocage=st.none() | st.sampled_from(list(Etat)),
        reparation=st.booleans(),
    ),
    evenements,
)
def test_au_plus_une_ligne_applicable(session: Session, evenement: Evenement) -> None:
    """Déterminisme : les gardes d'un même couple (état, événement) sont exclusives."""
    assert len(transitions_applicables(session, evenement)) <= 1
