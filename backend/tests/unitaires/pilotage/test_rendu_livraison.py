"""Rapport de livraison et guide de test écrits dans le dépôt du porteur (session 29)."""

from typing import Any

from cadence.pilotage.rendu_livraison import (
    avec_depenses,
    dossier_livraison,
    rendre_guide,
    rendre_rapport,
)

RAPPORT: dict[str, Any] = {
    "commit": "9f3c1ab" + "0" * 33,
    "plan_version": 1,
    "specification": "spec/ | version 2",
    "livrees": 1,
    "abandonnees": 1,
    "cout_eur": "1.25",
    "recette": {
        "verdict": "VALIDEE_AVEC_RESERVES",
        "modele": "mistral-large",
        "independante": True,
        "motif_absence": None,
    },
    "sessions": [
        {
            "numero": "01",
            "nom": "Ajout",
            "etat": "FUSIONNEE",
            "criteres": ["Une note est relue."],
            "pr": 3,
            "passes": 4,
            "recettes_refusees": 1,
            "cout_eur": "1.25",
        },
        {
            "numero": "02",
            "nom": "Export",
            "etat": "ABANDONNEE",
            "criteres": [],
            "pr": None,
            "passes": 0,
            "recettes_refusees": 0,
            "cout_eur": "0",
        },
    ],
    "couts": [{"fournisseur": "mistral", "cout_eur": "1.25", "consommation": "120 jetons"}],
    "reserves": [],
    "non_verifies": ["Windows"],
}


def test_rapport_complet() -> None:
    texte = rendre_rapport(1, "v1.0.0", RAPPORT)
    assert texte.startswith("# Rapport de livraison 1 — v1.0.0\n")
    for attendu in (
        "| Spécification | spec/ \\| version 2 |",
        "Verdict : **validée avec réserves** (modèle mistral-large).",
        "### 01 — Ajout (livrée)",
        "### 02 — Export (abandonnée)",
        "| Dépense | 1,25\u00a0€ |",
        "| 01 | #3 | 4 | 1 | 1,25\u00a0€ |",
        "| 02 | — | 0 | 0 | 0,00\u00a0€ |",
        "| Mistral | 1,25\u00a0€, 120\u00a0jetons |",
        "## Réserves ouvertes\n\nAucune.",
        "## Non vérifié\n\n- Windows",
    ):
        assert attendu in texte, attendu


def test_un_abonnement_ne_s_ecrit_jamais_0_euro_ni_en_unite_interne() -> None:
    """RP-37 : un rapport déjà enregistré se relit en clair, un nouveau est repris tel quel."""
    couts = [{"fournisseur": "a", "cout_eur": "0.00", "consommation": "33518765 jetons"}]
    ancien = RAPPORT | {"cout_eur": "0.00", "couts": couts}
    texte = rendre_rapport(1, None, ancien)
    assert "| Dépense | 33\u202f518\u202f765\u00a0jetons (abonnement) |" in texte
    assert "0,00" not in texte
    assert avec_depenses(avec_depenses(ancien)) == avec_depenses(ancien)


def test_rapport_ancien_avec_une_cle_d_api_et_un_abonnement() -> None:
    """RL-29 : les jetons d'une clé, déjà payés en euros, ne sont pas ceux d'un abonnement."""
    couts = [
        {"fournisseur": "anthropic", "cout_eur": "0.00", "consommation": "28.199 usd_cli"},
        {"fournisseur": "mistral", "cout_eur": "8.15", "consommation": "33518765 jetons"},
    ]
    texte = rendre_rapport(1, None, RAPPORT | {"cout_eur": "8.15", "couts": couts})
    assert "| Dépense | 8,15\u00a0€ + 28,20\u00a0$ indicatifs (abonnement) |" in texte
    assert "| Anthropic | 28,20\u00a0$ indicatifs (abonnement) |" in texte
    assert "| Mistral | 8,15\u00a0€, 33\u202f518\u202f765\u00a0jetons |" in texte
    assert "| 02 | — | 0 | 0 | abonnement, non détaillé |" in texte


def test_un_fournisseur_porte_son_nom_pas_son_identifiant() -> None:
    couts = [
        {"fournisseur": f, "cout_eur": "1.00", "consommation": "—"}
        for f in ("moonshot", "service-studio")
    ]
    texte = rendre_rapport(1, None, RAPPORT | {"couts": couts})
    assert "| Kimi (Moonshot AI) | 1,00\u00a0€ |" in texte
    assert "| studio | 1,00\u00a0€ |" in texte


def test_rapport_dit_ce_qui_manque_a_la_verification() -> None:
    dependante = RAPPORT | {"recette": RAPPORT["recette"] | {"independante": False}}
    assert "Aucun modèle étranger au développement" in rendre_rapport(1, None, dependante)
    absente = RAPPORT | {"recette": RAPPORT["recette"] | {"motif_absence": "délai dépassé"}}
    texte = rendre_rapport(1, None, absente)
    assert "Elle n'a pas abouti : délai dépassé" in texte
    assert "| Tag | pas encore posé |" in texte


def test_guide() -> None:
    point = {
        "code": "T1",
        "fonctionnalite": "Ajouter une note",
        "sessions": ["01"],
        "preparation": "Ouvrir un terminal.",
        "actions": ["Ajouter une note.", "Relire."],
        "commandes": ["carnet ajouter 'a'", "echo '```'"],
        "attendu": "La note est affichée.",
        "des_criteres": False,
    }
    critere = point | {
        "code": "T2",
        "sessions": [],
        "preparation": None,
        "actions": [],
        "commandes": [],
        "des_criteres": True,
    }
    texte = rendre_guide(2, "v1.1.0", "9f3c1abdef", [point, critere])
    assert "Version à essayer : tag `v1.1.0`, commit `9f3c1ab`." in texte
    assert "1. Ajouter une note.\n2. Relire." in texte
    # Une commande qui contient ``` ne ferme pas le bloc.
    assert "````sh\ncarnet ajouter 'a'\necho '```'\n````" in texte
    assert texte.count("voici les critères d'acceptation du plan") == 1
    assert dossier_livraison(2) == "livraisons/02"
