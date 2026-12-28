"""Gabarits des ordres de passe et modèle `AGENTS.md` (`spec` § 3.8)."""

import re
import shutil
from pathlib import Path
from typing import Literal

import jinja2
import pydantic
import pytest

from cadence.adaptateurs.compte_rendu import ChampFautif, extraire
from cadence.domaine.etats.modele import TypePasse
from cadence.prompts.gabarits import (
    GABARIT_PAR_TYPE,
    REPERTOIRE_PAR_DEFAUT,
    ContexteAgents,
    ContexteEscalade,
    ContextePlanification,
    ContexteRappel,
    ContexteRecetteFinale,
    ContexteSession,
    DecisionPrompt,
    Gabarit,
    RisquePrompt,
    SessionLivreePrompt,
    SessionPrompt,
    SessionSuivantePrompt,
    rendre,
    version,
)

SESSION = SessionPrompt.depuis_branche("07", "Escalades et décisions", "session/07-escalades")
CONTEXTE_SESSION = ContexteSession(
    projet_nom="Jouet",
    depot="exemple/jouet",
    session=SESSION,
    branche="session/07-escalades",
    numero_passe=2,
    commit_depart="abc1234",
    pr_numero=12,
    secrets=("CADENCE_TEST_CLE",),
    domaines_reseau=("pypi.org",),
    fichiers_prioritaires=("spec/SPECIFICATION.md",),
    decisions=(DecisionPrompt(fichier="decisions/2026-12-07-choix.md", texte="Option B : B"),),
)

CONTEXTES = {
    Gabarit.PLANIFICATION: ContextePlanification(
        projet_nom="Jouet", depot="exemple/jouet", branche="plan/initial"
    ),
    Gabarit.DEVELOPPEMENT: CONTEXTE_SESSION,
    Gabarit.RECETTE: CONTEXTE_SESSION,
    Gabarit.CORRECTION: CONTEXTE_SESSION,
    Gabarit.MISE_A_JOUR: CONTEXTE_SESSION,
    Gabarit.RECETTE_FINALE: ContexteRecetteFinale(
        projet_nom="Jouet",
        depot="exemple/jouet",
        commit="a" * 40,
        sessions=(
            SessionLivreePrompt(
                numero="07",
                nom="Exporter les notes",
                fichier="sessions/07-export.md",
                criteres=("`exporter` renvoie 0",),
            ),
        ),
        retours=("Exporter sur le carnet détruit les notes",),
    ),
    Gabarit.SYNTHESE_ESCALADE: ContexteEscalade(
        projet_nom="Jouet",
        categorie="SECRET_OU_ACCES",
        motif="Variable manquante",
        details="La variable CADENCE_TEST_CLE est absente.",
        session=SESSION,
        bloque="Session 07",
        options_proposees=("A : fournir", "B : simuler"),
        recommandation="A",
    ),
    Gabarit.RAPPEL_COMPTE_RENDU: ContexteRappel.depuis_erreurs(
        "recette", [ChampFautif("verdict", "obligatoire pour une recette terminée")]
    ),
    Gabarit.AGENTS: ContexteAgents(
        projet_nom="Jouet", depot_public=True, regles_projet=("Python 3.12",)
    ),
}

# Syntaxes et noms propres à un fournisseur ou à un outil : interdits dans un prompt rendu
# (`spec` § 3.8 : « aucune syntaxe ni balise propre à un fournisseur »).
INTERDITS = [
    r"\[INST\]",
    r"<<SYS>>",
    r"<\|[a-z_]+\|>",
    r"</?s>",
    r"\n\n(Human|Assistant|User|System)\s*:",
    r"(?i)\b(claude|anthropic|openai|gpt|chatgpt|gemini|mistral|vibe|copilot|codex|openhands)\b",
    r"CLAUDE\.md",
    r"copilot-instructions",
    r"\.cursorrules",
]
MARQUEURS_AUTORISES = {
    "<!-- orchestrateur:compte-rendu -->",
    "<!-- /orchestrateur:compte-rendu -->",
}


