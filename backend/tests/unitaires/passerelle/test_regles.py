"""Règles pures de la passerelle LLM (session 17) : configuration, clés, budget, coût."""

import hashlib
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cadence.domaine.budgets import GrilleTarifaire, TarifLong, TarifModele
from cadence.passerelle.regles import (
    ROUTES,
    AccesCleApi,
    Appel,
    ConfigurationPasserelleInvalide,
    RouteFournisseur,
    alias_cle,
    budget_cle,
    cle_de_passe,
    cout_mesure,
    duree_cle,
    empreinte,
    generer_configuration,
    id_modele,
    mesure_complete,
    modele_passerelle,
    nom_gere,
    tarif_litellm,
    variable_cle,
    variables_requises,
)

D = Decimal
GRILLE = GrilleTarifaire(
    date(2026, 12, 8),
    D("1.00"),
    {
        "devstral": TarifModele("mistral", D("0.40"), D("2.00")),
        "autre": TarifModele("openrouter", D("3"), D("15")),
        "sans-tarif": TarifModele("mistral", cout_defaut_passe_eur=D("0.50")),
    },
)
PASSE = uuid.UUID("01890000-0000-7000-8000-000000000001")


# --- Configuration LiteLLM ---------------------------------------------------------------


def test_configuration_avec_tarifs_de_la_grille_et_noms_de_variables() -> None:
    configuration = generer_configuration(
        [
            AccesCleApi("mistral-studio", "mistral", ("devstral",)),
            AccesCleApi("openrouter", "openrouter", ("autre", "devstral")),
        ],
        GRILLE,
    )
    modeles = {m["model_name"]: m["litellm_params"] for m in configuration["model_list"]}
    assert list(modeles) == [
        "mistral-studio/devstral",
        "openrouter/autre",
        "openrouter/devstral",
    ]
    devstral = modeles["mistral-studio/devstral"]
    assert devstral["model"] == "mistral/devstral"
    assert devstral["api_key"] == "os.environ/CADENCE_PASSERELLE_CLE_MISTRAL_STUDIO"
    # 0,40 € et 2,00 € le million de jetons, en euros par jeton.
    assert devstral["input_cost_per_token"] == pytest.approx(4e-7)
    assert devstral["output_cost_per_token"] == pytest.approx(2e-6)
    assert "api_base" not in devstral
    assert modeles["openrouter/autre"]["model"] == "openrouter/autre"
    # Aucune valeur de secret, seulement des références à l'environnement.
    assert configuration["general_settings"] == {
        "master_key": "os.environ/LITELLM_MASTER_KEY",
        "database_url": "os.environ/DATABASE_URL",
    }


def test_meme_acces_dans_deux_projets_une_seule_entree() -> None:
    acces = AccesCleApi("mistral-studio", "mistral", ("devstral",))
    configuration = generer_configuration([acces, acces], GRILLE)
    assert len(configuration["model_list"]) == 1


def test_route_supplementaire_avec_adresse() -> None:
    configuration = generer_configuration(
        [AccesCleApi("essai", "faux", ("devstral",))],
        GRILLE,
        {"faux": RouteFournisseur("openai", "http://faux:8000/v1")},
    )
    parametres = configuration["model_list"][0]["litellm_params"]
    assert parametres["model"] == "openai/devstral"
    assert parametres["api_base"] == "http://faux:8000/v1"


def test_fournisseurs_connus() -> None:
    assert set(ROUTES) == {"mistral", "openrouter", "openai", "deepseek", "moonshot"}


def test_fournisseur_inconnu_refuse() -> None:
    with pytest.raises(ConfigurationPasserelleInvalide, match="fournisseur 'anthropic' inconnu"):
        generer_configuration([AccesCleApi("a", "anthropic", ("devstral",))], GRILLE)


@pytest.mark.parametrize("modele", ["sans-tarif", "absent-de-la-grille"])
def test_modele_sans_tarif_refuse(modele: str) -> None:
    with pytest.raises(ConfigurationPasserelleInvalide, match="tarifs d'entrée et de sortie"):
        generer_configuration([AccesCleApi("a", "mistral", (modele,))], GRILLE)


def test_meme_nom_d_acces_pour_deux_fournisseurs_refuse() -> None:
    with pytest.raises(ConfigurationPasserelleInvalide, match="deux fournisseurs"):
        generer_configuration(
            [
                AccesCleApi("cle", "mistral", ("devstral",)),
                AccesCleApi("cle", "openrouter", ("autre",)),
            ],
            GRILLE,
        )


def test_variables_de_cle() -> None:
    assert variable_cle("Mistral studio (perso)") == "CADENCE_PASSERELLE_CLE_MISTRAL_STUDIO_PERSO"
    assert variables_requises(
        [
            AccesCleApi("b", "mistral", ()),
            AccesCleApi("a", "mistral", ()),
            AccesCleApi("a", "x", ()),
        ]
    ) == ("CADENCE_PASSERELLE_CLE_A", "CADENCE_PASSERELLE_CLE_B")
    with pytest.raises(ConfigurationPasserelleInvalide, match="inutilisable"):
        variable_cle("--")


def test_modele_passerelle() -> None:
    assert modele_passerelle("mistral-studio", "devstral") == "mistral-studio/devstral"


# --- Clé de passe ------------------------------------------------------------------------


