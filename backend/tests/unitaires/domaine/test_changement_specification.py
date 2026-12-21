"""Changement de spécification (session 23) : différentiel du plan, détection, règles.

Les plans comparés sont ceux du planificateur simulé (session 22) tirés de deux versions
d'une spécification d'exemple, lus par la validation de la session 05.
"""

from cadence.adaptateurs import simule_planification as planificateur
from cadence.domaine.changement_specification import (
    Differentiel,
    NatureChangement,
    calculer_differentiel,
    doit_replanifier,
    nouvelle_specification,
    specification_touchee,
)
from cadence.domaine.etats.modele import Etat
from cadence.domaine.plan import Plan
from cadence.persistance.fichiers_plan import lire_plan_fichiers

SPEC_V1 = """
## E1 — Socle
Critère : `uv run pytest` passe depuis un clone propre

## E2 — Saisie des notes
Dépend de : E1
Critère : `POST /notes` renvoie 201

## E3 — Recherche
Dépend de : E2
Critère : `GET /notes?q=mot` renvoie au plus 50 notes

## E4 — Export
Dépend de : E2
Critère : `GET /export` renvoie un fichier CSV
"""

SPEC_V2 = """
## E1 — Socle
Critère : `uv run pytest` passe depuis un clone propre

## E2 — Saisie des notes
Dépend de : E1
Critère : `POST /notes` renvoie 201

## E3 — Recherche
Dépend de : E2
Critère : `GET /notes?q=mot` renvoie au plus 20 notes

## E5 — Partage
Dépend de : E2
Critère : `POST /partages` renvoie 201
"""


def _plan(specification: str) -> tuple[Plan, dict[str, str]]:
    fichiers = planificateur.plan(
        "carnet", planificateur.lire_exigences({"spec/a.md": specification}), {}
    )
    return lire_plan_fichiers(fichiers), fichiers


def _differentiel(etats: dict[str, Etat], v1: str = SPEC_V1, v2: str = SPEC_V2) -> Differentiel:
    actuel, fichiers_actuels = _plan(v1)
    propose, fichiers_proposes = _plan(v2)
    return calculer_differentiel(
        actuel,
        fichiers_actuels,
        propose,
        fichiers_proposes,
        etats,
    )


def test_ajouts_modifications_et_abandons() -> None:
    etats = {
        "01": Etat.FUSIONNEE,
        "02": Etat.EN_RECETTE,
        "03": Etat.EN_DEVELOPPEMENT,
        "04": Etat.PRETE,
    }
    differentiel = _differentiel(etats)
    assert differentiel.erreurs == ()
    assert differentiel.numeros(NatureChangement.AJOUTEE) == ("05",)
    assert differentiel.numeros(NatureChangement.MODIFIEE) == ("03",)
    assert differentiel.numeros(NatureChangement.ABANDONNEE) == ("04",)
    assert differentiel.inchangees == ("01", "02")
    assert differentiel.fusionnees == ("01",)
    # Sessions non finales dont le périmètre change : mises en attente jusqu'à validation.
    assert differentiel.a_mettre_en_attente == ("03", "04")
    [modifiee] = [c for c in differentiel.changements if c.numero == "03"]
    assert modifiee.etat is Etat.EN_DEVELOPPEMENT
    assert "critères d'acceptation" in modifiee.details
    assert "checklist de recette" in modifiee.details
    [ajoutee] = [c for c in differentiel.changements if c.numero == "05"]
    assert ajoutee.etat is None and not ajoutee.mise_en_attente


def test_plan_identique_differentiel_vide() -> None:
    differentiel = _differentiel({"01": Etat.FUSIONNEE}, SPEC_V1, SPEC_V1)
    assert differentiel.vide and differentiel.erreurs == ()
    assert differentiel.inchangees == ("01", "02", "03", "04")


def test_session_fusionnee_jamais_modifiee() -> None:
    """Le plan qui modifie une session fusionnée est refusé (erreur de contrôle)."""
    v2 = SPEC_V1.replace("depuis un clone propre", "depuis un clone propre en 2 minutes")
    differentiel = _differentiel({"01": Etat.FUSIONNEE}, SPEC_V1, v2)
    [erreur] = differentiel.erreurs
    assert erreur.fichier.startswith("sessions/01-")
    assert "fusionnée" in erreur.message and "ne peut pas être modifiée" in erreur.message
    assert "01" not in {c.numero for c in differentiel.changements}


def test_session_fusionnee_jamais_retiree() -> None:
    v2 = SPEC_V1.replace("## E4 — Export", "## E9 — Export")
    differentiel = _differentiel({"04": Etat.FUSIONNEE}, SPEC_V1, v2)
    assert [e.message for e in differentiel.erreurs] == [
        "la session 04 est fusionnée : elle ne peut pas être retirée du plan"
    ]


def test_session_abandonnee_ni_modifiee_ni_rouverte() -> None:
    differentiel = _differentiel({"03": Etat.ABANDONNEE, "04": Etat.ABANDONNEE})
    # 04 retirée alors qu'elle était déjà abandonnée : rien à faire ; 03 modifiée : refusé.
    assert "04" not in {c.numero for c in differentiel.changements}
    [erreur] = differentiel.erreurs
    assert "abandonnée" in erreur.message


def test_session_deja_bloquee_pas_remise_en_attente() -> None:
    differentiel = _differentiel({"03": Etat.BLOQUEE, "04": Etat.PLANIFIEE})
    assert differentiel.a_mettre_en_attente == ("04",)


def test_sans_plan_precedent() -> None:
    propose, fichiers = _plan(SPEC_V2)
    differentiel = calculer_differentiel(
        None,
        {},
        propose,
        fichiers,
        {"01": Etat.FUSIONNEE, "02": Etat.EN_DEVELOPPEMENT},
    )
    assert differentiel.erreurs == ()
    assert differentiel.fusionnees == ("01",)
    [modifiee] = differentiel.numeros(NatureChangement.MODIFIEE)
    assert modifiee == "02"
    assert differentiel.numeros(NatureChangement.AJOUTEE) == ("03", "05")


def test_detection_et_regles() -> None:
    assert specification_touchee(["README.md", "spec/SPECIFICATION.md"], "spec/")
    assert specification_touchee(["docs/spec/a.md"], "docs/spec")
    assert not specification_touchee(["specification.md", "src/spec/a.py"], "spec/")
    assert doit_replanifier(["REMPLACE", "APPROUVE"])
    assert doit_replanifier(["PROPOSE"])
    assert not doit_replanifier(["REJETE", "REMPLACE"])
    assert not doit_replanifier([])
    assert nouvelle_specification(None, 1)
    assert nouvelle_specification(2, 3)
    assert not nouvelle_specification(3, 3)
