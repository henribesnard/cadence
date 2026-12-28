"""Un modèle ajouté n'arrête pas un projet qui marche (session 32, correction n° 1) : il n'est
candidat que si la passerelle le sert (D1) et ne prend ni la planification ni la vérification
finale tant qu'un modèle éprouvé est disponible (D2). Catalogue et base réels, passerelle en
mémoire."""

import asyncio
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.testing import WorkflowEnvironment

from aides.cloture import attendre_question, demarrer_cloture, repondre
from aides.passerelle import SEL_ESSAI, FaussePasserelle
from aides.pilotage import (
    Banc,
    SessionJouet,
    creer_projet,
    creer_projet_a_planifier,
    escalades_ouvertes,
    plan_propose_et_validation_ouverte,
)
from cadence.domaine.budgets import GrilleTarifaire, TarifModele
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, Agent, Passe, Projet, Session
from cadence.pilotage.activites_budget import ActivitesBudget
from cadence.pilotage.activites_passerelle import ActivitesPasserelle, ClePasseRefusee
from cadence.pilotage.activites_selection import ActivitesSelection
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.types import (
    ChoixModele,
    ContexteChoix,
    DemandeClePasse,
    DemandeSelection,
    ReponseEscalade,
)
from integration.pilotage.test_acces_arrete import hors_session
from integration.pilotage.test_cloture import _projet_termine

Fabrique = async_sessionmaker[AsyncSession]
D = Decimal
MAINTENANT = datetime(2026, 12, 27, 12, tzinfo=UTC)
GRILLE = GrilleTarifaire(
    MAINTENANT.date(),
    D("1"),
    {
        "ancien": TarifModele("mistral", D("2"), D("6"), D("2")),
        "neuf": TarifModele("mistral", D("0.1"), D("0.3"), D("0.10")),
    },
)
ANCIEN, NEUF = "studio/ancien", "studio/neuf"
FINALE, PLAN = TypePasse.RECETTE_FINALE, TypePasse.PLANIFICATION


async def servir(
    fabrique: Fabrique, projet: uuid.UUID, organisation: uuid.UUID, *modeles: str
) -> None:
    """Un accès par clé d'API ; `neuf` vient d'y être ajouté par le porteur. Tous au niveau 1."""
    async with fabrique() as bd, bd.begin():
        bd.add(
            Acces(
                id=uuid7(),
                organisation_id=organisation,
                projet_id=projet,
                nom="studio",
                fournisseur="mistral",
                type_acces="cle_api",
                modeles=list(modeles),
            )
        )
        for modele in modeles:
            bd.add(
                Agent(
                    organisation_id=organisation,
                    adaptateur="moteur_neutre",
                    fournisseur="mistral",
                    modele=modele,
                    type_acces="cle_api",
                    appel_outils=True,
                    ajoute_le=MAINTENANT if modele == "neuf" else None,
                )
            )


def selection(fabrique: Fabrique, passerelle: FaussePasserelle | None) -> ActivitesSelection:
    return ActivitesSelection(
        fabrique, GRILLE, ActivitesBudget(fabrique, GRILLE), passerelle is not None, passerelle
    )


async def jouet(
    fabrique: Fabrique, *modeles: str, servis: set[str] | None = None, complexite: int = 1
) -> tuple[DemandeSelection, ActivitesSelection, FaussePasserelle]:
    projet, organisation = await creer_projet(fabrique, [SessionJouet("01", "Socle")])
    await servir(fabrique, projet, organisation, *modeles)
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Session).where(Session.projet_id == projet).values(complexite=complexite)
        )
    passerelle = FaussePasserelle(GRILLE)
    if servis is not None:
        passerelle.servis = servis
    demande = DemandeSelection(
        projet, organisation, "01", TypePasse.DEVELOPPEMENT, MAINTENANT, adaptateur_projet="reel"
    )
    return demande, selection(fabrique, passerelle), passerelle


def motifs(choix: ChoixModele) -> dict[str, str]:
    return {e.modele: e.motif for e in choix.ecartes}


# --- D1 : ce que la passerelle sert vraiment -------------------------------------------------


