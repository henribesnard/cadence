"""Connexion : liste blanche, second facteur, session courte, droits et audit (`spec` § 2.10)."""

import time
import uuid
from urllib.parse import quote_plus

import httpx
import pyotp
import pytest
from fastapi import FastAPI
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.api import client_http, connecter
from cadence.persistance.modeles import Audit, Projet, Utilisateur
from integration.api.conftest import Connexion, autoriser


async def _audit(
    fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> list[tuple[str, str, str]]:
    async with fabrique() as bd:
        lignes = await bd.scalars(
            select(Audit).where(Audit.organisation_id == organisation).order_by(Audit.cree_le)
        )
        return [(a.login, a.action, a.resultat) for a in lignes]


async def test_rappel_oauth_sous_la_racine_du_relais(
    application: FastAPI,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    """P2-8 (pilote réel) : servie avec `root_path=/api` (relais de Vite qui retire le
    préfixe), l'API annonce à GitHub une adresse de retour sous `/api`, relayée par Vite."""
    await autoriser(fabrique, organisation, "porteur")
    transport = httpx.ASGITransport(app=application, root_path="/api")
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost:5173") as client:
        depart = await client.get("/auth/connexion?login=porteur")
    assert depart.status_code == 302
    assert depart.headers["location"].startswith("http://localhost:5173/api/auth/rappel?")


async def test_parcours_complet_puis_moi_et_deconnexion(
    application: FastAPI,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    await autoriser(fabrique, organisation, "porteur")
    async with client_http(application) as client:
        assert (await client.get("/auth/etat")).json()["etape"] == "anonyme"
        depart = await client.get("/auth/connexion?login=porteur")
        assert depart.status_code == 302
        rappel = await client.get(depart.headers["location"])
        assert rappel.status_code == 303
        assert rappel.headers["location"] == "http://tableau.exemple.test/connexion/second-facteur"
        etat = (await client.get("/auth/etat")).json()
        assert etat["etape"] == "second_facteur" and etat["second_facteur_configure"] is False
        # Avant le second facteur, rien n'est accessible.
        assert (await client.get("/projets")).status_code == 401
        inscription = (await client.post("/auth/second-facteur/inscription")).json()
        assert inscription["uri"].startswith("otpauth://totp/Cadence:porteur")
        code = pyotp.TOTP(inscription["secret"]).now()
        assert (await client.post("/auth/second-facteur", json={"code": code})).status_code == 200
        assert (await client.get("/auth/moi")).json() == {
            "login": "porteur",
            "role": "ADMIN",
            "categories": [],
            "suivi_technique": None,
        }
        assert (await client.get("/projets")).status_code == 200
        assert (await client.post("/auth/deconnexion")).status_code == 204
        assert (await client.get("/projets")).status_code == 401
    async with fabrique() as bd:
        utilisateur = await bd.scalar(
            select(Utilisateur).where(Utilisateur.organisation_id == organisation)
        )
    assert utilisateur is not None and utilisateur.totp_chiffre is not None
    assert inscription["secret"] not in utilisateur.totp_chiffre  # chiffré en base
    assert await _audit(fabrique, organisation) == [
        ("porteur", "auth.connexion", "ACCEPTEE"),
        ("porteur", "auth.second_facteur", "ACCEPTEE"),
        ("porteur", "auth.deconnexion", "ACCEPTEE"),
    ]


@pytest.mark.parametrize(
    ("suite", "rendue"),
    [
        ("/plan", "/plan"),
        ("/journal?type=session.*&session=08", "/journal?type=session.*&session=08"),
        ("//ailleurs.exemple.test/plan", None),
        ("/\\\\ailleurs.exemple.test", None),
        ("https://ailleurs.exemple.test/", None),
        ("/plan\r\nX: y", None),
        ("/" + "a" * 500, None),
    ],
)
async def test_retour_a_l_ecran_demande(
    application: FastAPI,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    suite: str,
    rendue: str | None,
) -> None:
    """RL-35 : l'écran demandé avant la connexion revient après GitHub, même après un refus ;
    jamais l'adresse d'un autre site."""
    await autoriser(fabrique, organisation, "porteur")
    tableau = "http://tableau.exemple.test/connexion"
    fin = f"suite={quote_plus(rendue)}" if rendue else ""
    async with client_http(application) as client:

        async def arrivee(**parametres: str) -> str:
            depart = await client.get("/auth/connexion", params=parametres)
            assert depart.status_code == 302
            retour = await client.get(depart.headers["location"])
            assert retour.status_code == 303
            return str(retour.headers["location"])

        refusee = await arrivee(refus="1", suite=suite)
        assert refusee == f"{tableau}?erreur=github" + (f"&{fin}" if fin else "")
        assert await arrivee(login="porteur", suite=suite) == f"{tableau}/second-facteur" + (
            f"?{fin}" if fin else ""
        )
        # Une connexion sans écran demandé n'hérite pas du précédent.
        await client.get("/auth/connexion", params={"login": "porteur", "suite": suite})
        assert await arrivee(login="porteur") == f"{tableau}/second-facteur"


async def test_compte_hors_liste_blanche_refuse(
    application: FastAPI, fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> None:
    async with client_http(application) as client:
        rappel = await client.get("/auth/rappel?login=intrus")
        assert rappel.headers["location"].endswith("/connexion?erreur=non-autorise")
        assert (await client.post("/auth/second-facteur/inscription")).status_code == 401
        assert (
            await client.post("/auth/second-facteur", json={"code": "123456"})
        ).status_code == 401
        refus = await client.get("/auth/rappel?refus=1")
        assert refus.headers["location"].endswith("/connexion?erreur=github")
        # I2 : motif transmis à l'écran (état OAuth incohérent, autorisation refusée).
        etat = await client.get("/auth/rappel?refus=etat")
        assert etat.headers["location"].endswith("/connexion?erreur=etat")
        refuse = await client.get("/auth/rappel?refus=refus")
        assert refuse.headers["location"].endswith("/connexion?erreur=refus")
    assert await _audit(fabrique, organisation) == [
        ("intrus", "auth.connexion", "REFUSEE"),
        ("inconnu", "auth.connexion", "REFUSEE"),
        ("inconnu", "auth.connexion", "REFUSEE"),
        ("inconnu", "auth.connexion", "REFUSEE"),
    ]


async def test_compte_retire_coupe_la_session_ouverte(
    connexion: Connexion, fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> None:
    client = await connexion("porteur")
    assert (await client.get("/projets")).status_code == 200
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Utilisateur)
            .where(Utilisateur.organisation_id == organisation)
            .values(actif=False)
        )
    assert (await client.get("/projets")).status_code == 401


async def test_session_expiree_refusee(
    connexion: Connexion, monkeypatch: pytest.MonkeyPatch, config_api: object
) -> None:
    client = await connexion("porteur")
    assert (await client.get("/projets")).status_code == 200
    plus_tard = time.time() + 31 * 60  # durée de session : 30 minutes par défaut
    monkeypatch.setattr(time, "time", lambda: plus_tard)
    reponse = await client.get("/projets")
    assert reponse.status_code == 401
    assert reponse.json()["detail"] == "Authentification requise : connectez-vous."


async def test_activite_prolonge_la_session_jusqu_a_sa_duree_maximale(
    connexion: Connexion, monkeypatch: pytest.MonkeyPatch
) -> None:
    """I12 : prolongée toutes les 20 minutes, la session dure ; au bout de 12 heures, non."""
    client = await connexion("porteur")
    depart = time.time()
    etat = (await client.get("/auth/etat")).json()
    assert etat["fin_max_le"] > etat["expire_le"] > etat["horloge"]

    def a(minutes: float) -> None:
        monkeypatch.setattr(time, "time", lambda: depart + minutes * 60)

    for minutes in range(20, 720, 20):
        a(minutes)
        assert (await client.post("/auth/prolonger")).status_code == 200, minutes
    fin = (await client.get("/auth/etat")).json()
    assert fin["expire_le"] == fin["fin_max_le"] == etat["fin_max_le"]
    a(719)
    assert (await client.get("/projets")).status_code == 200
    a(721)
    assert (await client.post("/auth/prolonger")).status_code == 401
    assert (await client.get("/projets")).status_code == 401


async def test_lectures_automatiques_ne_prolongent_pas_la_session(
    connexion: Connexion, monkeypatch: pytest.MonkeyPatch
) -> None:
    """I12 : un écran laissé ouvert relit ses données sans fin ; il expire quand même."""
    client = await connexion("porteur")
    depart = time.time()
    for minutes in (10, 20, 29):
        monkeypatch.setattr(time, "time", lambda m=minutes: depart + m * 60)
        for chemin in ("/projets", "/auth/etat", "/sante"):
            reponse = await client.get(chemin)
            assert reponse.status_code == 200 and "set-cookie" not in reponse.headers
    monkeypatch.setattr(time, "time", lambda: depart + 31 * 60)
    assert (await client.get("/projets")).status_code == 401
    assert (await client.post("/auth/prolonger")).status_code == 401


async def test_prolongation_refusee_apres_deconnexion(connexion: Connexion) -> None:
    """Un cookie prolongé en même temps que la déconnexion ne la défait pas."""
    client = await connexion("porteur")
    assert (await client.post("/auth/prolonger")).status_code == 200
    copie = client.cookies["cadence_session"]
    assert (await client.post("/auth/deconnexion")).status_code == 204
    client.cookies.clear()
    entete = {"Cookie": f"cadence_session={copie}"}
    assert (await client.post("/auth/prolonger", headers=entete)).status_code == 401


async def test_code_faux_puis_blocage_apres_cinq_essais(
    application: FastAPI, fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> None:
    await autoriser(fabrique, organisation, "porteur")
    async with client_http(application) as client:
        secret = await connecter(client, "porteur")
        await client.post("/auth/deconnexion")
        await client.get("/auth/rappel?login=porteur")
        faux = str((int(pyotp.TOTP(secret).now()) + 500_000) % 1_000_000).zfill(6)
        restants, messages = [], []
        for _ in range(5):
            reponse = await client.post("/auth/second-facteur", json={"code": faux})
            assert reponse.status_code == 401
            restants.append(reponse.headers["x-cadence-essais-restants"])
            messages.append(reponse.json()["detail"])
        # I4 : nombre d'essais restants, en en-tête et dans le message.
        assert restants == ["4", "3", "2", "1", "0"]
        assert messages[0] == "Code incorrect ou expiré. Il vous reste 4 essais sur quinze minutes."
        assert messages[3] == "Code incorrect ou expiré. Il vous reste 1 essai sur quinze minutes."
        assert messages[4] == (
            "Code incorrect ou expiré. Plus aucun essai : réessayez dans quinze minutes."
        )
        # Le bon code lui-même est refusé pendant quinze minutes, même après une reconnexion.
        await client.get("/auth/rappel?login=porteur")
        bon = pyotp.TOTP(secret).now()
        bloque = await client.post("/auth/second-facteur", json={"code": bon})
        assert bloque.status_code == 429
        assert (await client.get("/projets")).status_code == 401
    audit = await _audit(fabrique, organisation)
    assert audit.count(("porteur", "auth.second_facteur", "REFUSEE")) == 5


async def test_second_facteur_deja_inscrit_non_remplacable(
    application: FastAPI, fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> None:
    await autoriser(fabrique, organisation, "porteur")
    async with client_http(application) as client:
        secret = await connecter(client, "porteur")
        await client.post("/auth/deconnexion")
        await client.get("/auth/rappel?login=porteur")
        # Une session volée à l'étape GitHub ne peut pas imposer son propre secret.
        assert (await client.post("/auth/second-facteur/inscription")).status_code == 409
        await connecter(client, "porteur", secret)
        assert (await client.get("/auth/moi")).status_code == 200


async def test_etape_second_facteur_limitee_dans_le_temps(
    application: FastAPI,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await autoriser(fabrique, organisation, "porteur")
    async with client_http(application) as client:
        await client.get("/auth/rappel?login=porteur")
        plus_tard = time.time() + 6 * 60
        monkeypatch.setattr(time, "time", lambda: plus_tard)
        assert (await client.post("/auth/second-facteur/inscription")).status_code == 401


async def test_relecteur_refuse_sur_les_actions_d_administration(
    connexion: Connexion, fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> None:
    async with fabrique() as bd, bd.begin():
        projet = Projet(organisation_id=organisation, nom="P", depot="exemple/p")
        bd.add(projet)
    relecteur = await connexion("relecteur", role="RELECTEUR", categories=("SECURITE",))
    assert (await relecteur.get(f"/projets/{projet.id}")).status_code == 200  # lecture permise
    for chemin in ("arret-urgence", "pause", "reprendre", "plan/approuver"):
        reponse = await relecteur.post(f"/projets/{projet.id}/{chemin}")
        assert reponse.status_code == 403, chemin
        assert reponse.json()["detail"] == "Action réservée aux administrateurs du projet."
    assert (await relecteur.get("/utilisateurs")).status_code == 403
    assert (await relecteur.post("/projets", json={"nom": "x", "depot": "a/b"})).status_code == 403
    audit = await _audit(fabrique, organisation)
    assert ("relecteur", "POST /projets/{projet_id}/arret-urgence", "REFUSEE") in audit
    async with fabrique() as bd:
        assert (await bd.get(Projet, projet.id)).pause is False  # type: ignore[union-attr]


async def test_audit_en_ajout_seul(
    connexion: Connexion, fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> None:
    await connexion("porteur")
    for ordre in ("UPDATE audit SET login = 'x'", "DELETE FROM audit", "TRUNCATE audit"):
        async with fabrique() as bd:
            with pytest.raises(DBAPIError, match="audit est en ajout seul"):
                await bd.execute(text(ordre))
