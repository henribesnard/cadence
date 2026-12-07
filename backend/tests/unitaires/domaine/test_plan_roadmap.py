"""Lecture et génération de `ROADMAP.md` (`cadence.domaine.plan.roadmap`)."""

from datetime import date

import pytest

from cadence.domaine.etats.modele import Etat
from cadence.domaine.plan import (
    LIBELLES_ETAT,
    Critere,
    Environnement,
    ErreurRoadmap,
    EtatJalonRoadmap,
    EtatRoadmap,
    EtatSessionRoadmap,
    JalonPlan,
    LigneJournal,
    Phase,
    Plan,
    SessionPlan,
    generer_roadmap,
    lire_roadmap,
)
from cadence.domaine.plan.roadmap import decouper_cellules


def _session(numero: str, **valeurs: object) -> SessionPlan:
    champs: dict[str, object] = {
        "numero": numero,
        "nom": "essai",
        "titre": f"Session {numero}",
        "phase": "A",
        "chemin": f"sessions/{numero}-essai.md",
        "recette": f"sessions/{numero}-essai.recette.md",
        "environnement": Environnement.CLOUD,
        "complexite": 1,
        "fichiers_declares": ("backend/",),
        "criteres": (Critere(1, "ok"),),
    }
    champs.update(valeurs)
    return SessionPlan(**champs)  # type: ignore[arg-type]


PLAN = Plan(
    projet="Essai",
    phases=(Phase("A", "Socle", "Poser le socle."), Phase("B", "Vide"), Phase("C", "Seule")),
    jalons=(JalonPlan("H01", "Accès"), JalonPlan("H02", "Hébergement")),
    sessions=(
        _session("01"),
        _session(
            "02",
            depend_de=("01",),
            jalons=("H01",),
            precision_environnement="Docker requis",
            secrets=("`CADENCE_X`",),
        ),
        _session("03", phase="C"),
    ),
    suites=("Une idée",),
)

JOURNAL = (
    LigneJournal(
        "02",
        (
            "1",
            "2026-12-07 10:00",
            "Développement",
            "Claude",
            "#7",
            "terminée",
            "Fait `a \\| b`.",
            "[rapport](r.md)",
        ),
    ),
    LigneJournal(
        "01", ("1", "2026-12-07 09:00", "Développement", "Claude", "#6", "terminée", "Fait.", "r")
    ),
    LigneJournal(
        "02", ("1", "2026-12-07 11:00", "Recette n° 1", "Claude", "#7", "en cours", "", "r")
    ),
    LigneJournal(
        "99", ("—", "2026-12-07 12:00", "Fusion", "Claude", "—", "fusionnée", "Hors plan.", "")
    ),
)
ETAT = EtatRoadmap(
    sessions={
        "01": EtatSessionRoadmap(Etat.FUSIONNEE, 6),
        "02": EtatSessionRoadmap(Etat.EN_RECETTE, 7),
    },
    jalons={"H01": EtatJalonRoadmap(True, date(2026, 12, 7)), "H02": EtatJalonRoadmap(False)},
    journal=JOURNAL,
)


def test_generation_complete() -> None:
    texte = generer_roadmap(PLAN, ETAT)
    assert texte.startswith("# Feuille de route — Essai\n")
    assert "## Phase A — Socle (sessions 01 à 02)\n\nObjectif : Poser le socle." in texte
    assert "## Phase B — Vide\n" in texte
    assert "## Phase C — Seule (session 03)\n" in texte
    assert (
        "| 02 | [Session 02](sessions/02-essai.md) | 01, H01 | CLOUD (Docker requis) "
        "| `CADENCE_X` | 🟡 En recette | #7 |"
    ) in texte
    assert (
        "| 01 | [Session 01](sessions/01-essai.md) | — | CLOUD | aucun | ✅ Fusionnée | #6 |"
        in texte
    )
    assert (
        "| 03 | [Session 03](sessions/03-essai.md) | — | CLOUD | aucun | ⬜ À faire |  |" in texte
    )
    assert "| H01 | Accès | 02 | ✅ Levé le 2026-12-07 |" in texte
    assert "| H02 | Hébergement | — | ⏳ À faire |" in texte
    assert "## Suites proposées (hors plan actuel)\n\n- Une idée\n" in texte
    # Sections du journal : ordre du plan, puis sessions hors plan ; lignes dans leur ordre.
    assert texte.index("### S-01 — Session 01") < texte.index("### S-02 — Session 02")
    assert texte.index("### S-02 — Session 02") < texte.index("### S-99\n")
    assert texte.index("2026-12-07 10:00") < texte.index("2026-12-07 11:00")


