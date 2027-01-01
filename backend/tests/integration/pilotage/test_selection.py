"""Sélection automatique du modèle dans les workflows et en base (session 21).

- Essai négatif de la recette : un seul modèle disponible et une recette à lancer →
  session `BLOQUEE`, escalade qui explique pourquoi ; jamais de recette par le même modèle.
  Après l'ajout d'un second modèle et la réponse du porteur, la recette reprend avec lui.
- L'activité `choisir_modele` lit le catalogue (table `agent`), le modèle imposé, les
  enveloppes du budget et les quotas épuisés ; un modèle hors de tout accès n'est jamais
  pris (réserve R2 de la recette S-20).
- La justification est journalisée et lisible par l'API ; les niveaux sont mis à jour par
  les résultats réels après le verdict.
"""

import asyncio
import uuid
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import (
    Banc,
    SessionJouet,
    creer_projet,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    passes,
    repondre_a_la_session,
)
from cadence.adaptateurs.interface import OrdreDePasse, PoigneePasse
from cadence.adaptateurs.simule import AdaptateurSimule
from cadence.api.routes.sessions import choix_lu
from cadence.catalogue.veille import ModeleSuivi, etat_en_json
from cadence.domaine.budgets import GrilleTarifaire, TarifModele
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, Agent, Evenement, ListeModeles, Passe, Session
from cadence.persistance.repositories import AgentRepository
from cadence.pilotage.activites import ActivitesPersistance
from cadence.pilotage.activites_budget import ActivitesBudget
from cadence.pilotage.activites_selection import ActivitesSelection
from cadence.pilotage.types import (
    ChoixModele,
    CloturePasse,
    ContexteChoix,
    DemandeSelection,
    LectureBudget,
    Prevision,
    ReponseEscalade,
)

DELAI_MAX = 60.0
UNE_SESSION = [SessionJouet("01", "Socle", fichiers=("src/**",))]
NIVEAU_3 = {"developpement": 3, "recette": 3, "planification": 3}


async def attendre(condition: object, delai: float = DELAI_MAX) -> None:
    async with asyncio.timeout(delai):
        while not await condition():  # type: ignore[operator]
            await asyncio.sleep(0.02)


async def ajouter_agent(
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    modele: str,
    fournisseur: str,
    adaptateur: str = "simule",
    **champs: object,
) -> None:
    async with fabrique() as bd, bd.begin():
        await AgentRepository(bd, organisation).ajouter(
            Agent(
                adaptateur=adaptateur,
                fournisseur=fournisseur,
                modele=modele,
                type_acces="cle_api",
                appel_outils=True,
                niveau_par_role=dict(NIVEAU_3),
                **champs,
            )
        )


async def declarer_acces(
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet_id: uuid.UUID,
    modele: str,
    fournisseur: str,
) -> None:
    async with fabrique() as bd, bd.begin():
        bd.add(
            Acces(
                id=uuid7(),
                organisation_id=organisation,
                projet_id=projet_id,
                nom=f"cle-{modele}",
                fournisseur=fournisseur,
                type_acces="cle_api",
                modeles=[modele],
            )
        )


