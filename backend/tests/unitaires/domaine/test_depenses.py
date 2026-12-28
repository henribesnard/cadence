"""Dépenses d'un projet : euros facturés et abonnements, jamais mélangés (RP-8, RP-37, RP-43)."""

from decimal import Decimal

import pytest

from cadence.domaine.depenses import (
    Consommation,
    Depense,
    Famille,
    LigneCout,
    additionner,
    depense,
    lire_consommations,
    par_famille,
    texte_depense,
)

D = Decimal
SESSIONS, PLAN, ASSISTANT = Famille.SESSIONS, Famille.PLANIFICATION, Famille.ASSISTANT


def test_un_abonnement_ne_coute_pas_d_euros_et_deux_unites_ne_s_additionnent_pas() -> None:
    total = depense(
        [
            LigneCout(SESSIONS, D(0), D("28.199"), "usd_cli", abonnement=True),
            LigneCout(SESSIONS, D(0), D("0.4"), "usd_cli", abonnement=True),
            LigneCout(SESSIONS, D(0), D(33518765), "jetons", abonnement=True),
        ]
    )
    assert total == Depense(
        D(0), (Consommation("usd_cli", D("28.599")), Consommation("jetons", D(33518765)))
    )
    assert total.abonnement
    assert total.divisee(2).consommations[0].quantite == D("14.2995")


def test_les_jetons_d_une_cle_d_api_sont_deja_payes_en_euros() -> None:
    total = depense([LigneCout(ASSISTANT, D("0.02"), D(8491), "jetons", abonnement=False)])
    assert total == Depense(D("0.02"))
    assert not total.abonnement


def test_une_consommation_absente_est_non_mesuree_jamais_nulle() -> None:
    total = depense([LigneCout(SESSIONS, D(0), None, None, abonnement=True)])
    assert total == Depense(D(0), (), non_mesurees=1)
    assert total.abonnement
    assert texte_depense(total) == "non mesurée (abonnement)"


def test_ce_qui_n_est_pas_une_session_a_sa_propre_ligne() -> None:
    lignes = [
        LigneCout(SESSIONS, D(1), None, None, abonnement=False),
        LigneCout(PLAN, D(0), D("2.60"), "usd_cli", abonnement=True),
        LigneCout(ASSISTANT, D("0.01"), None, None, abonnement=False),
    ]
    parts = par_famille(lignes)
    assert list(parts) == [SESSIONS, PLAN, ASSISTANT]
    assert parts[PLAN].consommations == (Consommation("usd_cli", D("2.60")),)
    assert sum(p.montant_eur for p in parts.values()) == depense(lignes).montant_eur


@pytest.mark.parametrize(
    ("valeur", "attendu"),
    [
        (Depense(D("1.25")), "1,25\u00a0€"),
        (Depense(D(0)), "0,00\u00a0€"),
        (Depense(D("0.0004")), "moins de 0,01\u00a0€"),
        (
            Depense(D("1.25"), (Consommation("usd_cli", D("28.199")),)),
            "1,25\u00a0€ + 28,20\u00a0$ indicatifs (abonnement)",
        ),
        (
            Depense(D(0), (Consommation("requetes", D(1)),), non_mesurees=1),
            "1\u00a0requête + non mesurée (abonnement)",
        ),
        # RL-28 : dollars avant jetons ; RL-30 : une moyenne de jetons reste entière.
        (
            depense(
                [
                    LigneCout(SESSIONS, D(0), D("6092777.1"), "jetons", abonnement=True),
                    LigneCout(SESSIONS, D(0), D("28.2"), "usd_cli", abonnement=True),
                    LigneCout(SESSIONS, D(0), D(3), "requetes", abonnement=True),
                ]
            ).divisee(2),
            "14,10\u00a0$ indicatifs + 3\u202f046\u202f389\u00a0jetons + 1,50\u00a0requête"
            " (abonnement)",
        ),
    ],
)
def test_texte_d_une_depense(valeur: Depense, attendu: str) -> None:
    assert texte_depense(valeur) == attendu


def test_un_rapport_deja_ecrit_se_relit() -> None:
    lues = lire_consommations("33518765 jetons, 28.199 usd_cli")
    assert lues == (Consommation("jetons", D(33518765)), Consommation("usd_cli", D("28.199")))
    assert lire_consommations("—") == ()
    assert additionner([Depense(D(1), lues), Depense(D(0), lues[:1], 1)]) == Depense(
        D(1), (Consommation("usd_cli", D("28.199")), Consommation("jetons", D(67037530))), 1
    )
