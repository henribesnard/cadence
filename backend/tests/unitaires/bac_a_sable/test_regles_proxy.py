"""Règles du proxy de sortie : motifs, filtrage, injections, jeton, journal des refus."""

import uuid
from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cadence.bac_a_sable.proxy import regles
from cadence.bac_a_sable.proxy.regles import (
    ConfigurationPasse,
    ConfigurationProxyInvalide,
    InjectionEntete,
    RequeteRefusee,
    decider,
    empreinte_jeton,
    est_adresse_ip,
    hote_autorise,
    identifiant_passe,
    valider_motif,
)

PASSE = uuid.UUID("01890a5d-ac96-774b-bcce-b302099a8057")
JETON = "jeton-de-passe-de-test"


def configuration(**surcharges: object) -> ConfigurationPasse:
    valeurs: dict[str, object] = {
        "passe_id": PASSE,
        "empreinte_jeton": empreinte_jeton(JETON),
        "domaines": ("api.mistral.ai", "*.githubusercontent.com", "github.com"),
        "injections": (
            InjectionEntete("api.mistral.ai", "Authorization", "Bearer vrai"),
            InjectionEntete("API.Mistral.ai.", "X-Autre", "deux"),
        ),
    }
    valeurs.update(surcharges)
    return ConfigurationPasse(**valeurs)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "hote",
    ["127.0.0.1", "10.0.0.1", "::1", "[::1]", "127.1", "0x7f.0.0.1", "2130706433", "0177.0.0.1"],
)
def test_adresses_ip_reconnues(hote: str) -> None:
    assert est_adresse_ip(hote)


@pytest.mark.parametrize("hote", ["api.mistral.ai", "abc.de", "deadbeef.cafe", "github.com"])
def test_noms_non_pris_pour_des_ip(hote: str) -> None:
    assert not est_adresse_ip(hote)


@pytest.mark.parametrize(
    ("motif", "attendu"),
    [("API.Mistral.ai.", "api.mistral.ai"), ("*.GitHubUserContent.com", "*.githubusercontent.com")],
)
def test_motifs_normalises(motif: str, attendu: str) -> None:
    assert valider_motif(motif) == attendu


@pytest.mark.parametrize(
    "motif",
    [
        "",
        "*",
        "*.com",
        "localhost",
        "127.0.0.1",
        "*.10.0.0.1",
        "a.*.com",
        "-x.com",
        "x..com",
        "https://github.com",
        "github.com:443",
        "github.com/chemin",
        "x.123",
    ],
)
def test_motifs_refuses(motif: str) -> None:
    with pytest.raises(ConfigurationProxyInvalide):
        valider_motif(motif)


@pytest.mark.parametrize(
    ("hote", "attendu"),
    [
        ("api.mistral.ai", True),
        ("API.MISTRAL.AI.", True),
        ("raw.githubusercontent.com", True),
        ("a.b.githubusercontent.com", True),
        ("github.com", True),
        # Voisins d'un domaine autorisé : refusés.
        ("githubusercontent.com", False),
        ("evilgithubusercontent.com", False),
        ("x.api.mistral.ai", False),
        ("api.mistral.ai.evil.com", False),
        ("evil-api.mistral.ai", False),
        ("api-mistral.ai", False),
        ("api.mistral.ai.", True),
        ("gist.github.com", False),
        ("", False),
        ("140.82.112.3", False),
    ],
)
def test_hote_autorise(hote: str, attendu: bool) -> None:
    motifs = configuration().domaines
    assert hote_autorise(hote, motifs) is attendu


@given(st.from_regex(r"[a-z0-9-]{1,20}", fullmatch=True))
def test_prefixe_ou_suffixe_colle_jamais_autorise(texte: str) -> None:
    motifs = ("api.mistral.ai",)
    assert not hote_autorise(texte + "api.mistral.ai", motifs)
    assert not hote_autorise("api.mistral.ai" + texte, motifs)
    assert not hote_autorise(f"api.mistral.ai.{texte}", motifs)


def test_decisions() -> None:
    conf = configuration()
    assert decider(conf, "api.mistral.ai", 443, en_clair=False).autorisee
    assert decider(conf, "api.mistral.ai", 80, en_clair=False).autorisee
    assert decider(None, "api.mistral.ai", 443, en_clair=False).raison.startswith("passe inconnue")
    assert (
        decider(conf, "140.82.112.3", 443, en_clair=False).raison == "adresse IP directe interdite"
    )
    assert decider(conf, "api.mistral.ai", 22, en_clair=False).raison == "port 22 interdit"
    assert (
        decider(conf, "interdit.example", 443, en_clair=False).raison
        == "domaine non autorisé pour la passe"
    )


