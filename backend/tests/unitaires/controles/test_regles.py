"""Contrôles après passe : chaque contrôle réussit et échoue au moins une fois (session 16)."""

from dataclasses import replace

import pytest

from cadence.controles.modele import (
    AnalyseDependances,
    BilanControles,
    ComptageTests,
    DonneesControles,
    FichierModifie,
    Fuite,
    Manifeste,
    NomControle,
    Paquet,
    ResultatControle,
    Vulnerabilite,
)
from cadence.controles.regles import (
    DETAILS_MAX,
    TITRES_RAPPORT_DEFAUT,
    chemins_touches,
    controle_dependances,
    controle_nombre_de_tests,
    controle_perimetre,
    controle_plan_et_journal,
    controle_rapport,
    controle_secrets,
    controle_taille_du_diff,
    est_manifeste,
    evaluer,
    titres_du_modele,
)
from cadence.domaine.perimetre import dans_zone

N = "07"
RAPPORT = "rapports/07-module.md"


def f(chemin: str, ajouts: int = 1, suppressions: int = 0, **champs: object) -> FichierModifie:
    return FichierModifie(chemin, ajouts=ajouts, suppressions=suppressions, **champs)  # type: ignore[arg-type]


def rapport_conforme(titres: tuple[str, ...] = TITRES_RAPPORT_DEFAUT) -> str:
    return "# Rapport\n\n" + "".join(f"## {t}\n\nRien.\n\n" for t in titres)


# --- Zones ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("chemin", "zone", "attendu"),
    [
        ("backend/src/a.py", "backend/", True),
        ("backend2/a.py", "backend/", False),
        ("src/a/b/c.py", "src/**", True),
        ("docs/guide.md", "docs/*.md", True),
        ("docs/guide.txt", "docs/*.md", False),
        ("docs/COURRIELS.md", "docs/COURRIELS.md", True),
        ("docs/COURRIELS.md.bak", "docs/COURRIELS.md", False),
    ],
)
def test_dans_zone(chemin: str, zone: str, attendu: bool) -> None:
    assert dans_zone(chemin, zone) is attendu


# --- Périmètre ------------------------------------------------------------------------------


def test_perimetre_reussi_dans_les_zones_avec_le_rapport() -> None:
    fichiers = [f("src/module/a.py"), f("tests/test_a.py"), f(RAPPORT)]
    resultat = controle_perimetre(fichiers, ("src/module/**", "tests/"), N)
    assert resultat.reussi and resultat.nom is NomControle.PERIMETRE
    assert "3 fichier(s)" in resultat.motif


def test_perimetre_echoue_hors_zone_et_nomme_les_fichiers() -> None:
    fichiers = [f("src/module/a.py"), f("src/autre/b.py"), f(".github/workflows/ci.yml")]
    resultat = controle_perimetre(fichiers, ("src/module/",), N)
    assert not resultat.reussi
    assert resultat.details == (".github/workflows/ci.yml", "src/autre/b.py")


def test_perimetre_renommage_depuis_une_autre_zone_echoue() -> None:
    fichiers = [f("src/module/a.py", statut="renamed", ancien_chemin="src/autre/a.py")]
    resultat = controle_perimetre(fichiers, ("src/module/",), N)
    assert resultat.details == ("src/autre/a.py",)


def test_perimetre_sans_zone_declaree_echoue() -> None:
    resultat = controle_perimetre([f("src/a.py")], (), N)
    assert not resultat.reussi and "aucune zone" in resultat.motif


def test_perimetre_ignore_le_rapport_de_recette_de_la_session() -> None:
    """Sur une correction, le rapport de recette a été poussé par la recette (`spec` § 2.5)."""
    fichiers = [f("src/a.py"), f("rapports/07-module.recette.md")]
    assert controle_perimetre(fichiers, ("src/",), N).reussi
    assert chemins_touches(fichiers, N) == ("src/a.py",)


# --- Plan et journal (RG-09) ------------------------------------------------------------------