async def test_un_seul_modele_pour_la_recette_escalade_puis_reprise(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    # Catalogue de l'organisation : un seul modèle réel (moteur neutre, rattaché à un accès),
    # exécuté ici par l'agent simulé. La ligne `simule` du jeu de démonstration n'est jamais
    # candidate (R1 de la recette #34) : sans elle, rien ne recette non plus.
    await ajouter_agent(fabrique, organisation, "modele-unique", "fournisseur-a", "moteur_neutre")
    await declarer_acces(fabrique, organisation, projet_id, "modele-unique", "fournisseur-a")
    await ajouter_agent(fabrique, organisation, "simule-demo", "simule", "simule")
    banc = Banc(env.client, fabrique)
    banc.adaptateurs = {"moteur_neutre": banc.adaptateur}

    async def bloquee() -> bool:
        return bool(await escalades_ouvertes(fabrique, projet_id, "01"))

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, adaptateur="catalogue")
        await attendre(bloquee)
        assert (await etats_sessions(fabrique, projet_id))["01"] == "BLOQUEE"
        escalade = (await escalades_ouvertes(fabrique, projet_id, "01"))[0]
        assert escalade.categorie == "TECHNIQUE"
        assert escalade.question.startswith("Aucun modèle disponible pour la passe de recette")
        assert escalade.contexte is not None and "RG-02" in escalade.contexte
        assert any("Ajouter une clé" in str(o) for o in escalade.options)
        # Aucune recette n'a été lancée par le modèle qui a développé.
        assert [(p.type, p.modele) for _, p in await passes(fabrique, projet_id)] == [
            ("DEVELOPPEMENT", "modele-unique")
        ]
        # Le porteur ajoute un second modèle, d'un autre fournisseur, et répond.
        await ajouter_agent(
            fabrique, organisation, "modele-recette", "fournisseur-b", "moteur_neutre"
        )
        await declarer_acces(fabrique, organisation, projet_id, "modele-recette", "fournisseur-b")
        await repondre_a_la_session(
            env.client,
            fabrique,
            projet_id,
            "01",
            ReponseEscalade(commentaire="Second modèle ajouté au catalogue."),
        )
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert [(p.type, p.modele) for p in lignes] == [
        ("DEVELOPPEMENT", "modele-unique"),
        ("RECETTE", "modele-recette"),
    ]
    journal = [e for _, e in await evenements(fabrique, projet_id)]
    choix = [e for e in journal if e.type in ("modele.choisi", "modele.aucun_candidat")]
    assert all("simule-demo" not in e.donnees.get("candidats", []) for e in choix)
    assert [(e.type, e.donnees["modele"]) for e in choix] == [
        ("modele.choisi", "modele-unique"),
        ("modele.aucun_candidat", None),
        ("modele.choisi", "modele-recette"),
    ]
    dernier = choix_lu(choix[-1])
    assert dernier is not None
    assert dernier.justification.startswith("Modèle retenu : modele-recette")
    assert "Distinct des modèles qui ont développé la session : modele-unique" in (
        dernier.justification
    )
    assert any(e.modele == "modele-unique" and e.motif == "A_DEVELOPPE" for e in dernier.ecartes)
    # Mise à jour continue : la première recette a validé le travail de modele-unique.
    async with fabrique() as bd:
        agents = {
            a.modele: a
            for a in await bd.scalars(select(Agent).where(Agent.organisation_id == organisation))
        }
    assert agents["modele-unique"].taux_validation == Decimal("1.0000")
    assert agents["modele-recette"].taux_validation is None


GRILLE = GrilleTarifaire(
    date(2026, 12, 14),
    Decimal("1.00"),
    {
        "modele-a": TarifModele("mistral", cout_defaut_passe_eur=Decimal("0.50")),
        "modele-b": TarifModele("openrouter", cout_defaut_passe_eur=Decimal("2.00")),
    },
)


async def preparer(
    fabrique: async_sessionmaker[AsyncSession], plafond_a: Decimal | None
) -> tuple[uuid.UUID, uuid.UUID, ActivitesSelection]:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    for modele, fournisseur in (("modele-a", "mistral"), ("modele-b", "openrouter")):
        await ajouter_agent(fabrique, organisation, modele, fournisseur, "moteur_neutre")
    await ajouter_agent(fabrique, organisation, "modele-orphelin", "mistral", "moteur_neutre")
    async with fabrique() as bd, bd.begin():
        for nom, fournisseur, modele, plafond in (
            ("cle-a", "mistral", "modele-a", plafond_a),
            ("cle-b", "openrouter", "modele-b", None),
        ):
            bd.add(
                Acces(
                    id=uuid7(),
                    organisation_id=organisation,
                    projet_id=projet_id,
                    nom=nom,
                    fournisseur=fournisseur,
                    type_acces="cle_api",
                    modeles=[modele],
                    plafond_mensuel_eur=plafond,
                )
            )
    budget = ActivitesBudget(fabrique, GRILLE)
    return projet_id, organisation, ActivitesSelection(fabrique, GRILLE, budget)


def demande(projet_id: uuid.UUID, organisation: uuid.UUID) -> DemandeSelection:
    return DemandeSelection(
        projet_id=projet_id,
        organisation_id=organisation,
        session_numero="01",
        type_passe=TypePasse.DEVELOPPEMENT,
        instant=datetime(2026, 12, 14, 12, tzinfo=UTC),
        adaptateur_projet="catalogue",
    )


