"""Gardes pures et règles de gestion RG-01 à RG-12 (`spec/SPECIFICATION.md` § 2.9).

Chaque test cite la règle qu'il vérifie dans son nom ou sa docstring.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from aides.domaine import (
    RAPPORT,
    RAPPORT_RECETTE,
    creneau,
    en_developpement,
    en_recette,
    fin_passe,
    fusion,
    session,
    verdict,
)
from cadence.domaine.etats import gardes
from cadence.domaine.etats.actions import (
    EscaladerAlerteSecurite,
    Fusionner,
    LancerPasse,
    RelancerPasse,
)
from cadence.domaine.etats.evenements import DependancesEvaluees, ReponseHumaine
from cadence.domaine.etats.modele import (
    Etat,
    EtatCompteRendu,
    Session,
    TransitionInterdite,
    TypePasse,
    Verdict,
)
from cadence.domaine.etats.table import TABLE, appliquer, besoin_de_passe

# --- RG-01 --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("dependances", "jalons", "attendu"),
    [
        ((), (), True),
        ((Etat.FUSIONNEE,), (True, True), True),
        ((Etat.FUSIONNEE, Etat.A_FUSIONNER), (True,), False),
        ((Etat.ABANDONNEE,), (), False),
        ((Etat.FUSIONNEE,), (True, False), False),
    ],
)
def test_rg01_dependances_fusionnees_et_jalons_leves(
    dependances: tuple[Etat, ...], jalons: tuple[bool, ...], attendu: bool
) -> None:
    """RG-01 : une session ne démarre que si dépendances `FUSIONNEE` et jalons levés."""
    assert gardes.dependances_satisfaites(DependancesEvaluees(dependances, jalons)) is attendu


def test_rg01_jalon_ouvert_garde_la_session_planifiee() -> None:
    resultat = appliquer(session(Etat.PLANIFIEE), DependancesEvaluees((Etat.FUSIONNEE,), (False,)))
    assert resultat.session.etat is Etat.PLANIFIEE


# --- RG-02 et RG-03 -----------------------------------------------------------------


def test_rg02_agent_de_recette_distinct() -> None:
    """RG-02 : l'agent de recette n'a ni développé ni corrigé la session."""
    assert gardes.agent_recette_autorise("b", {"a", "c"})
    assert not gardes.agent_recette_autorise("a", {"a", "c"})


def test_rg02_recette_par_un_agent_ayant_touche_est_invalidee() -> None:
    resultat = appliquer(en_recette(), verdict(agent_recette="x", agents_ayant_touche={"x"}))
    assert resultat.session.etat is Etat.EN_RECETTE
    assert resultat.transition.endswith("invalide-rg02")


@pytest.mark.parametrize(
    ("fichiers", "attendu"),
    [
        ((RAPPORT_RECETTE,), True),
        ((), True),
        ((RAPPORT_RECETTE, "backend/src/a.py"), False),
        ((RAPPORT,), False),
        (("rapports/05-format-plan.recette.md",), False),
        (("rapports/04-x/y.recette.md",), False),
        (("rapports/04b-variante.recette.md",), False),
    ],
)
def test_rg03_la_recette_ne_pousse_que_son_rapport(
    fichiers: tuple[str, ...], attendu: bool
) -> None:
    """RG-03 : l'agent de recette ne pousse que son rapport ; tout autre commit l'invalide."""
    assert gardes.recette_ne_pousse_que_son_rapport(fichiers, "04") is attendu


def test_rg03_priorite_des_motifs_d_invalidation() -> None:
    faits = verdict(
        agent_recette="x",
        agents_ayant_touche=frozenset({"x"}),
        fichiers_modifies=("src/a.py",),
        criteres_bloquants_en_echec=1,
    )
    assert gardes.motif_invalidation(faits, "04") is gardes.MotifInvalidation.AGENT_NON_DISTINCT
    faits = replace(faits, agent_recette="y")
    assert gardes.motif_invalidation(faits, "04") is gardes.MotifInvalidation.COMMIT_HORS_RAPPORT
    faits = replace(faits, fichiers_modifies=())
    assert gardes.motif_invalidation(faits, "04") is gardes.MotifInvalidation.VERDICT_INCOHERENT
    faits = replace(faits, valeur=Verdict.REFUSEE)
    assert gardes.motif_invalidation(faits, "04") is None


# --- RG-04 --------------------------------------------------------------------------


def test_rg04_seul_l_etat_a_fusionner_produit_une_fusion() -> None:
    """RG-04 : seule la ligne A_FUSIONNER, conditions revérifiées, émet `Fusionner`."""
    lignes = [t for t in TABLE if any(isinstance(a, Fusionner) for a in t.actions)]
    assert [t.nom for t in lignes] == ["A_FUSIONNER/ConditionsFusionEvaluees/fusion"]


@pytest.mark.parametrize(
    "champ", ["ci_verte", "verdict_sur_dernier_commit_de_code", "rapports_presents"]
)
def test_rg04_condition_de_fusion_manquante(champ: str) -> None:
    faits = fusion(**{champ: False})
    assert not gardes.conditions_fusion_reunies(faits)
    resultat = appliquer(session(Etat.A_FUSIONNER), faits)
    assert resultat.session.etat is Etat.A_FUSIONNER
    assert resultat.actions == ()


def test_rg04_conflit_renvoie_en_mise_a_jour() -> None:
    assert not gardes.conditions_fusion_reunies(fusion(conflit=True))


# --- RG-05 --------------------------------------------------------------------------


def test_rg05_troisieme_recette_refusee_bloque_et_escalade() -> None:
    """RG-05 (§ 2.6) : la 3e recette refusée met la session en BLOQUEE avec escalade ;
    jamais de 4e recette sans décision humaine."""
    s = en_recette()
    for _ in range(2):
        s = appliquer(s, verdict(Verdict.REFUSEE)).session
        assert s.etat is Etat.A_CORRIGER
        s = appliquer(s, creneau()).session
        s = appliquer(s, fin_passe()).session
        s = appliquer(s, creneau()).session
    resultat = appliquer(s, verdict(Verdict.REFUSEE))
    assert resultat.session.etat is Etat.BLOQUEE
    assert resultat.session.nb_recettes_refusees == 3
    assert resultat.transition.endswith("refusee-plafond")
    with pytest.raises(TransitionInterdite):
        appliquer(resultat.session, creneau())


def test_rg05_plafond_reglable() -> None:
    s = en_recette(recettes_max=1)
    assert appliquer(s, verdict(Verdict.REFUSEE)).session.etat is Etat.BLOQUEE
    s = en_recette(recettes_max=5, nb_recettes_refusees=3)
    assert appliquer(s, verdict(Verdict.REFUSEE)).session.etat is Etat.A_CORRIGER


# --- RG-06 --------------------------------------------------------------------------


def test_rg06_delai_depasse() -> None:
    """RG-06 : une passe dépassant sa durée maximale (3 h par défaut) est arrêtée."""
    debut = datetime(2026, 12, 7, 8, 0, tzinfo=UTC)
    assert not gardes.delai_depasse(debut, debut + timedelta(hours=3))
    assert gardes.delai_depasse(debut, debut + timedelta(hours=3, seconds=1))
    assert gardes.delai_depasse(debut, debut + timedelta(minutes=31), timedelta(minutes=30))


def test_rg06_deux_echecs_changement_d_agent_trois_escalade() -> None:
    """RG-06 : deux échecs consécutifs → changement d'agent ; trois → escalade."""
    s = en_developpement()
    s = appliquer(s, fin_passe(ci_verte=False)).session
    assert appliquer(s, creneau()).actions == (RelancerPasse(changer_agent=False),)
    s = appliquer(s, creneau()).session
    s = appliquer(s, fin_passe(ci_verte=False)).session
    assert appliquer(s, creneau()).actions == (RelancerPasse(changer_agent=True),)
    s = appliquer(s, creneau()).session
    resultat = appliquer(s, fin_passe(ci_verte=False))
    assert resultat.session.etat is Etat.BLOQUEE
    assert resultat.transition.endswith("echec-escalade")