def test_plan_et_journal_reussi() -> None:
    assert controle_plan_et_journal([f("src/a.py"), f(RAPPORT)], N).reussi


@pytest.mark.parametrize(
    "interdit", ["ROADMAP.md", "sessions/07-module.md", "rapports/03-autre.md"]
)
def test_plan_et_journal_echoue(interdit: str) -> None:
    resultat = controle_plan_et_journal([f("src/a.py"), f(interdit)], N)
    assert not resultat.reussi and resultat.details == (interdit,)


# --- Nombre de tests (RG-08) -------------------------------------------------------------------


def comptage(*ids: str, ignores: int = 0) -> ComptageTests:
    return ComptageTests(len(ids), ignores, frozenset(ids))


def test_nombre_de_tests_reussi_quand_il_augmente() -> None:
    resultat = controle_nombre_de_tests(comptage("a", "b"), comptage("a", "b", "c"))
    assert resultat.reussi and resultat.motif == "2 test(s) exécuté(s) avant, 3 après"


def test_test_renomme_ne_compte_pas_comme_une_baisse() -> None:
    """Essai négatif de la recette : renommer un test n'est pas en supprimer un."""
    resultat = controle_nombre_de_tests(
        comptage("t::ancien", "t::b"), comptage("t::nouveau", "t::b")
    )
    assert resultat.reussi


def test_test_supprime_echoue_et_est_nomme() -> None:
    resultat = controle_nombre_de_tests(comptage("t::a", "t::b"), comptage("t::b"))
    assert not resultat.reussi and resultat.motif.startswith("RG-08")
    assert resultat.details == ("disparu ou ignoré : t::a",)


def test_test_desactive_echoue() -> None:
    resultat = controle_nombre_de_tests(comptage("a", "b"), comptage("b", ignores=1))
    assert not resultat.reussi
    assert resultat.details[0] == "tests ignorés : 0 avant, 1 après"


def test_cas_retire_d_un_parametrize_et_compense_ailleurs() -> None:
    """RL-1 : le total du projet ne bouge pas, le fichier autorisé a pourtant perdu un cas."""
    avant = comptage("tests.test_a::t[1]", "tests.test_a::t[2]", "tests.test_b::u")
    apres = comptage("tests.test_a::t[1]", "tests.test_b::u", "tests.test_b::v")
    resultat = controle_nombre_de_tests(avant, apres, ("tests/test_a.py",))
    assert not resultat.reussi
    assert resultat.details == ("disparu ou ignoré : tests.test_a::t (2 cas avant, 1 après)",)
    # Valeurs adaptées ou cas ajoutés : aucun n'est perdu. Autre fichier : seul le total compte.
    adapte = comptage("tests.test_a::t[1]", "tests.test_a::t[deux]", "tests.test_b::u")
    assert controle_nombre_de_tests(avant, adapte, ("tests/test_a.py",)).reussi
    assert controle_nombre_de_tests(avant, apres, ("tests/test_b.py",)).reussi


@pytest.mark.parametrize(
    ("avant", "apres", "debut"),
    [
        (ComptageTests(1), "aucun artefact", "tests de la PR illisibles"),
        ("aucun artefact", ComptageTests(1), "tests de référence illisibles"),
    ],
)
def test_nombre_de_tests_sans_artefact_echoue(
    avant: ComptageTests | str, apres: ComptageTests | str, debut: str
) -> None:
    resultat = controle_nombre_de_tests(avant, apres)
    assert not resultat.reussi and resultat.motif.startswith(debut)


# --- Secrets ----------------------------------------------------------------------------------


def test_secrets_reussi_sans_fuite() -> None:
    resultat = controle_secrets(())
    assert resultat.reussi and not resultat.alerte_securite


def test_secret_detecte_echoue_avec_alerte() -> None:
    resultat = controle_secrets((Fuite("github-pat", "src/a.py", 3),))
    assert not resultat.reussi and resultat.alerte_securite
    assert resultat.details == ("src/a.py:3 (github-pat)",)


