"""Règles des escalades (`spec` § 2.6) : catégories, relances, réponses, décisions."""

import re
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from cadence.domaine.escalades import (
    ECHEANCE_PAR_DEFAUT,
    MOTIF_OBLIGATOIRE,
    OPTION_LAISSER_BLOQUEE,
    REGLES,
    RELANCES,
    Effet,
    EscaladeInvalide,
    EtatEscalade,
    ModeEnvoi,
    Reponse,
    ReponseInvalide,
    chemin_decision,
    laisser_bloquee,
    normaliser_options,
    options_lettrees,
    prochain_recapitulatif,
    prochaine_relance,
    regle,
    suspend_les_lancements,
    texte_decision,
    titre_fichier,
    valider_reponse,
    verifier_options,
)
from cadence.domaine.etats.modele import CategorieEscalade, Etat
from cadence.domaine.ordonnancement import ContexteProjet, SessionPlan, Suspension, ordonnancer

C = CategorieEscalade
PARIS = ZoneInfo("Europe/Paris")
OPTIONS = ("Une seule organisation", "Plusieurs organisations", "Reporter la question")


# --- Catégories et effets -----------------------------------------------------------


def test_option_a_motif_obligatoire() -> None:
    """RP-4 : renvoyer un plan sans dire pourquoi ne servirait à rien."""
    options = ("Approuver", f"Renvoyer {MOTIF_OBLIGATOIRE}")
    with pytest.raises(ReponseInvalide, match="demande un motif"):
        valider_reponse(EtatEscalade.OUVERTE, options, Reponse("B", "   "))
    assert valider_reponse(EtatEscalade.OUVERTE, options, Reponse("B", "Trop gros")).choix == "B"
    assert valider_reponse(EtatEscalade.OUVERTE, options, Reponse("A")).choix == "A"


def test_toutes_les_categories_ont_une_regle() -> None:
    assert set(REGLES) == set(CategorieEscalade)


def test_securite_et_budget_partent_immediatement_les_autres_au_recapitulatif() -> None:
    immediates = {c for c in C if regle(c).envoi is ModeEnvoi.IMMEDIAT}
    assert immediates == {C.SECURITE, C.BUDGET}
    for categorie in set(C) - immediates:
        assert regle(categorie).envoi is ModeEnvoi.RECAPITULATIF


@pytest.mark.parametrize(
    ("categorie", "effet"),
    [
        (C.DECISION_PRODUIT, Effet.SESSION_BLOQUEE),
        (C.SECRET_OU_ACCES, Effet.SESSION_BLOQUEE),
        (C.JALON_HUMAIN, Effet.SESSIONS_DEPENDANTES_PLANIFIEES),
        (C.VALIDATION_PLAN, Effet.AUCUN_NOUVEAU_LANCEMENT),
        (C.PLAFOND_PASSES, Effet.SESSION_BLOQUEE),
        (C.BUDGET, Effet.AUCUN_NOUVEAU_LANCEMENT),
        (C.SECURITE, Effet.SESSION_BLOQUEE),
        (C.CHOIX_TECHNIQUE, Effet.SESSION_BLOQUEE),
        (C.LIVRAISON, Effet.PROJET_EN_VALIDATION),
    ],
)
def test_effets_du_tableau_de_la_specification(categorie: C, effet: Effet) -> None:
    assert regle(categorie).effet is effet


def test_seules_les_escalades_de_projet_suspensives_arretent_les_lancements() -> None:
    suspensives = {c for c in C if suspend_les_lancements(c)}
    assert suspensives == {C.VALIDATION_PLAN, C.BUDGET, C.LIVRAISON}


def test_libelles_en_francais_avec_accents() -> None:
    assert regle(C.SECURITE).libelle == "Sécurité"
    assert regle(C.DECISION_PRODUIT).libelle == "Décision produit"


def test_escalade_de_projet_ouverte_suspend_tout_lancement() -> None:
    session = SessionPlan(numero="01", etat=Etat.PRETE, dependances=frozenset())
    contexte = ContexteProjet(Decimal(100), Decimal(0), False, True, escalade_suspensive=True)
    decision = ordonnancer([session], contexte)
    assert decision.suspension is Suspension.ESCALADE
    assert decision.lancements == ()
    libre = ordonnancer([session], ContexteProjet(Decimal(100), Decimal(0), False, True))
    assert libre.lancements == ("01",)


# --- Relances : jamais de décision par le silence ------------------------------------


def test_relances_a_24_puis_72_heures_puis_plus_rien() -> None:
    cree_le = datetime(2026, 12, 7, 10, tzinfo=UTC)
    assert (timedelta(hours=24), timedelta(hours=72)) == RELANCES
    assert prochaine_relance(cree_le, 0) == cree_le + timedelta(hours=24)
    assert prochaine_relance(cree_le, 1) == cree_le + timedelta(hours=72)
    assert prochaine_relance(cree_le, 2) is None
    assert timedelta(hours=72) == ECHEANCE_PAR_DEFAUT


# --- Options et réponses --------------------------------------------------------------


def test_options_deux_a_quatre_ou_aucune() -> None:
    verifier_options(())
    verifier_options(OPTIONS)
    for invalide in (("seule",), ("A", "B", "C", "D", "E"), ("A", " ")):
        with pytest.raises(EscaladeInvalide):
            verifier_options(invalide)


def test_normaliser_les_options_d_un_agent() -> None:
    assert normaliser_options([" A ", "", "B"]) == ("A", "B")
    assert normaliser_options(["A"]) == ()
    assert normaliser_options(["1", "2", "3", "4", "5"]) == ("1", "2", "3", "4")


