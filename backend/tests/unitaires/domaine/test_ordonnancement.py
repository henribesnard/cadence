"""Ordonnancement pur (`spec/SPECIFICATION.md` § 2.4) : RG-01, priorité, parallélisme,
zones de fichiers, suspension (RG-07, RG-12, interrupteur d'arrêt)."""

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cadence.domaine.etats.modele import Etat
from cadence.domaine.ordonnancement import (
    ContexteProjet,
    SessionPlan,
    Suspension,
    cle_numero,
    est_reparation,
    motif_suspension,
    numero_reparation_suivant,
    ordonnancer,
    sessions_a_rendre_pretes,
    sessions_debloquees,
    sessions_en_attente_de_jalon,
    trier_par_priorite,
    zones_se_recouvrent,
)


def contexte(**champs: object) -> ContexteProjet:
    valeurs: dict[str, object] = {
        "budget_eur": Decimal(100),
        "cout_engage_eur": Decimal(0),
        "interrupteur_arret": False,
        "ci_main_verte": True,
    }
    valeurs.update(champs)
    return ContexteProjet(**valeurs)  # type: ignore[arg-type]


def plan(*sessions: SessionPlan) -> dict[str, SessionPlan]:
    return {s.numero: s for s in sessions}


# --- Étape 1 : RG-01 ----------------------------------------------------------------


def test_rg01_sessions_a_rendre_pretes() -> None:
    """RG-01 : dépendances fusionnées et jalons levés, sinon la session reste PLANIFIEE."""
    sessions = plan(
        SessionPlan("01", Etat.FUSIONNEE),
        SessionPlan("02", Etat.EN_RECETTE, frozenset({"01"})),
        SessionPlan("10", Etat.PLANIFIEE, frozenset({"01"})),
        SessionPlan("3", Etat.PLANIFIEE, frozenset({"01", "02"})),
        SessionPlan("4", Etat.PLANIFIEE, frozenset({"01"}), jalons_leves=False),
        SessionPlan("5", Etat.PLANIFIEE, frozenset({"inconnue"})),
        SessionPlan("6", Etat.PLANIFIEE),
    )
    assert sessions_a_rendre_pretes(sessions) == ("6", "10")


def test_session_que_seul_un_jalon_retient() -> None:
    """RP-19 : ni une dépendance à fusionner, ni une session déjà lancée n'appelle le porteur."""
    sessions = plan(
        SessionPlan("01", Etat.FUSIONNEE),
        SessionPlan("02", Etat.EN_DEVELOPPEMENT, frozenset({"01"}), jalons_leves=False),
        SessionPlan("03", Etat.PLANIFIEE, frozenset({"01"}), jalons_leves=False),
        SessionPlan("04", Etat.PLANIFIEE, frozenset({"02"}), jalons_leves=False),
        SessionPlan("05", Etat.PLANIFIEE, frozenset({"01"})),
    )
    assert sessions_en_attente_de_jalon(sessions) == ("03",)


# --- Étape 2 : priorité -------------------------------------------------------------


@pytest.mark.parametrize(
    ("numeros", "tries"),
    [(["10", "2", "15b", "15", "1"], ["1", "2", "10", "15", "15b"]), (["x", "3"], ["3", "x"])],
)
def test_ordre_naturel_des_numeros(numeros: list[str], tries: list[str]) -> None:
    assert sorted(numeros, key=cle_numero) == tries


def test_priorite_par_chemin_critique_puis_numero() -> None:
    sessions = plan(
        SessionPlan("02", Etat.PRETE),
        SessionPlan("04", Etat.PRETE),
        SessionPlan("10", Etat.PRETE),
        SessionPlan("03", Etat.PLANIFIEE, frozenset({"02"})),
        SessionPlan("05", Etat.PLANIFIEE, frozenset({"03", "04"})),
        SessionPlan("06", Etat.PLANIFIEE, frozenset({"05"})),
    )
    assert sessions_debloquees("02", sessions) == {"03", "05", "06"}
    assert sessions_debloquees("04", sessions) == {"05", "06"}
    assert trier_par_priorite(["10", "04", "02"], sessions) == ("02", "04", "10")


