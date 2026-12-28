"""Veille des modèles (session 32) : lecture des listes, comparaison, phrases. Code pur."""

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from cadence.catalogue.annonces import nom_source, par_importance, phrase
from cadence.catalogue.sources import (
    ListeInvalide,
    ModeleDecouvert,
    Prix,
    lire_mistral,
    lire_openrouter,
)
from cadence.catalogue.veille import (
    DELAI_CHUTE,
    DELAI_CONFIRMATION,
    NATURES_MENACE,
    Comparaison,
    Nature,
    comparer,
    etat_du_json,
    etat_en_json,
    trouver,
)
from cadence.persistance.modeles import AnnonceModele

T0 = datetime(2026, 12, 1, 5, tzinfo=UTC)
JOUR = timedelta(days=1)
PRIX = Prix(Decimal("0.5"), Decimal("1.5"))


def m(nom: str, **valeurs: Any) -> ModeleDecouvert:
    return ModeleDecouvert("openrouter", nom, 1000, True, **{"prix": PRIX, **valeurs})


def suivre(
    avant: Comparaison | None, lus: list[ModeleDecouvert], instant: datetime, **options: Any
) -> Comparaison:
    """Une lecture de plus, l'état passant par le JSON de la base."""
    etat = etat_du_json(json.loads(json.dumps(etat_en_json(avant.etat)))) if avant else None
    return comparer(etat, lus, instant, **options)


def natures(c: Comparaison) -> list[tuple[str, str]]:
    return [(x.nature.value, x.modele) for x in c.changements]


# --- Lecture des listes ------------------------------------------------------------------


def test_mistral_date_de_retrait_remplacant_et_alias() -> None:
    (modele,) = lire_mistral(
        {
            "data": [
                {
                    "id": "modele-2512",
                    "name": "Modèle 3",
                    "aliases": ["modele-latest", "modele-2512"],
                    "capabilities": {"completion_chat": True, "function_calling": True},
                    "deprecation": "2027-01-31T12:00:00Z",
                    "deprecation_replacement_model": "modele-4",
                }
            ]
        }
    )
    assert modele.retrait_le == date(2027, 1, 31)
    assert modele.retrait_ferme
    assert (modele.remplacant, modele.nom, modele.alias) == (
        "modele-4",
        "Modèle 3",
        ("modele-latest",),
    )
    assert modele.prix is None  # l'API n'en publie pas : inconnu


def _openrouter(**valeurs: Any) -> dict[str, Any]:
    return {"id": "ed/m", "supported_parameters": ["tools"], **valeurs}


@pytest.mark.parametrize(
    "tarifs",
    [
        None,
        {},
        {"prompt": "0.1"},
        {"prompt": None, "completion": "0"},
        {"prompt": "abc", "completion": "1"},
        {"prompt": "NaN", "completion": "1"},
        {"prompt": "-1", "completion": "-1"},
        {"prompt": True, "completion": True},
    ],
)
def test_prix_absent_ou_illisible_inconnu_jamais_zero(tarifs: Any) -> None:
    (modele,) = lire_openrouter({"data": [_openrouter(pricing=tarifs)]})
    assert modele.prix is None


def test_openrouter_prix_par_million_et_retrait() -> None:
    (modele,) = lire_openrouter(
        {
            "data": [
                _openrouter(
                    pricing={"prompt": "0.0000002", "completion": "0.000006"},
                    expiration_date="2027-02-03",
                )
            ]
        }
    )
    assert modele.prix == Prix(Decimal("0.2"), Decimal(6))
    assert modele.retrait_le == date(2027, 2, 3)
    assert not modele.retrait_ferme  # « peut être retiré après » : pas un retrait certain


@pytest.mark.parametrize("autre", [{"total_count": 500}, {"links": {"next": "/page/2"}}])
def test_openrouter_liste_tronquee_refusee(autre: dict[str, Any]) -> None:
    with pytest.raises(ListeInvalide, match="tronquée"):
        lire_openrouter({"data": [_openrouter()], **autre})


@pytest.mark.parametrize(
    "element",
    [
        {"id": "~ed/m-latest"},
        {"id": "ed/m:free"},
        {"alias_target": "ed/autre"},
        {"pricing": {"prompt": "-1", "completion": "-1"}},
        {"supported_parameters": []},
        # `openrouter/free` : gratuit, donc sans prix négatif.
        {"pricing": {"prompt": "0", "completion": "0"}, "architecture": {"tokenizer": "Router"}},
    ],
)
def test_renvois_variantes_routeurs_jamais_proposes(element: dict[str, Any]) -> None:
    (modele,) = lire_openrouter({"data": [_openrouter(**element)]})
    assert not modele.proposable


