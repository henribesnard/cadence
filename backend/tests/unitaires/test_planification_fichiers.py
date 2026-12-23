"""Lecture de la critique et du plan en mémoire, planificateur simulé et prompt (session 22)."""

import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any, cast

import pytest
import yaml
from temporalio.testing import ActivityEnvironment

from aides.pilotage import Banc
from cadence.adaptateurs import simule_planification as planificateur
from cadence.adaptateurs.interface import EtatPasse, OrdreDePasse
from cadence.adaptateurs.simule import AdaptateurSimule, Comportement, Scenario
from cadence.config import charger_configuration
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse
from cadence.domaine.plan import PlanInvalide
from cadence.domaine.planification import Etape, Reponse
from cadence.github.faux_depot import FauxDepot, depots_simules
from cadence.persistance.fichiers_plan import (
    lire_critique,
    lire_plan,
    lire_plan_fichiers,
    verifier_plan_propose,
)
from cadence.pilotage import worker
from cadence.pilotage.activites import rendre_ordre
from cadence.pilotage.types import ConsignePlanification, DemandePrompt

SPECIFICATION = (
    Path(__file__).resolve().parents[1] / "donnees" / "specification_exemple" / "SPECIFICATION.md"
)
PLAN_CADENCE = Path(__file__).resolve().parents[1] / "donnees" / "plan_cadence"


def _exigences() -> tuple[planificateur.Exigence, ...]:
    return planificateur.lire_exigences({"spec/S.md": SPECIFICATION.read_text(encoding="utf-8")})


def test_lire_plan_fichiers_equivaut_a_lire_plan() -> None:
    sur_disque = lire_plan(PLAN_CADENCE)
    fichiers = {
        f"sessions/{f.name}": f.read_text(encoding="utf-8")
        for f in (PLAN_CADENCE / "sessions").iterdir()
        if f.is_file()
    }
    assert lire_plan_fichiers({**fichiers, "autre/x.md": "ignoré"}) == sur_disque


def test_lire_critique() -> None:
    texte = planificateur.critique(_exigences(), question_bloquante=True)
    critique = lire_critique(texte)
    assert [q.code for q in critique.bloquantes] == ["Q1"]
    assert critique.bloquantes[0].options and critique.bloquantes[0].recommandation
    assert [q.hypothese for q in critique.a_defaut] == ["Le français, comme la spécification."]
    assert critique.manques == ("E4 « Export des notes » n'a aucun critère vérifiable",)


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        (None, "sessions/critique.yaml : fichier absent"),
        ("questions: [", "YAML illisible"),
        ("inconnue: 1", "inconnue"),
        (
            "questions:\n- {code: Q1, texte: Question, bloquante: true, options: [A]}",
            "2 à 4 options",
        ),
        (
            "questions:\n- {code: Q1, texte: Question, bloquante: true, options: [A, B]}",
            "recommandation",
        ),
        ("questions:\n- {code: Q1, texte: Question, bloquante: false}", "hypothese"),
        (
            "questions:\n- {code: Q1, texte: A, bloquante: false, hypothese: h}\n"
            "- {code: Q1, texte: B, bloquante: false, hypothese: h}",
            "`Q1` en double",
        ),
    ],
)
def test_critique_invalide(texte: str | None, attendu: str) -> None:
    with pytest.raises(PlanInvalide) as refus:
        lire_critique(texte)
    assert attendu in str(refus.value)


def test_critique_vide_acceptee() -> None:
    assert lire_critique("").questions == ()


def test_plan_simule_valide_et_reponses_appliquees() -> None:
    fichiers = planificateur.plan("carnet", _exigences(), {"Q1": "Option B : Non"})
    plan = verifier_plan_propose(fichiers)
    assert [(s.numero, s.depend_de) for s in plan.sessions] == [
        ("01", ()),
        ("02", ("01",)),
        ("03", ("02",)),
        ("04", ("02",)),
    ]
    assert plan.suites == ("Réponse appliquée Q1 : Option B : Non",)
    assert yaml.safe_load(fichiers["sessions/plan.yaml"])["projet"] == "carnet"


@pytest.mark.parametrize(
    ("options", "attendu"),
    [
        ({"cycle": True}, "cycle de dépendances"),
        ({"non_testable": True}, "critère 1 non testable"),
    ],
)
def test_plan_simule_invalide(options: dict[str, bool], attendu: str) -> None:
    fichiers = planificateur.plan("carnet", _exigences(), {}, **options)
    with pytest.raises(PlanInvalide) as refus:
        verifier_plan_propose(fichiers)
    assert attendu in str(refus.value)


def _prompt(etape: Etape, **consigne: object) -> str:
    return rendre_ordre(
        DemandePrompt(
            type_passe=TypePasse.PLANIFICATION,
            depot="exemple/carnet",
            session_numero="",
            session_nom="Planification v1",
            branche="plan/v1",
            numero_passe=1,
            duree_max=timedelta(hours=1),
            planification=ConsignePlanification(etape, "Carnet", **consigne),  # type: ignore[arg-type]
        )
    ).texte


