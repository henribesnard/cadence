"""Catalogue des modèles : listes des fournisseurs, construction, évaluation, niveaux."""

import json
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest

from cadence.catalogue.commande import lire_fichier, listes, telecharger
from cadence.catalogue.construction import (
    AccesDeclare,
    construire,
    modele_d_un_autre_editeur,
)
from cadence.catalogue.evaluation import (
    EvaluateurSimule,
    PasseVue,
    calculer_niveaux,
    evaluation_du_json,
    evaluer_modele,
    resultats_reels,
)
from cadence.catalogue.fournisseurs import lire
from cadence.catalogue.sources import (
    URL_MISTRAL,
    URL_OPENROUTER,
    ListeInvalide,
    ModeleDecouvert,
    Prix,
    lire_mistral,
    lire_openrouter,
)
from cadence.domaine.etats.modele import TypePasse
from cadence.domaine.selection import ResultatReference, ResultatsReels, Role
from cadence.passerelle.regles import variable_cle
from cadence.persistance.modeles import Agent
from cadence.pilotage.activites_selection import entree_catalogue, niveaux_du_json, resultat
from cadence.prompts.references import charger

# Réponses construites d'après les schémas publiés (ADR 0018) ; identifiants fictifs.
MISTRAL = {
    "object": "list",
    "data": [
        {
            "id": "modele-a",
            "capabilities": {"completion_chat": True, "function_calling": True},
            "max_context_length": 131072,
        },
        {
            "id": "modele-ancien",
            "capabilities": {"completion_chat": True, "function_calling": False},
            "deprecation": "2026-10-31T00:00:00Z",
        },
        {"id": "plongement", "capabilities": {"embedding": True}},
        {
            "id": "affine",
            "capabilities": {"completion_chat": True},
            "archived": True,
            "job": "x",
            "root": "modele-a",
        },
    ],
}
OPENROUTER = {
    "data": [
        {
            "id": "editeur/modele-b",
            "context_length": 200000,
            "supported_parameters": ["tools", "temperature"],
            "pricing": {"prompt": "0.000003", "completion": "0.000015"},
        },
        {"id": "editeur/modele-c", "context_length": None, "supported_parameters": []},
    ],
    "total_count": 2,
    "links": {"next": None},
}


# --- Sources ----------------------------------------------------------------------------


def test_lire_mistral() -> None:
    modeles = {m.modele: m for m in lire_mistral(MISTRAL)}
    assert set(modeles) == {"modele-a", "modele-ancien"}  # ni plongement ni modèle archivé
    assert modeles["modele-a"] == ModeleDecouvert(
        "mistral", "modele-a", 131072, True, retrait_ferme=True
    )
    assert modeles["modele-ancien"].deprecie
    assert not modeles["modele-ancien"].appel_outils
    # L'exemple de la documentation est un tableau nu : accepté aussi.
    assert lire_mistral(MISTRAL["data"]) == lire_mistral(MISTRAL)


def test_lire_openrouter_ne_reprend_pas_les_prix_en_dollars() -> None:
    modeles = {m.modele: m for m in lire_openrouter(OPENROUTER)}
    assert modeles["editeur/modele-b"] == ModeleDecouvert(
        "openrouter", "editeur/modele-b", 200000, True, prix=Prix(Decimal(3), Decimal(15))
    )
    assert modeles["editeur/modele-c"].contexte_max is None
    assert not modeles["editeur/modele-c"].appel_outils
    # Le prix publié (session 32) se lit à l'écran ; il n'entre jamais au catalogue.
    assert not hasattr(modeles["editeur/modele-b"], "tarif")
    plan = construire(
        [AccesDeclare("routeur", "openrouter", "cle_api", ("editeur/modele-b",))],
        {"openrouter": lire_openrouter(OPENROUTER)},
    )
    assert not hasattr(plan.entrees[0], "prix")