def test_cycle_dans_le_plan_ne_boucle_pas() -> None:
    sessions = plan(
        SessionPlan("1", Etat.PLANIFIEE, frozenset({"2"})),
        SessionPlan("2", Etat.PLANIFIEE, frozenset({"1"})),
    )
    assert sessions_debloquees("1", sessions) == {"2"}


# --- Étape 4 : zones de fichiers ----------------------------------------------------


@pytest.mark.parametrize(
    ("a", "b", "attendu"),
    [
        (["backend/src/cadence/domaine/**"], ["backend/src/cadence/domaine/etats/table.py"], True),
        (["backend/src/cadence/domaine/**"], ["backend/src/cadence/api/**"], False),
        (["docs/a.md"], ["docs/*.md"], True),
        (["**/*.py"], ["frontend/x.ts"], True),
        (["frontend/"], ["frontend/src/app.ts"], True),
        ([], ["backend/"], False),
        (["docs/a.md"], ["docs/b.md"], False),
    ],
)
def test_zones_de_fichiers(a: list[str], b: list[str], attendu: bool) -> None:
    assert zones_se_recouvrent(a, b) is attendu
    assert zones_se_recouvrent(b, a) is attendu


# --- Étape 5 : suspension -----------------------------------------------------------


def test_motif_de_suspension() -> None:
    assert motif_suspension(contexte()) is None
    assert motif_suspension(contexte(interrupteur_arret=True)) is Suspension.ARRET
    assert motif_suspension(contexte(ci_main_verte=False)) is Suspension.CI_MAIN_ROUGE


# --- Boucle complète ----------------------------------------------------------------


def test_parallelisme_et_priorite() -> None:
    """Par défaut 3 passes en parallèle ; les créneaux vont au chemin critique d'abord."""
    sessions = [
        SessionPlan("01", Etat.EN_DEVELOPPEMENT, passe_en_cours=True),
        SessionPlan("02", Etat.PRETE),
        SessionPlan("03", Etat.A_CORRIGER),
        SessionPlan("04", Etat.PRETE),
        SessionPlan("05", Etat.PLANIFIEE, frozenset({"04"})),
    ]
    decision = ordonnancer(sessions, contexte())
    assert decision.lancements == ("04", "02")
    assert decision.suspension is None


def test_parallelisme_reglable() -> None:
    sessions = [SessionPlan(str(n), Etat.PRETE) for n in range(5)]
    assert len(ordonnancer(sessions, contexte(parallelisme_max=4)).lancements) == 4


def test_zones_recouvertes_pas_de_lancement_parallele() -> None:
    sessions = [
        SessionPlan("02", Etat.A_FUSIONNER, fichiers=("backend/src/cadence/persistance/**",)),
        SessionPlan("03", Etat.PRETE, fichiers=("backend/src/cadence/persistance/modeles.py",)),
        SessionPlan("04", Etat.PRETE, fichiers=("backend/src/cadence/domaine/**",)),
        SessionPlan("05", Etat.PRETE, fichiers=("backend/src/cadence/domaine/plan.py",)),
        SessionPlan("06", Etat.EN_RECETTE, fichiers=("backend/src/cadence/persistance/**",)),
    ]
    decision = ordonnancer(sessions, contexte())
    # 03 recouvre 02 (branche ouverte) ; 05 recouvre 04 lancée dans le même tour.
    # 06 a déjà sa branche : sa recette est lancée malgré le recouvrement.
    assert decision.lancements == ("04", "06")


def test_rg07_budget_cumule_sur_les_lancements_du_tour() -> None:
    """RG-07 : le coût estimé des passes lancées dans le même tour s'additionne."""
    sessions = [SessionPlan(n, Etat.PRETE, cout_estime_passe_eur=Decimal(40)) for n in "123"]
    decision = ordonnancer(sessions, contexte(cout_engage_eur=Decimal(10)))
    assert decision.lancements == ("1", "2")
    assert decision.budget_insuffisant == ("3",)