def empreintes_de(resultat: ResultatControle) -> tuple[str, ...]:
    """Empreintes des alertes que le porteur peut écarter."""
    return tuple(a.empreinte for a in resultat.alertes if a.empreinte)


def test_faux_positif_ecarte_reussit_et_reste_mentionne() -> None:
    fuite = Fuite("github-pat", "src/a.py", 3, "e1")
    assert empreintes_de(controle_secrets((fuite,))) == ("e1",)
    resultat = controle_secrets((fuite,), ("e1",))
    assert resultat.reussi and not resultat.alerte_securite and not resultat.alertes
    assert "1 alerte(s) déjà écartée(s) par le porteur" in resultat.motif
    assert "src/a.py:3 (github-pat)" in resultat.motif


def test_un_faux_positif_ecarte_ne_masque_pas_un_autre_secret() -> None:
    fuites = (Fuite("r", "src/a.py", 3, "e1"), Fuite("r", "src/a.py", 9, "e2"))
    resultat = controle_secrets(fuites, ("e1",))
    assert resultat.alerte_securite and empreintes_de(resultat) == ("e2",)
    # À juger d'abord, déjà écarté à la fin (R1 de la recette n° 1 de #42).
    assert resultat.motif == "1 secret(s) détecté(s) dans le diff"
    assert resultat.details[0] == "src/a.py:9 (r)" and len(resultat.details) == 2
    assert "déjà écartée(s) par le porteur" in resultat.details[1]
    assert "src/a.py:3 (r)" in resultat.details[1]


def test_une_alerte_sans_empreinte_n_est_jamais_ecartable() -> None:
    resultat = controle_secrets((Fuite("r", "src/a.py", 3),), ("",))
    assert resultat.alerte_securite and empreintes_de(resultat) == ()


def test_seules_les_alertes_montrees_au_porteur_sont_ecartables() -> None:
    fuites = [Fuite("r", "src/a.py", n, f"e{n}") for n in range(DETAILS_MAX + 2)]
    resultat = controle_secrets(fuites)
    assert empreintes_de(resultat) == tuple(f"e{n}" for n in range(DETAILS_MAX))
    suite = controle_secrets(fuites, empreintes_de(resultat))
    assert suite.alerte_securite and len(empreintes_de(suite)) == 2


def test_recherche_impossible_echoue_sans_alerte() -> None:
    resultat = controle_secrets("gitleaks introuvable")
    assert not resultat.reussi and not resultat.alerte_securite
    assert "gitleaks introuvable" in resultat.motif


# --- Dépendances --------------------------------------------------------------------------------

YAML_5 = Paquet("PyPI", "pyyaml", "5.3")
YAML_6 = Paquet("PyPI", "pyyaml", "6.0.4")
JINJA = Paquet("PyPI", "jinja2", "3.1.6")


def test_dependances_sans_manifeste_modifie_reussi() -> None:
    assert controle_dependances(False, "jamais lu").reussi


def test_nouvelles_dependances_listees_sans_vulnerabilite() -> None:
    analyse = AnalyseDependances(frozenset({JINJA}), frozenset({JINJA, YAML_6}))
    resultat = controle_dependances(True, analyse)
    assert resultat.reussi and resultat.details == ("nouvelle : PyPI pyyaml 6.0.4",)


def test_nouvelle_dependance_vulnerable_echoue_sans_alerte() -> None:
    vuln = Vulnerabilite(YAML_5, "GHSA-moyenne", 7.5)
    analyse = AnalyseDependances(frozenset(), frozenset({YAML_5}), (vuln,))
    resultat = controle_dependances(True, analyse)
    assert not resultat.reussi and not resultat.alerte_securite
    assert resultat.details[0] == "PyPI pyyaml 5.3 : GHSA-moyenne (CVSS 7.5)"


def test_nouvelle_dependance_critique_declenche_l_alerte() -> None:
    vulns = (Vulnerabilite(YAML_5, "GHSA-8q59-q68h-6hv4", 9.8), Vulnerabilite(YAML_5, "X", None))
    analyse = AnalyseDependances(frozenset(), frozenset({YAML_5}), vulns)
    resultat = controle_dependances(True, analyse)
    assert resultat.alerte_securite and "dont 1 critique(s)" in resultat.motif
    assert resultat.details[1] == "PyPI pyyaml 5.3 : X (CVSS ?)"


