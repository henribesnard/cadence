"""Activités du pilotage appelées directement : idempotence et erreurs non relançables."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from aides.pilotage import SessionJouet, creer_projet
from cadence.adaptateurs.interface import EtatPasse, OrdreDePasse, PoigneePasse, ResultatPasse
from cadence.adaptateurs.simule import AdaptateurSimule, Comportement, Scenario
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.github.faux_depot import FauxDepot, depots_simules
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Agent, Cout, Evenement, Jalon, Passe, Session, SessionJalon
from cadence.pilotage.activites import (
    ActivitesAgent,
    ActivitesDepot,
    ActivitesPersistance,
    DonneeIntrouvable,
)
from cadence.pilotage.types import (
    ADAPTATEUR_SIMULE,
    CloturePasse,
    DemandeFusion,
    DemandePrompt,
    EcritureEvenement,
    EcritureTransition,
    LectureFaitsFusion,
    LecturePlan,
    OuverturePasse,
    RefBranche,
    SessionPlanifiee,
    SuiviPasse,
)
from cadence.prompts.gabarits import Gabarit, version

MAINTENANT = datetime(2026, 12, 7, 12, tzinfo=UTC)


def _evenement(projet: uuid.UUID, org: uuid.UUID, numero: str | None) -> EcritureEvenement:
    return EcritureEvenement(
        id=uuid7(),
        projet_id=projet,
        organisation_id=org,
        type="essai",
        acteur="test",
        horodatage=MAINTENANT,
        donnees={"etat": Etat.PRETE},
        session_numero=numero,
    )


async def test_charger_plan_avec_jalon_ouvert(fabrique: async_sessionmaker[AsyncSession]) -> None:
    projet, org = await creer_projet(
        fabrique,
        [
            SessionJouet("01", "Socle", fichiers=("src/**",)),
            SessionJouet("02", "Suite", ("01",)),
        ],
    )
    async with fabrique() as bd, bd.begin():
        jalon = Jalon(organisation_id=org, projet_id=projet, code="H1", libelle="Accès")
        bd.add(jalon)
        await bd.flush()
        session_02 = await bd.scalar(
            select(Session.id).where(Session.numero == "02", Session.projet_id == projet)
        )
        bd.add(SessionJalon(organisation_id=org, session_id=session_02, jalon_id=jalon.id))
    plan = await ActivitesPersistance(fabrique).charger_plan(LecturePlan(projet, org))
    assert plan == [
        SessionPlanifiee("01", "Socle", fichiers=("src/**",)),
        SessionPlanifiee("02", "Suite", dependances=("01",), jalons_leves=False),
    ]


async def test_erreurs_non_relancables(fabrique: async_sessionmaker[AsyncSession]) -> None:
    activites = ActivitesPersistance(fabrique)
    projet, org = await creer_projet(fabrique, [SessionJouet("01", "Socle")])
    with pytest.raises(DonneeIntrouvable) as erreur:
        await activites.charger_plan(LecturePlan(uuid7(), org))
    assert erreur.value.non_retryable
    with pytest.raises(DonneeIntrouvable):
        await activites.journaliser(_evenement(projet, org, "99"))
    with pytest.raises(DonneeIntrouvable):
        await activites.enregistrer_transition(
            EcritureTransition(_evenement(projet, org, None), Etat.PRETE, 0)
        )
    with pytest.raises(DonneeIntrouvable):
        await activites.clore_passe(
            CloturePasse(
                uuid7(),
                projet,
                org,
                "01",
                uuid7(),
                "TERMINEE",
                MAINTENANT,
                adaptateur=ADAPTATEUR_SIMULE,
            )
        )
    with pytest.raises(DonneeIntrouvable):
        await ActivitesAgent({}).demarrer_passe(
            "inconnu", OrdreDePasse(uuid7(), "01", TypePasse.DEVELOPPEMENT, "a", "d", "b")
        )


async def test_ecritures_idempotentes(fabrique: async_sessionmaker[AsyncSession]) -> None:
    """Une activité rejouée par Temporal n'écrit pas deux fois."""
    activites = ActivitesPersistance(fabrique)
    projet, org = await creer_projet(fabrique, [SessionJouet("01", "Socle")])
    evenement = _evenement(projet, org, "01")
    transition = EcritureTransition(evenement, Etat.PRETE, 0, branche="session/01", pr_numero=3)
    for _ in range(2):
        await activites.journaliser(_evenement(projet, org, None) if _ else evenement)
        await activites.enregistrer_transition(transition)
        ouverture = OuverturePasse(
            uuid.UUID(int=evenement.id.int + 1),
            projet,
            org,
            "01",
            1,
            TypePasse.DEVELOPPEMENT,
            "dev",
            MAINTENANT,
            uuid.UUID(int=evenement.id.int + 2),
        )
        await activites.ouvrir_passe(ouverture)
    async with fabrique() as bd:
        nombre = await bd.scalar(
            select(func.count()).select_from(Evenement).where(Evenement.projet_id == projet)
        )
        session = await bd.scalar(select(Session).where(Session.projet_id == projet))
    # 1 événement « essai » de session, 1 de projet (second tour), 1 « passe.lancee ».
    assert nombre == 3
    assert session is not None
    assert (session.etat, session.branche, session.pr_numero) == ("PRETE", "session/01", 3)


