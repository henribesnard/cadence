"""Adaptateur `simule` : conformité à l'interface et comportements du scénario."""

import uuid
from dataclasses import replace
from decimal import Decimal

import pytest

from cadence.adaptateurs.interface import AdaptateurAgent, EtatPasse, OrdreDePasse, PoigneePasse
from cadence.adaptateurs.simule import (
    AdaptateurSimule,
    Comportement,
    PasseInconnue,
    Scenario,
    contenu_rapport,
    dossier_de_zone,
    faux_secret,
    rapport,
)
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse, Verdict
from cadence.github.faux_depot import FauxDepot

B = "session/01-socle"
D, R, M = TypePasse.DEVELOPPEMENT, TypePasse.RECETTE, TypePasse.MISE_A_JOUR


def ordre(type_passe: TypePasse = D, agent: str = "dev") -> OrdreDePasse:
    return OrdreDePasse(uuid.uuid4(), "01", type_passe, agent, "exemple/depot", B)


def adaptateur(**comportements: Comportement) -> AdaptateurSimule:
    cles = {
        (n.split("_")[0], TypePasse(n.split("_")[1]), int(n.split("_")[2])): c
        for n, c in comportements.items()
    }
    return AdaptateurSimule(FauxDepot(), Scenario(cles))


def test_conforme_a_l_interface() -> None:
    agent: AdaptateurAgent = AdaptateurSimule(FauxDepot())
    assert agent.nom == "simule"
    assert set(agent.capacites.roles) == set(TypePasse)


async def test_demarrer_idempotent() -> None:
    agent = adaptateur()
    o = ordre()
    p1 = await agent.demarrer(o)
    p2 = await agent.demarrer(o)
    assert p1 == p2 == PoigneePasse("simule", str(o.passe_id))
    assert agent.demarrages == [o.passe_id, o.passe_id]
    assert agent.lancements() == [o.passe_id]
    assert agent.lancements("02") == []


async def test_poignee_inconnue() -> None:
    with pytest.raises(PasseInconnue):
        await adaptateur().etat(PoigneePasse("simule", str(uuid.uuid4())))
    with pytest.raises(PasseInconnue):
        await adaptateur().etat(PoigneePasse("simule", "pas-un-uuid"))


async def test_developpement_reussi() -> None:
    agent = adaptateur()
    o = ordre()
    poignee = await agent.demarrer(o)
    assert await agent.etat(poignee) is EtatPasse.TERMINEE
    assert await agent.etat(poignee) is EtatPasse.TERMINEE  # effets appliqués une fois
    resultat = await agent.resultat(poignee)
    assert resultat.compte_rendu is not None
    assert resultat.compte_rendu.etat is EtatCompteRendu.TERMINEE
    assert resultat.cout_eur == Decimal("0.10")
    branche = agent.depot.branche(B)
    assert len(branche.commits) == 1
    assert rapport("01") in branche.fichiers
    assert branche.pr_numero == 1 and branche.ci_verte
    assert [sens for _, sens, _, _ in agent.chronologie] == ["debut", "fin"]


async def test_etats_en_cours_avant_la_fin() -> None:
    agent = AdaptateurSimule(FauxDepot(), Scenario(etats_en_cours=2))
    poignee = await agent.demarrer(ordre())
    assert [await agent.etat(poignee) for _ in range(3)] == [
        EtatPasse.EN_COURS,
        EtatPasse.EN_COURS,
        EtatPasse.TERMINEE,
    ]


async def test_ci_rouge() -> None:
    agent = adaptateur(**{"01_DEVELOPPEMENT_1": Comportement.CI_ROUGE})
    await agent.resultat(await agent.demarrer(ordre()))
    assert not agent.depot.branche(B).ci_verte


async def test_bloque() -> None:
    agent = adaptateur(**{"01_DEVELOPPEMENT_1": Comportement.BLOQUE})
    resultat = await agent.resultat(await agent.demarrer(ordre()))
    assert resultat.compte_rendu is not None
    assert resultat.compte_rendu.etat is EtatCompteRendu.BLOQUEE
    assert resultat.compte_rendu.besoins_humains[0].categorie == "DECISION_PRODUIT"


async def test_recette_bloquee() -> None:
    agent = adaptateur(**{"01_RECETTE_1": Comportement.BLOQUE})
    resultat = await agent.resultat(await agent.demarrer(ordre(R)))
    assert resultat.compte_rendu is not None
    assert resultat.compte_rendu.verdict is None


async def test_echec_technique() -> None:
    agent = adaptateur(**{"01_DEVELOPPEMENT_1": Comportement.ECHEC_TECHNIQUE})
    poignee = await agent.demarrer(ordre())
    assert await agent.etat(poignee) is EtatPasse.ECHEC
    assert (await agent.resultat(poignee)).motif_echec == "plantage simulé de l'agent"