def test_cle_derivee_stable_au_format_litellm() -> None:
    cle = cle_de_passe("sel", PASSE)
    assert cle == cle_de_passe("sel", PASSE)
    assert cle.startswith("sk-") and len(cle) >= 16
    assert cle != cle_de_passe("autre-sel", PASSE)
    assert cle != cle_de_passe("sel", uuid.uuid4())
    # Le sel n'apparaît pas dans la clé.
    assert "sel" not in cle.removeprefix("sk-cadence-")


def test_cle_sans_sel_refusee() -> None:
    with pytest.raises(ValueError, match="sel"):
        cle_de_passe("", PASSE)


def test_empreinte_comme_litellm() -> None:
    # LiteLLM range chaque clé sous son SHA-256 hexadécimal (`hash_token`).
    assert empreinte("sk-abc") == hashlib.sha256(b"sk-abc").hexdigest()


def test_alias() -> None:
    assert alias_cle(PASSE) == f"cadence-passe-{PASSE}"


@pytest.mark.parametrize(
    ("plafond", "marge", "attendu"),
    [
        (None, None, None),
        (D(2), None, D(2)),
        (None, D(3), D(3)),
        (D(2), D(3), D(2)),
        (D(5), D("0.5"), D("0.5")),
        (D(5), D(-1), D(0)),
    ],
)
def test_budget_de_la_cle(plafond: D | None, marge: D | None, attendu: D | None) -> None:
    assert budget_cle(plafond, marge) == attendu


def test_duree_de_la_cle() -> None:
    assert duree_cle(timedelta(hours=3)) == "14400s"
    assert duree_cle(timedelta(minutes=10), marge=timedelta(0)) == "600s"


# --- Coût mesuré -------------------------------------------------------------------------


def test_cout_mesure_en_decimal_depuis_les_jetons() -> None:
    appels = [
        Appel("mistral-studio/devstral", 1000, 200, D("0.0008")),
        Appel("mistral-studio/devstral", 2500, 0, D("0.001")),
    ]
    mesure = cout_mesure(appels, "devstral", GRILLE)
    # 3 500 x 0,40 €/M + 200 x 2,00 €/M = 0,0014 + 0,0004 = 0,0018 €.
    assert mesure.cout_eur == D("0.001800")
    assert (mesure.jetons_entree, mesure.jetons_sortie, mesure.nb_appels) == (3500, 200, 2)


def test_cout_mesure_arrondi_au_millionieme() -> None:
    mesure = cout_mesure([Appel("x", 1, 1, D(0))], "devstral", GRILLE)
    # 0,0000004 + 0,000002 = 0,0000024 → 0,000002.
    assert mesure.cout_eur == D("0.000002")


def test_cout_mesure_sans_appel() -> None:
    assert cout_mesure([], "devstral", GRILLE).cout_eur == D("0.000000")


@pytest.mark.parametrize("modele", ["sans-tarif", "absent"])
def test_cout_mesure_sans_tarif_refuse(modele: str) -> None:
    with pytest.raises(ConfigurationPasserelleInvalide, match="coût mesuré impossible"):
        cout_mesure([], modele, GRILLE)


@given(
    st.lists(st.tuples(st.integers(0, 10**7), st.integers(0, 10**7)), max_size=20),
)
def test_cout_mesure_additif(jetons: list[tuple[int, int]]) -> None:
    appels = [Appel("m", e, s, D(0)) for e, s in jetons]
    total = cout_mesure(appels, "autre", GRILLE)
    entree = sum(e for e, _ in jetons)
    sortie = sum(s for _, s in jetons)
    assert total.cout_eur == ((entree * D(3) + sortie * D(15)) / D(1_000_000)).quantize(
        D("0.000001")
    )


def test_mesure_complete() -> None:
    appels = [Appel("m", 1, 1, D("0.0017")), Appel("m", 1, 1, D("0.0017"))]
    assert mesure_complete(appels, D("0.0034"))
    assert mesure_complete(appels, D("0.0033999999999"))  # arrondis des flottants
    assert not mesure_complete(appels[:1], D("0.0034"))
    assert mesure_complete([], D(0))


# --- Modèles réglés par Cadence (session 34) ------------------------------------------------


def test_tarif_long_au_nom_que_litellm_connait() -> None:
    """LiteLLM ignore en silence un seuil qu'elle ne connaît pas (`above_272000_tokens`)."""
    tarif = TarifModele("openai", Decimal(2), Decimal(10), long=TarifLong(272_000, D(4), D(15)))
    assert tarif_litellm(tarif) == {
        "input_cost_per_token": 0.000002,
        "output_cost_per_token": 0.00001,
        "input_cost_per_token_above_272k_tokens": 0.000004,
        "output_cost_per_token_above_272k_tokens": 0.000015,
    }


def test_seuil_inconnu_de_litellm_compte_au_plus_cher() -> None:
    tarif = TarifModele("x", Decimal(2), Decimal(10), long=TarifLong(300_000, D(4), D(5)))
    assert tarif_litellm(tarif) == {
        "input_cost_per_token": 0.000004,
        "output_cost_per_token": 0.00001,
    }
    with pytest.raises(ConfigurationPasserelleInvalide, match="incomplet"):
        tarif_litellm(TarifModele("x", Decimal(2)))


def test_identifiant_stable_et_propre_au_reglage() -> None:
    acces = uuid.UUID(int=1)
    premier = id_modele(acces, "m", "v1")
    assert premier == id_modele(acces, "m", "v1") and premier.startswith("cadence-")
    assert len({premier, id_modele(acces, "m", "v2"), id_modele(acces, "n", "v1")}) == 3
    assert nom_gere(acces, "m") == f"cadence/{acces}/m"