async def test_modele_ajoute_choisi_seulement_quand_la_passerelle_le_sert(
    fabrique: Fabrique,
) -> None:
    demande, activites, passerelle = await jouet(fabrique, "ancien", "neuf", servis={ANCIEN})
    choix = await activites.choisir_modele(demande)
    assert choix.modele == "ancien"  # le nouveau, vingt fois moins cher, attend
    assert motifs(choix) == {"neuf": "HORS_PASSERELLE"}
    assert "en attente de la passerelle" in choix.justification
    passerelle.servis = {ANCIEN, NEUF}
    assert (await activites.choisir_modele(demande)).modele == "neuf"


async def test_aucun_modele_servi_la_question_dit_la_passerelle_et_le_remede(
    fabrique: Fabrique,
) -> None:
    demande, activites, _ = await jouet(fabrique, "neuf", servis=set())
    session = await activites.choisir_modele(demande)
    assert session.modele is None and session.escalade is not None
    assert "en attente de la passerelle" in session.escalade.contexte
    assert session.escalade.options[0].startswith("Mettre à jour la passerelle")
    assert session.escalade.recommandation == session.escalade.options[0]
    assert session.remedes == ()
    for type_passe in (PLAN, FINALE):
        choix = await activites.choisir_modele(
            replace(demande, type_passe=type_passe, session_numero="")
        )
        assert choix.modele is None
        (remede,) = choix.remedes
        assert "mettre à jour la passerelle" in remede
        assert "ajouter un autre modèle à un accès" in remede  # R1
        assert choix.escalade is not None and "session" not in choix.escalade.question


async def test_passerelle_injoignable_ne_retire_aucun_modele_en_service(
    fabrique: Fabrique,
) -> None:
    demande, activites, passerelle = await jouet(fabrique, "ancien", "neuf", servis={ANCIEN})
    passerelle.injoignable = True
    # Jamais jointe depuis le démarrage du worker : on ne sait rien, on n'écarte rien.
    choix = await activites.choisir_modele(demande)
    assert "HORS_PASSERELLE" not in motifs(choix).values()
    passerelle.injoignable = False
    assert (await activites.choisir_modele(demande)).modele == "ancien"
    # Injoignable un instant : sa dernière réponse vaut encore.
    passerelle.injoignable = True
    choix = await activites.choisir_modele(demande)
    assert (choix.modele, motifs(choix)) == ("ancien", {"neuf": "HORS_PASSERELLE"})


async def test_cle_de_passe_refusee_avant_tout_appel_si_le_modele_n_est_pas_servi(
    fabrique: Fabrique,
) -> None:
    """Choisi pendant que la passerelle se taisait : la passe échoue avec la vraie raison."""
    demande, _, passerelle = await jouet(fabrique, "neuf", servis={ANCIEN})
    activites = ActivitesPasserelle(fabrique, GRILLE, passerelle, SEL_ESSAI)
    cle = DemandeClePasse(
        evenement_id=uuid7(),
        projet_id=demande.projet_id,
        organisation_id=demande.organisation_id,
        session_numero="01",
        passe_id=uuid7(),
        modele="neuf",
        budget_eur=None,
        duree_max=timedelta(hours=1),
        instant=MAINTENANT,
    )
    with pytest.raises(ClePasseRefusee, match="ne sert pas encore « neuf »"):
        await activites.ouvrir_cle_passe(cle)
    assert passerelle.cles == {}
    async with fabrique() as bd, bd.begin():
        bd.add(
            Passe(
                id=cle.passe_id,
                organisation_id=cle.organisation_id,
                projet_id=cle.projet_id,
                session_id=await bd.scalar(
                    select(Session.id).where(Session.projet_id == cle.projet_id)
                ),
                numero=1,
                type="DEVELOPPEMENT",
                modele="neuf",
            )
        )
    passerelle.servis = {NEUF}
    assert await activites.ouvrir_cle_passe(cle) is not None


# --- D2 : un modèle à l'essai ne prend que des sessions simples -----------------------------


