"""`PiloteE2E` (backend de test de l'interface, session 12) : une réponse à une escalade
débloque la session et un abandon la termine, par la machine à états du domaine et les
activités du pilotage, à travers les vraies routes de l'API."""

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.pilote_e2e import PiloteE2E
from cadence.domaine.etats.modele import CategorieEscalade, Etat
from cadence.notifications.courriel import NotifieurSmtp
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Decision, Escalade, Evenement, Passe, Projet, Session
from cadence.pilotage.activites import ActivitesPersistance
from cadence.pilotage.activites_escalade import ActivitesEscalade, ParametresCourriel
from cadence.pilotage.types import (
    EcritureEscalade,
    EcritureEvenement,
    EcritureTransition,
    EntreeEscalade,
)

from .conftest import Connexion


@pytest.fixture
def pilote(fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID) -> PiloteE2E:
    return PiloteE2E(fabrique=fabrique, organisation_id=organisation)


async def _projet(
    fabrique: async_sessionmaker[AsyncSession], org: uuid.UUID, etat: str
) -> tuple[uuid.UUID, uuid.UUID]:
    async with fabrique() as bd, bd.begin():
        projet = Projet(organisation_id=org, nom="Jouet", depot="exemple/jouet", etat="EXECUTION")
        bd.add(projet)
        await bd.flush()
        session = Session(
            organisation_id=org, projet_id=projet.id, numero="02", nom="API", etat=etat
        )
        bd.add(session)
        await bd.flush()
        return projet.id, session.id


async def _bloquer(
    fabrique: async_sessionmaker[AsyncSession], org: uuid.UUID, projet: uuid.UUID, de: Etat
) -> None:
    await ActivitesPersistance(fabrique).enregistrer_transition(
        EcritureTransition(
            evenement=EcritureEvenement(
                id=uuid7(),
                projet_id=projet,
                organisation_id=org,
                type="session.transition",
                acteur="orchestrateur",
                horodatage=datetime.now(UTC),
                donnees={"de": de.value, "vers": "BLOQUEE", "transition": "essai"},
                session_numero="02",
            ),
            etat=Etat.BLOQUEE,
            nb_recettes_refusees=0,
        )
    )


async def _escalade(
    fabrique: async_sessionmaker[AsyncSession],
    org: uuid.UUID,
    projet: uuid.UUID,
    config: object,
) -> uuid.UUID:
    escalade_id = uuid7()
    activites = ActivitesEscalade(
        fabrique,
        lambda _nom: None,  # type: ignore[arg-type,return-value]
        NotifieurSmtp(config),  # type: ignore[arg-type]
        ParametresCourriel(lien_tableau_de_bord="http://localhost"),
    )
    await activites.creer_escalade(
        EcritureEscalade(
            escalade=EntreeEscalade(
                escalade_id=escalade_id,
                projet_id=projet,
                organisation_id=org,
                categorie=CategorieEscalade.DECISION_PRODUIT,
                question="Une ou deux organisations ?",
                contexte="Ligne 1\nLigne 2",
                bloque="la session 02",
                options=("Une seule", "Deux"),
                recommandation="A",
                session_numero="02",
                echeance=timedelta(days=1),
            ),
            evenement_id=uuid7(),
            cree_le=datetime.now(UTC),
            envoi="aucun",
        )
    )
    return escalade_id


async def test_reponse_consignee_puis_session_debloquee(
    connexion: Connexion,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    config_api: object,
) -> None:
    admin = await connexion()
    projet, session_id = await _projet(fabrique, organisation, "EN_RECETTE")
    await _bloquer(fabrique, organisation, projet, Etat.EN_RECETTE)
    escalade = await _escalade(fabrique, organisation, projet, config_api)

    reponse = await admin.post(
        f"/escalades/{escalade}/reponse", json={"choix": "b", "commentaire": "Pour la v2."}
    )

    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["fichier"].startswith("decisions/")
    async with fabrique() as bd:
        lue = await bd.get(Escalade, escalade)
        session = await bd.get(Session, session_id)
        decision = await bd.scalar(select(Decision).where(Decision.escalade_id == escalade))
        evenements = list(
            await bd.scalars(
                select(Evenement).where(Evenement.projet_id == projet).order_by(Evenement.rang)
            )
        )
    assert lue is not None and lue.etat == "REPONDUE"
    assert lue.reponse == "Option B : Deux — Pour la v2."
    assert decision is not None and decision.fichier_adr == reponse.json()["fichier"]
    assert session is not None and session.etat == "EN_RECETTE"
    types = [e.type for e in evenements]
    # RG-11 : la décision est consignée avant la reprise de la session.
    assert types.index("decision.consignee") < len(types) - 1 - types[::-1].index(
        "session.transition"
    )
    reprise = [e for e in evenements if e.type == "session.transition"][-1]
    assert reprise.donnees["transition"] == "BLOQUEE/ReponseHumaine/reprise-recette"
    assert reprise.acteur == "humain:porteur"

    # Historique des décisions : le fichier consigné est publié avec l'escalade.
    fiche = (await admin.get(f"/escalades/{escalade}")).json()
    assert fiche["decision_fichier"] == reponse.json()["fichier"]
    file = (await admin.get(f"/escalades?projet_id={projet}")).json()
    assert [e["decision_fichier"] for e in file] == [reponse.json()["fichier"]]

    seconde = await admin.post(f"/escalades/{escalade}/reponse", json={"choix": "A"})
    assert seconde.status_code == 409 and "déjà reçu une réponse" in seconde.json()["detail"]


async def test_option_inexistante_refusee_sans_rien_consigner(
    connexion: Connexion,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    config_api: object,
) -> None:
    admin = await connexion()
    projet, session_id = await _projet(fabrique, organisation, "PRETE")
    await _bloquer(fabrique, organisation, projet, Etat.PRETE)
    escalade = await _escalade(fabrique, organisation, projet, config_api)

    refus = await admin.post(f"/escalades/{escalade}/reponse", json={"choix": "Z"})

    assert refus.status_code == 409
    async with fabrique() as bd:
        assert (await bd.get(Escalade, escalade)).etat == "OUVERTE"  # type: ignore[union-attr]
        assert (await bd.get(Session, session_id)).etat == "BLOQUEE"  # type: ignore[union-attr]


async def test_abandon_arrete_la_passe_et_annule_les_escalades(
    connexion: Connexion,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    config_api: object,
) -> None:
    admin: httpx.AsyncClient = await connexion()
    projet, session_id = await _projet(fabrique, organisation, "EN_DEVELOPPEMENT")
    async with fabrique() as bd, bd.begin():
        passe = Passe(
            organisation_id=organisation,
            session_id=session_id,
            numero=1,
            type="DEVELOPPEMENT",
            etat="EN_COURS",
            debut=datetime.now(UTC) - timedelta(minutes=5),
        )
        bd.add(passe)
    escalade = await _escalade(fabrique, organisation, projet, config_api)

    reponse = await admin.post(f"/sessions/{session_id}/abandonner")

    assert reponse.json() == {"signal_transmis": True, "moteur_joignable": True}
    async with fabrique() as bd:
        assert (await bd.get(Session, session_id)).etat == "ABANDONNEE"  # type: ignore[union-attr]
        arretee = await bd.get(Passe, passe.id)
        assert arretee is not None and arretee.etat == "ECHEC"
        assert (await bd.get(Escalade, escalade)).etat == "ANNULEE"  # type: ignore[union-attr]
    assert (await admin.post(f"/sessions/{session_id}/abandonner")).status_code == 409
