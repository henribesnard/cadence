"""De la fin d'une passe à la fusion, avec un agent au comportement réel (passe 4 de S-26).

`AgentRealiste` reformule ses « non vérifié », nomme ses rapports d'après son prompt et
consomme un abonnement ; la CI du faux dépôt peut être lente. Chaque essai couvre une garde
qui supposait un agent parfait, ou un défaut D-P4-x de `rapports/26-pilote-reel.md`.
"""

import asyncio
import uuid
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.agent_realiste import NON_VERIFIES, REFORMULATIONS, RISQUE
from aides.historiques_passe_4 import agents_realistes, attendre, catalogue_du_pilote
from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    SessionJouet,
    creer_projet,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    passes,
    repondre_a_la_session,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.persistance.modeles import Passe, Session
from cadence.pilotage.regles import id_session
from cadence.pilotage.types import ReponseEscalade

DELAI_MAX = 60.0
REGLAGES = replace(
    REGLAGES_ESSAI,
    intervalle_ci=timedelta(milliseconds=50),
    attente_ci_max=timedelta(seconds=1),
    demarrage_ci_max=timedelta(milliseconds=200),
    intervalle_fusion=timedelta(milliseconds=200),
    delai_alerte_fusion=timedelta(seconds=1),
)
"""Minuteries courtes, en temps réel : l'essai attend des conditions, sans saut de temps."""
NOM = "Socle du paquet carnet et commande version"
UNE_SESSION = [SessionJouet("01", NOM, fichiers=("src/**",))]
FICHIER_DU_PLAN = "sessions/01-socle.md"
"""Nom court choisi par le planificateur, différent de la branche (D-P4-5)."""

Fabrique = async_sessionmaker[AsyncSession]


async def monter(
    env: WorkflowEnvironment,
    fabrique: Fabrique,
    scenario: Scenario | None = None,
    complexite: int = 1,
    **options: Any,
) -> tuple[Banc, uuid.UUID, uuid.UUID]:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Session).where(Session.projet_id == projet_id).values(complexite=complexite)
        )
    await catalogue_du_pilote(fabrique, organisation, projet_id)
    banc = Banc(env.client, fabrique)
    banc.depot.ecrire_sur_main(FICHIER_DU_PLAN, "# S-01\n")
    banc.depot.ecrire_sur_main("sessions/01-socle.recette.md", "# Recette\n")
    banc.adaptateurs = agents_realistes(banc, scenario, **options)
    return banc, projet_id, organisation


def branche_01(banc: Banc) -> Any:
    return next(b for n, b in banc.depot.branches.items() if n.startswith("session/01-"))


async def lignes_passes(fabrique: Fabrique, projet_id: uuid.UUID) -> list[Passe]:
    return [p for _, p in await passes(fabrique, projet_id)]


async def donnees(fabrique: Fabrique, projet_id: uuid.UUID, type_: str) -> list[dict[str, Any]]:
    return [e.donnees for _, e in await evenements(fabrique, projet_id) if e.type == type_]