@pytest.mark.parametrize("type_passe", [PLAN, FINALE])
async def test_planification_et_verification_finale_gardees_par_un_modele_eprouve(
    fabrique: Fabrique, type_passe: TypePasse
) -> None:
    demande, activites, _ = await jouet(fabrique, "ancien", "neuf")
    choix = await activites.choisir_modele(replace(demande, type_passe=type_passe))
    assert (choix.modele, motifs(choix)) == ("ancien", {"neuf": "A_L_ESSAI"})
    # Une session simple lui revient : c'est ainsi qu'il fait ses preuves.
    assert (await activites.choisir_modele(demande)).modele == "neuf"


@pytest.mark.parametrize("type_passe", [PLAN, FINALE])
async def test_seul_modele_a_l_essai_le_porteur_decide(
    fabrique: Fabrique, type_passe: TypePasse
) -> None:
    demande, activites, _ = await jouet(fabrique, "neuf")
    demande = replace(demande, type_passe=type_passe, session_numero="")
    choix = await activites.choisir_modele(demande)
    assert choix.modele is None
    assert choix.remedes[-1] == "Confier ce travail à un modèle pas encore éprouvé : neuf"
    accepte = replace(demande, contexte=ContexteChoix(essai_accepte=True))
    assert (await activites.choisir_modele(accepte)).modele == "neuf"


@pytest.mark.parametrize("champ", ["taux_validation", "niveau_par_role"])
async def test_modele_eprouve_apres_une_session_validee_ou_une_evaluation(
    fabrique: Fabrique, champ: str
) -> None:
    demande, activites, _ = await jouet(fabrique, "ancien", "neuf")
    reference = {"code": "R1", "role": "DEVELOPPEMENT", "complexite": 1, "reussie": True}
    valeur = {"taux_validation": D("1"), "niveau_par_role": {"evaluation": [reference]}}[champ]
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Agent)
            .where(Agent.organisation_id == demande.organisation_id, Agent.modele == "neuf")
            .values({champ: valeur})
        )
    choix = await activites.choisir_modele(replace(demande, type_passe=PLAN))
    assert choix.modele == "neuf"


async def test_modele_deja_au_travail_au_niveau_1_garde_tous_ses_roles(
    fabrique: Fabrique,
) -> None:
    """Le cas du poste : un modèle d'avant la mise à jour, au niveau 1, jamais évalué."""
    demande, activites, _ = await jouet(fabrique, "ancien")
    for type_passe in (PLAN, FINALE, TypePasse.RECETTE):
        choix = await activites.choisir_modele(replace(demande, type_passe=type_passe))
        assert choix.modele == "ancien"


async def test_accord_de_projet_anterieur_ne_couvre_pas_un_modele_ajoute_ensuite(
    fabrique: Fabrique,
) -> None:
    demande, activites, _ = await jouet(fabrique, "ancien", "neuf", complexite=3)

    async def accepter(quand: datetime) -> None:
        async with fabrique() as bd, bd.begin():
            await bd.execute(
                update(Projet)
                .where(Projet.id == demande.projet_id)
                .values(niveau_inferieur_accepte_le=quand)
            )

    await accepter(MAINTENANT - timedelta(days=1))
    choix = await activites.choisir_modele(demande)
    assert (choix.modele, motifs(choix)) == ("ancien", {"neuf": "NIVEAU"})
    # Accord redonné après l'ajout : un modèle éprouvé passe toujours avant.
    await accepter(MAINTENANT + timedelta(days=1))
    choix = await activites.choisir_modele(demande)
    assert (choix.modele, motifs(choix)) == ("ancien", {"neuf": "A_L_ESSAI"})
    # Seul restant : l'accord d'avant l'ajout ne suffit pas, la question le nomme.
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Agent).where(Agent.modele == "ancien").values(exclu=True))
    assert (await activites.choisir_modele(demande)).modele == "neuf"
    await accepter(MAINTENANT - timedelta(days=1))
    choix = await activites.choisir_modele(demande)
    assert choix.modele is None and choix.escalade is not None
    assert any("pour tout le projet" in o for o in choix.escalade.options)


# --- Jusqu'à la réponse du porteur, avec les vrais workflows ----------------------------------