def test_un_gabarit_par_type_de_passe() -> None:
    assert set(GABARIT_PAR_TYPE) == set(TypePasse)
    for gabarit in Gabarit:
        assert (REPERTOIRE_PAR_DEFAUT / gabarit.fichier).is_file()


@pytest.mark.parametrize("gabarit", list(Gabarit))
def test_aucune_syntaxe_propre_a_un_fournisseur(gabarit: Gabarit) -> None:
    texte = rendre(gabarit, CONTEXTES[gabarit]).texte
    for motif in INTERDITS:
        assert re.search(motif, texte) is None, f"{gabarit} contient {motif}"
    # Aucune balise de type XML ou HTML, hormis les deux marqueurs du compte rendu.
    balises = set(re.findall(r"<[^<>\n]*>", texte))
    assert balises <= MARQUEURS_AUTORISES, balises - MARQUEURS_AUTORISES


@pytest.mark.parametrize("gabarit", list(Gabarit))
def test_rendu_complet_et_propre(gabarit: Gabarit) -> None:
    rendu = rendre(gabarit, CONTEXTES[gabarit])
    assert rendu.gabarit == gabarit.value
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", rendu.version)
    assert "{{" not in rendu.texte and "{%" not in rendu.texte
    assert "\n\n\n" not in rendu.texte
    assert rendu.texte.startswith("# ")


@pytest.mark.parametrize(
    ("gabarit", "type_passe"),
    [
        (Gabarit.PLANIFICATION, "planification"),
        (Gabarit.DEVELOPPEMENT, "developpement"),
        (Gabarit.RECETTE, "recette"),
        (Gabarit.CORRECTION, "correction"),
        (Gabarit.MISE_A_JOUR, "mise_a_jour"),
        (Gabarit.RECETTE_FINALE, "recette_finale"),
        (Gabarit.RAPPEL_COMPTE_RENDU, "recette"),
    ],
)
def test_exemple_de_compte_rendu_valide(gabarit: Gabarit, type_passe: str) -> None:
    """L'exemple montré à l'agent passe lui-même la validation stricte."""
    cr = extraire(rendre(gabarit, CONTEXTES[gabarit]).texte)
    assert cr.type_passe == type_passe


def test_contexte_de_session_dans_le_prompt() -> None:
    texte = rendre(Gabarit.DEVELOPPEMENT, CONTEXTE_SESSION).texte
    for attendu in (
        "`sessions/07-escalades.md`",
        "`rapports/07-escalades.md`",
        "`session/07-escalades`, partie du commit `abc1234`",
        "Pull request : #12",
        "Passe n° 2",
        "CADENCE_TEST_CLE",
        "pypi.org",
        "`decisions/2026-12-07-choix.md` : Option B : B",
        "`[S-07]`",
    ):
        assert attendu in texte
    recette = rendre(Gabarit.RECETTE, CONTEXTE_SESSION).texte
    assert "`rapports/07-escalades.recette.md`" in recette
    assert "`sessions/07-escalades.recette.md`" in recette
    assert (
        "`rapports/07-escalades.recette.md`" in rendre(Gabarit.CORRECTION, CONTEXTE_SESSION).texte
    )


@pytest.mark.parametrize(
    "type_passe", [TypePasse.DEVELOPPEMENT, TypePasse.RECETTE, TypePasse.CORRECTION]
)
def test_session_de_reparation_sans_fichier_de_session(type_passe: TypePasse) -> None:
    """RG-12 : la session de réparation n'a ni fichier de session ni checklist ; son ordre
    porte le périmètre (rendre la CI de `main` verte)."""
    session = SessionPrompt.depuis_branche(
        "R1", "Réparation de la CI de main", "session/R1-reparation-de-la-ci-de-main", True
    )
    contexte = CONTEXTE_SESSION.model_copy(
        update={"session": session, "branche": "session/R1-reparation-de-la-ci-de-main"}
    )
    texte = rendre(GABARIT_PAR_TYPE[type_passe], contexte).texte
    assert "Session de réparation de `main` (RG-12)" in texte
    assert "dernier échec de la CI de `main`" in texte
    assert "sessions/R1" not in texte
    assert "Fichier de session" not in texte
    # Aucune consigne d'une session ordinaire (réserve R1 de la recette de la correction).
    for consigne in (
        "livrables",
        "le fichier de session",
        "critère d'acceptation",
        "checklist spécifique",
        "fichier_recette",
    ):
        assert consigne not in texte, consigne
    for code in ("REP1", "REP2", "REP3"):
        assert f"`{code}`" in texte, code
    assert "critère de la réparation (`REP1` à `REP3`)" in texte