async def test_suivre_passe_avec_battements() -> None:
    depot = FauxDepot()
    agent = AdaptateurSimule(
        depot, Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.DELAI})
    )
    activites = ActivitesAgent({agent.nom: agent})
    battements: list[object] = []
    environnement = ActivityEnvironment()
    environnement.on_heartbeat = lambda *details: battements.append(details)
    ordre = OrdreDePasse(uuid7(), "01", TypePasse.DEVELOPPEMENT, "dev", "d", "session/01")
    poignee = await environnement.run(activites.demarrer_passe, agent.nom, ordre)
    suivi = SuiviPasse(poignee, fenetre=timedelta(milliseconds=50), pas=timedelta(milliseconds=10))
    assert await environnement.run(activites.suivre_passe, suivi) is EtatPasse.EN_COURS
    assert len(battements) >= 2
    await environnement.run(activites.annuler_passe, poignee)
    assert await environnement.run(activites.suivre_passe, suivi) is EtatPasse.ECHEC
    resultat = await environnement.run(activites.resultat_passe, poignee)
    assert resultat.compte_rendu is None


async def test_activites_du_depot() -> None:
    depot = FauxDepot()
    activites = ActivitesDepot(depots_simules(depot))
    d = "exemple/jouet"
    assert await activites.ci_main_verte(d)
    base = await activites.preparer_branche(RefBranche(d, "session/01"))
    assert base == depot.sha_main
    assert await activites.tete_branche(RefBranche(d, "session/01")) == base
    assert await activites.tete_branche(RefBranche(d, "session/02")) is None
    depot.pousser("session/01", "dev", ("src/a.py",))
    await activites.passer_pr_prete(RefBranche(d, "session/01"))
    assert depot.branche("session/01").pr_prete
    faits = await activites.faits_fusion(LectureFaitsFusion("session/01", "01", d))
    assert faits.sha_tete == depot.tete("session/01")
    sha = await activites.fusionner(DemandeFusion("session/01", faits.sha_tete, "[S-01] x", d))
    assert depot.sha_main == sha


async def test_fusion_refusee_si_la_tete_a_change() -> None:
    """Un commit arrive entre la vérification et la fusion : refus non relançable, rien fusionné."""
    depot = FauxDepot()
    activites = ActivitesDepot(depots_simules(depot))
    depot.pousser("session/01", "dev", ("src/a.py",))
    verifie = depot.tete("session/01")
    depot.pousser("session/01", "dev", ("src/b.py",))
    avant = depot.sha_main
    with pytest.raises(ApplicationError) as erreur:
        await activites.fusionner(DemandeFusion("session/01", verifie, "[S-01] x", "d/d"))
    assert erreur.value.type == "FusionRefusee"
    assert erreur.value.non_retryable
    assert erreur.value.details == ("tete_modifiee",)
    assert depot.sha_main == avant
    assert not depot.branche("session/01").fusionnee


async def test_rendre_prompt() -> None:
    """L'activité rend l'ordre depuis le gabarit du type de passe (`spec` § 3.8)."""
    demande = DemandePrompt(
        type_passe=TypePasse.RECETTE,
        depot="exemple/jouet",
        session_numero="02",
        session_nom="Suite",
        branche="session/02-suite",
        numero_passe=3,
        duree_max=timedelta(minutes=90),
        secrets=("CADENCE_TEST_CLE",),
    )
    rendu = await ActivityEnvironment().run(ActivitesAgent({}).rendre_prompt, demande)
    assert rendu.gabarit == "recette"
    assert rendu.version == version(Gabarit.RECETTE)
    assert "`rapports/02-suite.recette.md`" in rendu.texte
    assert "90 minutes" in rendu.texte
    assert "Projet : jouet (dépôt `exemple/jouet`)" in rendu.texte