def banc_reel(env: WorkflowEnvironment, fabrique: Fabrique, passerelle: FaussePasserelle) -> Banc:
    """Le vrai choix sur le catalogue réel ; la passe retenue est jouée par l'agent simulé."""
    banc = Banc(
        env.client,
        fabrique,
        grille=GRILLE,
        passerelle=ActivitesPasserelle(fabrique, GRILLE, passerelle, SEL_ESSAI),
    )
    reelle = selection(fabrique, passerelle)

    @activity.defn(name="choisir_modele")
    async def choisir(demande: DemandeSelection) -> ChoixModele:
        choix = await reelle.choisir_modele(replace(demande, adaptateur_projet="reel"))
        return replace(choix, adaptateur="simule") if choix.modele else choix

    banc.remplacements = (choisir,)
    return banc


async def question(fabrique: Fabrique, projet: uuid.UUID, sauf: Any = None) -> Any:
    async with asyncio.timeout(60):
        while True:
            for e in await escalades_ouvertes(fabrique, projet):
                if e.id != sauf and "Aucun modèle disponible" in e.question:
                    return e
            await asyncio.sleep(0.05)


def lettre(options: list[Any], debut: str) -> str:
    return "ABCD"[next(i for i, o in enumerate(options) if str(o).startswith(debut))]


async def modeles_des_passes(fabrique: Fabrique, projet: uuid.UUID) -> set[str | None]:
    return {p.modele for p in await hors_session(fabrique, projet)}


async def test_planification_sans_modele_servi_puis_confiee_par_le_porteur(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """D1, D2, R1 : la question dit la passerelle ; le remède fait, relancer suffit ; le seul
    modèle étant à l'essai, le porteur le confie, et le plan est proposé."""
    passerelle = FaussePasserelle(GRILLE, servis=set())
    banc = banc_reel(env, fabrique, passerelle)
    projet, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    await servir(fabrique, projet, organisation, "neuf")

    async def repondre_par(e: Any, debut: str) -> None:
        reponse = ReponseEscalade(choix=lettre(e.options, debut), auteur="porteur")
        await repondre_escalade(banc.client, projet, e.id, reponse)

    async with banc.worker():
        handle = await banc.planifier(projet, organisation)
        premiere = await question(fabrique, projet)
        assert "la planification" in premiere.question
        assert "passerelle" in premiere.contexte
        remede = "Une fois fait, relancer"
        assert premiere.recommandation.startswith(remede)
        assert "ajouter un autre modèle à un accès" in premiere.recommandation
        assert str(premiere.options[1]).startswith("Abandonner")
        passerelle.servis = {NEUF}
        await repondre_par(premiere, remede)
        seconde = await question(fabrique, projet, sauf=premiere.id)
        assert await modeles_des_passes(fabrique, projet) == set()  # aucune passe perdue
        await repondre_par(seconde, "Confier ce travail")
        async with asyncio.timeout(60):
            while not await plan_propose_et_validation_ouverte(fabrique, projet):
                await asyncio.sleep(0.05)
        await banc.annuler(handle)
    assert await modeles_des_passes(fabrique, projet) == {"neuf"}


async def test_verification_finale_confiee_par_le_porteur_au_seul_modele_a_l_essai(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    passerelle = FaussePasserelle(GRILLE)
    banc = banc_reel(env, fabrique, passerelle)
    projet, organisation = await _projet_termine(fabrique)
    await servir(fabrique, projet, organisation, "neuf")
    async with banc.worker():
        await demarrer_cloture(banc, projet, organisation)
        cloture = await attendre_question(fabrique, projet, "RECETTE_FINALE")
        assert await modeles_des_passes(fabrique, projet) == set()
        (ouverte,) = await escalades_ouvertes(fabrique, projet)
        assert ouverte.contexte is not None and "pas encore éprouvé" in ouverte.contexte
        assert len(ouverte.options) == 4
        await repondre(banc, cloture, lettre(ouverte.options, "Confier ce travail"))
        await attendre_question(fabrique, projet, "TAG_A_CHOISIR", sauf=cloture.escalade_id)
    assert await modeles_des_passes(fabrique, projet) == {"neuf"}