def test_session_ordinaire_inchangee_par_la_reparation() -> None:
    texte = rendre(Gabarit.DEVELOPPEMENT, CONTEXTE_SESSION).texte
    assert "Fichier de session : `sessions/07-escalades.md`" in texte
    assert "réparation" not in texte


def test_sans_secret_ni_reseau() -> None:
    contexte = CONTEXTE_SESSION.model_copy(update={"secrets": (), "domaines_reseau": ()})
    texte = rendre(Gabarit.DEVELOPPEMENT, contexte).texte
    assert "Aucun secret n'est disponible" in texte
    assert "aucun domaine externe" in texte


def test_planification_peut_ecrire_le_plan() -> None:
    texte = rendre(Gabarit.PLANIFICATION, CONTEXTES[Gabarit.PLANIFICATION]).texte
    assert "le plan n'est écrit que sur la branche de cette passe" in texte
    assert "`[PLAN] Jouet`" in texte


def test_planification_differentielle() -> None:
    """Session 23 : le prompt nomme les sessions intouchables et celles qu'on peut modifier."""
    initial = rendre(Gabarit.PLANIFICATION, CONTEXTES[Gabarit.PLANIFICATION]).texte
    assert "planification différentielle" not in initial
    contexte = ContextePlanification(
        projet_nom="Jouet",
        depot="exemple/jouet",
        branche="plan/v2",
        differentiel=True,
        sessions_finales=("01", "02"),
        sessions_en_cours=("03", "04"),
    )
    rendu = rendre(Gabarit.PLANIFICATION, contexte)
    assert "planification différentielle" in rendu.texte
    assert "à garder **identiques**" in rendu.texte and ": 01, 02." in rendu.texte
    assert ": 03, 04." in rendu.texte
    assert "\n\n\n" not in rendu.texte


def test_agents_md() -> None:
    texte = rendre(Gabarit.AGENTS, CONTEXTES[Gabarit.AGENTS]).texte
    assert texte.startswith("# Règles pour tout agent travaillant sur Jouet")
    for regle in ("Périmètre", "Langue", "Secrets", "Ne rien inventer", "Tests", "Python 3.12"):
        assert regle in texte
    prive = rendre(Gabarit.AGENTS, {"projet_nom": "Jouet"}).texte
    assert "Dépôt privé" in prive


def test_contexte_valide_avant_rendu() -> None:
    with pytest.raises(pydantic.ValidationError):
        rendre(Gabarit.DEVELOPPEMENT, {"projet_nom": "Jouet", "inconnu": 1})


def test_variable_inconnue_refusee(tmp_path: Path) -> None:
    shutil.copytree(
        REPERTOIRE_PAR_DEFAUT, tmp_path / "p", ignore=shutil.ignore_patterns("references")
    )
    (tmp_path / "p" / "developpement.md.j2").write_text("{{ variable_absente }}\n")
    with pytest.raises(jinja2.UndefinedError):
        rendre(Gabarit.DEVELOPPEMENT, CONTEXTE_SESSION, tmp_path / "p")


def test_version_suit_le_gabarit_et_ses_parties(tmp_path: Path) -> None:
    copie = tmp_path / "p"
    shutil.copytree(REPERTOIRE_PAR_DEFAUT, copie, ignore=shutil.ignore_patterns("references"))
    depart = version(Gabarit.RECETTE, copie)
    assert depart == version(Gabarit.RECETTE, REPERTOIRE_PAR_DEFAUT)
    assert depart != version(Gabarit.DEVELOPPEMENT, copie)
    partie = copie / "_compte_rendu.md.j2"
    partie.write_text(partie.read_text() + "\n")
    assert version(Gabarit.RECETTE, copie) != depart
    # Un gabarit qui n'inclut pas la partie modifiée garde sa version.
    assert version(Gabarit.SYNTHESE_ESCALADE, copie) == version(
        Gabarit.SYNTHESE_ESCALADE, REPERTOIRE_PAR_DEFAUT
    )