@pytest.mark.parametrize(
    ("entete", "autorisee"),
    [
        ("api.mistral.ai", True),
        ("API.mistral.ai:443", True),
        ("github.com", False),
        ("github.com:443", False),
        ("[::1]:443", False),
    ],
)
def test_entete_host_doit_correspondre(entete: str, autorisee: bool) -> None:
    assert (
        decider(configuration(), "api.mistral.ai", 443, entete, en_clair=False).autorisee
        is autorisee
    )


def test_aucun_secret_en_clair() -> None:
    """R1 (recette n° 1) : une requête en clair vers un domaine porteur de secret est refusée."""
    conf = configuration()
    refus = decider(conf, "api.mistral.ai", 80, en_clair=True)
    assert refus.raison == "requête en clair vers un domaine porteur de secret"
    # Même sur le port 443 (HTTP en clair dans un tunnel), même chose.
    assert not decider(conf, "api.mistral.ai", 443, en_clair=True).autorisee
    # Un domaine sans secret reste joignable en clair.
    assert decider(conf, "github.com", 80, en_clair=True).autorisee


def test_injections_par_domaine_exact() -> None:
    conf = configuration()
    assert [(i.entete, i.valeur) for i in conf.injections_pour("API.mistral.ai")] == [
        ("Authorization", "Bearer vrai"),
        ("X-Autre", "deux"),
    ]
    assert conf.injections_pour("github.com") == ()


def test_valeur_secrete_absente_de_la_representation() -> None:
    assert "vrai" not in repr(configuration())


@pytest.mark.parametrize(
    ("injection", "message"),
    [
        (InjectionEntete("interdit.example", "Authorization", "x"), "non autorisé"),
        (InjectionEntete("*.githubusercontent.com", "Authorization", "x"), "non autorisé"),
        (InjectionEntete("github.com", "Host", "x"), "nom d'en-tête invalide"),
        (InjectionEntete("github.com", "Mauvais Nom", "x"), "nom d'en-tête invalide"),
        (InjectionEntete("github.com", "Authorization", "x\r\nX-Injecte: 1"), "valeur"),
    ],
)
def test_injections_refusees(injection: InjectionEntete, message: str) -> None:
    with pytest.raises(ConfigurationProxyInvalide, match=message):
        configuration(injections=(injection,))


def test_meme_entete_deux_fois_refuse() -> None:
    with pytest.raises(ConfigurationProxyInvalide, match="deux fois"):
        configuration(
            injections=(
                InjectionEntete("github.com", "Authorization", "a"),
                InjectionEntete("GitHub.com", "authorization", "b"),
            )
        )


def test_empreinte_invalide_refusee() -> None:
    with pytest.raises(ConfigurationProxyInvalide, match="empreinte"):
        configuration(empreinte_jeton="abc")


def test_jeton_verifie_par_empreinte() -> None:
    conf = configuration()
    assert conf.verifier_jeton(JETON)
    assert not conf.verifier_jeton(JETON + "x")
    assert JETON not in conf.vers_json()


def test_aller_retour_json() -> None:
    conf = configuration()
    assert ConfigurationPasse.depuis_json(conf.vers_json()) == conf


@pytest.mark.parametrize("texte", ["", "{}", "[]", '{"passe_id": "x"}', "pas du json"])
def test_json_illisible(texte: str) -> None:
    with pytest.raises(ConfigurationProxyInvalide):
        ConfigurationPasse.depuis_json(texte)


def test_json_avec_domaine_invalide_garde_le_motif_d_erreur() -> None:
    texte = configuration().vers_json().replace("github.com", "127.0.0.1")
    with pytest.raises(ConfigurationProxyInvalide, match="motif"):
        ConfigurationPasse.depuis_json(texte)


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        (str(PASSE), PASSE),
        (str(PASSE).upper(), None),
        ("../../etc/passwd", None),
        (f"{PASSE}/../x", None),
        ("", None),
    ],
)
def test_identifiant_passe(texte: str, attendu: uuid.UUID | None) -> None:
    assert identifiant_passe(texte) == attendu


@pytest.mark.parametrize("passe_id", [PASSE, None])
def test_journal_des_refus_aller_retour(passe_id: uuid.UUID | None) -> None:
    refus = RequeteRefusee(
        horodatage=datetime(2026, 12, 7, 12, 0, tzinfo=UTC),
        passe_id=passe_id,
        methode="CONNECT",
        hote="interdit.example",
        port=443,
        raison="domaine non autorisé pour la passe",
    )
    assert RequeteRefusee.depuis_json(refus.vers_json()) == refus


def test_ports_autorises() -> None:
    assert frozenset({80, 443}) == regles.PORTS_AUTORISES