# --- RG-07 et RG-12 -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("budget", "engage", "estime", "attendu"),
    [
        ("100", "90", "10", True),
        ("100", "90", "10.01", False),
        # Session 08 (`spec` § 4.4) : à 100 % du budget, plus rien ne démarre, même à 0 €.
        ("100", "100", "0", False),
        ("0", "0", "0", False),
        ("100", "99.99", "0", True),
    ],
)
def test_rg07_budget(budget: str, engage: str, estime: str, attendu: bool) -> None:
    """RG-07 : aucune passe si coût engagé + coût estimé dépasse le budget, ni à 100 %."""
    assert gardes.budget_suffisant(Decimal(budget), Decimal(engage), Decimal(estime)) is attendu


def test_rg07_sans_budget_aucun_plafond() -> None:
    assert gardes.budget_suffisant(None, Decimal(10**6), Decimal(10**6))


def test_rg07_budget_depasse_aucun_lancement() -> None:
    resultat = appliquer(session(Etat.PRETE), creneau(budget="100", engage="95", estime="10"))
    assert resultat.session.etat is Etat.PRETE
    assert not any(isinstance(a, LancerPasse) for a in resultat.actions)


def test_rg12_ci_rouge_sur_main_suspend_sauf_reparation() -> None:
    """RG-12 : une CI rouge sur `main` suspend tout lancement sauf la session de réparation."""
    rouge = creneau(ci_main_verte=False)
    assert appliquer(session(Etat.PRETE), rouge).session.etat is Etat.PRETE
    reparation = session(Etat.PRETE, reparation=True)
    assert appliquer(reparation, rouge).session.etat is Etat.EN_DEVELOPPEMENT


