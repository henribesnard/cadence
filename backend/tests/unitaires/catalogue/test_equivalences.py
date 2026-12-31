"""Équivalences publiées par un fournisseur (session 35) : jamais déduites d'une ressemblance."""

from datetime import UTC, datetime

import pytest

from cadence.catalogue.equivalences import Equivalences, nom_principal, noms_du_modele
from cadence.catalogue.sources import ModeleDecouvert
from cadence.catalogue.veille import ModeleSuivi


def test_noms_declares_dans_un_sens_ou_dans_les_deux() -> None:
    """La documentation ne dit pas si un alias a sa propre entrée : les deux formes conviennent."""
    seul = Equivalences.des_noms([("m-5", "m-5-0", "m-latest")])
    double = Equivalences.des_noms([("m-5", "m-5-0", "m-latest"), ("m-5-0",), ("m-latest", "m-5")])
    for e in (seul, double):
        assert e.noms("m-5-0") == {"m-5", "m-5-0", "m-latest"}
        assert e.autres("m-5") == ["m-5-0", "m-latest"]


def test_ressemblance_jamais_reunie() -> None:
    """Recette, point 3 : proches, mais rien ne les déclare équivalents."""
    e = Equivalences.des_noms([("mistral-large-4",), ("mistral-large-4-0",), ("a", "b")])
    assert e.noms("mistral-large-4") == {"mistral-large-4"}
    assert e.autres("mistral-large-4-0") == []
    assert e.autres("jamais-vu") == []


def test_nom_ambigu_reste_seul_et_ne_relie_personne() -> None:
    e = Equivalences.des_noms([("v1", "v1-0", "latest"), ("v2", "latest")])
    assert e.noms("v1") == {"v1", "v1-0"}
    assert e.noms("v2") == {"v2"}
    assert e.noms("latest") == {"latest"}


@pytest.mark.parametrize("declares", [[("a", "b"), ("b", "c"), ("c", "d")], [("a", "b", "c")], []])
def test_vraie_relation_d_equivalence(declares: list[tuple[str, ...]]) -> None:
    e = Equivalences.des_noms(declares)
    for n in "abcd":
        assert n in e.noms(n)
        assert all(e.noms(autre) == e.noms(n) for autre in e.noms(n))


def test_modele_retire_ne_declare_plus_rien() -> None:
    instant = datetime(2026, 12, 29, tzinfo=UTC)
    etat = {
        "vieux": ModeleSuivi("vieux", alias=("ancien",), retire_le=instant),
        "neuf": ModeleSuivi("neuf", alias=("neuf-0",), absent_depuis=instant),
    }
    e = Equivalences.de_l_etat(etat)
    assert e.autres("vieux") == []
    assert e.autres("neuf") == ["neuf-0"]  # une lecture incomplète ne sépare pas les noms


def test_recherche_parmi_des_noms_connus() -> None:
    e = Equivalences.des_modeles([ModeleDecouvert("f", "a", None, True, alias=("a-0",))])
    assert e.parmi("a", {"a", "a-0"}) == "a-0"
    assert e.parmi("a", {"a"}) is None
    assert e.etendre(["a", "z"]) == {"a", "a-0", "z"}


def test_nom_principal() -> None:
    assert nom_principal({"m-latest", "m-5-0", "m-5"}) == "m-5"
    assert nom_principal({"m-5", "m-5-0"}, servis={"m-5-0"}) == "m-5-0"
    assert nom_principal({"m-latest"}) == "m-latest"


def test_noms_reunis_entre_abonnement_et_cle_d_un_fournisseur() -> None:
    """RG-02 (L6-1) : le même travailleur, que l'on passe par l'abonnement ou par la clé."""
    abonnement = Equivalences.des_noms([("m-5", "court")])
    cle = Equivalences.des_noms([("m-5-20260101", "m-5"), ("m-4",)])
    assert noms_du_modele("court", [abonnement, cle]) == {"court", "m-5", "m-5-20260101"}
    assert noms_du_modele("m-5-20260101", [abonnement, cle]) == {"court", "m-5", "m-5-20260101"}
    assert noms_du_modele("m-4", [abonnement, cle]) == {"m-4"}
    assert noms_du_modele("jamais-vu", []) == {"jamais-vu"}
