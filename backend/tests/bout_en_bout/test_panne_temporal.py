"""Temporal réellement arrêté pendant que le porteur agit (B1 de la recette n° 1 du lot 1).

Le conteneur Temporal de l'infrastructure de développement est arrêté puis redémarré ; son
historique est conservé sur son volume, comme sur le poste. Les scénarios se jouent l'un après
l'autre : aucun autre n'en dépend pendant l'arrêt, et il est redémarré quoi qu'il arrive.
"""

import asyncio
import contextlib
import time
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import docker
from docker.models.containers import Container
from sqlalchemy import select
from temporalio.service import RPCError

from bout_en_bout.pile import Pile, attendre, pile_demarree
from bout_en_bout.verifications import types, verifier_fusions, verifier_journal
from cadence.adaptateurs.simule import Scenario
from cadence.persistance.modeles import Jalon, Session, SessionJalon
from cadence.pilotage.regles import id_projet

PANNE_MIN = 12.0
"""Bien au-delà de ce que les relances du SDK absorbent (secondes)."""


def _conteneur_temporal() -> Container:
    [conteneur] = docker.from_env().containers.list(
        all=True,
        filters={
            "label": ["com.docker.compose.project=cadence", "com.docker.compose.service=temporal"]
        },
    )
    return conteneur


@contextlib.asynccontextmanager
async def temporal_arrete(pile: Pile) -> AsyncIterator[None]:
    conteneur = await asyncio.to_thread(_conteneur_temporal)
    await asyncio.to_thread(conteneur.stop)
    debut = time.monotonic()
    try:
        yield
        await asyncio.sleep(max(0.0, PANNE_MIN - (time.monotonic() - debut)))
    finally:
        await asyncio.to_thread(conteneur.start)

        async def repond() -> bool:
            try:
                return await pile.client.service_client.check_health(timeout=timedelta(seconds=2))
            except RPCError:
                return False

        await attendre(repond, message="Temporal redémarré")


async def _poser_jalon(pile: Pile, projet_id: uuid.UUID) -> None:
    """H01 retient la session 05 ; le pilotage, déjà démarré, relit le plan."""
    async with pile.fabrique() as bd, bd.begin():
        jalon = Jalon(
            organisation_id=pile.organisation_id,
            projet_id=projet_id,
            code="H01",
            libelle="Relire le guide avec le support",
        )
        bd.add(jalon)
        await bd.flush()
        session_id = await bd.scalar(
            select(Session.id).where(Session.projet_id == projet_id, Session.numero == "05")
        )
        bd.add(
            SessionJalon(
                organisation_id=pile.organisation_id, session_id=session_id, jalon_id=jalon.id
            )
        )
    await pile.client.get_workflow_handle(id_projet(projet_id)).signal("jalons_changes")


async def test_jalon_leve_pendant_une_panne_de_temporal(url_base: str) -> None:
    """La levée est enregistrée, l'API le dit, une seconde n'est pas une impasse, et le projet
    repart seul au retour de Temporal, sans autre action."""
    # Chaque passe dure quelques observations : le jalon est posé avant la fusion de la 01,
    # dont dépend la 05.
    async with pile_demarree(url_base, scenario=Scenario(etats_en_cours=2)) as pile:
        await _poser_jalon(pile, await pile.creer_projet_jouet())
        assert (await pile.etats())["01"] != "FUSIONNEE"

        # Au repos : tout est fusionné sauf la 05, que seul le jalon retient.
        async def au_repos() -> bool:
            etats = await pile.etats()
            return all(
                etats[n] == "FUSIONNEE" for n in ("01", "02", "03", "04")
            ) and "jalon.attendu" in types(await pile.journal())

        await attendre(au_repos, message="seule la session 05 reste, retenue par H01")
        assert (await pile.etats())["05"] == "PLANIFIEE"
        [jalon] = await pile.api("GET", f"/projets/{pile.projet_id}/jalons")

        async with temporal_arrete(pile):
            leve: dict[str, Any] = await pile.api("POST", f"/jalons/{jalon['id']}/lever")
            assert leve["etat"] == "LEVE"
            assert leve["moteur_joignable"] is False
            encore = await pile.api("POST", f"/jalons/{jalon['id']}/lever")
            assert encore == leve
            assert (await pile.etats())["05"] == "PLANIFIEE"

        etats = await pile.attendre_fin()
        assert set(etats.values()) == {"FUSIONNEE"}
        journal = await pile.journal()
        assert types(journal).count("humain.jalon.leve") == 1
        await verifier_fusions(pile, journal)
        await verifier_journal(pile, journal)