async def test_cycle_complet_avec_un_agent_reel(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Développement → recette refusée → correction → recette → fusion, avec une CI lente."""
    scenario = Scenario({("01", TypePasse.RECETTE, 1): Comportement.REFUSEE})
    banc, projet_id, organisation = await monter(env, fabrique, scenario)
    banc.depot.lenteur_ci = 3

    async def bloquee() -> bool:
        return bool(await escalades_ouvertes(fabrique, projet_id, "01"))

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        # Modèles jamais évalués : la recette refusée porte la complexité à 2 (`spec` § 3.5).
        await attendre(bloquee)
        escalade = (await escalades_ouvertes(fabrique, projet_id, "01"))[0]
        assert "complexité relevée de 1 à 2 après 1 recette(s) refusée(s)" in str(escalade.contexte)
        await repondre_a_la_session(
            env.client, fabrique, projet_id, "01", ReponseEscalade(choix="B")
        )
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lignes = await lignes_passes(fabrique, projet_id)
    assert [p.type for p in lignes] == ["DEVELOPPEMENT", "RECETTE", "CORRECTION", "RECETTE"]
    assert all("motifs_rejet" not in (p.compte_rendu or {}) for p in lignes)
    # RG-10 : chaque « non vérifié » est dans la PR, mot pour mot, une fois par passe.
    listes = branche_01(banc).listes_publiees
    assert [listes[p.id] for p in lignes if p.type != "RECETTE"] == [NON_VERIFIES, NON_VERIFIES]
    assert not set(NON_VERIFIES) & set(REFORMULATIONS)
    # D-P4-5 : le prompt et le rapport suivent le fichier du plan.
    assert all(FICHIER_DU_PLAN in (p.prompt or "") for p in lignes)
    assert {"rapports/01-socle.md", "rapports/01-socle.recette.md"} <= set(
        branche_01(banc).fichiers
    )
    # RG-02 : développement et recettes par des modèles distincts, de fournisseurs distincts.
    assert not {p.modele for p in lignes if p.type != "RECETTE"} & {
        p.modele for p in lignes if p.type == "RECETTE"
    }
    choix = {
        (c["type_passe"], c["adaptateur"])
        for c in await donnees(fabrique, projet_id, "modele.choisi")
    }
    assert {a for r, a in choix if r != "RECETTE"} == {"claude_code"}
    assert {a for r, a in choix if r == "RECETTE"} == {"vibe"}  # Anthropic, puis Mistral
    # Consommation de l'abonnement, sans coût en euros (I11).
    fins = await donnees(fabrique, projet_id, "passe.terminee")
    assert {(f["consommation"], f["unite"]) for f in fins} == {("0.7902", "usd_cli")}
    # D-P4-7 : le nombre de tests du journal est celui des contrôles.
    terminees = [
        t["evenement"]
        for t in await donnees(fabrique, projet_id, "session.transition")
        if t["evenement"]["type"] == "PasseTerminee"
    ]
    assert [(t["nb_tests_avant"], t["nb_tests_apres"]) for t in terminees] == [(10, 13), (10, 16)]


async def test_non_verifie_impossible_a_publier_rejete_avec_son_motif(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """RG-10 reste entière : un élément non publié fait rejeter la passe, avec son motif
    dans le journal, sur la passe et dans le prompt suivant (D-P4-2, D-P4-3)."""
    banc, projet_id, organisation = await monter(env, fabrique)
    banc.depot.publication_refusee = True

    async def deux_passes() -> bool:
        return len(await lignes_passes(fabrique, projet_id)) == 2

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        await attendre(deux_passes)
        banc.depot.publication_refusee = False
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    premiere, seconde = (await lignes_passes(fabrique, projet_id))[:2]
    motifs = (premiere.compte_rendu or {})["motifs_rejet"]
    assert len(motifs) == 1 and motifs[0].startswith("RG-10")
    assert all(element in motifs[0] for element in NON_VERIFIES)
    assert "a été rejetée par l'Orchestrateur" not in (premiere.prompt or "")
    assert "a été rejetée par l'Orchestrateur" in (seconde.prompt or "")
    assert motifs[0] in (seconde.prompt or "")
    assert (await donnees(fabrique, projet_id, "passe.terminee"))[0]["motifs_rejet"] == motifs
    rejet = next(
        t
        for t in await donnees(fabrique, projet_id, "session.transition")
        if t["transition"].endswith("echec-relance")
    )
    assert rejet["motifs_rejet"] == motifs


@pytest.mark.parametrize("complexite", [1, 2])
async def test_catalogue_jamais_evalue_ne_verrouille_pas_le_projet(
    env: WorkflowEnvironment, fabrique: Fabrique, complexite: int
) -> None:
    """D-P4-4 : l'escalade dit la vraie cause et « accepter un niveau inférieur » est
    réellement appliqué, jusqu'à la fusion, même pour une session de complexité 2."""
    banc, projet_id, organisation = await monter(env, fabrique, complexite=complexite)
    banc.depot.publication_refusee = complexite == 1  # deux rejets de suite

    async def bloquee() -> bool:
        return (await etats_sessions(fabrique, projet_id))["01"] == "BLOQUEE" and bool(
            await escalades_ouvertes(fabrique, projet_id, "01")
        )

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        await attendre(bloquee)
        escalade = (await escalades_ouvertes(fabrique, projet_id, "01"))[0]
        assert "jamais évalué" in str(escalade.contexte)
        if complexite == 1:
            assert "complexité relevée de 1 à 2 après 2 échecs consécutifs" in str(
                escalade.contexte
            )
            assert "Dernière passe rejetée" in str(escalade.contexte)
            assert "RG-10" in str(escalade.contexte)
        banc.depot.publication_refusee = False
        await repondre_a_la_session(
            env.client, fabrique, projet_id, "01", ReponseEscalade(choix="B")
        )
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    choix = await donnees(fabrique, projet_id, "modele.choisi")
    assert ("accepté par le porteur" in choix[-1]["justification"]) == (complexite == 2)


async def test_ci_de_main_en_cours_ne_cree_pas_de_reparation(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """D-P4-1 : ni verte ni rouge, la CI de `main` en cours ne déclenche pas RG-12."""
    banc, projet_id, organisation = await monter(env, fabrique)
    banc.depot.ci_main_en_cours = True
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def test_ci_jamais_finie_rejet_explique(env: WorkflowEnvironment, fabrique: Fabrique) -> None:
    """L'attente de la CI est bornée ; le rejet dit alors qu'elle n'a pas fini."""
    banc, projet_id, organisation = await monter(env, fabrique)
    banc.depot.lenteur_ci = 10_000

    async def rejetee() -> bool:
        return bool(await donnees(fabrique, projet_id, "passe.terminee"))

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        await attendre(rejetee)
        banc.depot.lenteur_ci = 0
        branche_01(banc).lectures_ci = 0
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    motifs = (await donnees(fabrique, projet_id, "passe.terminee"))[0]["motifs_rejet"]
    assert any("encore en cours" in m for m in motifs)


async def test_recette_bloquee_transmet_sa_question(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Une recette `bloquée` escalade le besoin de son agent, sans compter d'échec."""
    scenario = Scenario({("01", TypePasse.RECETTE, 1): Comportement.BLOQUE})
    banc, projet_id, organisation = await monter(env, fabrique, scenario)

    async def bloquee() -> bool:
        return bool(await escalades_ouvertes(fabrique, projet_id, "01"))

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        await attendre(bloquee)
        escalade = (await escalades_ouvertes(fabrique, projet_id, "01"))[0]
        assert not escalade.question.startswith("RG-06")
        await repondre_a_la_session(
            env.client, fabrique, projet_id, "01", ReponseEscalade(commentaire="Continue.")
        )
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    noms = [t["transition"] for t in await donnees(fabrique, projet_id, "session.transition")]
    assert "EN_RECETTE/PasseTerminee/agent-bloque" in noms
    assert not any("echec" in n for n in noms)
    assert "Continue." in ((await lignes_passes(fabrique, projet_id))[-1].prompt or "")


async def test_verdict_sans_rapport_pousse_est_relance(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Sans rapport, la fusion (RG-04) attendrait sans fin : la recette est refaite."""
    banc, projet_id, organisation = await monter(env, fabrique, sans_rapport=frozenset({("01", 1)}))
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lignes = await lignes_passes(fabrique, projet_id)
    assert [p.type for p in lignes] == ["DEVELOPPEMENT", "RECETTE", "RECETTE"]
    assert "sans rapport de recette" in (lignes[2].prompt or "")


async def test_recette_sans_essai_hors_checklist_refaite(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """R3 de la recette S-26 : la checklist seule ne suffit pas. Les risques du développeur
    sont transmis ; une recette au vert qui ne va pas au-delà est refaite, avec son motif."""
    banc, projet_id, organisation = await monter(env, fabrique, sans_essais=frozenset({("01", 1)}))
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lignes = await lignes_passes(fabrique, projet_id)
    assert [p.type for p in lignes] == ["DEVELOPPEMENT", "RECETTE", "RECETTE"]
    for ligne in lignes[1:]:
        assert f"`N1` : {RISQUE}" in (ligne.prompt or "")
        assert all(e in (ligne.prompt or "") for e in NON_VERIFIES)
    assert "recette incomplète" in str((lignes[1].compte_rendu or {})["motifs_rejet"])
    assert "recette incomplète" in (lignes[2].prompt or "")
    # L'essai est dit sans code de risque : signalé au journal, jamais rejeté.
    signales = [
        e.donnees["risques_non_eprouves"]
        for _, e in await evenements(fabrique, projet_id)
        if "risques_non_eprouves" in e.donnees
    ]
    assert signales and RISQUE in signales[-1]


async def test_code_pousse_apres_le_verdict_nouvelle_recette(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Un verdict périmé ne se répare pas en attendant : une recette est relancée."""
    banc, projet_id, organisation = await monter(env, fabrique)
    banc.depot.lenteur_ci = 2  # la fusion attend la CI : le temps d'un commit de plus

    async def validee() -> bool:
        return (await etats_sessions(fabrique, projet_id))["01"] == "A_FUSIONNER"

    async with banc.worker():
        await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        await attendre(validee)
        branche = branche_01(banc)
        banc.depot.lenteur_ci = 0
        banc.depot.pousser(branche.nom, "porteur", ("src/retouche.py",))

        async def fusionnee() -> bool:
            return (await etats_sessions(fabrique, projet_id))["01"] == "FUSIONNEE"

        await attendre(fusionnee)
    noms = [t["transition"] for t in await donnees(fabrique, projet_id, "session.transition")]
    assert "A_FUSIONNER/VerdictPerime/nouvelle-recette" in noms
    types = [p.type for p in await lignes_passes(fabrique, projet_id)]
    assert types == ["DEVELOPPEMENT", "RECETTE", "RECETTE"]


async def test_attente_de_fusion_signalee_une_fois_avec_sa_cause(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """PR validée mais à CI rouge : le porteur est prévenu une fois, puis la fusion se fait
    seule quand la CI repasse au vert."""
    banc, projet_id, organisation = await monter(env, fabrique)
    banc.depot.lenteur_ci = 2

    async def validee() -> bool:
        return (await etats_sessions(fabrique, projet_id))["01"] == "A_FUSIONNER"

    async def signalee() -> bool:
        return bool(await escalades_ouvertes(fabrique, projet_id, "01"))

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        await attendre(validee)
        branche_01(banc).ci_verte = False
        await attendre(signalee)

        async def reverifiee() -> bool:
            noms = [str(t["transition"]) for t in await transitions()]
            return bool(sum(n.endswith("/en-attente") for n in noms) >= vues + 6)

        async def transitions() -> list[dict[str, Any]]:
            return await donnees(fabrique, projet_id, "session.transition")

        vues = sum(t["transition"].endswith("/en-attente") for t in await transitions())
        await attendre(reverifiee)  # plus d'un délai d'alerte de plus : pas de seconde escalade
        ouvertes = await escalades_ouvertes(fabrique, projet_id, "01")
        assert len(ouvertes) == 1
        assert "la CI de la PR n'est pas verte (en échec : tests)" in str(ouvertes[0].contexte)
        assert "la fusion se fera seule" in str(ouvertes[0].bloque)
        branche_01(banc).ci_verte = True
        await env.client.get_workflow_handle(id_session(projet_id, "01")).signal("ci_changee")
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert not await escalades_ouvertes(fabrique, projet_id, "01")


async def test_cout_de_l_abonnement_reste_a_zero_euro(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    banc, projet_id, organisation = await monter(env, fabrique)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert {p.cout_eur for p in await lignes_passes(fabrique, projet_id)} == {Decimal(0)}
