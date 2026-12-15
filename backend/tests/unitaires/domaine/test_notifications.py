"""Choix des canaux par catégorie (`spec` § 2.8, session 25)."""

from cadence.domaine.notifications import Abonnement, canaux_retenus

ABONNEMENTS = [
    Abonnement("SECURITE", "WEBHOOK"),
    Abonnement("SECURITE", "COURRIEL", "b@exemple.test"),
    Abonnement("SECURITE", "COURRIEL", "a@exemple.test"),
    Abonnement("BUDGET", "MOBILE"),
    Abonnement("DECISION_PRODUIT", "ISSUE_GITHUB"),
    Abonnement("BUDGET", "INCONNU"),
]


def test_seuls_les_canaux_des_categories_visees_sont_retenus() -> None:
    assert canaux_retenus(ABONNEMENTS, ["SECURITE"], "porteur@exemple.test") == {
        "WEBHOOK": (),
        "COURRIEL": ("a@exemple.test", "b@exemple.test"),
    }
    assert canaux_retenus(ABONNEMENTS, ["BUDGET"], None) == {"MOBILE": ()}
    assert canaux_retenus(ABONNEMENTS, ["BUDGET", "DECISION_PRODUIT"], None) == {
        "MOBILE": (),
        "ISSUE_GITHUB": (),
    }


def test_le_courriel_part_en_dernier() -> None:
    assert list(canaux_retenus(ABONNEMENTS, ["SECURITE", "BUDGET"], None)) == [
        "MOBILE",
        "WEBHOOK",
        "COURRIEL",
    ]


def test_sans_abonnement_le_courriel_va_au_destinataire_par_defaut() -> None:
    assert canaux_retenus(ABONNEMENTS, ["JALON_HUMAIN"], "p@exemple.test") == {
        "COURRIEL": ("p@exemple.test",)
    }
    assert canaux_retenus([], ["JALON_HUMAIN"], None) == {"COURRIEL": ()}