def test_interrupteur_d_arret_suspend_tout_lancement() -> None:
    faits = creneau(arret=True)
    assert not gardes.lancement_autorise(faits, reparation=True)


# --- RG-08, RG-09, RG-10 ------------------------------------------------------------


def test_rg08_nombre_de_tests_non_diminue() -> None:
    """RG-08 : l'Orchestrateur compare le nombre de tests avant et après chaque PR."""
    assert gardes.nb_tests_non_diminue(10, 10)
    assert not gardes.nb_tests_non_diminue(10, 9)
    resultat = appliquer(en_developpement(), fin_passe(nb_tests_avant=10, nb_tests_apres=9))
    assert resultat.transition.endswith("echec-relance")


@pytest.mark.parametrize(
    ("fichier", "interdit"),
    [
        ("ROADMAP.md", True),
        ("sessions/04-machine-etats.md", True),
        ("sessions/05-format-plan.md", True),
        ("rapports/05-format-plan.md", True),
        ("rapports/04-machine-etats.recette.md", True),
        ("rapports/04-machine-etats.md", False),
        ("backend/src/cadence/domaine/etats/table.py", False),
        ("docs/ROADMAP.md", False),
    ],
)
def test_rg09_fichiers_interdits(fichier: str, interdit: bool) -> None:
    """RG-09 : une PR ne modifie ni le plan, ni le journal, ni les fichiers d'une autre session."""
    assert (gardes.fichiers_interdits([fichier], "04") == (fichier,)) is interdit
    assert gardes.aucun_fichier_interdit([fichier], "04") is not interdit


def test_rg09_passe_modifiant_le_journal_est_un_echec() -> None:
    faits = fin_passe(fichiers_modifies=("ROADMAP.md", RAPPORT))
    assert appliquer(en_developpement(), faits).session.etat is Etat.EN_DEVELOPPEMENT