def test_options_lettrees() -> None:
    assert options_lettrees(OPTIONS) == [
        ("A", OPTIONS[0]),
        ("B", OPTIONS[1]),
        ("C", OPTIONS[2]),
    ]


def test_reponse_par_option_normalisee() -> None:
    reponse = valider_reponse(EtatEscalade.OUVERTE, OPTIONS, Reponse(" b ", "  "))
    assert reponse == Reponse("B", None)
    assert texte_decision(OPTIONS, reponse) == "Option B : Plusieurs organisations"


def test_reponse_option_et_texte_libre() -> None:
    reponse = valider_reponse(EtatEscalade.OUVERTE, OPTIONS, Reponse("A", "Pour la v1."))
    assert texte_decision(OPTIONS, reponse) == "Option A : Une seule organisation — Pour la v1."


def test_reponse_texte_libre_sans_option() -> None:
    reponse = valider_reponse(EtatEscalade.OUVERTE, (), Reponse(commentaire="Oui."))
    assert texte_decision((), reponse) == "Oui."


@pytest.mark.parametrize(
    ("etat", "options", "reponse", "message"),
    [
        (EtatEscalade.REPONDUE, OPTIONS, Reponse("A"), "déjà reçu une réponse"),
        (EtatEscalade.ANNULEE, OPTIONS, Reponse("A"), "annulée"),
        (EtatEscalade.OUVERTE, OPTIONS, Reponse(), "Réponse vide"),
        (EtatEscalade.OUVERTE, OPTIONS, Reponse(" ", " "), "Réponse vide"),
        (
            EtatEscalade.OUVERTE,
            OPTIONS,
            Reponse("E"),
            "« E » n'existe pas : choisissez parmi A, B, C",
        ),
        (EtatEscalade.OUVERTE, (), Reponse("A"), "pas d'options"),
    ],
)
def test_reponses_refusees_avec_un_message_explicite(
    etat: EtatEscalade, options: tuple[str, ...], reponse: Reponse, message: str
) -> None:
    with pytest.raises(ReponseInvalide, match=message):
        valider_reponse(etat, options, reponse)


# --- Fichier de décision ----------------------------------------------------------------


def test_titre_de_fichier_sans_accent_ni_ponctuation() -> None:
    question = "Un utilisateur peut-il appartenir à deux organisations ?"
    assert titre_fichier(question) == "un-utilisateur-peut-il-appartenir-a-deux-organisations"
    assert titre_fichier("???") == "decision"
    long = titre_fichier("mot " * 40)
    assert len(long) <= 60 and not long.endswith("-")


def test_chemin_de_decision_date_et_titre_suffixe_si_pris() -> None:
    jour = date(2026, 12, 8)
    chemin = chemin_decision(jour, "PostgreSQL ou SQLite ?")
    assert chemin == "decisions/2026-12-08-postgresql-ou-sqlite.md"
    assert chemin_decision(jour, "PostgreSQL ou SQLite ?", [chemin]) == (
        "decisions/2026-12-08-postgresql-ou-sqlite-2.md"
    )
    assert chemin_decision(
        jour, "PostgreSQL ou SQLite ?", [chemin, chemin.replace(".md", "-2.md")]
    ).endswith("-3.md")


# --- Récapitulatif quotidien -------------------------------------------------------------


def test_prochain_recapitulatif_le_jour_meme_ou_le_lendemain() -> None:
    huit = time(8, 0)
    avant = datetime(2026, 12, 8, 6, 0, tzinfo=UTC)  # 7 h à Paris
    assert prochain_recapitulatif(avant, huit, PARIS) == datetime(2026, 12, 8, 7, 0, tzinfo=UTC)
    pile = datetime(2026, 12, 8, 7, 0, tzinfo=UTC)  # 8 h à Paris : c'est le suivant
    assert prochain_recapitulatif(pile, huit, PARIS) == datetime(2026, 12, 9, 7, 0, tzinfo=UTC)


def test_prochain_recapitulatif_suit_le_changement_d_heure() -> None:
    # Passage à l'heure d'été à Paris dans la nuit du 28 au 29 mars 2026.
    veille = datetime(2026, 3, 28, 7, 30, tzinfo=UTC)  # 8 h 30 à Paris (UTC+1)
    assert prochain_recapitulatif(veille, time(8, 0), PARIS) == datetime(
        2026, 3, 29, 6, 0, tzinfo=UTC
    )  # 8 h à Paris (UTC+2)


@pytest.mark.parametrize(
    ("decision", "attendu"),
    [
        (f"Option D : {OPTION_LAISSER_BLOQUEE}", True),
        (f"Option D : {OPTION_LAISSER_BLOQUEE} — jusqu'à lundi", True),
        ("Option A : Ajouter une clé d'API, puis reprendre", False),
        # Un commentaire libre n'est jamais interprété.
        (f"Option A : Reprendre — {OPTION_LAISSER_BLOQUEE}", False),
        (OPTION_LAISSER_BLOQUEE, False),
    ],
)
def test_laisser_bloquee_lue_dans_la_seule_option(decision: str, attendu: bool) -> None:
    assert laisser_bloquee(decision) is attendu


def test_libelles_des_categories() -> None:
    """RP-12 : le courriel et l'interface nomment chaque catégorie de la même façon."""
    source = (Path(__file__).parents[4] / "web/src/lib/format.ts").read_text(encoding="utf-8")
    bloc = source.split("LIBELLES_CATEGORIE: Record<CategorieEscalade, string> = {")[1]
    ecran = dict(re.findall(r'(\w+): "([^"]+)"', bloc.split("};")[0]))
    ecran["SECRET_OU_ACCES"] = ecran.pop("SECRET_ACCES")
    assert ecran == {c.value: r.libelle for c, r in REGLES.items()}
