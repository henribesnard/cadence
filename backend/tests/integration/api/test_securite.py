"""Correction n° 1 de S-09 : défauts D1, D2 et réserves R1 à R7 de la recette n° 1.

- D1 : un flux SSE ouvert se ferme dès que la session expire, que le compte se déconnecte
  ou qu'il est retiré de la liste blanche (vrai serveur uvicorn, vraie base) ;
- D2 : des codes faux envoyés en parallèle ne dépassent pas le plafond de cinq ;
- R1 : un code TOTP ne sert qu'une fois ; R2 : la déconnexion révoque le cookie côté
  serveur ; R3 : fiche de passe et escalades masquées ; R4 : taille du webhook contrôlée
  avant lecture ; R5 : nombre de flux plafonné ; R6 : identité rattachée à l'identifiant
  numérique GitHub ; R7 : requêtes d'une autre origine refusées, connexion ratée sans
  déconnexion.
"""

import asyncio
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from decimal import Decimal

import httpx
import pyotp
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.api import FauxPilote, application_de_test, client_http, connecter
from cadence.api.routes import journal as routes_journal
from cadence.api.routes import systeme
from cadence.config import Configuration
from cadence.persistance.modeles import Audit, Escalade, Passe, Projet, Session, Utilisateur
from cadence.persistance.repositories import JournalRepository
from integration.api.conftest import Serveur, autoriser

JETON_FACTICE = "ghp_" + "A" * 36
"""Forme d'un jeton GitHub (motif masqué), assemblée à l'exécution : aucune vraie valeur."""


# --- Aides -----------------------------------------------------------------------------------


@pytest.fixture
async def projet(fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID) -> uuid.UUID:
    async with fabrique() as bd, bd.begin():
        ligne = Projet(organisation_id=organisation, nom="Sécurité", depot="exemple/securite")
        bd.add(ligne)
    return ligne.id


async def _ecrire(
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet: uuid.UUID,
    type_: str,
) -> None:
    async with fabrique() as bd, bd.begin():
        await JournalRepository(bd, organisation).ajouter(projet, type_, "orchestrateur")


@asynccontextmanager
async def flux_brut(
    serveur: Serveur, cookie: str, projet: uuid.UUID
) -> AsyncIterator[tuple[asyncio.Queue[str], asyncio.Task[None]]]:
    """Lit les types d'événements reçus ; la tâche se termine quand le serveur ferme le flux."""
    recus: asyncio.Queue[str] = asyncio.Queue()
    pret = asyncio.Event()

    async def lire() -> None:
        async with (
            httpx.AsyncClient(base_url=serveur.url, timeout=30) as client,
            client.stream(
                "GET",
                f"/projets/{projet}/evenements",
                headers={"Cookie": f"cadence_session={cookie}"},
            ) as reponse,
        ):
            assert reponse.status_code == 200, await reponse.aread()
            pret.set()
            async for ligne in reponse.aiter_lines():
                if ligne.startswith("event: "):
                    await recus.put(ligne.removeprefix("event: "))

    tache = asyncio.create_task(lire())
    await asyncio.wait_for(pret.wait(), 10)
    await asyncio.sleep(0.2)
    try:
        yield recus, tache
    finally:
        if not tache.done():
            tache.cancel()
        await asyncio.gather(tache, return_exceptions=True)


def _cookie(client: httpx.AsyncClient) -> str:
    valeur = client.cookies.get("cadence_session")
    assert valeur is not None
    return valeur


async def _refus_2fa(fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID) -> int:
    async with fabrique() as bd:
        nombre = await bd.scalar(
            select(func.count()).where(
                Audit.organisation_id == organisation,
                Audit.action == "auth.second_facteur",
                Audit.resultat == "REFUSEE",
            )
        )
    return int(nombre or 0)


# --- D1 : flux SSE fermé dès que l'autorisation tombe ----------------------------------------


