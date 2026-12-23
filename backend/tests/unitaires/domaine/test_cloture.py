"""Règles pures de la clôture (session 29)."""

import pytest

from cadence.adaptateurs.simule_planification import lire_exigences
from cadence.domaine.cloture import (
    OPTIONS_RECETTE_EN_ECHEC,
    OPTIONS_VALIDATION_LIVRAISON,
    Choix,
    NatureRetour,
    OrigineRetour,
    PointGuide,
    Retour,
    SessionLivree,
    Version,
    VersionDeclaree,
    choix_retenu,
    commentaire_de,
    completer_guide,
    ecart_de_version,
    lire_version,
    motif_non_ouvrable,
    options_tag,
    proposer_tag,
    refus_de_validation,
    refus_du_nom,
    rendre_retours,
    validation_commentee,
    version_declaree,
)
from cadence.domaine.escalades import Reponse, texte_decision
from cadence.domaine.etats.modele import Etat

COMMIT, AUTRE = "a" * 40, "b" * 40
D, A = NatureRetour.DEFAUT, NatureRetour.AMELIORATION


def _decision(options: tuple[str, ...], choix: str | None, commentaire: str | None) -> str:
    return texte_decision(options, Reponse(choix, commentaire))


@pytest.mark.parametrize(
    ("etats", "ouvrable"),
    [
        ((), False),
        ((Etat.FUSIONNEE, Etat.EN_RECETTE), False),
        ((Etat.FUSIONNEE, Etat.BLOQUEE), False),
        ((Etat.ABANDONNEE,), False),
        ((Etat.FUSIONNEE, Etat.ABANDONNEE), True),
    ],
)
def test_ouverture(etats: tuple[Etat, ...], ouvrable: bool) -> None:
    assert (motif_non_ouvrable(etats) is None) is ouvrable


@pytest.mark.parametrize(
    ("existants", "natures", "attendu"),
    [
        ((), (), "v1.0.0"),
        (("brouillon", "v1"), (D,), "v1.0.0"),
        (("v1.0.0",), (D, D), "v1.0.1"),
        (("v1.0.0",), (D, A), "v1.1.0"),
        (("v1.0.0",), (), "v1.1.0"),
        (("v1.9.0", "v1.10.2"), (D,), "v1.10.3"),
        (("2.0.0",), (A,), "2.1.0"),
    ],
)
def test_nom_propose(
    existants: tuple[str, ...], natures: tuple[NatureRetour, ...], attendu: str
) -> None:
    nom = proposer_tag(existants, natures)
    assert nom == attendu
    assert refus_du_nom(nom, dict.fromkeys(existants, AUTRE), COMMIT) is None


@pytest.mark.parametrize(
    "nom", ["", "1.0", "v1.0", "v01.0.0", "v1.0.0-rc1", "v1.0.0\n", "refs/tags/v1.0.0", "v 1.0.0"]
)
def test_nom_invalide(nom: str) -> None:
    assert lire_version(nom) is None
    refus = refus_du_nom(nom, {}, COMMIT)
    assert refus is not None and "v1.0.0" in refus


def test_nom_deja_pris() -> None:
    assert refus_du_nom("v1.0.0", {"v1.0.0": COMMIT}, COMMIT) is None  # activité rejouée
    pris = refus_du_nom("v1.0.0", {"v1.0.0": AUTRE}, COMMIT)
    assert pris is not None and "jamais déplacé" in pris
    assert refus_du_nom("1.0.0", {"v1.0.0": COMMIT}, COMMIT) is not None


def test_reponses_du_porteur() -> None:
    """Chaque option est reconnue dans la décision consignée ; un texte libre n'accorde rien."""
    options = options_tag("v1.0.0", COMMIT)
    attendus = (Choix.TAG, Choix.AUTRE_TAG, Choix.RETOURS, Choix.ACTUALISER)
    for lettre, attendu in zip("ABCD", attendus, strict=True):
        decision = _decision(options, lettre, "v2.0.0")
        assert choix_retenu(decision) is attendu
        assert commentaire_de(decision, options) == "v2.0.0"
        assert commentaire_de(_decision(options, lettre, None), options) == ""
    for lettre, attendu in zip("AB", (Choix.VALIDER, Choix.RETOURS), strict=True):
        assert choix_retenu(_decision(OPTIONS_VALIDATION_LIVRAISON, lettre, None)) is attendu
    for lettre, attendu in zip("AB", (Choix.RELANCER_RECETTE, Choix.SANS_RECETTE), strict=True):
        assert choix_retenu(_decision(OPTIONS_RECETTE_EN_ECHEC, lettre, None)) is attendu
    apres_refus = options_tag("v1.0.0", COMMIT, refusee=True)
    assert "Corriger d'abord" in apres_refus[2] and "essayer" in apres_refus[0]
    for lettre, attendu in zip("ABCD", attendus, strict=True):
        assert choix_retenu(_decision(apres_refus, lettre, None)) is attendu
        assert commentaire_de(_decision(apres_refus, lettre, "note"), apres_refus) == "note"
    assert choix_retenu(_decision(options, None, "Poser le tag, oui")) is None
    assert choix_retenu("Valider la livraison") is None