async def test_delai_puis_annulation() -> None:
    agent = adaptateur(**{"01_DEVELOPPEMENT_1": Comportement.DELAI})
    poignee = await agent.demarrer(ordre())
    assert await agent.etat(poignee) is EtatPasse.EN_COURS
    await agent.annuler(poignee)
    await agent.annuler(poignee)  # idempotent
    assert await agent.etat(poignee) is EtatPasse.ECHEC
    resultat = await agent.resultat(poignee)
    assert resultat.compte_rendu is None
    assert resultat.motif_echec == "passe annulée par l'Orchestrateur"
    assert [sens for _, sens, _, _ in agent.chronologie] == ["debut", "fin"]


async def test_rangs_par_type_de_passe() -> None:
    agent = adaptateur(**{"01_DEVELOPPEMENT_2": Comportement.ECHEC_TECHNIQUE})
    premiere = await agent.demarrer(ordre())
    seconde = await agent.demarrer(ordre())
    assert await agent.etat(premiere) is EtatPasse.TERMINEE
    assert await agent.etat(seconde) is EtatPasse.ECHEC


@pytest.mark.parametrize(
    ("comportement", "verdict", "bloquants"),
    [
        (Comportement.SUCCES, Verdict.VALIDEE, 0),
        (Comportement.VALIDEE_AVEC_RESERVES, Verdict.VALIDEE_AVEC_RESERVES, 0),
        (Comportement.REFUSEE, Verdict.REFUSEE, 1),
        (Comportement.COMMIT_HORS_RAPPORT, Verdict.VALIDEE, 0),
        (Comportement.VALIDEE_PUIS_CONFLIT, Verdict.VALIDEE, 0),
        (Comportement.VALIDEE_PUIS_CI_ROUGE, Verdict.VALIDEE, 0),
    ],
)
async def test_recettes(comportement: Comportement, verdict: Verdict, bloquants: int) -> None:
    agent = adaptateur(**{"01_RECETTE_1": comportement})
    resultat = await agent.resultat(await agent.demarrer(ordre(R, "recette")))
    compte_rendu = resultat.compte_rendu
    assert compte_rendu is not None
    assert compte_rendu.verdict is verdict
    assert compte_rendu.criteres_bloquants_en_echec == bloquants
    assert bool(compte_rendu.reserves) == (comportement is Comportement.VALIDEE_AVEC_RESERVES)
    branche = agent.depot.branche(B)
    fichiers = branche.commits[-1].fichiers
    assert rapport("01", recette=True) in fichiers
    assert (len(fichiers) == 2) == (comportement is Comportement.COMMIT_HORS_RAPPORT)
    assert branche.conflit == (comportement is Comportement.VALIDEE_PUIS_CONFLIT)
    assert branche.ci_verte == (comportement is not Comportement.VALIDEE_PUIS_CI_ROUGE)
    assert branche.sequence_verdict is not None


async def test_mise_a_jour_resout_le_conflit() -> None:
    agent = adaptateur()
    agent.depot.creer_branche(B)
    agent.depot.marquer_conflit(B)
    resultat = await agent.resultat(await agent.demarrer(ordre(M)))
    assert resultat.compte_rendu is not None
    branche = agent.depot.branche(B)
    assert not branche.conflit
    assert branche.commits[-1].fichiers == ()


# --- Contrôles après passe (session 16) ------------------------------------------------------


@pytest.mark.parametrize(
    ("zones", "attendu"),
    [
        ((), None),
        (("src/a/**",), "src/a/"),
        (("backend/",), "backend/"),
        (("docs/*.md",), "docs/"),
        (("docs/GUIDE.md",), "docs/"),
        (("*.py",), ""),
        (("LISEZMOI.md",), ""),
    ],
)
def test_dossier_de_zone(zones: tuple[str, ...], attendu: str | None) -> None:
    assert dossier_de_zone(zones) == attendu


async def test_developpement_ecrit_dans_la_zone_un_rapport_conforme() -> None:
    agent = adaptateur()
    o = replace(ordre(), zones=("src/module/**", "docs/"))
    await agent.resultat(await agent.demarrer(o))
    branche = agent.depot.branche(B)
    assert branche.fichiers == (
        "rapports/01-session.md",
        "src/module/module_1.py",
        "src/module/test_module_1.py",
    )
    assert branche.contenus["rapports/01-session.md"] == contenu_rapport("01")
    assert faux_secret() not in branche.contenus["src/module/module_1.py"]


async def test_secret_factice_pousse() -> None:
    agent = adaptateur(**{"01_DEVELOPPEMENT_1": Comportement.SECRET})
    await agent.resultat(await agent.demarrer(ordre()))
    contenu = agent.depot.branche(B).contenus["src/session_01/module_1.py"]
    assert faux_secret() in contenu
    assert faux_secret().startswith("gh" + "p_") and len(faux_secret()) == 40


async def test_test_supprime_ci_verte() -> None:
    agent = adaptateur(**{"01_DEVELOPPEMENT_1": Comportement.TEST_SUPPRIME})
    await agent.resultat(await agent.demarrer(ordre()))
    branche = agent.depot.branche(B)
    assert branche.ci_verte and branche.nb_tests == agent.depot.nb_tests_main - 1