async def test_flux_ferme_quand_le_compte_est_retire(
    serveur: Serveur,
    admin: httpx.AsyncClient,
    projet: uuid.UUID,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    async with flux_brut(serveur, _cookie(admin), projet) as (recus, tache):
        await _ecrire(fabrique, organisation, projet, "avant.retrait")
        assert await asyncio.wait_for(recus.get(), 5) == "avant.retrait"
        async with fabrique() as bd, bd.begin():
            await bd.execute(
                update(Utilisateur)
                .where(Utilisateur.organisation_id == organisation)
                .values(actif=False)
            )
        await _ecrire(fabrique, organisation, projet, "apres.retrait")
        await asyncio.wait_for(tache, 5)  # le serveur a fermé le flux
    assert recus.empty()  # rien reçu après le retrait


async def test_flux_ferme_quand_la_session_expire(
    serveur: Serveur,
    admin: httpx.AsyncClient,
    projet: uuid.UUID,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with flux_brut(serveur, _cookie(admin), projet) as (recus, tache):
        await _ecrire(fabrique, organisation, projet, "avant.expiration")
        assert await asyncio.wait_for(recus.get(), 5) == "avant.expiration"
        plus_tard = time.time() + 31 * 60  # durée de session : 30 minutes
        monkeypatch.setattr(time, "time", lambda: plus_tard)
        await _ecrire(fabrique, organisation, projet, "apres.expiration")
        await asyncio.wait_for(tache, 5)
    assert recus.empty()


async def test_flux_ferme_a_la_deconnexion_et_cookie_revoque(
    serveur: Serveur,
    admin: httpx.AsyncClient,
    projet: uuid.UUID,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    copie = _cookie(admin)
    async with flux_brut(serveur, copie, projet) as (recus, tache):
        assert (await admin.post("/auth/deconnexion")).status_code == 204
        await _ecrire(fabrique, organisation, projet, "apres.deconnexion")
        await asyncio.wait_for(tache, 5)
    assert recus.empty()
    # R2 : la copie du cookie gardée avant la déconnexion ne vaut plus rien.
    async with httpx.AsyncClient(base_url=serveur.url) as client:
        reponse = await client.get("/projets", headers={"Cookie": f"cadence_session={copie}"})
    assert reponse.status_code == 401


# --- D2 : plafond des codes faux sous concurrence ---------------------------------------------


@pytest.mark.parametrize("paralleles", [20, 60])
async def test_codes_faux_en_parallele_plafonnes_a_cinq(
    application: FastAPI,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    paralleles: int,
) -> None:
    await autoriser(fabrique, organisation, "porteur")
    async with client_http(application) as client:
        secret = await connecter(client, "porteur")
        await client.post("/auth/deconnexion")
        await client.get("/auth/rappel?login=porteur")
        bons = {pyotp.TOTP(secret).at(time.time() + d) for d in (-30, 0, 30)}
        faux = next(f"{n:06d}" for n in range(1_000_000) if f"{n:06d}" not in bons)
        reponses = await asyncio.gather(
            *(client.post("/auth/second-facteur", json={"code": faux}) for _ in range(paralleles))
        )
    codes = sorted(r.status_code for r in reponses)
    assert codes.count(401) == 5, codes
    assert codes.count(429) == paralleles - 5
    assert await _refus_2fa(fabrique, organisation) == 5  # au plus cinq codes évalués


# --- R1 : code à usage unique ------------------------------------------------------------


async def test_code_totp_non_rejouable(
    application: FastAPI, fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> None:
    await autoriser(fabrique, organisation, "porteur")
    async with client_http(application) as client:
        secret = await connecter(client, "porteur")
        code = pyotp.TOTP(secret).at(time.time() + 30)
        await client.post("/auth/deconnexion")
        await client.get("/auth/rappel?login=porteur")
        assert (await client.post("/auth/second-facteur", json={"code": code})).status_code == 200
        await client.post("/auth/deconnexion")
        await client.get("/auth/rappel?login=porteur")
        rejeu = await client.post("/auth/second-facteur", json={"code": code})
        assert rejeu.status_code == 401
    async with fabrique() as bd:
        motifs = list(
            await bd.scalars(
                select(Audit.donnees).where(
                    Audit.organisation_id == organisation, Audit.resultat == "REFUSEE"
                )
            )
        )
    assert motifs == [{"motif": "code déjà utilisé"}]


# --- R3 : fiche de passe et escalades masquées -----------------------------------------------


async def test_fiche_de_passe_et_escalade_masquees(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    async with fabrique() as bd, bd.begin():
        session = Session(organisation_id=organisation, projet_id=projet, numero="01", nom="S")
        bd.add(session)
        await bd.flush()
        passe = Passe(
            organisation_id=organisation,
            session_id=session.id,
            numero=1,
            type="DEVELOPPEMENT",
            cout_eur=Decimal(0),
            prompt=f"Utilise {JETON_FACTICE}",
            compte_rendu={"notes": [f"jeton : {JETON_FACTICE}"]},
            motif_echec=f"TOKEN={JETON_FACTICE}",
        )
        escalade = Escalade(
            organisation_id=organisation,
            projet_id=projet,
            categorie="SECURITE",
            question=f"Faut-il révoquer {JETON_FACTICE} ?",
            options=[f"Oui, révoquer {JETON_FACTICE}", "Non"],
        )
        bd.add_all([passe, escalade])
    fiche = await admin.get(f"/passes/{passe.id}")
    session_lue = await admin.get(f"/sessions/{session.id}")
    liste = await admin.get("/escalades")
    detail = await admin.get(f"/escalades/{escalade.id}")
    for reponse in (fiche, session_lue, liste, detail):
        assert reponse.status_code == 200
        assert JETON_FACTICE not in reponse.text
        assert "[valeur masquée]" in reponse.text


# --- R4 : webhook borné avant lecture ----------------------------------------------------


async def test_webhook_trop_gros_refuse_sans_lecture(
    admin: httpx.AsyncClient, pilote: FauxPilote, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(systeme, "TAILLE_MAX_WEBHOOK", 1024)
    annonce = await admin.post(
        "/webhooks/github", content=b"x" * 2048, headers={"X-GitHub-Delivery": "a"}
    )
    assert annonce.status_code == 413

    async def morceaux() -> AsyncIterator[bytes]:  # sans Content-Length
        for _ in range(4):
            yield b"y" * 512

    par_morceaux = await admin.post("/webhooks/github", content=morceaux())
    assert par_morceaux.status_code == 413
    correct = await admin.post(
        "/webhooks/github", content=b"{}", headers={"X-GitHub-Delivery": "b"}
    )
    assert correct.status_code == 202
    assert [a[1] for a in pilote.appels] == ["b"]


# --- R5 : nombre de flux plafonné --------------------------------------------------------


async def test_nombre_de_flux_par_compte_plafonne(
    serveur: Serveur, admin: httpx.AsyncClient, projet: uuid.UUID
) -> None:
    cookie = _cookie(admin)
    async with AsyncExitStack() as pile:
        premier = AsyncExitStack()
        await premier.enter_async_context(flux_brut(serveur, cookie, projet))
        for _ in range(routes_journal.FLUX_MAX_PAR_UTILISATEUR - 1):
            await pile.enter_async_context(flux_brut(serveur, cookie, projet))
        async with httpx.AsyncClient(base_url=serveur.url) as client:
            refus = await client.get(
                f"/projets/{projet}/evenements", headers={"Cookie": f"cadence_session={cookie}"}
            )
        assert refus.status_code == 429
        await premier.aclose()  # un onglet fermé libère sa place
        await asyncio.sleep(0.5)
        async with flux_brut(serveur, cookie, projet):
            pass


# --- R6 : identifiant numérique GitHub -------------------------------------------------


async def test_identite_rattachee_a_l_identifiant_numerique(
    application: FastAPI, fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> None:
    await autoriser(fabrique, organisation, "Porteur")
    async with client_http(application) as client:
        # Première connexion : login comparé sans la casse, identifiant 42 rattaché.
        rappel = await client.get("/auth/rappel?login=porteur&id=42")
        assert rappel.headers["location"].endswith("/connexion/second-facteur")
        # Le compte GitHub 42 a changé de login : il est toujours reconnu.
        renomme = await client.get("/auth/rappel?login=nouveau-nom&id=42")
        assert renomme.headers["location"].endswith("/connexion/second-facteur")
        # Un autre compte qui reprend l'ancien login n'est pas reconnu.
        usurpe = await client.get("/auth/rappel?login=Porteur&id=99")
        assert usurpe.headers["location"].endswith("/connexion?erreur=non-autorise")
    async with fabrique() as bd:
        github_id = await bd.scalar(
            select(Utilisateur.github_id).where(Utilisateur.organisation_id == organisation)
        )
    assert github_id == 42


# --- R7 : falsification de requête et liens tiers ----------------------------------------


async def test_requete_d_une_autre_origine_refusee(
    admin: httpx.AsyncClient, projet: uuid.UUID, pilote: FauxPilote
) -> None:
    for entete in (
        {"Origin": "https://malveillant.test"},
        {"Referer": "https://malveillant.test/page"},
    ):
        refus = await admin.post(f"/projets/{projet}/pause", headers=entete)
        assert refus.status_code == 403
        assert (await admin.post("/auth/deconnexion", headers=entete)).status_code == 403
    assert pilote.appels == []
    assert (await admin.get("/auth/moi")).status_code == 200  # toujours connecté
    tableau = await admin.post(
        f"/projets/{projet}/pause", headers={"Origin": "http://tableau.exemple.test"}
    )
    assert tableau.status_code == 200
    meme = await admin.post(
        f"/projets/{projet}/reprendre", headers={"Origin": "http://api.exemple.test"}
    )
    assert meme.status_code == 200


async def test_lien_tiers_vers_la_connexion_ne_deconnecte_pas(admin: httpx.AsyncClient) -> None:
    assert (await admin.get("/auth/connexion?login=x")).status_code == 302
    assert (await admin.get("/auth/rappel?refus=1")).status_code == 303
    assert (await admin.get("/auth/moi")).status_code == 200


@pytest.mark.parametrize(
    ("depart", "regle", "arrivee"),
    [
        ("127.0.0.1:5173", "http://localhost:5173", "http://localhost:5173/auth/connexion"),
        ("localhost:5173", "http://127.0.0.1:5173", "http://127.0.0.1:5173/auth/connexion"),
        # Déjà la bonne adresse, ou un nom qui n'est pas celui du poste : la connexion démarre.
        ("localhost:5173", "http://localhost:5173", None),
        ("api.exemple.test", "http://tableau.exemple.test", None),
        ("127.0.0.1:5173", "http://tableau.exemple.test", None),
        # API appelée directement, sur son propre port.
        ("127.0.0.1:8000", "http://localhost:5173", None),
    ],
)
async def test_connexion_par_un_autre_nom_du_poste(
    config_api: Configuration,
    fabrique: async_sessionmaker[AsyncSession],
    pilote: FauxPilote,
    organisation: uuid.UUID,
    depart: str,
    regle: str,
    arrivee: str | None,
) -> None:
    """RP-9 : ouvert sur `127.0.0.1`, Cadence repart de l'adresse connue de GitHub."""
    assert Configuration.model_fields["dashboard_url"].default == "http://localhost:5173"
    configuration = config_api.model_copy(update={"dashboard_url": regle})
    application = application_de_test(configuration, fabrique, pilote)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application), base_url=f"http://{depart}"
    ) as client:
        reponse = await client.get("/auth/connexion?login=x")
    assert reponse.status_code == (303 if arrivee else 302)
    assert arrivee is None or reponse.headers["location"] == arrivee
    if arrivee is not None:  # RL-35 : l'écran demandé suit le changement de nom
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url=f"http://{depart}"
        ) as client:
            reponse = await client.get("/auth/connexion?login=x&suite=/plan")
            etranger = await client.get("/auth/connexion?suite=//autre.exemple.test")
        assert reponse.headers["location"] == f"{arrivee}?suite=%2Fplan"
        assert etranger.headers["location"] == arrivee
        # L6-11 : l'écran demandé s'ouvre bien à la fin, à l'adresse d'arrivée.
        await autoriser(fabrique, organisation, "x")
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url=regle
        ) as client:
            github = await client.get(f"{reponse.headers['location']}&login=x")
            assert github.status_code == 302
            retour = await client.get(github.headers["location"])
        assert retour.headers["location"] == f"{regle}/connexion/second-facteur?suite=%2Fplan"
