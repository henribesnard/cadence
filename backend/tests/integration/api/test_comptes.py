"""`cadence-utilisateur` (premier administrateur, hors API) et gestion des comptes par l'API."""

import uuid

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.api.comptes import executer, main
from cadence.config import ConfigurationInvalide
from cadence.persistance.modeles import Audit, Utilisateur
from integration.api.conftest import CodeNeuf


@pytest.fixture
def org_env(
    monkeypatch: pytest.MonkeyPatch, environnement: dict[str, str], organisation: uuid.UUID
) -> uuid.UUID:
    for cle, valeur in environnement.items():
        if cle.startswith("CADENCE_"):
            monkeypatch.setenv(cle, valeur)
    monkeypatch.setenv("CADENCE_ORGANISATION_ID", str(organisation))
    return organisation


async def test_ajouter_retirer_lister(
    org_env: uuid.UUID, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    assert await executer(["lister"]) == "Aucun compte."
    assert await executer(["ajouter", "porteur"]) == "Compte porteur autorisé (ADMIN)."
    assert await executer(["ajouter", "relectrice", "--role", "RELECTEUR"]) == (
        "Compte relectrice autorisé (RELECTEUR)."
    )
    assert await executer(["retirer", "relectrice"]) == "Compte relectrice retiré."
    assert await executer(["retirer", "inconnu"]) == "Compte inconnu inconnu."
    # Réautoriser un compte retiré le réactive avec le rôle demandé.
    await executer(["ajouter", "relectrice", "--role", "ADMIN"])
    assert await executer(["lister"]) == (
        "porteur\tADMIN\tactif\tsans 2FA\nrelectrice\tADMIN\tactif\tsans 2FA"
    )
    async with fabrique() as bd:
        actions = list(
            await bd.scalars(
                select(Audit.action).where(Audit.organisation_id == org_env).order_by(Audit.cree_le)
            )
        )
    assert actions == [
        "utilisateur.ajoute",
        "utilisateur.ajoute",
        "utilisateur.retire",
        "utilisateur.ajoute",
    ]


async def test_organisation_obligatoire(
    org_env: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CADENCE_ORGANISATION_ID")
    with pytest.raises(ConfigurationInvalide, match="CADENCE_ORGANISATION_ID"):
        await executer(["lister"])


def test_main_sans_configuration(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for cle in ("CADENCE_DATABASE_URL", "CADENCE_TEMPORAL_ADDRESS"):
        monkeypatch.delenv(cle, raising=False)
    monkeypatch.setattr("sys.argv", ["cadence-utilisateur", "lister"])
    assert main() == 2
    assert "CADENCE_DATABASE_URL" in capsys.readouterr().err


async def test_modifier_un_compte_par_l_api(
    admin: httpx.AsyncClient,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    code_neuf: CodeNeuf,
) -> None:
    nouveau = {"login": "relu", "role": "RELECTEUR"}
    for code in (None, "000000"):
        refus = await admin.post("/utilisateurs", json={**nouveau, "code": code})
        assert refus.status_code == 403
    recu = await admin.post("/utilisateurs", json={**nouveau, "code": await code_neuf(admin)})
    cree = recu.json()
    async with fabrique() as bd, bd.begin():
        compte = await bd.get(Utilisateur, uuid.UUID(cree["id"]))
        assert compte is not None
        compte.totp_chiffre = "chiffre"
    droits = {"role": "ADMIN", "categories": ["BUDGET"], "reinitialiser_second_facteur": True}
    chemin = f"/utilisateurs/{cree['id']}"
    # Donner un droit se confirme, un par un ; en retirer un reste immédiat.
    for un_droit in (droits, {"role": "ADMIN"}, {"reinitialiser_second_facteur": True}):
        assert (await admin.patch(chemin, json=un_droit)).status_code == 403
    assert (await admin.patch(chemin, json={"actif": False})).status_code == 200
    assert (await admin.patch(chemin, json={"actif": True})).status_code == 403
    rendu = await admin.patch(chemin, json={"actif": True, "code": await code_neuf(admin)})
    assert rendu.json()["actif"] is True and rendu.json()["role"] == "RELECTEUR"
    modifie = await admin.patch(chemin, json={**droits, "code": await code_neuf(admin)})
    assert modifie.status_code == 200
    corps = modifie.json()
    assert corps["role"] == "ADMIN" and corps["categories"] == ["BUDGET"]
    assert corps["second_facteur_configure"] is False
    assert (await admin.patch(f"/utilisateurs/{uuid.uuid4()}", json={})).status_code == 404
    assert (await admin.patch(f"/agents/{uuid.uuid4()}", json={"exclu": True})).status_code == 404
    audit = (await admin.get("/audit", params={"login": "porteur", "resultat": "ACCEPTEE"})).json()
    assert {"utilisateur.ajoute", "utilisateur.modifie"} <= {a["action"] for a in audit}