@pytest.mark.parametrize(
    ("fournisseur", "reponse"),
    [
        ("mistral", {"objet": []}),
        ("mistral", [{"capabilities": {}}]),
        ("mistral", [{"id": "x"}]),
        ("openrouter", {"data": [{"nom": "x"}]}),
        ("openrouter", {"data": [{"id": "x", "supported_parameters": "tools"}]}),
        ("autre", {"data": []}),
    ],
)
def test_reponses_illisibles(fournisseur: str, reponse: Any) -> None:
    with pytest.raises(ListeInvalide):
        lire(fournisseur, reponse)


# --- Construction ----------------------------------------------------------------------


DECOUVERTS = {"mistral": lire_mistral(MISTRAL), "openrouter": lire_openrouter(OPENROUTER)}


def test_construction_depuis_les_acces_declares() -> None:
    plan = construire(
        [
            AccesDeclare("studio", "mistral", "cle_api", ("modele-a", "modele-ancien", "absent")),
            AccesDeclare("routeur", "openrouter", "cle_api", ("editeur/modele-b",)),
            AccesDeclare("vibe", "mistral", "abonnement", ("modele-vibe",)),
            AccesDeclare("claude", "anthropic", "abonnement", ("modele-claude",)),
            AccesDeclare("autre", "inconnu", "abonnement", ("x",)),
            AccesDeclare("sans-liste", "fournisseur-x", "cle_api", ("y",)),
        ],
        DECOUVERTS,
    )
    entrees = {(e.adaptateur, e.modele): e for e in plan.entrees}
    assert set(entrees) == {
        ("moteur_neutre", "modele-a"),
        ("moteur_neutre", "modele-ancien"),
        ("moteur_neutre", "editeur/modele-b"),
        ("vibe", "modele-vibe"),
        ("claude_code", "modele-claude"),
    }
    assert entrees[("moteur_neutre", "modele-a")].contexte_max == 131072
    assert entrees[("vibe", "modele-vibe")].type_acces == "abonnement"
    texte = "\n".join(plan.avertissements)
    assert "absent absent de la liste de mistral" in texte
    assert "modele-ancien annoncé obsolète" in texte
    assert "modele-ancien sans appel d'outils" in texte
    assert "abonnement inconnu sans adaptateur" in texte
    assert "liste des modèles de fournisseur-x non lue" in texte


def test_construction_deterministe() -> None:
    acces = [
        AccesDeclare("b", "mistral", "cle_api", ("modele-a",)),
        AccesDeclare("a", "mistral", "cle_api", ("modele-a",)),
    ]
    assert construire(acces, DECOUVERTS) == construire(list(reversed(acces)), DECOUVERTS)
    assert len(construire(acces, DECOUVERTS).entrees) == 1


# --- Téléchargement (sans réseau : transport simulé) ----------------------------------


async def test_telecharger_pose_la_cle_dans_l_en_tete_seulement() -> None:
    vues: list[httpx.Request] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        vues.append(requete)
        corps = MISTRAL if str(requete.url) == URL_MISTRAL else OPENROUTER
        return httpx.Response(200, json=corps)

    async with httpx.AsyncClient(transport=httpx.MockTransport(repondre)) as client:
        modeles = await telecharger("mistral", "valeur-factice", client)
        await telecharger("openrouter", None, client)
    assert {m.modele for m in modeles} == {"modele-a", "modele-ancien"}
    assert vues[0].headers["Authorization"] == "Bearer valeur-factice"
    assert "valeur-factice" not in str(vues[0].url)
    assert str(vues[1].url) == URL_OPENROUTER
    assert "Authorization" not in vues[1].headers