# --- Comparaison ---------------------------------------------------------------------------


def test_nouveau_modele_annonce_une_fois() -> None:
    depart = suivre(None, [m("a")], T0)
    assert natures(depart) == []  # première lecture : point de départ
    lu = suivre(depart, [m("a"), m("b")], T0 + JOUR)
    assert natures(lu) == [("NOUVEAU", "b")]
    encore = suivre(lu, [m("a"), m("b")], T0 + 2 * JOUR)
    assert natures(encore) == []
    assert etat_en_json(encore.etat) == etat_en_json(lu.etat)  # rien à écrire


def test_premiere_lecture_ne_dit_que_ce_qui_touche_un_modele_declare() -> None:
    lus = [m("a", deprecie=True), m("b", deprecie=True, retrait_le=date(2027, 1, 1))]
    assert natures(suivre(None, lus, T0, declares=["b"])) == [("OBSOLETE", "b")]


def test_modele_non_proposable_jamais_annonce_sauf_declare() -> None:
    depart = suivre(None, [m("a")], T0)
    lus = [m("a"), m("x", proposable=False)]
    assert natures(suivre(depart, lus, T0 + JOUR)) == []
    assert natures(suivre(depart, lus, T0 + JOUR, declares=["x"])) == [("NOUVEAU", "x")]


def test_obsolete_annonce_une_fois_puis_si_la_date_change() -> None:
    c = suivre(None, [m("a")], T0)
    c = suivre(c, [m("a", deprecie=True)], T0 + JOUR)
    assert natures(c) == [("OBSOLETE", "a")]
    c = suivre(c, [m("a", deprecie=True)], T0 + 2 * JOUR)
    assert natures(c) == []
    c = suivre(c, [m("a", deprecie=True, retrait_le=date(2027, 1, 9))], T0 + 3 * JOUR)
    assert natures(c) == [("OBSOLETE", "a")]
    assert c.changements[0].donnees["retrait_le"] == "2027-01-09"


def test_date_ferme_passee_vaut_retrait_meme_encore_liste() -> None:
    fiche = m("a", deprecie=True, retrait_le=date(2026, 12, 2), retrait_ferme=True)
    c = suivre(None, [fiche], T0)
    assert c.etat["a"].present
    c = suivre(c, [fiche], T0 + JOUR)
    assert natures(c) == [("RETIRE", "a")]
    assert natures(suivre(c, [fiche], T0 + 2 * JOUR)) == []
    # Une date « peut être retiré » ne suffit pas : il répond tant qu'il est listé.
    souple = m("a", deprecie=True, retrait_le=date(2026, 12, 2))
    assert suivre(None, [souple], T0 + JOUR).etat["a"].present


def test_absence_confirmee_seulement_a_la_lecture_du_lendemain() -> None:
    autres = [m(f"x{i}") for i in range(9)]
    depart = suivre(None, [m("a"), *autres], T0)
    doute = suivre(depart, autres, T0 + JOUR)
    assert natures(doute) == []
    assert doute.etat["a"].retire_le is None
    # « Vérifier maintenant » deux fois de suite n'est pas une confirmation.
    presque = suivre(doute, autres, T0 + JOUR + DELAI_CONFIRMATION - timedelta(minutes=1))
    assert natures(presque) == []
    retire = suivre(presque, autres, T0 + JOUR + DELAI_CONFIRMATION)
    assert natures(retire) == [("RETIRE", "a")]
    assert natures(suivre(retire, autres, T0 + 5 * JOUR)) == []


def test_absence_passagere_oubliee() -> None:
    c = suivre(None, [m("a"), m("b")], T0)
    c = suivre(c, [m("a")], T0 + JOUR)
    c = suivre(c, [m("a"), m("b")], T0 + 2 * JOUR)
    assert natures(c) == []
    assert c.etat["b"].absent_depuis is None


def test_chute_de_la_liste_suspecte_bien_plus_longtemps() -> None:
    c = suivre(None, [m(f"x{i}") for i in range(10)], T0)
    reste = [m("x0")]
    for heures in (0, 24, 48, 67):
        c = suivre(c, reste, T0 + JOUR + timedelta(hours=heures))
        assert natures(c) == []
    c = suivre(c, reste, T0 + JOUR + DELAI_CHUTE)
    assert len(c.changements) == 9