# --- Correction n° 1 : synthèse d'escalade masquée par le code avant rendu (R2) ---------

FAUX_JETON = "ghp_" + "Ab1" * 10  # forme de jeton GitHub, valeur factice
VALEUR_CONNUE = "valeur-connue-de-la-configuration"


def test_synthese_escalade_masquee_avant_rendu() -> None:
    contexte = {
        "projet_nom": "Jouet",
        "categorie": "SECURITE",
        "motif": f"Jeton {FAUX_JETON} poussé",
        "details": f"API_TOKEN={VALEUR_CONNUE}\nURL postgresql://u:{VALEUR_CONNUE}@hote/b",
        "bloque": f"Session 07 ({VALEUR_CONNUE})",
        "options_proposees": (f"A : révoquer {FAUX_JETON}", "B : attendre"),
        "recommandation": f"A, {VALEUR_CONNUE} est exposée",
    }
    texte = rendre(Gabarit.SYNTHESE_ESCALADE, contexte, valeurs_secretes=[VALEUR_CONNUE]).texte
    assert FAUX_JETON not in texte and VALEUR_CONNUE not in texte
    assert texte.count("[valeur masquée]") >= 6
    assert "API_TOKEN=" in texte  # le nom de la variable reste lisible


def test_synthese_escalade_masquee_meme_contexte_deja_construit() -> None:
    contexte = ContexteEscalade(projet_nom="Jouet", categorie="SECURITE", motif="x", details="x")
    contexte = contexte.model_copy(update={"details": f"fuite : {FAUX_JETON}"})  # sans validation
    texte = rendre(Gabarit.SYNTHESE_ESCALADE, contexte).texte
    assert FAUX_JETON not in texte
    assert "fuite : [valeur masquée]" in texte


# --- D-P3-5, P2-2, P2-3 : le planificateur ne dépend que de ce que Cadence lui fournit ------

RACINE_DEPOT = Path(__file__).resolve().parents[4]
SECTIONS_FORMAT = (
    "## En-tête d'un fichier de session",
    "## `sessions/plan.yaml`",
    "## Exemple complet",
    "## `sessions/critique.yaml`",
)


def _section(document: str, titre: str) -> str:
    """Section de niveau 2 de `document`, jusqu'au titre suivant hors bloc de code."""
    lignes = document[document.index(titre + "\n") :].split("\n")
    retenues: list[str] = []
    dans_code = False
    for rang, ligne in enumerate(lignes):
        if ligne.startswith("```"):
            dans_code = not dans_code
        if rang and not dans_code and re.match(r"^#{1,3} ", ligne):
            break
        retenues.append(ligne)
    return "\n".join(retenues).rstrip()


def test_format_du_plan_recopie_sans_divergence() -> None:
    """Le format remis au planificateur est mot pour mot celui de `docs/FORMAT-PLAN.md` :
    une modification de la documentation sans le gabarit (ou l'inverse) fait échouer."""
    documentation = (RACINE_DEPOT / "docs" / "FORMAT-PLAN.md").read_text(encoding="utf-8")
    partie = (RACINE_DEPOT / "prompts" / "_format_plan.md.j2").read_text(encoding="utf-8")
    for titre in SECTIONS_FORMAT:
        assert _section(documentation, titre) in partie, titre


@pytest.mark.parametrize("etape", ["critique", "plan"])
def test_planification_sans_fichier_absent_du_depot_produit(
    etape: Literal["critique", "plan"],
) -> None:
    """D-P3-5 : le prompt contient le format du plan et ne demande plus de lire
    `docs/FORMAT-PLAN.md` ; `AGENTS.md` n'est lu que s'il existe."""
    contexte = ContextePlanification(
        projet_nom="Carnet", depot="o/carnet", branche="plan/v1", etape=etape
    )
    texte = rendre(Gabarit.PLANIFICATION, contexte).texte
    assert "## En-tête d'un fichier de session" in texte
    assert "questions:\n  - code: Q1" in texte  # exemple de `sessions/critique.yaml`
    assert "Ne cherche pas `docs/FORMAT-PLAN.md` dans le dépôt." in texte
    assert "Lis `AGENTS.md` et" not in texte and "et `docs/FORMAT-PLAN.md`" not in texte
    assert "`AGENTS.md` s'il existe" in texte
    if etape == "plan":
        assert "### Modèle de `AGENTS.md`" in texte
        assert "« État à la fin de la session »" in texte
        assert "artefact nommé `junit`" in texte


