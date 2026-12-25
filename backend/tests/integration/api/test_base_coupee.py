"""Base coupée juste après l'accord de Temporal (RL-12), question visible trop tôt (RQ-5)."""

import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import update
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.api import FauxPilote
from cadence.api.routes import projets as routes
from cadence.domaine.cloture import OPTIONS_VALIDATION_LIVRAISON
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Cloture
from integration.api.test_cloture import ouvrir, projet_id  # noqa: F401 (fixture)

Fabrique = async_sessionmaker[AsyncSession]


@pytest.fixture
def base_coupee(monkeypatch: pytest.MonkeyPatch) -> None:
    """La première écriture qui suit l'accord de Temporal échoue, comme une connexion rompue."""

    async def coupee(*_: Any, **__: Any) -> None:
        raise OperationalError("INSERT", {}, ConnectionResetError("coupée"))

    monkeypatch.setattr(routes, "auditer", coupee)


@pytest.mark.usefixtures("base_coupee")
async def test_demande_acceptee_jamais_en_erreur(
    admin: httpx.AsyncClient,
    pilote: FauxPilote,
    projet_id: uuid.UUID,  # noqa: F811
    fabrique: Fabrique,
) -> None:
    reponse = await admin.post(f"/projets/{projet_id}/cloture")
    assert (reponse.status_code, reponse.json()) == (202, {"demarree": True})
    [(_, entree)] = [a for a in pilote.appels if a[0] == "cloture"]
    # Le workflow porte la demande : il l'écrira au journal.
    assert entree.demande.acteur == "humain:porteur"
    protection = await admin.post(f"/projets/{projet_id}/protection")
    assert protection.status_code == 202, protection.text
    escalade_id = await ouvrir(fabrique, projet_id, "EN_ESSAI", OPTIONS_VALIDATION_LIVRAISON)
    repondue = await admin.post(f"/escalades/{escalade_id}/reponse", json={"choix": "A"})
    assert repondue.status_code == 200, repondue.text


async def test_question_montree_seulement_si_on_peut_y_repondre(
    admin: httpx.AsyncClient,
    projet_id: uuid.UUID,  # noqa: F811
    fabrique: Fabrique,
) -> None:
    escalade_id = await ouvrir(fabrique, projet_id, "EN_ESSAI", OPTIONS_VALIDATION_LIVRAISON)

    async def vue() -> tuple[object, object]:
        cloture = (await admin.get(f"/projets/{projet_id}/cloture")).json()["courante"]
        projet = (await admin.get(f"/projets/{projet_id}")).json()
        return cloture["escalade_id"], projet["cloture_question"]

    assert await vue() == (str(escalade_id), True)
    async with fabrique() as bd, bd.begin():  # la livraison l'annonce, l'escalade n'existe pas
        await bd.execute(
            update(Cloture).where(Cloture.projet_id == projet_id).values(escalade_id=uuid7())
        )
    assert await vue() == (None, False)