def test_prompts_de_planification() -> None:
    critique = _prompt(Etape.CRITIQUE)
    assert planificateur.etape_du_prompt(critique) == "critique"
    assert "sessions/critique.yaml" in critique and "N'écris aucun fichier de session" in critique
    plan = _prompt(
        Etape.PLAN,
        reponses=(Reponse("Q1", "Conservation ?", "Option B : Non"),),
        hypotheses=("Q2 : français",),
        erreurs=("sessions/01-x.md : cycle de dépendances : 01 → 02 → 01",),
    )
    assert planificateur.etape_du_prompt(plan) == "plan"
    assert planificateur.reponses_du_prompt(plan) == {"Q1": "Option B : Non"}
    assert "Q2 : français" in plan and "cycle de dépendances" in plan
    assert "[PLAN] Carnet" in plan
    assert planificateur.reponses_du_prompt(_prompt(Etape.PLAN)) == {}


def test_prompt_de_planification_sans_consigne_refuse() -> None:
    from cadence.pilotage.activites import DonneeIntrouvable

    demande = DemandePrompt(
        TypePasse.PLANIFICATION, "exemple/carnet", "", "", "plan/v1", 1, timedelta(hours=1)
    )
    with pytest.raises(DonneeIntrouvable):
        rendre_ordre(demande)


async def test_adaptateur_simule_planifie() -> None:
    depot = FauxDepot("exemple/carnet")
    depot.ecrire_sur_main("spec/S.md", SPECIFICATION.read_text(encoding="utf-8"))
    scenario = Scenario({("", TypePasse.PLANIFICATION, 1): Comportement.BLOQUE})
    agent = AdaptateurSimule(depot, scenario)

    def ordre(prompt: str) -> OrdreDePasse:
        return OrdreDePasse(
            uuid.uuid4(),
            "",
            TypePasse.PLANIFICATION,
            "simule-planificateur",
            depot.nom,
            "plan/v1",
            prompt=prompt,
        )

    bloque = await agent.demarrer(ordre(_prompt(Etape.CRITIQUE)))
    assert await agent.etat(bloque) is EtatPasse.TERMINEE
    resultat = await agent.resultat(bloque)
    assert resultat.compte_rendu is not None
    assert resultat.compte_rendu.etat is EtatCompteRendu.BLOQUEE
    critique = await agent.demarrer(ordre(_prompt(Etape.CRITIQUE)))
    await agent.etat(critique)
    assert list(depot.lire_dossier("plan/v1", "sessions")) == ["sessions/critique.yaml"]
    plan = await agent.demarrer(ordre(_prompt(Etape.PLAN)))
    await agent.etat(plan)
    fichiers = depot.lire_dossier("plan/v1", "sessions")
    assert len(verifier_plan_propose(fichiers).sessions) == 4
    assert depot.branche("plan/v1").pr_numero is not None
    # Le dossier lu sur une branche inconnue est celui de `main`.
    assert depot.lire_dossier("inconnue", "spec") == {"spec/S.md": SPECIFICATION.read_text()}


def test_faux_depot_fusion_porte_les_fichiers_sur_main() -> None:
    """Le plan approuvé se relit à l'empreinte de la fusion (squash), même si la branche
    change ou disparaît ensuite (D3) ; `main` contient les fichiers fusionnés, comme sur
    GitHub (B1 de la recette de la correction « essai de livraison »)."""
    depot = FauxDepot("exemple/carnet")
    depot.pousser(
        "plan/v1", "agent", ("sessions/plan.yaml",), contenus={"sessions/plan.yaml": "v1"}
    )
    sha = depot.fusionner("plan/v1")
    depot.pousser(
        "plan/v1", "agent", ("sessions/plan.yaml",), contenus={"sessions/plan.yaml": "v2"}
    )
    assert depot.lire_dossier(sha, "sessions") == {"sessions/plan.yaml": "v1"}
    assert depot.lire_dossier("plan/v1", "sessions") == {"sessions/plan.yaml": "v2"}
    del depot.branches["plan/v1"]
    assert depot.lire_dossier(sha, "sessions") == {"sessions/plan.yaml": "v1"}
    assert depot.fichiers_main == {"sessions/plan.yaml": "v1"}


async def test_artefact_junit_reglable_transmis_au_prompt_de_planification() -> None:
    """Réserve de la recette n° 1 : `CADENCE_CONTROLES_ARTEFACT_JUNIT` arrive jusqu'au prompt
    rendu par l'activité `rendre_prompt` du worker, pas seulement le défaut « junit »."""
    configuration = charger_configuration(
        {
            "CADENCE_DATABASE_URL": "postgresql+asyncpg://u:motdepasse-factice@127.0.0.1:5432/b",
            "CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:7233",
            "CADENCE_CONTROLES_ARTEFACT_JUNIT": "rapports-junit",
        }
    )
    banc = Banc(cast(Any, None), cast(Any, None))
    activites = worker.activites_du_pilotage(
        banc.fabrique,
        depots_simules(banc.depot),
        {},
        cast(Any, banc.notifieur),
        banc.parametres,
        banc.grille,
        controles=worker.parametres_controles(configuration),
    )
    [rendre] = [a for a in activites if getattr(a, "__name__", "") == "rendre_prompt"]
    demande = DemandePrompt(
        type_passe=TypePasse.PLANIFICATION,
        depot="exemple/carnet",
        session_numero="",
        session_nom="Planification v1",
        branche="plan/v1",
        numero_passe=1,
        duree_max=timedelta(hours=1),
        planification=ConsignePlanification(Etape.PLAN, "Carnet"),
    )
    texte = (await ActivityEnvironment().run(rendre, demande)).texte
    assert "`rapports-junit`" in texte
    assert "`junit`" not in texte
    # Sans réglage, le défaut reste celui des contrôles.
    assert "`junit`" in _prompt(Etape.PLAN)