def test_rg12_ci_rouge_sur_main_seule_la_reparation_est_lancee() -> None:
    """RG-12 : CI rouge sur `main` → seule la session de réparation est lancée."""
    sessions = [
        SessionPlan("02", Etat.PRETE),
        SessionPlan("R1", Etat.PRETE, reparation=True),
    ]
    decision = ordonnancer(sessions, contexte(ci_main_verte=False))
    assert decision.suspension is Suspension.CI_MAIN_ROUGE
    assert decision.lancements == ("R1",)
    assert decision.reparation_requise is False


def test_rg12_ci_rouge_sans_session_de_reparation() -> None:
    decision = ordonnancer([SessionPlan("02", Etat.PRETE)], contexte(ci_main_verte=False))
    assert decision.lancements == ()
    assert decision.reparation_requise is True


def test_rg12_reparation_requise_jusqu_a_sa_fusion() -> None:
    """Une réparation non finale suffit ; fusionnée alors que `main` est encore rouge, il en
    faut une nouvelle (`spec` § 2.4, étape 5)."""
    rouge = contexte(ci_main_verte=False)
    en_cours = [SessionPlan("02", Etat.PRETE), SessionPlan("R1", Etat.EN_RECETTE, reparation=True)]
    assert ordonnancer(en_cours, rouge).reparation_requise is False
    fusionnee = [SessionPlan("02", Etat.PRETE), SessionPlan("R1", Etat.FUSIONNEE, reparation=True)]
    assert ordonnancer(fusionnee, rouge).reparation_requise is True
    assert ordonnancer(fusionnee, contexte()).reparation_requise is False


@pytest.mark.parametrize(
    ("numero", "attendu"),
    [("R1", True), ("R12", True), ("R0", False), ("r1", False), ("01", False), ("15b", False)],
)
def test_est_reparation(numero: str, attendu: bool) -> None:
    assert est_reparation(numero) is attendu


def test_numero_reparation_suivant() -> None:
    assert numero_reparation_suivant(["01", "02", "15b"]) == "R1"
    assert numero_reparation_suivant(["01", "R1", "R3", "R2"]) == "R4"
    # Jamais en collision avec un numéro du plan (deux chiffres et une lettre facultative).
    assert not est_reparation("10")


def test_interrupteur_d_arret() -> None:
    sessions = [
        SessionPlan("01", Etat.FUSIONNEE),
        SessionPlan("02", Etat.PRETE, reparation=True),
        SessionPlan("03", Etat.PLANIFIEE, frozenset({"01"})),
    ]
    decision = ordonnancer(sessions, contexte(interrupteur_arret=True))
    assert decision.suspension is Suspension.ARRET
    assert decision.lancements == ()
    assert decision.a_rendre_pretes == ("03",)


ETATS = st.sampled_from(list(Etat))


@given(
    st.lists(
        st.builds(
            SessionPlan,
            numero=st.sampled_from([f"{n:02d}" for n in range(12)]),
            etat=ETATS,
            dependances=st.frozensets(st.sampled_from([f"{n:02d}" for n in range(12)])),
            fichiers=st.lists(st.sampled_from(["a/**", "a/b.py", "c/", "d/e.py"]), max_size=2).map(
                tuple
            ),
            passe_en_cours=st.booleans(),
            reparation=st.booleans(),
            cout_estime_passe_eur=st.decimals(0, 50, places=2),
        ),
        max_size=12,
        unique_by=lambda s: s.numero,
    ),
    st.integers(1, 4),
    st.decimals(0, 200, places=2),
    st.booleans(),
)
def test_proprietes_de_l_ordonnancement(
    sessions: list[SessionPlan], parallelisme: int, budget: Decimal, ci_verte: bool
) -> None:
    """Parallélisme, budget (RG-07), RG-12 et zones respectés pour tout plan."""
    ctx = contexte(parallelisme_max=parallelisme, budget_eur=budget, ci_main_verte=ci_verte)
    decision = ordonnancer(sessions, ctx)
    par_numero = {s.numero: s for s in sessions}
    lancees = [par_numero[n] for n in decision.lancements]
    en_cours = sum(1 for s in sessions if s.passe_en_cours)
    assert len(lancees) <= max(0, parallelisme - en_cours)
    assert all(s.cout_estime_passe_eur is not None for s in lancees)
    assert sum((s.cout_estime_passe_eur or Decimal(0)) for s in lancees) <= budget
    assert all(not s.passe_en_cours for s in lancees)
    if not ci_verte:
        assert all(s.reparation for s in lancees)
    nouvelles = [s for s in lancees if s.etat is Etat.PRETE]
    for i, s in enumerate(nouvelles):
        for autre in nouvelles[i + 1 :]:
            assert not zones_se_recouvrent(s.fichiers, autre.fichiers)