def test_aller_retour_conserve_etat_et_journal() -> None:
    relu = lire_roadmap(generer_roadmap(PLAN, ETAT))
    assert relu.sessions == {**ETAT.sessions, "03": EtatSessionRoadmap(Etat.PLANIFIEE)}
    assert relu.jalons == ETAT.jalons
    assert sorted(relu.journal, key=lambda ligne: ligne.cle) == sorted(
        JOURNAL, key=lambda ligne: ligne.cle
    )
    # Régénérer depuis l'état relu redonne exactement le même fichier.
    assert generer_roadmap(PLAN, relu) == generer_roadmap(PLAN, ETAT)


def test_jalon_leve_sans_date_et_plan_sans_jalon() -> None:
    plan = Plan("P", (Phase("A", "S"),), (), (_session("01"),))
    texte = generer_roadmap(plan, EtatRoadmap())
    assert "## Jalons humains" not in texte
    assert "## Suites" not in texte
    plan_jalon = Plan("P", (Phase("A", "S"),), (JalonPlan("H01", "x"),), (_session("01"),))
    texte = generer_roadmap(plan_jalon, EtatRoadmap(jalons={"H01": EtatJalonRoadmap(True)}))
    assert "| H01 | x | — | ✅ Levé |" in texte
    assert lire_roadmap(texte).jalons == {"H01": EtatJalonRoadmap(True, None)}


@pytest.mark.parametrize("etat", list(Etat))
def test_chaque_etat_a_un_libelle_relu(etat: Etat) -> None:
    texte = generer_roadmap(PLAN, EtatRoadmap(sessions={"01": EtatSessionRoadmap(etat)}))
    relu = lire_roadmap(texte).sessions["01"].etat
    attendu = Etat.PLANIFIEE if etat is Etat.PRETE else etat
    assert relu is attendu
    assert LIBELLES_ETAT[relu] == LIBELLES_ETAT[etat]


def test_decouper_cellules() -> None:
    assert decouper_cellules("| a | `b \\| c` |  |") == ("a", "`b \\| c`", "")
    assert decouper_cellules("| a | fin \\|") == ("a", "fin \\|")


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        (
            "## Phase A — S\n\n| N° | Session | Dépend de | Env | Secrets | État | PR |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| 01 | x | — | CLOUD | aucun | 🟣 Inconnu | |\n",
            "ROADMAP.md, ligne 5 : état inconnu : « 🟣 Inconnu »",
        ),
        (
            "## Phase A — S\n\n| N° | Session |\n| --- | --- |\n| 01 | x |\n",
            "ROADMAP.md, ligne 5 : ligne de session à sept colonnes attendue",
        ),
        (
            "## Jalons humains\n\n| Jalon | Objet |\n| --- | --- |\n| H01 | x |\n",
            "ROADMAP.md, ligne 5 : ligne de jalon à quatre colonnes attendue",
        ),
        (
            "## Journal des passes\n\n### Session 05\n",
            "ROADMAP.md, ligne 3 : section du journal attendue : `### S-NN — titre`",
        ),
    ],
)
def test_roadmap_mal_formee(texte: str, attendu: str) -> None:
    with pytest.raises(ErreurRoadmap) as erreur:
        lire_roadmap(texte)
    assert str(erreur.value) == attendu


def test_tableaux_hors_sections_connues_ignores() -> None:
    texte = (
        "# T\r\n\r\n## Légende\r\n\r\n| État | Sens |\r\n| --- | --- |\r\n| ⬜ À faire | x |\r\n"
        "\r\n## Journal des passes\r\n\r\n### S-05\r\n\r\n| P | D | T |\r\n| --- | --- | --- |\r\n"
        "| 1 | d | t |\r\n"
    )
    etat = lire_roadmap(texte)
    assert etat.sessions == {} and etat.jalons == {}
    assert etat.journal == (LigneJournal("05", ("1", "d", "t")),)
    assert etat.journal[0].cle == ("05", "1", "d", "t")