def test_guide_complete_par_les_criteres_du_plan() -> None:
    livrees = (
        SessionLivree("01", "Socle", ("`carnet --version` affiche la version",)),
        SessionLivree("02", "Ajout"),
    )
    guide = completer_guide([PointGuide("Version", "1.0", ("01", "99", "01"))], livrees)
    assert [(p.code, p.sessions, p.des_criteres) for p in guide] == [
        ("T1", ("01",), False),
        ("T2", ("02",), True),
    ]
    assert "Aucun critère" in guide[1].attendu
    seul = completer_guide([], livrees[:1])
    assert seul[0].attendu == "`carnet --version` affiche la version"


def test_validation_refusee_tant_que_le_porteur_a_signale_quelque_chose() -> None:
    reserve = Retour(D, "Réserve", origine=OrigineRetour.RECETTE_FINALE)
    assert refus_de_validation({"T1": "CONFORME", "T2": "NON_TESTE"}, [reserve]) is None
    refus = refus_de_validation({}, [Retour(A, "Mieux")])
    assert refus is not None and "1 retour non envoyé" in refus
    refus = refus_de_validation({"T2": "DEFAUT"}, [])
    assert refus is not None and "T2" in refus


def test_retours_ecrits_puis_lus_par_le_planificateur() -> None:
    texte = rendre_retours(
        1,
        "v1.0.0",
        COMMIT,
        [
            Retour(D, "Exporter\n# détruit", "# Titre\nDétail", "le carnet reste\nintact", "T3"),
            Retour(A, "Garder les champs", origine=OrigineRetour.RECETTE_FINALE),
        ],
    )
    assert "## Retour 1 — Exporter # détruit" in texte
    assert "\\# Titre" in texte  # un titre du porteur ne devient pas une section
    assert "- Point du guide de test : T3" in texte
    # Le constat d'un agent n'est jamais présenté comme une demande du porteur.
    premier, second = texte.split("## Retour ")[1:]
    assert "- Origine : porteur" in premier
    assert "- Origine : vérification finale" in second
    fichiers = {"spec/SPECIFICATION.md": "## E1 — Un\n", "spec/retours-01.md": texte}
    exigences = lire_exigences(fichiers)
    assert [(e.code, e.titre) for e in exigences[-2:]] == [
        ("E2", "Exporter # détruit"),
        ("E3", "Garder les champs"),
    ]
    assert exigences[-2].criteres == ("le carnet reste intact",)


# --- Version déclarée par le produit (DP-4) ------------------------------------------------------


@pytest.mark.parametrize(
    ("fichiers", "attendu"),
    [
        ({"pyproject.toml": '[project]\nversion = "0.1.0"\n'}, ("0.1.0", "pyproject.toml")),
        ({"pyproject.toml": '[tool.poetry]\nversion = "2.0.1"\n'}, ("2.0.1", "pyproject.toml")),
        ({"package.json": '{"version": "1.4.0"}'}, ("1.4.0", "package.json")),
        ({"Cargo.toml": '[package]\nversion = "0.3.0"\n'}, ("0.3.0", "Cargo.toml")),
        # Un fichier sans version (calculée, illisible, valeur par défaut) laisse la place.
        (
            {
                "pyproject.toml": '[project]\ndynamic = ["version"]\n',
                "package.json": '{"version": "1.4.0"}',
            },
            ("1.4.0", "package.json"),
        ),
        ({"pyproject.toml": "[project\n", "package.json": "[]"}, None),
        ({"package.json": '{"version": "0.0.0"}'}, None),
        ({"pyproject.toml": '[project]\nversion = "1.0.0rc1"\n'}, None),
        ({"Cargo.toml": "[package]\nversion = {workspace = true}\n"}, None),
        ({}, None),
    ],
)
def test_version_declaree(fichiers: dict[str, str], attendu: tuple[str, str] | None) -> None:
    lue = version_declaree(fichiers)
    assert (lue and (str(lue.version), lue.fichier)) == attendu


@pytest.mark.parametrize(
    ("existants", "natures", "declaree", "attendu", "ecart"),
    [
        ((), (), (0, 1, 0), "v0.1.0", False),
        (("v0.1.0",), (A,), (0, 2, 0), "v0.2.0", False),  # le produit a avancé sa version
        (("0.1.0",), (D,), (0, 2, 0), "0.2.0", False),
        (("v0.1.0",), (D,), (0, 1, 0), "v0.1.1", True),  # il ne l'a pas fait : on le dit
        (("v1.0.0",), (A,), (0, 1, 0), "v1.1.0", True),
    ],
)
def test_tag_propose_depuis_la_version_declaree(
    existants: tuple[str, ...],
    natures: tuple[NatureRetour, ...],
    declaree: tuple[int, int, int],
    attendu: str,
    ecart: bool,
) -> None:
    lue = VersionDeclaree(Version(*declaree), "pyproject.toml")
    nom = proposer_tag(existants, natures, lue)
    assert nom == attendu
    assert (ecart_de_version(nom, lue) is not None) is ecart
    assert ecart_de_version(nom, None) is None


def test_validation_commentee_dit_quoi_faire() -> None:
    texte = validation_commentee("Merci,\ntout est bon " + "x" * 200)
    assert "« Merci, tout est bon" in texte and "…" in texte and "\n" not in texte
    assert "supprimez-le" in texte and "envoyez vos retours" in texte