def test_controle_apres_passe_en_echec_rend_la_passe_non_conforme() -> None:
    """Session 16 : un contrôle après passe en échec est un échec de passe (relance)."""
    faits = fin_passe(controles_en_echec=("perimetre",))
    assert not gardes.verifications_passe_ok(faits, "04")
    assert appliquer(en_developpement(), faits).transition.endswith("echec-relance")


@pytest.mark.parametrize("etat_compte_rendu", list(EtatCompteRendu))
def test_alerte_securite_bloque_la_session_meme_si_l_agent_se_dit_bloque(
    etat_compte_rendu: EtatCompteRendu,
) -> None:
    """Session 16 : un secret ou une vulnérabilité critique l'emporte sur tout compte rendu."""
    faits = fin_passe(compte_rendu=etat_compte_rendu, alerte_securite="secret détecté")
    resultat = appliquer(en_developpement(), faits)
    assert resultat.session.etat is Etat.BLOQUEE
    assert resultat.transition.endswith("alerte-securite")
    assert resultat.actions == (EscaladerAlerteSecurite(),)


def test_rg10_non_verifies_listes_dans_la_pr() -> None:
    """RG-10 : tout élément non vérifié du compte rendu est listé dans la PR."""
    assert gardes.non_verifies_listes(["a"], ["a", "b"])
    assert not gardes.non_verifies_listes(["a", "c"], ["a"])
    faits = fin_passe(non_verifies_compte_rendu=("version X",), non_verifies_pr=())
    assert appliquer(en_developpement(), faits).transition.endswith("echec-relance")


# --- RG-11 --------------------------------------------------------------------------


def test_rg11_decision_consignee_avant_utilisation() -> None:
    """RG-11 : une décision du porteur est consignée avant d'être utilisée."""
    bloquee = session(Etat.BLOQUEE, etat_avant_blocage=Etat.EN_DEVELOPPEMENT)
    resultat = appliquer(bloquee, ReponseHumaine(decision_consignee=False))
    assert resultat.session == bloquee
    assert appliquer(bloquee, ReponseHumaine(True)).session.etat is Etat.PRETE


# --- Transitions interdites ---------------------------------------------------------


def test_verdict_sur_session_planifiee_leve_transition_interdite() -> None:
    with pytest.raises(TransitionInterdite) as erreur:
        appliquer(session(Etat.PLANIFIEE), verdict())
    assert erreur.value.etat is Etat.PLANIFIEE
    assert erreur.value.evenement == "VerdictRendu"
    assert "PLANIFIEE" in str(erreur.value)
    assert "VerdictRendu" in str(erreur.value)


@pytest.mark.parametrize(
    ("depart", "evenement"),
    [
        (session(Etat.FUSIONNEE), creneau()),
        (session(Etat.ABANDONNEE), ReponseHumaine(True)),
        (session(Etat.EN_RECETTE), verdict()),
        (session(Etat.EN_DEVELOPPEMENT, echecs_consecutifs=1), fin_passe()),
        (en_developpement(), creneau()),
        (session(Etat.EN_DEVELOPPEMENT), creneau()),
        (session(Etat.BLOQUEE, etat_avant_blocage=Etat.BLOQUEE), ReponseHumaine(True)),
        (session(Etat.BLOQUEE), DependancesEvaluees((), ())),
    ],
)
def test_transitions_absentes_levent_une_erreur(depart: Session, evenement: object) -> None:
    with pytest.raises(TransitionInterdite, match=depart.etat.value):
        appliquer(depart, evenement)  # type: ignore[arg-type]


def test_table_ambigue_detectee() -> None:
    ligne = TABLE[0]
    with pytest.raises(TransitionInterdite, match="table ambiguë"):
        appliquer(
            session(Etat.PLANIFIEE),
            DependancesEvaluees((), ()),
            table=(ligne, replace(ligne, nom="doublon")),
        )