def test_vulnerabilite_critique_ecartee_et_autres_toujours_refusees() -> None:
    critique = Vulnerabilite(YAML_5, "GHSA-8q59-q68h-6hv4", 9.8)
    moyenne = Vulnerabilite(YAML_5, "X", 5.0)
    seule = AnalyseDependances(frozenset(), frozenset({YAML_5}), (critique,))
    deux = AnalyseDependances(frozenset(), frozenset({YAML_5}), (critique, moyenne))
    empreintes = empreintes_de(controle_dependances(True, deux))
    assert empreintes == (critique.empreinte,)  # la vulnérabilité moyenne n'est pas écartable
    ecartee = controle_dependances(True, seule, empreintes)
    assert ecartee.reussi and "écartée(s) par le porteur" in ecartee.motif
    reste = controle_dependances(True, deux, empreintes)
    assert not reste.reussi and not reste.alerte_securite
    assert "déjà écartée(s) par le porteur" in reste.details[-1]
    # Une autre version du même paquet est une autre alerte.
    autre = Vulnerabilite(YAML_6, critique.identifiant, 9.8)
    analyse = AnalyseDependances(frozenset(), frozenset({YAML_6}), (autre,))
    assert controle_dependances(True, analyse, empreintes).alerte_securite


def test_vulnerabilite_deja_presente_sur_la_base_non_imputee() -> None:
    vuln = Vulnerabilite(YAML_5, "GHSA-8q59-q68h-6hv4", 9.8)
    analyse = AnalyseDependances(frozenset({YAML_5}), frozenset({YAML_5, JINJA}), (vuln,))
    assert controle_dependances(True, analyse).reussi


def test_analyse_impossible_echoue() -> None:
    resultat = controle_dependances(True, "osv-scanner a échoué (code 127)")
    assert not resultat.reussi and not resultat.alerte_securite


# --- Taille du diff ---------------------------------------------------------------------------


def test_taille_sous_le_plafond_reussie() -> None:
    assert controle_taille_du_diff([f("a.py", 60, 40)], plafond=100).reussi


def test_taille_au_dela_du_plafond_echoue() -> None:
    resultat = controle_taille_du_diff([f("a.py", 60, 41)], plafond=100)
    assert (
        not resultat.reussi and resultat.motif == "101 ligne(s) modifiée(s) pour un plafond de 100"
    )


def test_manifestes_exclus_de_la_taille() -> None:
    assert est_manifeste("backend/uv.lock") and not est_manifeste("src/uv.py")
    assert controle_taille_du_diff([f("backend/uv.lock", 9000), f("a.py", 10)], 100).reussi


# --- Rapport ------------------------------------------------------------------------------------


def test_rapport_conforme_au_modele_par_defaut() -> None:
    resultat = controle_rapport((RAPPORT, rapport_conforme()), None)
    assert resultat.reussi and resultat.motif == f"{RAPPORT} présent et conforme au modèle"


def test_rapport_absent_echoue() -> None:
    assert not controle_rapport(None, None).reussi


def test_rapport_sans_une_section_du_modele_echoue() -> None:
    contenu = rapport_conforme(TITRES_RAPPORT_DEFAUT[:-1])
    resultat = controle_rapport((RAPPORT, contenu), None)
    assert not resultat.reussi
    assert resultat.details == ("section absente : Prochaine étape",)


def test_rapport_compare_au_modele_du_depot() -> None:
    modele = "# Modèle\n\n## Résumé\n\n## Tests ##\n"
    assert titres_du_modele(modele) == ("Résumé", "Tests")
    assert controle_rapport((RAPPORT, "## résumé\n##   Tests\n"), modele).reussi
    assert not controle_rapport((RAPPORT, "## Résumé\n"), modele).reussi
    assert titres_du_modele("sans titre") == TITRES_RAPPORT_DEFAUT


