"""Relever une limite depuis son escalade : règles pures (RP-23)."""

from decimal import Decimal

import pytest

from cadence.domaine.budgets import EUR, POURCENT, Enveloppe, Perimetre, PlafondsProjet
from cadence.domaine.limites import (
    Relevement,
    RelevementRefuse,
    arrondi_superieur,
    controler_montant,
    lettre_relever,
    limite_a_relever,
)

D = Decimal
SANS_PLAFOND = PlafondsProjet()


def quota(limite: str, consomme: str, unite: str = "usd_cli", arret: str = "100") -> Enveloppe:
    return Enveloppe(
        Perimetre.QUOTA, D(limite), D(consomme), "2026-12", unite, "claude", arret=D(arret)
    )


def projet(perimetre: Perimetre, limite: str, consomme: str) -> Enveloppe:
    return Enveloppe(perimetre, D(limite), D(consomme), "2026-12")


@pytest.mark.parametrize(
    ("options", "lettre"),
    [
        (("Relever la limite (25,00 aujourd'hui)", "Attendre"), "A"),
        (("Attendre", "Relever la limite dans Réglages (25,00 aujourd'hui)"), "B"),
        (("Relever le seuil d'arrêt (80 % aujourd'hui)",), "A"),
        (("Attendre", "Mettre le projet en pause"), None),
        ((), None),
    ],
)
def test_option_qui_demande_une_valeur(options: tuple[str, ...], lettre: str | None) -> None:
    """Les escalades ouvertes avant le lot 2 (« … dans Réglages ») se répondent pareil."""
    assert lettre_relever(options) == lettre


@pytest.mark.parametrize(
    ("valeur", "attendu"),
    [("39.06", "40"), ("50278147", "51000000"), ("0.012", "0.02"), ("5.5", "5.5"), ("0", "0")],
)
def test_arrondi(valeur: str, attendu: str) -> None:
    assert arrondi_superieur(D(valeur)) == D(attendu)


def test_valeur_proposee_du_cas_reel() -> None:
    claude = limite_a_relever("A", quota("25", "26.04"), SANS_PLAFOND)
    assert (claude.actuelle, claude.minimum, claude.proposee) == (D(25), D("26.04"), D(40))
    mistral = limite_a_relever("A", quota("30000000", "33518765", "jetons"), SANS_PLAFOND)
    assert mistral.proposee == D(51000000)
    # La valeur proposée passe toujours le contrôle.
    for limite in (claude, mistral):
        assert limite.proposee is not None
        controler_montant(limite, limite.proposee, limite.actuelle)


def test_marge_trop_faible_pour_la_passe_suivante() -> None:
    """RG-07 : relever juste au-dessus du consommé ne libérerait pas la passe estimée."""
    limite = limite_a_relever("A", quota("10", "9", EUR), SANS_PLAFOND, besoin=D(4))
    assert limite.minimum == D(13)
    with pytest.raises(RelevementRefuse, match="ne suffit pas"):
        controler_montant(limite, D(12), None)


def test_seuil_d_arret_compris_dans_le_minimum() -> None:
    limite = limite_a_relever("A", quota("100", "85", arret="80"), SANS_PLAFOND)
    assert limite.minimum == D("106.25")


def test_forfait_en_pourcentage() -> None:
    limite = limite_a_relever("A", quota("100", "85", POURCENT, "80"), SANS_PLAFOND)
    assert (limite.seuil, limite.actuelle, limite.minimum) == (True, D(80), D(85))
    assert limite.proposee is not None and D(85) < limite.proposee <= D(100)
    with pytest.raises(RelevementRefuse, match="100"):
        controler_montant(limite, D(101), None)
    epuise = limite_a_relever("A", quota("100", "100", POURCENT, "80"), SANS_PLAFOND)
    assert epuise.proposee is None and epuise.empechement is not None
    with pytest.raises(RelevementRefuse, match="épuisé"):
        controler_montant(epuise, D(99), None)


def test_budget_mensuel_borne_par_le_total() -> None:
    mensuel = projet(Perimetre.PROJET_MENSUEL, "10", "10")
    assert limite_a_relever("A", mensuel, PlafondsProjet(total_eur=D(12))).proposee == D(12)
    bloque = limite_a_relever("A", mensuel, PlafondsProjet(total_eur=D(10)))
    assert bloque.proposee is None and "budget total" in (bloque.empechement or "")


def test_limite_nulle() -> None:
    """Une limite à zéro (accès coupé volontairement) se relève aussi."""
    limite = limite_a_relever("A", quota("0", "0"), SANS_PLAFOND)
    assert limite.proposee == D(1)
    controler_montant(limite, D(1), D(0))


@pytest.mark.parametrize(
    ("montant", "vue", "motif"),
    [
        ("25", None, "ne relève rien"),
        ("26.04", None, "ne suffit pas"),
        ("2605", None, "plus de 100 fois"),
        ("40", "24", "a changé entre-temps"),
    ],
)
def test_refus(montant: str, vue: str | None, motif: str) -> None:
    limite = limite_a_relever("A", quota("25", "26.04"), SANS_PLAFOND)
    with pytest.raises(RelevementRefuse, match=motif):
        controler_montant(limite, D(montant), D(vue) if vue else None)


def test_phrase_consignee() -> None:
    limite = Relevement(Perimetre.QUOTA, D(25), D(40), "usd_cli")
    assert limite.phrase.startswith("nouvelle limite : 40,00")
    seuil = Relevement(Perimetre.QUOTA, D(80), D(93), POURCENT, seuil=True)
    assert seuil.phrase.startswith("nouveau seuil d'arrêt : 93")