def test_lecture_partielle_aucune_absence_deduite() -> None:
    c = suivre(None, [m("a"), m("b")], T0)
    c = suivre(c, [m("a")], T0 + JOUR, complete=False)
    assert c.etat["b"].absent_depuis is None


def test_modele_du_catalogue_absent_des_la_premiere_lecture_suivi() -> None:
    c = suivre(None, [m("a")], T0, declares=["vieux"], au_catalogue=["vieux"])
    assert natures(c) == []
    c = suivre(c, [m("a")], T0 + JOUR, declares=["vieux"], au_catalogue=["vieux"])
    assert natures(c) == [("RETIRE", "vieux")]


def test_retour_d_un_modele_retire() -> None:
    c = suivre(None, [m("a"), m("b"), m("c")], T0)
    c = suivre(c, [m("a"), m("c")], T0 + JOUR)
    c = suivre(c, [m("a"), m("c")], T0 + 2 * JOUR)
    assert natures(c) == [("RETIRE", "b")]
    c = suivre(c, [m("a"), m("b"), m("c")], T0 + 3 * JOUR)
    assert natures(c) == [("NOUVEAU", "b")]
    assert c.changements[0].donnees["revenu"] is True
    assert c.etat["b"].present


def test_prix_change_prix_absent_puis_revenu() -> None:
    c = suivre(None, [m("a")], T0)
    c = suivre(c, [m("a", prix=None)], T0 + JOUR)
    assert natures(c) == []  # prix absent : inconnu, pas un changement
    assert c.etat["a"].prix is None
    c = suivre(c, [m("a", prix=Prix(Decimal("0.50"), Decimal("1.50")))], T0 + 2 * JOUR)
    assert natures(c) == []  # même prix, écrit autrement
    cher = Prix(Decimal(1), Decimal("1.5"))
    c = suivre(c, [m("a", prix=cher)], T0 + 3 * JOUR)
    assert natures(c) == [("PRIX", "a")]
    assert c.changements[0].donnees["avant"] == {"entree": "0.5", "sortie": "1.5"}
    assert c.changements[0].donnees["apres"] == {"entree": "1", "sortie": "1.5"}


def test_abonnement_plus_annonce_n_est_pas_retire_par_l_editeur() -> None:
    c = suivre(None, [m("a"), m("b")], T0, abonnement=True)
    c = suivre(c, [m("a")], T0 + JOUR, abonnement=True)
    c = suivre(c, [m("a")], T0 + 2 * JOUR, abonnement=True)
    assert natures(c) == [("PLUS_ANNONCE", "b")]


def test_nom_declare_par_un_alias() -> None:
    fiche = m("m-2512", alias=("m-latest",), deprecie=True)
    c = suivre(None, [fiche], T0, declares=["m-latest"], au_catalogue=["m-latest"])
    assert natures(c) == [("OBSOLETE", "m-2512")]
    trouve = trouver(c.etat, "m-latest")
    assert trouve is not None and trouve.modele == "m-2512"
    assert "m-latest" not in c.etat


def test_nom_stable_qui_change_de_version_n_est_pas_un_retrait() -> None:
    """D3 a et b : `x-latest` passe de `x-1` à `x-2` et répond toujours. Seul `x-1`, que personne
    n'utilise, disparaît."""
    for abonnement in (False, True):
        suite = {"declares": ["x-latest"], "abonnement": abonnement}
        c = suivre(None, [m("x-1", alias=("x-latest",))], T0, **suite)
        for jour in (1, 2, 3):
            c = suivre(c, [m("x-2", alias=("x-latest",))], T0 + jour * JOUR, **suite)
            porteur = trouver(c.etat, "x-latest")
            assert porteur is not None and (porteur.modele, porteur.present) == ("x-2", True)
            menaces = [x for x in c.changements if x.nature is not Nature.NOUVEAU]
            assert all("x-latest" not in x.donnees.get("alias", []) for x in menaces)
        assert c.etat["x-1"].alias == ()