def test_agents_md_transmet_le_contrat_junit_et_la_ci_du_porteur() -> None:
    """P2-2 et P2-3 : l'artefact `junit` (RG-08) et l'interdiction d'écrire sous
    `.github/workflows/` (besoin humain plutôt que contournement)."""
    texte = rendre(Gabarit.AGENTS, {"projet_nom": "Jouet"}).texte
    assert "artefact nommé `junit`" in texte and "RG-08" in texte
    assert "`.github/workflows/`" in texte and "`SECRET_OU_ACCES`" in texte
    autre = rendre(Gabarit.AGENTS, {"projet_nom": "Jouet", "artefact_junit": "rapports"}).texte
    assert "artefact nommé `rapports`" in autre


@pytest.mark.parametrize(
    "gabarit", [Gabarit.DEVELOPPEMENT, Gabarit.CORRECTION, Gabarit.RECETTE, Gabarit.MISE_A_JOUR]
)
def test_zones_motifs_precedents_et_fichier_du_plan(gabarit: Gabarit) -> None:
    """D-P4-3 et D-P4-5 : l'agent suivant sait pourquoi la passe précédente a été rejetée, où
    il peut écrire, et lit le fichier de session du plan."""
    session = SessionPrompt.depuis_branche(
        "01",
        "Socle du paquet carnet et commande version",
        "session/01-socle-du-paquet-carnet-et-commande-versi",
        fichier="sessions/01-socle.md",
    )
    contexte = CONTEXTE_SESSION.model_copy(
        update={
            "session": session,
            "zones": ("src/**", "tests/**"),
            "motifs_precedents": ("RG-10 : éléments absents : x",),
        }
    )
    texte = rendre(gabarit, contexte).texte
    assert "`sessions/01-socle.md`" in texte
    assert "rapports/01-socle" in texte
    assert "commande-versi.md" not in texte
    assert "a été rejetée par l'Orchestrateur" in texte
    assert "- RG-10 : éléments absents : x" in texte
    if gabarit is not Gabarit.RECETTE:
        assert "`src/**`, `tests/**`" in texte
    assert "rejetée par l'Orchestrateur" not in rendre(gabarit, CONTEXTE_SESSION).texte


ZONES = CONTEXTE_SESSION.model_copy(update={"zones": ("src/**",)})


def test_la_recette_ne_liste_aucun_fichier_modifiable() -> None:
    """R2 de la recette de #39 : le recetteur ne pousse que son rapport."""
    recette = rendre(Gabarit.RECETTE, ZONES).texte
    assert "src/**" not in recette and "peut modifier" not in recette
    assert "le seul fichier que tu peux pousser est `rapports/07-escalades.recette.md`" in recette
    for gabarit in (Gabarit.DEVELOPPEMENT, Gabarit.CORRECTION):
        assert "`src/**`" in rendre(gabarit, ZONES).texte


def test_ouverture_de_la_pr_avec_les_outils_de_l_image() -> None:
    """D-P5-5 : `gh` n'est dans aucune image ; `/user` rend 403 avec un jeton d'App."""
    premiere = rendre(
        Gabarit.DEVELOPPEMENT, CONTEXTE_SESSION.model_copy(update={"pr_numero": None})
    ).texte
    assert "le client `gh` n'est pas installé" in premiere
    assert "-X POST" in premiere and "api.github.com/repos/exemple/jouet/pulls" in premiere
    assert '"head": "session/07-escalades", "base": "main", "draft": True' in premiere
    assert "head=exemple:session/07-escalades" in premiere
    assert "https://api.github.com/repos/exemple/jouet` rend `200`" in premiere
    # Passe suivante : la PR existe, on ne la recrée pas.
    suivante = rendre(Gabarit.DEVELOPPEMENT, CONTEXTE_SESSION).texte
    assert "@/tmp/pr.json" not in suivante and "-X PATCH" in suivante
    assert re.findall(r"-X POST .*", suivante) == [
        "-X POST -H 'Accept: application/vnd.github+json' --data @/tmp/compte-rendu.json "
        "https://api.github.com/repos/exemple/jouet/issues/NUMERO/comments"
    ]