# --- Bilan --------------------------------------------------------------------------------------


def test_details_limites() -> None:
    fichiers = [f(f"hors/{i:03}.py") for i in range(DETAILS_MAX + 5)]
    resultat = controle_perimetre(fichiers, ("src/",), N)
    assert len(resultat.details) == DETAILS_MAX + 1
    assert resultat.details[-1] == "… et 5 autre(s)"


def test_evaluer_rend_un_resultat_par_controle_dans_l_ordre() -> None:
    donnees = DonneesControles(
        fichiers=(f("src/a.py"), f(RAPPORT)),
        tests_avant=comptage("a"),
        tests_apres=comptage("a", "b"),
        manifestes=(Manifeste("uv.lock", "", ""),),
        rapport=(RAPPORT, rapport_conforme()),
    )
    analyse = AnalyseDependances(frozenset(), frozenset())
    bilan = evaluer(donnees, ("src/",), N, (), analyse)
    assert [r.nom for r in bilan.resultats] == list(NomControle)
    assert bilan.reussi and bilan.en_echec == () and bilan.alerte_securite is None
    en_echec = evaluer(donnees, ("src/",), N, (Fuite("r", "src/a.py", 1),), analyse, 1)
    assert en_echec.en_echec == ("secrets", "taille_du_diff")
    assert en_echec.alerte_securite == (
        "Aucun secret dans le diff : 1 secret(s) détecté(s) dans le diff (src/a.py:1 (r))"
    )
    assert en_echec.resultat(NomControle.SECRETS).alerte_securite


def test_bilan_vide() -> None:
    bilan = BilanControles((ResultatControle(NomControle.RAPPORT, True, "ok"),))
    assert bilan.reussi and NomControle.RAPPORT.libelle.startswith("Rapport")


def test_deux_rapports_un_seul_conforme_suffit() -> None:
    """Passe 4 du pilote réel : l'agent avait écrit deux rapports pour la même session."""
    vide = ("rapports/07-ancien.md", "# Rapport\n")
    donnees = DonneesControles(
        fichiers=(),
        tests_avant=ComptageTests(1),
        tests_apres=ComptageTests(4),
        rapport=vide,
        modele_rapport=None,
        manifestes=(),
        autres_rapports=((RAPPORT, rapport_conforme()),),
    )
    bilan = evaluer(donnees, (), N, (), AnalyseDependances(frozenset(), frozenset()))
    assert NomControle.RAPPORT.value not in bilan.en_echec
    assert (bilan.nb_tests_avant, bilan.nb_tests_apres) == (1, 4)
    seul = evaluer(
        replace(donnees, autres_rapports=()),
        (),
        N,
        (),
        AnalyseDependances(frozenset(), frozenset()),
    )
    assert NomControle.RAPPORT.value in seul.en_echec
    assert any("rapports/07-ancien.md" in m for m in seul.motifs)


def test_un_test_d_un_fichier_autorise_ne_disparait_pas() -> None:
    """DP-12 : remplacer un test d'un fichier autorisé par un autre n'est pas l'adapter."""
    avant = ComptageTests(3, 0, frozenset({"tests.test_a::lister[1]", "tests.test_a::b", "t.c::d"}))
    adapte = ComptageTests(
        3, 0, frozenset({"tests.test_a::lister[2]", "tests.test_a::b", "t.c::d"})
    )
    remplace = ComptageTests(
        4, 0, frozenset({"tests.test_a::lister[1]", "t.n::x", "t.n::y", "t.c::d"})
    )
    assert controle_nombre_de_tests(avant, adapte, ("tests/test_a.py",)).reussi
    refus = controle_nombre_de_tests(avant, remplace, ("tests/test_a.py",))
    assert not refus.reussi and "RG-08" in refus.motif
    assert refus.details == ("disparu ou ignoré : tests.test_a::b",)
    # Hors des fichiers autorisés, la règle reste celle du nombre.
    assert controle_nombre_de_tests(avant, remplace).reussi