@pytest.mark.parametrize(
    ("type_passe", "attendus"),
    [
        (TypePasse.DEVELOPPEMENT, ("pypi.org", "files.pythonhosted.org")),
        (TypePasse.RECETTE, ("pypi.org", "files.pythonhosted.org")),
        (TypePasse.PLANIFICATION, ()),
    ],
)
async def test_registres_de_paquets_des_passes_de_session(
    type_passe: TypePasse, attendus: tuple[str, ...]
) -> None:
    """D-P4-6 : l'agent peut installer les dépendances et lancer les tests ; le prompt le dit.
    La planification, qui n'exécute rien, garde un accès réseau plus étroit."""
    recus: list[OrdreDePasse] = []

    class Temoin(AdaptateurSimule):
        async def demarrer(self, ordre: OrdreDePasse) -> PoigneePasse:
            recus.append(ordre)
            return PoigneePasse(self.nom, "ref")

    activites = ActivitesAgent(
        {"simule": Temoin(FauxDepot())},
        domaines_paquets=("pypi.org", "files.pythonhosted.org"),
    )
    ordre = OrdreDePasse(
        passe_id=uuid.uuid4(),
        type_passe=type_passe,
        session_numero="01",
        depot="exemple/jouet",
        branche="session/01-socle",
        prompt="ordre",
        agent="a",
    )
    await ActivityEnvironment().run(activites.demarrer_passe, "simule", ordre)
    assert recus[0].domaines_reseau == attendus
    if type_passe is TypePasse.PLANIFICATION:
        return
    demande = DemandePrompt(
        type_passe=type_passe,
        depot="exemple/jouet",
        session_numero="01",
        session_nom="Socle",
        branche="session/01-socle",
        numero_passe=1,
        duree_max=timedelta(minutes=90),
    )
    rendu = await ActivityEnvironment().run(activites.rendre_prompt, demande)
    assert "seuls ces domaines sont joignables : pypi.org, files.pythonhosted.org." in rendu.texte
    assert "/repos/exemple/jouet/commits/COMMIT/check-runs" in rendu.texte


async def test_ouvrir_passe_renseigne_l_agent_du_catalogue(
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """D-P3-1 : la passe référence l'entrée du catalogue de son modèle et de son adaptateur ;
    sans entrée unique (modèle inconnu, ou même modèle sur deux adaptateurs sans adaptateur
    connu), `agent_id` reste vide plutôt que d'être choisi au hasard."""
    activites = ActivitesPersistance(fabrique)
    projet, org = await creer_projet(fabrique, [SessionJouet("01", "Socle")])
    async with fabrique() as bd, bd.begin():
        claude = Agent(
            organisation_id=org,
            adaptateur="claude_code",
            fournisseur="anthropic",
            modele="claude-opus-5-5",
            type_acces="abonnement",
        )
        neutre = Agent(
            organisation_id=org,
            adaptateur="moteur_neutre",
            fournisseur="anthropic",
            modele="claude-opus-5-5",
            type_acces="cle_api",
        )
        bd.add_all([claude, neutre])
    cas = [
        ("claude-opus-5-5", "claude_code", claude.id),
        ("claude-opus-5-5", "moteur_neutre", neutre.id),
        ("claude-opus-5-5", None, None),
        ("modele-absent", "claude_code", None),
    ]
    for rang, (modele, adaptateur, attendu) in enumerate(cas, start=1):
        passe_id = uuid7()
        await activites.ouvrir_passe(
            OuverturePasse(
                passe_id,
                projet,
                org,
                "01",
                rang,
                TypePasse.DEVELOPPEMENT,
                modele,
                MAINTENANT,
                uuid7(),
                modele=modele,
                adaptateur=adaptateur,
            )
        )
        async with fabrique() as bd:
            passe = await bd.get(Passe, passe_id)
            assert passe is not None
            assert passe.agent_id == attendu, (modele, adaptateur)
            lancee = await bd.scalar(select(Evenement).where(Evenement.passe_id == passe_id))
            assert lancee is not None and lancee.donnees["adaptateur"] == adaptateur


async def test_clore_passe_d_abonnement_en_echec_garde_sa_consommation(
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """D-P3-6 : une passe d'abonnement en échec ne coûte rien en euros, mais sa consommation
    (unité du quota) est consignée dans `cout` et dans l'événement `passe.terminee`."""
    activites = ActivitesPersistance(fabrique)
    projet, org = await creer_projet(fabrique, [SessionJouet("01", "Socle")])
    passe_id = uuid7()
    await activites.ouvrir_passe(
        OuverturePasse(
            passe_id, projet, org, "01", 1, TypePasse.DEVELOPPEMENT, "m", MAINTENANT, uuid7()
        )
    )
    resultat = ResultatPasse(
        None,
        motif_echec="compte rendu absent ou invalide",
        quantite=Decimal("0.3551"),
        unite="usd_cli",
    )
    evenement_id = uuid7()
    await activites.clore_passe(
        CloturePasse(
            passe_id,
            projet,
            org,
            "01",
            evenement_id,
            "ECHEC",
            MAINTENANT,
            resultat=resultat,
            motif_echec=resultat.motif_echec,
            cout_id=uuid7(),
            adaptateur="claude_code",
        )
    )
    async with fabrique() as bd:
        cout = await bd.scalar(select(Cout).where(Cout.passe_id == passe_id))
        terminee = await bd.get(Evenement, evenement_id)
    assert cout is not None and (cout.quantite, cout.unite) == (Decimal("0.3551"), "usd_cli")
    assert terminee is not None
    assert terminee.donnees["consommation"] == "0.3551"
    assert terminee.donnees["unite"] == "usd_cli"