@pytest.mark.parametrize("etape", ["critique", "plan"])
@pytest.mark.parametrize("differentiel", [False, True])
def test_la_planification_ouvre_sa_pr_avec_les_outils_de_l_image(
    etape: Literal["critique", "plan"], differentiel: bool
) -> None:
    """DP-6 : le planificateur cherchait `gh`, puis testait `/user` et se croyait sans accès."""
    texte = rendre(
        Gabarit.PLANIFICATION,
        ContextePlanification(
            projet_nom="L'atelier « Jouet »",
            depot="exemple/jouet",
            branche="plan/v2",
            etape=etape,
            differentiel=differentiel,
            titre_pr="[PLAN] L'atelier « Jouet » (version 2)",
        ),
    ).texte
    assert "le client `gh` n'est pas installé" in texte
    assert "N'utilise pas `https://api.github.com/user`" in texte
    assert "head=exemple:plan/v2" in texte
    assert '"head": "plan/v2", "base": "main", "draft": True' in texte
    assert "`[PLAN] L'atelier « Jouet » (version 2)` dans `/tmp/pr-titre.txt`" in texte
    assert "--data @/tmp/pr.json https://api.github.com/repos/exemple/jouet/pulls" in texte
    assert "l'Orchestrateur ouvrira la pull request" in texte
    # Le titre vient du projet : jamais dans une commande, où une apostrophe la casserait.
    assert not any("atelier" in ligne for ligne in texte.splitlines() if "python3 -c" in ligne)
    assert "\n\n\n" not in texte


@pytest.mark.parametrize(
    "gabarit",
    [
        Gabarit.PLANIFICATION,
        Gabarit.DEVELOPPEMENT,
        Gabarit.RECETTE,
        Gabarit.CORRECTION,
        Gabarit.MISE_A_JOUR,
    ],
)
def test_toute_passe_qui_publie_sait_joindre_github(gabarit: Gabarit) -> None:
    """DP-6 : tous les gabarits qui demandent un commentaire donnent la commande."""
    texte = rendre(gabarit, CONTEXTES[gabarit]).texte
    assert "le client `gh` n'est pas installé" in texte
    assert "/issues/NUMERO/comments" in texte
    finale = rendre(Gabarit.RECETTE_FINALE, CONTEXTES[Gabarit.RECETTE_FINALE]).texte
    assert "sans rien publier ailleurs" in finale and "/comments" not in finale


ELARGI = CONTEXTE_SESSION.model_copy(
    update={"zones": ("src/**", "tests/test_a.py"), "fichiers_autorises": ("tests/test_a.py",)}
)


def test_perimetre_elargi_dit_au_developpeur_et_au_recetteur() -> None:
    """DP-12 : le fichier autorisé s'adapte sans être affaibli ; la recette le vérifie."""
    for gabarit in (Gabarit.DEVELOPPEMENT, Gabarit.CORRECTION):
        texte = rendre(gabarit, ELARGI).texte
        assert "autorisés en plus, pour cette session seulement : `tests/test_a.py`" in texte
        assert "ni supprimé, ni ignoré, ni affaibli (RG-08)" in texte
        assert "git fetch origin main" in texte and "sans rebase" in texte
        assert "`fichiers_hors_zones`" in texte
    recette = rendre(Gabarit.RECETTE, ELARGI).texte
    assert "a élargi le périmètre de cette session à : `tests/test_a.py`" in recette
    assert "défaut bloquant : verdict `REFUSÉE`" in recette
    assert "fichiers_hors_zones" not in recette
    ordinaire = rendre(Gabarit.RECETTE, CONTEXTE_SESSION).texte
    assert "élargi" not in ordinaire