def test_session_a_estimer_garde_son_creneau() -> None:
    """§ 2.4 : une session prioritaire pas encore estimée (prévision changée pendant le tour)
    garde son créneau ; une session moins prioritaire ne le prend pas.

    Cas de l'instabilité de `test_budgets` (S-08) : 01 vient de finir son développement et
    attend sa recette, 02 est `PRETE`, un seul créneau.
    """
    sessions = [
        SessionPlan("01", Etat.EN_RECETTE, cout_estime_passe_eur=None),
        SessionPlan("02", Etat.PRETE, cout_estime_passe_eur=Decimal("0.10")),
    ]
    decision = ordonnancer(sessions, contexte(parallelisme_max=1))
    assert decision.lancements == ()
    assert decision.a_estimer == ("01",)
    # Au tour suivant, avec son estimation, 01 part.
    estimee = [
        SessionPlan("01", Etat.EN_RECETTE, cout_estime_passe_eur=Decimal("0.10")),
        sessions[1],
    ]
    assert ordonnancer(estimee, contexte(parallelisme_max=1)).lancements == ("01",)


def test_session_a_estimer_garde_sa_zone() -> None:
    sessions = [
        SessionPlan("01", Etat.PRETE, fichiers=("src/a/**",), cout_estime_passe_eur=None),
        SessionPlan("02", Etat.PRETE, fichiers=("src/a/b.py",)),
        SessionPlan("03", Etat.PRETE, fichiers=("src/c/**",)),
    ]
    decision = ordonnancer(sessions, contexte())
    assert decision.a_estimer == ("01",)
    assert decision.lancements == ("03",)


@given(
    st.lists(
        st.builds(
            SessionPlan,
            numero=st.sampled_from([f"{n:02d}" for n in range(8)]),
            etat=ETATS,
            passe_en_cours=st.booleans(),
            cout_estime_passe_eur=st.none() | st.decimals(0, 5, places=2),
        ),
        max_size=8,
        unique_by=lambda s: s.numero,
    ),
    st.integers(1, 4),
)
def test_proprietes_priorite_avec_sessions_a_estimer(
    sessions: list[SessionPlan], parallelisme: int
) -> None:
    """Les sessions à estimer comptent dans les créneaux : lancements et attentes
    d'estimation n'en prennent jamais plus qu'il n'y en a de libres."""
    decision = ordonnancer(sessions, contexte(parallelisme_max=parallelisme))
    en_cours = sum(1 for s in sessions if s.passe_en_cours)
    assert len(decision.lancements) + len(decision.a_estimer) <= max(0, parallelisme - en_cours)


def test_a_egalite_une_session_commencee_passe_d_abord() -> None:
    """RP-51 : la 15, débloquée par une réponse, passe avant la 13, neuve. Le chemin critique
    reste premier."""
    treize = SessionPlan("13", Etat.PRETE, fichiers=("docs/API.md",))
    quinze = SessionPlan("15", Etat.PRETE, fichiers=("docs/API.md",), commencee=True)
    assert ordonnancer([treize, quinze], contexte()).lancements == ("15",)
    assert ordonnancer([treize, quinze], contexte(parallelisme_max=1)).lancements == ("15",)
    dependante = SessionPlan("20", Etat.PLANIFIEE, frozenset({"13"}))
    assert ordonnancer([treize, quinze, dependante], contexte()).lancements == ("13",)
