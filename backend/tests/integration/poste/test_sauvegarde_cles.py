"""Sauvegarde d'un poste dont une clé d'API a été ajoutée depuis l'interface (session 34) : vraie
passerelle du compose, sur une infrastructure à part. Aucun appel à un fournisseur."""

import asyncio
import secrets
import sys
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from cadence.domaine.budgets import GrilleTarifaire, TarifModele
from cadence.passerelle.client import ClientPasserelle, ErreurPasserelle, PasserelleIndisponible
from cadence.passerelle.regles import nom_gere
from cadence.persistance.coffre import Coffre
from cadence.persistance.modeles import Acces, CleAcces, Projet, SecretRef
from cadence.pilotage.activites_synchro import ActivitesSynchro
from integration.poste.test_sauvegarde import COMPOSE, SCRIPT, Poste, _ports_libres

CLE = "valeur-d-essai-de-la-sauvegarde"
MODELE = "modele-sauvegarde"
GRILLE = GrilleTarifaire(
    date(2026, 12, 8), Decimal(1), {MODELE: TarifModele("openai", Decimal(1), Decimal(2))}
)


class PosteAvecPasserelle(Poste):
    def __init__(self, sauvegardes: Path, nom: str, cle_maitre: str, coffre: Coffre) -> None:
        super().__init__(sauvegardes, nom)
        [port] = _ports_libres(1)
        self.environnement |= {
            "CADENCE_DEV_PASSERELLE_PORT": str(port),
            "CADENCE_PASSERELLE_CLE_MAITRE": cle_maitre,
            "CADENCE_PASSERELLE_URL": f"http://127.0.0.1:{port}",
            "CADENCE_PASSERELLE_SEL_CLES": secrets.token_urlsafe(32),
        }
        self.client = ClientPasserelle(f"http://127.0.0.1:{port}", cle_maitre)
        self.coffre = coffre
        base = self.environnement["CADENCE_DEV_POSTGRES_PORT"]
        self.url = f"postgresql+asyncpg://cadence:cadence@127.0.0.1:{base}/cadence"
        self.environnement["CADENCE_DATABASE_URL"] = self.url
        temporal = self.environnement["CADENCE_DEV_TEMPORAL_PORT"]
        self.environnement["CADENCE_TEMPORAL_ADDRESS"] = f"127.0.0.1:{temporal}"

    def lancer_passerelle(self) -> None:
        """Comme `make passerelle-up` ; le premier lancement télécharge l'image."""
        commande = (*COMPOSE, "--profile", "passerelle", "up", "--detach", "--wait")
        self.lancer(*commande, "passerelle-llm", delai=600)

    async def servis(self) -> set[str]:
        """Ce que sert la passerelle, qui redémarre peut-être."""
        fin = time.monotonic() + 100
        while True:
            try:
                return {m.nom for m in await self.client.modeles_poses()}
            except (ErreurPasserelle, PasserelleIndisponible):
                if time.monotonic() > fin:
                    raise
                await asyncio.sleep(1)

    async def synchroniser(self, *changements: object) -> Acces | None:
        moteur = create_async_engine(self.url)
        fabrique = async_sessionmaker(moteur, expire_on_commit=False)
        try:
            for changement in changements:
                await changement(fabrique, self.coffre)  # type: ignore[operator]
            await ActivitesSynchro(
                fabrique, GRILLE, self.client, self.coffre
            ).synchroniser_passerelle()
            async with fabrique() as bd:
                acces: Acces | None = await bd.scalar(select(Acces))
                return acces
        finally:
            await moteur.dispose()  # la sauvegarde refuse de partir tant qu'on lit la base


async def _ajouter(fabrique: async_sessionmaker[AsyncSession], coffre: Coffre) -> None:
    async with fabrique() as bd, bd.begin():
        projet = Projet(organisation_id=uuid.uuid4(), nom="Poste", depot="exemple/poste")
        bd.add(projet)
        await bd.flush()
        commun = {"organisation_id": projet.organisation_id, "projet_id": projet.id}
        ref = SecretRef(**commun, nom="acces/neuve", coffre_chemin="x")
        bd.add(ref)
        await bd.flush()
        await coffre.ranger(bd, projet.organisation_id, ref.id, CLE)
        bd.add(
            Acces(
                **commun,
                nom="neuve",
                fournisseur="openai",
                type_acces="cle_api",
                modeles=[MODELE],
                secret_ref_id=ref.id,
                service_revision=1,
            )
        )


async def _retirer(fabrique: async_sessionmaker[AsyncSession], _: Coffre) -> None:
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(CleAcces).values(
                retrait_le=datetime.now(UTC), service_revision=CleAcces.service_revision + 1
            )
        )


@pytest.fixture
def postes(tmp_path: Path) -> Iterator[tuple[PosteAvecPasserelle, PosteAvecPasserelle]]:
    """Le poste, et une machine neuve qui a reçu le même `.env`."""
    env = (f"sk-essai-{secrets.token_urlsafe(16)}", Coffre(Fernet.generate_key().decode()))
    poste = PosteAvecPasserelle(tmp_path / "ici", "cles", *env)
    neuf = PosteAvecPasserelle(tmp_path / "ailleurs", "cles-neuf", *env)
    try:
        poste.compose("up", "--detach", "--wait", "postgres", "temporal")
        yield poste, neuf
    finally:
        for p in (poste, neuf):
            p.compose("--profile", "passerelle", "down", "--volumes")


def test_les_cles_ajoutees_depuis_l_interface_reviennent(
    postes: tuple[PosteAvecPasserelle, PosteAvecPasserelle],
) -> None:
    poste, neuf = postes
    racine = Path(__file__).resolve().parents[3]
    poste.lancer(
        sys.executable, "-m", "alembic", "-c", str(racine / "alembic.ini"), "upgrade", "head"
    )
    poste.lancer_passerelle()
    acces = asyncio.run(poste.synchroniser(_ajouter))
    assert acces is not None and (acces.service_faite, acces.service_erreur) == (1, None)
    servi = {nom_gere(acces.id, MODELE)}
    assert asyncio.run(poste.servis()) == servi

    # Passerelle en marche, comme après `make poste` arrêté par Ctrl+C.
    poste.lancer(SCRIPT, "sauvegarder")
    [sauvegarde] = poste.dossiers()
    for base in ("cadence", "litellm"):
        contenu = poste.compose("exec", "-T", "postgres", "pg_dump", "-U", "cadence", "-d", base)
        assert "CREATE TABLE" in contenu and CLE not in contenu

    # Clé retirée après la sauvegarde ; la restauration la rend, et la passerelle avec elle.
    asyncio.run(poste.synchroniser(_retirer))
    assert asyncio.run(poste.servis()) == set()
    poste.lancer(SCRIPT, "restaurer", str(sauvegarde))
    assert asyncio.run(poste.servis()) == servi

    # Machine neuve, même `.env` : la clé se lit, et sert dès le démarrage de la passerelle.
    neuf.lancer(SCRIPT, "restaurer", str(sauvegarde))
    neuf.lancer_passerelle()
    assert asyncio.run(neuf.servis()) == servi
    revenu = asyncio.run(neuf.synchroniser())
    assert revenu is not None and revenu.service_erreur is None
    assert asyncio.run(neuf.servis()) == servi