# --- Sessions en attente de créneau -------------------------------------------------


@pytest.mark.parametrize(
    ("depart", "attendu"),
    [
        (session(Etat.PRETE), True),
        (session(Etat.A_CORRIGER), True),
        (session(Etat.EN_RECETTE), True),
        (en_recette(), False),
        (session(Etat.PLANIFIEE), False),
        (session(Etat.A_FUSIONNER), False),
        (session(Etat.EN_DEVELOPPEMENT, passe_en_cours=TypePasse.CORRECTION), False),
    ],
)
def test_besoin_de_passe(depart: Session, attendu: bool) -> None:
    assert besoin_de_passe(depart) is attendu


# --- Motifs de rejet et d'attente (passe 4 du pilote réel, D-P4-3) -------------------------


@pytest.mark.parametrize(
    ("champs", "attendu"),
    [
        ({}, ()),
        ({"alerte_securite": "secret détecté"}, ("alerte de sécurité : secret détecté",)),
        (
            {"controles_en_echec": ("perimetre",)},
            ("contrôle après passe en échec : perimetre",),
        ),
        (
            {"controles_en_echec": ("perimetre",), "motifs_controles": ("RG-09 : `a` hors zone",)},
            ("RG-09 : `a` hors zone",),
        ),
        ({"pr_presente": False}, ("aucune pull request ouverte sur la branche de la session",)),
        (
            {"ci_verte": False, "detail_ci": "en échec : tests"},
            ("la CI de la branche n'est pas verte : en échec : tests",),
        ),
        ({"nb_tests_avant": 3, "nb_tests_apres": 2}, ("RG-08 : 3 test(s) avant, 2 après",)),
        (
            {"non_verifies_compte_rendu": ("b", "a", "c"), "non_verifies_pr": ("c",)},
            ("RG-10 : éléments « non vérifié » du compte rendu absents de la PR : a ; b",),
        ),
    ],
)
def test_motifs_de_non_conformite(champs: dict[str, object], attendu: tuple[str, ...]) -> None:
    faits = fin_passe(**champs)
    assert gardes.motifs_non_conformite(faits, "04") == attendu
    assert gardes.verifications_passe_ok(faits, "04") is (not attendu)


def test_motifs_de_non_conformite_cumules() -> None:
    faits = fin_passe(rapport_present=False, fichiers_modifies=("ROADMAP.md",))
    motifs = gardes.motifs_non_conformite(faits, "04")
    assert [m.split(" ")[0] for m in motifs] == ["rapport", "RG-09"]


def test_rg10_une_reformulation_n_est_pas_acceptee() -> None:
    """La règle n'est pas affaiblie : aucun rapprochement approximatif de textes."""
    faits = fin_passe(
        non_verifies_compte_rendu=("Le rendu sous Windows",),
        non_verifies_pr=("Rendu Windows non testé",),
    )
    assert not gardes.verifications_passe_ok(faits, "04")


@pytest.mark.parametrize(
    ("champs", "extrait"),
    [
        ({"ci_verte": False, "detail_ci": "en échec : tests"}, "(en échec : tests)"),
        ({"verdict_sur_dernier_commit_de_code": False}, "après le verdict"),
        ({"rapports_presents": False}, "un rapport de la session"),
        ({"conflit": True}, "en conflit"),
        ({"alertes_sans_reponse": ("a.py:2 (r)",)}, "attend votre réponse : a.py:2 (r)"),
        ({"alertes_retablies": ("a.py:2 (r)",)}, "n'écartez plus : a.py:2 (r)"),
    ],
)
def test_motifs_d_attente_de_fusion(champs: dict[str, object], extrait: str) -> None:
    [motif] = gardes.motifs_attente_fusion(fusion(**champs))
    assert extrait in motif
    assert gardes.motifs_attente_fusion(fusion()) == ()