async def _worker_arrete_puis_temporal_redemarre(pile: Pile) -> None:
    """Le PC redémarre : Temporal revient avec son historique, puis le worker."""
    async with temporal_arrete(pile):
        pass
    await pile.demarrer_worker()


async def test_reponse_envoyee_worker_arrete_survit_au_redemarrage_de_temporal(
    url_base: str,
) -> None:
    """RL-16 : la réponse donnée worker arrêté est enregistrée, l'écran le dit, et elle s'applique
    une seule fois au retour, même si Temporal a redémarré entre-temps."""
    async with pile_demarree(url_base) as pile:
        await pile.proposer_plan_jouet()
        [question] = await pile.escalades("OUVERTE")
        await pile.arreter_worker()
        chemin = f"/escalades/{question['id']}/reponse"
        reponse = await pile.http.post(chemin, json={"choix": "A", "commentaire": "On y va."})
        assert reponse.status_code == 503
        message = reponse.json()["detail"]
        assert "enregistrée" in message and "même si" in message and "une seule fois" in message

        # En attente, visible, et rien n'est donné pour fait.
        [lue] = await pile.escalades("OUVERTE")
        assert lue["reponse_en_attente"]["choix"] == "A"
        assert lue["reponse_en_attente"]["commentaire"] == "On y va."
        # Une autre réponse ne remplace pas la première, et on le dit.
        seconde = await pile.http.post(chemin, json={"choix": "B"})
        assert seconde.status_code == 409 and "déjà enregistrée" in seconde.json()["detail"]

        await _worker_arrete_puis_temporal_redemarre(pile)
        etats = await pile.attendre_fin()
        assert set(etats.values()) == {"FUSIONNEE"}
        journal = await pile.journal()
        assert types(journal).count("decision.consignee") == 1
        assert types(journal).count("plan.approuve") == 1
        assert types(journal).count("humain.escalade.reponse_en_attente") == 1
        [repondue] = [e for e in await pile.escalades() if e["id"] == question["id"]]
        assert repondue["etat"] == "REPONDUE" and "On y va." in repondue["reponse"]
        assert repondue["reponse_en_attente"] is None


async def test_plan_approuve_worker_arrete_survit_au_redemarrage_de_temporal(
    url_base: str,
) -> None:
    """RL-16, bouton « Approuver le plan » : même garantie que pour une réponse."""
    async with pile_demarree(url_base) as pile:
        projet_id = await pile.proposer_plan_jouet()
        await pile.arreter_worker()
        chemin = f"/projets/{projet_id}/plan/approuver"
        for _ in range(2):  # un second clic est sans danger
            reponse = await pile.http.post(chemin)
            assert reponse.status_code == 503
            message = reponse.json()["detail"]
            assert "approbation est enregistrée" in message and "même si" in message
        await _worker_arrete_puis_temporal_redemarre(pile)
        etats = await pile.attendre_fin()
        assert set(etats.values()) == {"FUSIONNEE"}
        journal = await pile.journal()
        assert types(journal).count("plan.approuve") == 1
        assert not any(e["categorie"] == "VALIDATION_PLAN" for e in await pile.escalades("OUVERTE"))
