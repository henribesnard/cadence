"""Enregistrement (JSON) et affichage (Markdown) du bilan des contrôles (session 16)."""

import json

from cadence.controles.modele import BilanControles, NomControle, ResultatControle
from cadence.controles.presentation import depuis_donnees, en_donnees, en_markdown

BILAN = BilanControles(
    (
        ResultatControle(NomControle.PERIMETRE, True, "2 fichier(s), tous dans les zones"),
        ResultatControle(
            NomControle.SECRETS,
            False,
            "1 secret(s) détecté(s) dans le diff",
            ("src/a|b.py:3 (github-pat)",),
            alerte_securite=True,
        ),
        ResultatControle(NomControle.RAPPORT, False, "rapport absent"),
    )
)


def test_aller_retour_json() -> None:
    donnees = json.loads(json.dumps(en_donnees(BILAN)))
    assert donnees["en_echec"] == ["secrets", "rapport"]
    assert donnees["alerte_securite"].startswith("Aucun secret dans le diff")
    assert donnees["resultats"][0]["libelle"] == "Fichiers dans les zones déclarées"
    assert depuis_donnees(donnees) == BILAN


def test_markdown_tableau_et_details() -> None:
    texte = en_markdown(BILAN)
    assert "1 contrôle(s) réussi(s) sur 3." in texte
    assert "**Alerte Sécurité**" in texte
    assert "| Aucun secret dans le diff | échec | 1 secret(s) détecté(s) dans le diff |" in texte
    assert "| Fichiers dans les zones déclarées | réussi |" in texte
    assert "- src/a\\|b.py:3 (github-pat)" in texte
    assert "### Rapport présent" not in texte  # échec sans détail : pas de section


def test_markdown_sans_alerte() -> None:
    reussi = BilanControles((ResultatControle(NomControle.RAPPORT, True, "ok"),))
    assert "Alerte" not in en_markdown(reussi)