async def test_activite_choisir_modele_catalogue_et_budget(
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    projet_id, organisation, activites = await preparer(fabrique, plafond_a=None)
    choix = await activites.choisir_modele(demande(projet_id, organisation))
    assert (choix.modele, choix.adaptateur, choix.acces) == ("modele-a", "moteur_neutre", "cle-a")
    assert not choix.en_attente_budget
    # R2 (S-20) : un modèle du catalogue rattaché à aucun accès n'est jamais pris.
    assert any(e.modele == "modele-orphelin" and e.motif == "SANS_ACCES" for e in choix.ecartes)

    # Quota épuisé signalé par une CLI sur l'accès de modele-a : bascule sur modele-b.
    async with fabrique() as bd, bd.begin():
        bd.add(
            Evenement(
                id=uuid7(),
                organisation_id=organisation,
                projet_id=projet_id,
                type="acces.quota_epuise",
                acteur="vibe",
                donnees={"acces": "cle-a", "horodatage": "2026-12-14T11:30:00+00:00"},
            )
        )
    bascule = await activites.choisir_modele(demande(projet_id, organisation))
    assert bascule.modele == "modele-b"
    assert any(e.motif == "QUOTA_EPUISE" for e in bascule.ecartes)


async def declarer_noms(
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    fournisseur: str,
    type_acces: str,
    *entrees: ModeleSuivi,
) -> None:
    async with fabrique() as bd, bd.begin():
        bd.add(
            ListeModeles(
                id=uuid7(),
                organisation_id=organisation,
                fournisseur=fournisseur,
                type_acces=type_acces,
                etat="LUE",
                verifiee_le=datetime(2026, 12, 14, 12, tzinfo=UTC),
                modeles=etat_en_json({m.modele: m for m in entrees}),
            )
        )


async def test_recette_ecartee_pour_un_autre_nom_du_meme_modele(
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """L6-1 : l'accès existe déjà ; l'abonnement déclare « court », la clé déclare la version
    datée. Trois noms, un seul modèle, donc un seul travailleur."""
    projet_id, organisation, activites = await preparer(fabrique, plafond_a=None)
    recette = replace(
        demande(projet_id, organisation),
        type_passe=TypePasse.RECETTE,
        contexte=ContexteChoix(developpeurs=("court",)),
    )
    avant = await activites.choisir_modele(recette)
    assert avant.modele == "modele-a"  # rien n'est déclaré : Cadence ne devine pas

    suivi = ModeleSuivi
    await declarer_noms(
        fabrique, organisation, "mistral", "abonnement", suivi("modele-5", alias=("court",))
    )
    await declarer_noms(
        fabrique, organisation, "mistral", "cle_api", suivi("modele-a", alias=("modele-5",))
    )
    # Le même nom chez un autre fournisseur ne relie rien.
    await declarer_noms(
        fabrique, organisation, "autre", "cle_api", suivi("modele-b", alias=("court",))
    )
    choix = await activites.choisir_modele(recette)
    assert choix.modele == "modele-b"
    assert next(e.detail for e in choix.ecartes if e.modele == "modele-a").startswith(
        "même modèle que « court »"
    )
    # Le développement n'est pas concerné, et retient les autres noms de son modèle.
    dev = await activites.choisir_modele(demande(projet_id, organisation))
    assert (dev.modele, dev.autres_noms) == ("modele-a", ("court", "modele-5"))


async def test_deux_noms_d_un_modele_ne_se_relisent_pas_dans_une_session(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """L6-1, de bout en bout : la recette attend le porteur au lieu d'être confiée au même modèle,
    même quand le fournisseur déplace le nom entre le développement et la recette."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    for nom in ("grand-1", "grand-latest"):
        await ajouter_agent(fabrique, organisation, nom, "mistral", "moteur_neutre")
        await declarer_acces(fabrique, organisation, projet_id, nom, "mistral")
    await declarer_noms(
        fabrique,
        organisation,
        "mistral",
        "cle_api",
        ModeleSuivi("grand-1", alias=("grand-latest",)),
    )
    banc = Banc(env.client, fabrique)

    class NomDeplace(AdaptateurSimule):
        async def demarrer(self, ordre: OrdreDePasse) -> PoigneePasse:
            async with fabrique() as bd, bd.begin():
                await bd.execute(update(ListeModeles).values(modeles={}))
            return await super().demarrer(ordre)

    banc.adaptateur = NomDeplace(banc.depot, banc.scenario)
    banc.adaptateurs = {"moteur_neutre": banc.adaptateur}

    async def bloquee() -> bool:
        return bool(await escalades_ouvertes(fabrique, projet_id, "01"))

    async with banc.worker():
        await banc.demarrer(projet_id, organisation, adaptateur="catalogue")
        await attendre(bloquee)
        escalade = (await escalades_ouvertes(fabrique, projet_id, "01"))[0]
        assert escalade.contexte is not None and "RG-02" in escalade.contexte
        assert [p.type for _, p in await passes(fabrique, projet_id)] == ["DEVELOPPEMENT"]


async def test_activite_ecarte_un_modele_retire_ou_sans_tarif_a_la_passerelle(
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """Session 32 : `agent.retire_le`, et la grille quand la passerelle sert les clés d'API."""
    projet_id, organisation, activites = await preparer(fabrique, plafond_a=None)
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Agent)
            .where(Agent.organisation_id == organisation, Agent.modele == "modele-a")
            .values(retire_le=datetime(2026, 12, 13, tzinfo=UTC))
        )
    choix = await activites.choisir_modele(demande(projet_id, organisation))
    assert choix.modele == "modele-b"
    assert any(e.modele == "modele-a" and e.motif == "RETIRE" for e in choix.ecartes)
    # La grille d'essai n'a pas le prix des jetons : la passerelle refuserait le modèle.
    par_passerelle = ActivitesSelection(fabrique, GRILLE, activites.budget, passerelle=True)
    aucun = await par_passerelle.choisir_modele(demande(projet_id, organisation))
    assert aucun.modele is None
    assert any(e.modele == "modele-b" and e.motif == "SANS_TARIF" for e in aucun.ecartes)


async def test_activite_choisir_modele_impose_et_budget_epuise(
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    projet_id, organisation, activites = await preparer(fabrique, plafond_a=Decimal("0"))
    # Plafond nul sur cle-a : seul modele-b reste candidat.
    assert (await activites.choisir_modele(demande(projet_id, organisation))).modele == "modele-b"

    # Le porteur impose modele-a : son accès est épuisé, la passe attend le budget (RG-07)
    # au lieu de bloquer la session (escalade Budget du projet, session 08).
    async with fabrique() as bd, bd.begin():
        agent_a = await bd.scalar(
            select(Agent).where(Agent.organisation_id == organisation, Agent.modele == "modele-a")
        )
        session = await bd.scalar(
            select(Session).where(Session.projet_id == projet_id, Session.numero == "01")
        )
        assert agent_a is not None and session is not None
        session.modele_impose = agent_a.id
    impose = await activites.choisir_modele(demande(projet_id, organisation))
    assert impose.modele == "modele-a"
    assert impose.en_attente_budget
    assert "Imposé par le porteur" in impose.justification


# --- D1 de la recette n° 1 : même modèle servi par deux accès ----------------------------


async def preparer_deux_acces(
    fabrique: async_sessionmaker[AsyncSession], nom_studio: str, nom_vibe: str
) -> tuple[uuid.UUID, uuid.UUID, ActivitesSelection]:
    """`devstral` servi par une clé d'API (moteur neutre) et par un abonnement (Vibe)."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    async with fabrique() as bd, bd.begin():
        for adaptateur, type_acces in (("vibe", "abonnement"), ("moteur_neutre", "cle_api")):
            bd.add(
                Agent(
                    organisation_id=organisation,
                    adaptateur=adaptateur,
                    fournisseur="mistral",
                    modele="devstral",
                    type_acces=type_acces,
                    appel_outils=True,
                    niveau_par_role=dict(NIVEAU_3),
                )
            )
        for nom, type_acces in ((nom_studio, "cle_api"), (nom_vibe, "abonnement")):
            bd.add(
                Acces(
                    id=uuid7(),
                    organisation_id=organisation,
                    projet_id=projet_id,
                    nom=nom,
                    fournisseur="mistral",
                    type_acces=type_acces,
                    modeles=["devstral"],
                )
            )
        bd.add(
            Evenement(
                id=uuid7(),
                organisation_id=organisation,
                projet_id=projet_id,
                type="acces.quota_epuise",
                acteur="vibe",
                donnees={"acces": nom_vibe, "horodatage": "2026-12-14T11:30:00+00:00"},
            )
        )
    budget = ActivitesBudget(fabrique, GRILLE)
    return projet_id, organisation, ActivitesSelection(fabrique, GRILLE, budget)


@pytest.mark.parametrize(("studio", "vibe"), [("a-studio", "b-vibe"), ("b-studio", "a-vibe")])
async def test_meme_modele_deux_acces_quota_epuise_bascule_sur_la_cle(
    fabrique: async_sessionmaker[AsyncSession], studio: str, vibe: str
) -> None:
    """Quota de l'abonnement épuisé : la passe part par le moteur neutre sur la clé d'API,
    quel que soit l'ordre des accès en base ; l'estimation du projet suit le même couple."""
    projet_id, organisation, activites = await preparer_deux_acces(fabrique, studio, vibe)
    choix = await activites.choisir_modele(demande(projet_id, organisation))
    assert (choix.modele, choix.adaptateur, choix.acces) == ("devstral", "moteur_neutre", studio)
    assert not choix.en_attente_budget
    assert any(e.motif == "QUOTA_EPUISE" for e in choix.ecartes)

    etat = await activites.budget.etat_budget(
        LectureBudget(
            projet_id,
            organisation,
            datetime(2026, 12, 14, 12, tzinfo=UTC),
            "Europe/Paris",
            (Prevision("01", TypePasse.DEVELOPPEMENT),),
            adaptateur_projet="catalogue",
        )
    )
    assert etat.modeles_prevus == {"01": "devstral"}
    assert etat.acces_des_sessions == {"01": studio}


@pytest.mark.parametrize(("studio", "vibe"), [("a-studio", "b-vibe"), ("b-studio", "a-vibe")])
async def test_cout_et_quota_imputes_a_l_acces_de_l_adaptateur(
    fabrique: async_sessionmaker[AsyncSession], studio: str, vibe: str
) -> None:
    """Le coût et le quota épuisé d'une passe vont à l'accès du couple (modèle, type d'accès
    de son adaptateur), jamais au premier accès qui contient le nom du modèle."""
    projet_id, organisation, _ = await preparer_deux_acces(fabrique, studio, vibe)
    passe = Passe(compte_rendu={"agent": "devstral"})
    async with fabrique() as bd:
        for adaptateur, attendu in (("vibe", vibe), ("moteur_neutre", studio)):
            cloture = CloturePasse(
                passe_id=uuid7(),
                projet_id=projet_id,
                organisation_id=organisation,
                session_numero="01",
                evenement_id=uuid7(),
                etat="TERMINEE",
                fin=datetime(2026, 12, 14, 12, tzinfo=UTC),
                adaptateur=adaptateur,
            )
            acces = await ActivitesPersistance._acces_de_l_agent(bd, cloture, passe)
            assert acces is not None and acces.nom == attendu


# --- R-1 de la recette n° 1 : pas de lancement quand le budget manque au dernier moment ---


async def test_pas_de_lancement_si_le_budget_manque_au_lancement(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Le budget manque entre la lecture du projet et le lancement (fenêtre étroite) : le
    premier choix ne trouve qu'un modèle « sans budget » (`en_attente_budget`). Rien n'est
    lancé, le créneau est rendu ; au tour suivant le vrai choix reprend et la session va au
    bout."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique)
    reelle = ActivitesSelection(fabrique, banc.grille, ActivitesBudget(fabrique, banc.grille))
    appels: list[DemandeSelection] = []

    @activity.defn(name="choisir_modele")
    async def choisir_modele(demande: DemandeSelection) -> ChoixModele:
        appels.append(demande)
        if len(appels) == 1:
            return ChoixModele("simule-dev-a", "simule", en_attente_budget=True)
        return await reelle.choisir_modele(demande)

    banc.remplacements = (choisir_modele,)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    journal = [e for _, e in await evenements(fabrique, projet_id)]
    differes = [e for e in journal if e.type == "modele.lancement_differe"]
    assert len(differes) == 1 and differes[0].donnees["en_attente_budget"]
    # Le créneau différé n'a produit aucune transition : le premier lancement vient après.
    types = [e.type for e in journal]
    premier_lancement = next(
        i
        for i, e in enumerate(journal)
        if e.type == "session.transition"
        and e.donnees.get("transition") == "PRETE/CreneauLibre/lancement"
    )
    assert types.index("modele.lancement_differe") < premier_lancement
    assert [(p.type, p.modele) for _, p in await passes(fabrique, projet_id)] == [
        ("DEVELOPPEMENT", "simule-dev-a"),
        ("RECETTE", "simule-recette-a"),
    ]