async def test_listes_fichier_variable_et_erreurs(tmp_path: Path) -> None:
    fichier = tmp_path / "openrouter.json"
    fichier.write_text(json.dumps(OPENROUTER), encoding="utf-8")
    cles: list[str | None] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        cles.append(requete.headers.get("Authorization"))
        return httpx.Response(503)

    acces = [
        AccesDeclare("studio", "mistral", "cle_api", ("modele-a",)),
        AccesDeclare("studio-bis", "mistral", "cle_api", ("modele-a",)),
        AccesDeclare("routeur", "openrouter", "cle_api", ("editeur/modele-b",)),
        AccesDeclare("vibe", "mistral", "abonnement", ("m",)),
        AccesDeclare("x", "fournisseur-x", "cle_api", ("y",)),
    ]
    environ = {variable_cle("studio"): "valeur-factice"}
    async with httpx.AsyncClient(transport=httpx.MockTransport(repondre)) as client:
        trouves, erreurs = await listes(acces, {"openrouter": fichier}, environ, client)
    assert set(trouves) == {"openrouter"}
    assert cles == ["Bearer valeur-factice"]  # un seul appel par fournisseur
    assert any("mistral" in e and "503" in e for e in erreurs)
    assert any("fournisseur-x : aucune liste" in e for e in erreurs)
    assert all("valeur-factice" not in e for e in erreurs)


def test_lire_fichier() -> None:
    assert lire_fichier("mistral=liste.json") == ("mistral", Path("liste.json"))
    with pytest.raises(Exception, match="attendu"):
        lire_fichier("mistral")


# --- Évaluation sur les sessions de référence ------------------------------------------


async def test_evaluation_simulee_execute_les_verifications_des_references() -> None:
    references = [r for r in charger() if r.code in {"R01", "R04"}]
    bon = await evaluer_modele("bon", references, EvaluateurSimule())
    assert [(r.code, r.reussie, r.format_respecte) for r in bon] == [
        ("R01", True, True),
        ("R04", True, True),
    ]
    assert bon[1].role is Role.RECETTE
    mauvais = await evaluer_modele("m", references[:1], EvaluateurSimule(echouent=frozenset({"m"})))
    assert not mauvais[0].reussie  # les tests cachés de R01 échouent sans solution
    muet = await evaluer_modele(
        "m", references[:1], EvaluateurSimule(sans_compte_rendu=frozenset({"m"}))
    )
    assert not muet[0].reussie and not muet[0].format_respecte


def test_resultats_reels() -> None:
    passes = [
        PasseVue("s1", 1, TypePasse.DEVELOPPEMENT, "dev-a", "TERMINEE"),
        PasseVue("s1", 2, TypePasse.RECETTE, "rec", "TERMINEE", verdict="REFUSEE"),
        PasseVue("s1", 3, TypePasse.CORRECTION, "dev-b", "TERMINEE"),
        PasseVue("s1", 4, TypePasse.RECETTE, "rec", "TERMINEE", verdict="VALIDEE"),
        PasseVue("s2", 1, TypePasse.DEVELOPPEMENT, "dev-a", "ECHEC", "compte rendu absent"),
        PasseVue("s2", 2, TypePasse.DEVELOPPEMENT, "dev-a", "TERMINEE"),
        PasseVue("s2", 3, TypePasse.RECETTE, "rec", "ECHEC", "délai"),
        PasseVue("s2", 4, TypePasse.RECETTE, "rec", "TERMINEE", verdict="VALIDEE_AVEC_RESERVES"),
        PasseVue("s3", 1, TypePasse.DEVELOPPEMENT, "dev-b", "EN_COURS"),
        PasseVue("s3", 2, TypePasse.DEVELOPPEMENT, None, "TERMINEE"),
    ]
    reels = resultats_reels(passes)
    assert reels["dev-a"][Role.DEVELOPPEMENT] == ResultatsReels(
        passes=3, echecs_techniques=1, comptes_rendus_invalides=1, premieres_recettes=2, validees=1
    )
    assert reels["dev-b"][Role.DEVELOPPEMENT] == ResultatsReels(passes=1)
    assert reels["rec"][Role.RECETTE] == ResultatsReels(
        passes=4, echecs_techniques=1, premieres_recettes=4, validees=3
    )