def test_nom_principal_devenu_alias_repond_encore() -> None:
    """D3 c : `x` n'est plus publié que comme autre nom de `x-2512`."""
    suite = {"declares": ["x"], "au_catalogue": ["x"]}
    c = suivre(None, [m("x")], T0, **suite)
    vues = []
    for jour in (1, 2, 3):
        c = suivre(c, [m("x-2512", alias=("x",))], T0 + jour * JOUR, **suite)
        vues += natures(c)
        trouve = trouver(c.etat, "x")
        assert trouve is not None and trouve.modele == "x-2512" and trouve.present
    assert vues == [("NOUVEAU", "x-2512")]
    # Il disparaît vraiment, sous tous ses noms : là seulement, c'est un retrait.
    for jour in (4, 5):
        c = suivre(c, [m("y")], T0 + jour * JOUR, **suite)
    assert ("RETIRE", "x-2512") in natures(c)
    parti = trouver(c.etat, "x")
    assert parti is not None and parti.retire_le is not None


def test_modele_tenu_pour_retire_revient_sous_un_autre_nom() -> None:
    suite = {"declares": ["x"], "au_catalogue": ["x"]}
    c = suivre(None, [m("x")], T0, **suite)
    for jour in (1, 2):
        c = suivre(c, [m("y")], T0 + jour * JOUR, **suite)
    assert ("RETIRE", "x") in natures(c)
    c = suivre(c, [m("y"), m("x-2512", alias=("x",))], T0 + 3 * JOUR, **suite)
    revenu = trouver(c.etat, "x")
    assert revenu is not None and revenu.present


def test_date_ferme_passee_ne_retire_pas_un_nom_passe_a_la_suite() -> None:
    parti = m("x-1", alias=("x-latest",), retrait_le=T0.date(), retrait_ferme=True)
    c = suivre(None, [parti, m("x-2", alias=("x-latest",))], T0, declares=["x-latest"])
    porteur = trouver(c.etat, "x-latest")
    assert porteur is not None and porteur.modele == "x-2"
    assert natures(c) == []


# --- Phrases -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("nature", "donnees", "attendu"),
    [
        ("NOUVEAU", {}, "prix inconnu"),
        ("NOUVEAU", {"revenu": True}, "de nouveau proposé"),
        ("NOUVEAU", {"prix": {"entree": "0.0375", "sortie": "2"}}, "0,0375"),
        ("OBSOLETE", {"retrait_le": "2027-01-31", "remplacant": "n"}, "le 31/01/2027"),
        ("OBSOLETE", {}, "sans date de retrait"),
        ("RETIRE", {}, "Cadence ne le choisit plus"),
        ("PLUS_ANNONCE", {}, "ne l'annonce plus"),
        ("PRIX", {"apres": {"entree": "1", "sortie": "2"}}, "prix inconnu avant"),
    ],
)
def test_phrases(nature: str, donnees: dict[str, Any], attendu: str) -> None:
    texte = phrase(nature, "ed/m", "openrouter", "cle_api", donnees)
    assert attendu in texte
    assert texte.startswith("ed/m : ")
    assert "0,00" not in texte


def test_abonnement_nomme_sans_prix() -> None:
    texte = phrase("NOUVEAU", "m", "mistral", "abonnement", {"nom": "Modèle"})
    assert texte == "Modèle (m) : nouveau chez Mistral (abonnement)"
    assert nom_source("inconnu", "cle_api") == "inconnu"


def test_modeles_utilises_d_abord() -> None:
    annonces = [
        AnnonceModele(modele="1", nature="NOUVEAU", donnees={}),
        AnnonceModele(modele="2", nature="RETIRE", donnees={}),
        AnnonceModele(modele="3", nature="PRIX", donnees={"utilise": True}),
    ]
    assert [a.modele for a in par_importance(annonces)] == ["3", "2", "1"]


def test_natures_connues_de_la_base() -> None:
    from cadence.persistance.modeles import NATURES_ANNONCE

    assert {n.value for n in Nature} == set(NATURES_ANNONCE)


def test_modele_renomme_puis_retire_n_est_annonce_qu_une_fois() -> None:
    """V4 : `grand`, devenu un autre nom de `grand-2512`, reste ce modèle quand il disparaît."""
    suite: dict[str, Any] = {"declares": ["grand", "grand-2512"], "au_catalogue": ["grand"]}
    c = suivre(None, [m("grand"), m("y")], T0, **suite)
    c = suivre(c, [m("grand-2512", alias=("grand",)), m("y")], T0 + JOUR, **suite)
    menaces = []
    for jour in range(2, 6):
        c = suivre(c, [m("y")], T0 + jour * JOUR, **suite)
        menaces += [x.modele for x in c.changements if x.nature in NATURES_MENACE]
    assert menaces == ["grand-2512"]
    renomme = trouver(c.etat, "grand")
    assert renomme is not None and renomme.retire_le is not None
