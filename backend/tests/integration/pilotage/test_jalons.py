"""Jalon humain (RP-19) : le porteur est prévenu dès qu'un jalon est la seule chose qui retient
une session, il le lève par l'API, et la session part. Rien n'est levé à sa place."""

import asyncio
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    NotifieurMemoire,
    SessionJouet,
    creer_projet,
    etats_sessions,
    evenements,
    passes,
)
from cadence.adaptateurs.simule import Scenario
from cadence.domaine.etats.modele import Etat
from cadence.notifications.courriel import Courriel
from cadence.persistance.modeles import Evenement, Jalon, Session, SessionJalon
from integration.pilotage.test_api_pilotage import DELAI_MAX, _api, attendre

Fabrique = async_sessionmaker[AsyncSession]
OBJET = "Créer le compte de test du prestataire de paiement"
SESSIONS = [
    SessionJouet("01", "Socle", fichiers=("src/a/**",)),
    SessionJouet("02", "Paiement", ("01",), ("src/b/**",)),
    SessionJouet("03", "Facture", ("02",), ("src/c/**",)),
]


async def _projet_avec_jalon(fabrique: Fabrique) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """H01 retient 02 et 03 ; 03 attend en plus la 02."""
    projet_id, organisation = await creer_projet(fabrique, SESSIONS)
    async with fabrique() as bd, bd.begin():
        jalon = Jalon(organisation_id=organisation, projet_id=projet_id, code="H01", libelle=OBJET)
        bd.add(jalon)
        await bd.flush()
        for session_id in await bd.scalars(
            select(Session.id).where(
                Session.projet_id == projet_id, Session.numero.in_(["02", "03"])
            )
        ):
            bd.add(
                SessionJalon(organisation_id=organisation, session_id=session_id, jalon_id=jalon.id)
            )
        return projet_id, organisation, jalon.id


async def _attendus(fabrique: Fabrique, projet_id: uuid.UUID) -> list[Evenement]:
    return [e for _, e in await evenements(fabrique, projet_id) if e.type == "jalon.attendu"]


async def test_jalon_annonce_puis_leve_la_session_part(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    projet_id, organisation, jalon_id = await _projet_avec_jalon(fabrique)
    banc = Banc(env.client, fabrique, Scenario())
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES_ESSAI)

        async def annonce() -> bool:
            return bool(await _attendus(fabrique, projet_id))

        await attendre(annonce)
        # Annoncé seulement une fois la dépendance fusionnée, avec la seule session prête.
        assert (await etats_sessions(fabrique, projet_id))["01"] == "FUSIONNEE"
        # Une journée plus tard : rien n'a démarré, rien n'est levé, aucune annonce répétée.
        await env.sleep(timedelta(days=1))
        etats = await etats_sessions(fabrique, projet_id)
        assert (etats["02"], etats["03"]) == ("PLANIFIEE", "PLANIFIEE")
        assert {numero for numero, _ in await passes(fabrique, projet_id)} == {"01"}
        [evenement] = await _attendus(fabrique, projet_id)
        assert evenement.donnees["jalon"] == "H01"
        assert evenement.donnees["libelle"] == OBJET
        assert evenement.donnees["sessions"] == ["02"]
        assert isinstance(banc.notifieur, NotifieurMemoire)
        [courriel] = [c for c in banc.notifieur.courriels if "Jalon" in c.sujet]
        assert "Jalon H01 à lever" in courriel.sujet
        assert OBJET in courriel.corps and "02 — Paiement" in courriel.corps

        async for api in _api(banc, fabrique, organisation):
            assert (await api.post(f"/jalons/{jalon_id}/lever")).status_code == 200
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert set(bilan.etats.values()) == {Etat.FUSIONNEE}
    assert len(await _attendus(fabrique, projet_id)) == 1


class NotifieurEnPanne:
    actif = True

    async def envoyer(self, courriel: Courriel) -> None:
        if "Jalon" in courriel.sujet:
            raise ConnectionRefusedError


async def test_panne_de_messagerie_le_projet_continue(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    projet_id, organisation, jalon_id = await _projet_avec_jalon(fabrique)
    banc = Banc(env.client, fabrique, Scenario(), notifieur=NotifieurEnPanne())
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES_ESSAI)

        async def echec_consigne() -> bool:
            types = {e.type for _, e in await evenements(fabrique, projet_id)}
            return {"jalon.attendu", "notification.echouee"} <= types

        await attendre(echec_consigne)
        async for api in _api(banc, fabrique, organisation):
            assert (await api.post(f"/jalons/{jalon_id}/lever")).status_code == 200
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert set(bilan.etats.values()) == {Etat.FUSIONNEE}
