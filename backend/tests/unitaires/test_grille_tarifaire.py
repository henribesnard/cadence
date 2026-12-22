"""Grille tarifaire datée (session 08, `spec` § 3.9) : lecture et refus explicites."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from cadence.config import GRILLE_TARIFAIRE_PAR_DEFAUT
from cadence.persistance.grille_tarifaire import GrilleInvalide, charger_grille, lire_grille


def test_grille_du_depot_valide_et_sans_tarif_invente() -> None:
    grille = charger_grille(GRILLE_TARIFAIRE_PAR_DEFAUT)
    assert isinstance(grille.cout_defaut_passe_eur, Decimal)
    # Seuls les agents simulés y figurent : aucun tarif de fournisseur réel non relevé.
    assert {t.fournisseur for t in grille.modeles.values()} == {"simule"}


def test_lecture_en_decimal() -> None:
    grille = lire_grille(
        'date: "2026-12-07"\ncout_defaut_passe_eur: "1.00"\n'
        'modeles:\n  m: {fournisseur: f, entree_eur_par_million: "0.10", '
        'sortie_eur_par_million: "0.30"}\n'
    )
    assert grille.date == date(2026, 12, 7)
    assert grille.modeles["m"].sortie_eur_par_million == Decimal("0.30")
    assert grille.modeles["m"].cout_defaut_passe_eur is None


@pytest.mark.parametrize(
    ("texte", "message"),
    [
        ('date: "2026-12-07"\ncout_defaut_passe_eur: 0.1\n', "jamais en flottant"),
        ('date: "2026-12-07"\ncout_defaut_passe_eur: "-1"\n', "cout_defaut_passe_eur"),
        ('cout_defaut_passe_eur: "1"\n', "date"),
        ('date: "2026-12-07"\ncout_defaut_passe_eur: "1"\ninconnu: 1\n', "inconnu"),
        ("date: [\n", "YAML illisible"),
    ],
)
def test_grille_invalide(texte: str, message: str) -> None:
    with pytest.raises(GrilleInvalide, match=message):
        lire_grille(texte)


def test_grille_introuvable(tmp_path: Path) -> None:
    with pytest.raises(GrilleInvalide, match="introuvable"):
        charger_grille(tmp_path / "absente.yaml")


TARIF_CONVERTI = """date: "2026-12-21"
cout_defaut_passe_eur: "1.00"
modeles:
  m:
    fournisseur: f
    entree_eur_par_million: "0.14"
    sortie_eur_par_million: "0.56"
    source: https://fournisseur.exemple.test/tarifs
    taux: {devise: USD, valeur: "1.0707", date: "2026-12-21",
           source: https://banque.exemple.test/taux}
"""


def test_source_et_taux_du_tarif() -> None:
    """P2-6 (pilote réel) : la source et le taux de change ne vivent plus en commentaires."""
    grille = lire_grille(TARIF_CONVERTI)
    assert grille.modeles["m"].entree_eur_par_million == Decimal("0.14")


@pytest.mark.parametrize(
    ("remplacer", "par", "message"),
    [
        ("    source: https://fournisseur.exemple.test/tarifs\n", "", "nomme aussi sa source"),
        ('valeur: "1.0707"', "valeur: 1.0707", "jamais en flottant"),
        ("devise: USD", "devise: dollar", "devise"),
        ("source: https://banque", "source: http://banque", "source"),
        (
            '    entree_eur_par_million: "0.14"\n    sortie_eur_par_million: "0.56"\n',
            "",
            "tarif par million",
        ),
    ],
)
def test_source_et_taux_incoherents(remplacer: str, par: str, message: str) -> None:
    assert remplacer in TARIF_CONVERTI
    with pytest.raises(GrilleInvalide, match=message):
        lire_grille(TARIF_CONVERTI.replace(remplacer, par))