SUIVANTES = CONTEXTE_SESSION.model_copy(
    update={
        "sessions_suivantes": (
            SessionSuivantePrompt(
                numero="08",
                nom="API de consultation",
                fichier="sessions/08-consultation.md",
                zones=("app/bookings.py",),
            ),
        )
    }
)


def test_ne_pas_figer_une_absence_provisoire() -> None:
    """RP-20 : trois sessions sur huit du projet d'essai arrêtées par un test « aucune route »
    ou « GET renvoie 405 » écrit par une session précédente."""
    ligne = "- Session 08, API de consultation (`sessions/08-consultation.md`) : `app/bookings.py`"
    for gabarit in (Gabarit.DEVELOPPEMENT, Gabarit.CORRECTION, Gabarit.RECETTE):
        texte = rendre(gabarit, SUIVANTES).texte
        assert ligne in texte
        assert "\n\n\n" not in texte
        assert "GET renvoie 405" in texte and "aucune route" in texte
    recette = rendre(Gabarit.RECETTE, SUIVANTES).texte
    assert "Compare les tests ajoutés aux sessions suivantes" in recette
    assert "défaut bloquant" in recette and "interdiction durable" in recette
    # Dernière session du plan : rien à comparer.
    seule = rendre(Gabarit.RECETTE, CONTEXTE_SESSION).texte
    assert "sessions suivantes" not in seule and "sessions du plan changeront" not in seule
    plan = rendre(Gabarit.PLANIFICATION, CONTEXTES[Gabarit.PLANIFICATION]).texte
    assert "tester une absence provisoire" in plan


def test_le_plan_declare_les_tests_existants_a_adapter() -> None:
    """DP-12 : critique et plan cherchent les tests que chaque session devra adapter."""
    for etape in ("critique", "plan"):
        contexte = CONTEXTES[Gabarit.PLANIFICATION].model_copy(update={"etape": etape})
        texte = rendre(Gabarit.PLANIFICATION, contexte).texte
        assert "fige" in texte and "tests et la documentation" in texte
        # RP-20, suite : la 15 bloquée par un essai de la 07, que le plan n'avait pas trouvé.
        assert "**tout**" in texte and "`git grep -n`" in texte


def test_le_plan_prevoit_des_points_d_extension() -> None:
    """RP-5 : 06 et 07, indépendantes, déclaraient toutes deux `app/main.py`."""
    texte = rendre(Gabarit.PLANIFICATION, CONTEXTES[Gabarit.PLANIFICATION]).texte
    assert "point d'extension" in texte and "jamais en même temps" in texte


@pytest.mark.parametrize("image", ["passe-vibe", "passe-claude-code", "passe-openhands"])
def test_outils_cites_par_la_consigne_presents_dans_les_images_d_agent(image: str) -> None:
    texte = (REPERTOIRE_PAR_DEFAUT.parent / "infra/images" / image / "Dockerfile").read_text()
    assert re.search(r"--no-install-recommends git curl", texte) and "python:3.12" in texte
    assert not re.search(r"\bgh\b", texte)


def test_la_recette_eprouve_les_risques_du_developpeur() -> None:
    """R3 de la recette de S-26 : essais hors checklist, perte de données d'abord."""
    risque = RisquePrompt(code="N1", texte="Le fichier est réécrit en entier.")
    contexte = CONTEXTE_SESSION.model_copy(update={"risques": (risque,)})
    recette = rendre(Gabarit.RECETTE, contexte).texte
    assert "`N1` : Le fichier est réécrit en entier." in recette
    assert "un par un" in recette and '"essais": [' in recette
    assert recette.index("perte ou la corruption de données") < recette.index("entrées inattendues")
    sans = rendre(Gabarit.RECETTE, CONTEXTE_SESSION).texte
    assert "hors checklist" in sans and "un par un" not in sans
    dev = rendre(Gabarit.DEVELOPPEMENT, contexte).texte
    assert '"risques": []' in dev and '"essais"' not in dev and "`N1`" not in dev