def test_niveaux_et_json() -> None:
    evaluation = (
        ResultatReference("R01", Role.DEVELOPPEMENT, 1, True),
        ResultatReference("R02", Role.DEVELOPPEMENT, 2, True),
        ResultatReference("R04", Role.RECETTE, 1, True),
    )
    reels = {Role.DEVELOPPEMENT: ResultatsReels(passes=2, premieres_recettes=4, validees=3)}
    niveaux = calculer_niveaux(evaluation, reels)
    assert niveaux.par_role == {
        Role.DEVELOPPEMENT: 2,
        Role.RECETTE: 1,
        Role.PLANIFICATION: 2,
    }
    assert niveaux.taux_validation == Decimal("0.75")
    donnees = niveaux.en_json()
    assert donnees["developpement"] == 2
    assert evaluation_du_json(donnees) == evaluation
    assert niveaux_du_json(donnees) == niveaux.par_role
    assert evaluation_du_json({"evaluation": [{"code": "R01"}, "x"]}) == ()
    assert evaluation_du_json(None) == ()


def test_entree_catalogue_et_resultat() -> None:
    agent = Agent(
        organisation_id=uuid.uuid4(),
        adaptateur="vibe",
        fournisseur="mistral",
        modele="modele-vibe",
        type_acces="abonnement",
        contexte_max=None,
        appel_outils=True,
        niveau_par_role={"DEVELOPPEMENT": 2, "recette": True, "inconnu": 3},
        taux_validation=Decimal("0.5"),
        exclu=False,
    )
    entree = entree_catalogue(agent)
    assert entree.roles == frozenset({Role.DEVELOPPEMENT, Role.RECETTE})
    assert entree.niveau(Role.DEVELOPPEMENT) == 2
    assert entree.niveau(Role.RECETTE) == 1  # booléen ignoré
    assert entree.taux_validation == Decimal("0.5")


def test_resultat_de_la_selection() -> None:
    from cadence.domaine.selection import ContexteBudget, DemandeChoix, choisir_modele
    from cadence.pilotage.regles import catalogue_simule
    from cadence.pilotage.types import AttenteAcces

    demande = DemandeChoix(Role.DEVELOPPEMENT, 1, TypePasse.DEVELOPPEMENT)
    choix = choisir_modele(demande, catalogue_simule(), ContexteBudget())
    attente = AttenteAcces("a", "forfait", "Reprise automatique le 24/12/2026 à 09:00.")
    lu = resultat(choix, "07", attente)
    assert lu.attente == attente and "le 24/12/2026 à 09:00" in lu.justification
    assert lu.modele == "simule-dev-a" and lu.adaptateur == "simule"
    assert lu.en_attente_budget and "la passe attend" in lu.justification
    assert lu.journal()["candidats"] == ["simule-dev-a", "simule-dev-b"]
    aucun = resultat(choisir_modele(demande, (), ContexteBudget()), "07")
    assert aucun.modele is None and aucun.escalade is not None
    assert aucun.justification.startswith("Aucun modèle disponible")


def test_adaptateur_inconnu_sans_aucun_role() -> None:
    """R3 de la recette #34 : un adaptateur absent de `ROLES_ADAPTATEUR` (faute de frappe,
    adaptateur retiré) n'obtient aucun rôle, au lieu de tous."""
    agent = Agent(
        organisation_id=uuid.uuid4(),
        adaptateur="adaptateur-inconnu",
        fournisseur="essai",
        modele="modele-x",
        type_acces="cle_api",
        niveau_par_role={},
        exclu=False,
        appel_outils=True,
    )
    assert entree_catalogue(agent).roles == frozenset()


@pytest.mark.parametrize(
    ("fournisseur", "modele", "autre"),
    [
        ("mistral", "claude-x", True),
        ("mistral", "Opus", True),
        ("mistral", "devstral-x", False),
        ("anthropic", "devstral-x", True),
        ("anthropic", "mistral-large-x", True),
        ("anthropic", "claude-x", False),
        # Un nom inconnu n'est pas une preuve, et un revendeur sert les modèles de tous.
        ("mistral", "nom-libre", False),
        ("openrouter", "anthropic/claude-x", False),
        ("openai", "claude-x", False),
    ],
)
def test_modele_d_un_autre_editeur(fournisseur: str, modele: str, autre: bool) -> None:
    assert modele_d_un_autre_editeur(fournisseur, modele) is autre
