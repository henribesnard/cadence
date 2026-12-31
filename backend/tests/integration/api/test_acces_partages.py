"""Réutiliser une clé d'un projet à l'autre (session 38) : partage, cloisonnement, secret."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select, text, update

from aides.api import FauxPilote
from cadence.catalogue.sources import ModeleDecouvert
from cadence.catalogue.veille import comparer, etat_en_json
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    Acces,
    Agent,
    CleAcces,
    Cout,
    Evenement,
    ListeModeles,
    Projet,
    SecretRef,
    SecretValeur,
    Session,
)
from integration.api.conftest import Connexion
from integration.api.test_fournisseurs import (  # noqa: F401 (fixtures)
    AUTRE_CLE,
    CLE,
    Fabrique,
    Fournisseur,
    _projet,
    application,
    corps,
    fournisseur,
    passerelle,
    projet,
    tarif,
)

D = Decimal
JETON = "essai-jeton-s38-k7m2"


async def cle_api(admin: httpx.AsyncClient, projet_id: uuid.UUID, **autres: Any) -> dict[str, Any]:
    reponse = await admin.post(f"/projets/{projet_id}/acces-cle", json=corps(**autres))
    assert reponse.status_code == 201, reponse.text
    return dict(reponse.json())


async def abonnement(admin: httpx.AsyncClient, projet_id: uuid.UUID, **v: Any) -> dict[str, Any]:
    saisie = {
        "nom": "claude",
        "fournisseur": "anthropic",
        "type_acces": "abonnement",
        "modeles": ["opus-x"],
        "valeur": JETON,
        **v,
    }
    reponse = await admin.post(f"/projets/{projet_id}/acces", json=saisie)
    assert reponse.status_code == 201, reponse.text
    return dict(reponse.json())


async def reutiliser(
    admin: httpx.AsyncClient, projet_id: uuid.UUID, cle_id: str, **v: Any
) -> httpx.Response:
    return await admin.post(
        f"/projets/{projet_id}/acces/reutilisation", json={"cle_id": cle_id, **v}
    )


async def acces_de(admin: httpx.AsyncClient, projet_id: uuid.UUID) -> dict[str, dict[str, Any]]:
    return {a["nom"]: a for a in (await admin.get(f"/projets/{projet_id}/acces")).json()}


async def journal(fabrique: Fabrique, projet_id: uuid.UUID) -> list[str]:
    async with fabrique() as bd:
        return list(
            await bd.scalars(
                select(Evenement.type)
                .where(Evenement.projet_id == projet_id)
                .order_by(Evenement.cree_le, Evenement.id)
            )
        )


@pytest.fixture
async def second(fabrique: Fabrique, organisation: uuid.UUID) -> uuid.UUID:
    return await _projet(fabrique, organisation, "Second")


async def test_un_second_projet_reprend_cle_et_abonnement_sans_rien_ressaisir(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    second: uuid.UUID,
    pilote: FauxPilote,
) -> None:
    """Critère 1 : modèles et tarifs repris ; la limite mensuelle est propre au projet."""
    cle, abo = await cle_api(admin, projet), await abonnement(admin, projet)
    listees = {c["nom"]: c for c in (await admin.get("/acces")).json()}
    assert set(listees) == {"openai", "claude"}
    assert listees["openai"]["fournisseur_nom"] == "OpenAI"
    assert listees["openai"]["projets"] == [{"id": str(projet), "nom": "Jouet", "archive": False}]
    assert listees["openai"]["etat"]["etat"]
    assert await acces_de(admin, second) == {}  # rien n'est partagé d'office

    pilote.appels.clear()
    repris = await reutiliser(admin, second, cle["cle_id"], plafond_mensuel_eur="5.00")
    assert repris.status_code == 201, repris.text
    lu = repris.json()
    assert (lu["nom"], lu["modeles"], lu["plafond_mensuel_eur"]) == ("openai", ["modele-a"], "5.00")
    assert lu["cle_enregistree"] and lu["cle_id"] == cle["cle_id"] and lu["id"] != cle["id"]
    assert [p["nom"] for p in lu["autres_projets"]] == ["Jouet"]
    assert ("synchro",) in pilote.appels
    assert (await reutiliser(admin, second, abo["cle_id"])).status_code == 201

    siens = await acces_de(admin, second)
    assert siens["claude"]["modeles"] == ["opus-x"]
    tarifs = (await admin.get(f"/projets/{second}/acces/{lu['id']}/tarifs")).json()
    assert tarifs["modeles"][0]["actuel"]["origine"] == "CONFIRME"
    # La limite du premier projet n'a pas bougé.
    assert (await acces_de(admin, projet))["openai"]["plafond_mensuel_eur"] == "20.00"
    assert (await reutiliser(admin, second, cle["cle_id"])).status_code == 409


async def test_creation_d_un_projet_avec_ses_acces(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    fabrique: Fabrique,
) -> None:
    """Critère 6 : choisis à la création, dans la même transaction ; aucun d'office."""
    cle = await cle_api(admin, projet)
    demande = {"nom": "Neuf", "depot": "exemple/neuf"}
    inconnue = {"acces": [{"cle_id": str(uuid.uuid4())}]}
    assert (await admin.post("/projets", json={**demande, **inconnue})).status_code == 404
    async with fabrique() as bd:
        assert await bd.scalar(select(Projet.id).where(Projet.depot == "exemple/neuf")) is None
    choix = [{"cle_id": cle["cle_id"], "plafond_mensuel_eur": "7.00"}]
    cree = await admin.post("/projets", json={**demande, "acces": choix})
    assert cree.status_code == 201, cree.text
    siens = await acces_de(admin, cree.json()["id"])
    assert siens["openai"]["plafond_mensuel_eur"] == "7.00"
    sans = await admin.post("/projets", json={"nom": "Vide", "depot": "exemple/vide"})
    assert await acces_de(admin, sans.json()["id"]) == {}


async def test_remplacer_puis_revoquer_vaut_pour_tous(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    second: uuid.UUID,
    fabrique: Fabrique,
    pilote: FauxPilote,
) -> None:
    """Critère 2, côté API : une seule valeur au coffre, un seul état, chaque projet prévenu."""
    cle, abo = await cle_api(admin, projet), await abonnement(admin, projet)
    ici = (await reutiliser(admin, second, cle["cle_id"])).json()
    ici_abo = (await reutiliser(admin, second, abo["cle_id"])).json()
    async with fabrique() as bd:
        avant = await bd.get_one(CleAcces, uuid.UUID(cle["cle_id"]))
        revision, ref = avant.service_revision, avant.secret_ref_id
    remplace = await admin.put(
        f"/projets/{second}/acces/{ici['id']}/cle", json={"valeur": AUTRE_CLE}
    )
    assert remplace.status_code == 200, remplace.text
    async with fabrique() as bd:
        apres = await bd.get_one(CleAcces, uuid.UUID(cle["cle_id"]))
        assert (apres.secret_ref_id, apres.service_revision) == (ref, (revision or 0) + 1)

    pilote.appels.clear()
    for depuis, acces_id, nom in ((projet, cle["id"], "openai"), (second, ici_abo["id"], "claude")):
        assert (await admin.delete(f"/projets/{depuis}/acces/{acces_id}/cle")).status_code == 200
        for p in (projet, second):
            lu = (await acces_de(admin, p))[nom]
            assert lu["revoquee"] and not lu["cle_enregistree"]
            assert lu["etat"]["etat"] == "PAS_EN_SERVICE"
    prevenus = {str(p) for p in (projet, second) if any(str(p) in str(a) for a in pilote.appels)}
    assert prevenus == {str(projet), str(second)}
    for p in (projet, second):
        types = await journal(fabrique, p)
        assert types.count("humain.acces.cle_revoquee") == 2
        assert "humain.acces.cle_enregistree" in types
    # Révoquée : plus personne ne peut la choisir.
    assert (await admin.get("/acces")).json() == []
    tiers = await _projet(fabrique, (await _organisation(fabrique, projet)), "Tiers")
    assert (await reutiliser(admin, tiers, cle["cle_id"])).status_code == 409

    # Un nouveau jeton remet l'abonnement en service partout, sans celui du serveur.
    corps_cle = {"valeur": JETON + "-neuf"}
    neuf = await admin.put(f"/projets/{projet}/acces/{abo['id']}/cle", json=corps_cle)
    assert neuf.status_code == 200 and not neuf.json()["revoquee"]
    assert not (await acces_de(admin, second))["claude"]["revoquee"]


async def _organisation(fabrique: Fabrique, projet_id: uuid.UUID) -> uuid.UUID:
    async with fabrique() as bd:
        return (await bd.get_one(Projet, projet_id)).organisation_id


async def test_abonnement_du_serveur_revoque_ou_remplace(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    fabrique: Fabrique,
) -> None:
    """Un abonnement d'avant la mise à jour garde le jeton du serveur, jusqu'au remplacement ; le
    révoquer l'arrête même si le coffre n'a rien de lui."""
    organisation = await _organisation(fabrique, projet)
    async with fabrique() as bd, bd.begin():
        acces = Acces(
            organisation_id=organisation,
            projet_id=projet,
            nom="vibe",
            fournisseur="mistral",
            type_acces="abonnement",
            modeles=["m"],
        )
        acces.cle.jeton_serveur = True
        bd.add(acces)
        await bd.flush()
        chemin = f"/projets/{projet}/acces/{acces.id}/cle"
    assert (await acces_de(admin, projet))["vibe"]["jeton_serveur"]
    assert [c["nom"] for c in (await admin.get("/acces")).json()] == ["vibe"]
    assert (await admin.delete(chemin)).status_code == 200
    assert (await admin.delete(chemin)).status_code == 409  # déjà révoqué
    assert (await acces_de(admin, projet))["vibe"]["etat"]["etat"] == "PAS_EN_SERVICE"
    remplace = await admin.put(chemin, json={"valeur": JETON})
    assert not remplace.json()["jeton_serveur"] and not remplace.json()["revoquee"]


async def test_retirer_ne_touche_pas_les_autres_et_se_reprend(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    second: uuid.UUID,
    organisation: uuid.UUID,
    fabrique: Fabrique,
) -> None:
    cle = await cle_api(admin, projet)
    ici = (await reutiliser(admin, second, cle["cle_id"], plafond_mensuel_eur="5.00")).json()
    async with fabrique() as bd, bd.begin():
        bd.add(
            Cout(
                organisation_id=organisation,
                projet_id=second,
                acces_id=uuid.UUID(ici["id"]),
                fournisseur="openai",
                source="MESURE",
                montant_eur=D(1),
            )
        )
        agent = (
            await bd.scalars(select(Agent).where(Agent.organisation_id == organisation))
        ).first()
        assert agent is not None
        session = Session(
            organisation_id=organisation,
            projet_id=second,
            numero="01",
            nom="s",
            modele_impose=agent.id,
        )
        bd.add(session)
        await bd.flush()
        session_id = session.id
    chemin = f"/projets/{second}/acces/{ici['id']}"
    impose = await admin.delete(chemin)
    assert impose.status_code == 409 and "session 01" in impose.json()["detail"]
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Session).where(Session.id == session_id).values(modele_impose=None))
    assert (await admin.delete(chemin)).status_code == 204
    assert (await admin.delete(chemin)).status_code == 404
    assert await acces_de(admin, second) == {}
    premier = (await acces_de(admin, projet))["openai"]
    assert premier["cle_enregistree"] and premier["autres_projets"] == []
    assert "humain.acces.retire" not in await journal(fabrique, projet)
    # Repris : le même accès revient, ses dépenses avec lui, et sa nouvelle limite.
    repris = (await reutiliser(admin, second, cle["cle_id"], plafond_mensuel_eur="9.00")).json()
    assert (repris["id"], repris["plafond_mensuel_eur"]) == (ici["id"], "9.00")


async def test_cle_du_dernier_projet_reste_reutilisable(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    second: uuid.UUID,
    fabrique: Fabrique,
) -> None:
    """Retirée de tous ses projets, elle garde ses modèles ; la passerelle la réapprend."""
    cle = await cle_api(admin, projet)
    assert (await admin.delete(f"/projets/{projet}/acces/{cle['id']}")).status_code == 204
    (listee,) = (await admin.get("/acces")).json()
    assert (listee["projets"], listee["modeles"]) == ([], ["modele-a"])
    async with fabrique() as bd:
        avant = (await bd.get_one(CleAcces, uuid.UUID(cle["cle_id"]))).service_revision
    repris = await reutiliser(admin, second, cle["cle_id"])
    assert repris.json()["modeles"] == ["modele-a"]
    async with fabrique() as bd:
        apres = (await bd.get_one(CleAcces, uuid.UUID(cle["cle_id"]))).service_revision
    assert apres == (avant or 0) + 1


async def test_projet_archive_et_noms_deja_pris(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    second: uuid.UUID,
    fournisseur: Fournisseur,  # noqa: F811
    fabrique: Fabrique,
) -> None:
    cle = await cle_api(admin, projet)
    async with fabrique() as bd, bd.begin():
        ligne = await bd.get_one(Projet, projet)
        ligne.archive_le, ligne.archive_par = datetime.now(UTC), "porteur"
    (listee,) = (await admin.get("/acces")).json()
    assert listee["projets"][0]["archive"]
    # Même nom, autre modèle : la clé reprise porte un numéro.
    await cle_api(admin, second, modeles=["modele-b"], tarifs=[tarif("modele-b")])
    repris = await reutiliser(admin, second, cle["cle_id"])
    assert (repris.status_code, repris.json()["nom"]) == (201, "openai-2")
    # Un modèle déjà servi par un autre accès du projet y reste : rien à reprendre.
    tiers = await _projet(fabrique, await _organisation(fabrique, projet), "Tiers")
    await cle_api(admin, tiers, nom="autre")
    refus = await reutiliser(admin, tiers, cle["cle_id"])
    assert refus.status_code == 409 and "« autre »" in refus.json()["detail"]


async def test_limites_de_la_cle_communes_et_part_du_projet(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    second: uuid.UUID,
    organisation: uuid.UUID,
    fabrique: Fabrique,
    pilote: FauxPilote,
) -> None:
    """Critère 3, côté écran : le seuil compte la somme, chaque projet lit sa part."""
    abo = await abonnement(admin, projet)
    ici = (await reutiliser(admin, second, abo["cle_id"])).json()
    pilote.appels.clear()
    quota = {"unite": "usd_cli", "limite": "10", "fenetre": "SEMAINE", "nb": 1, "arret": "90"}
    regle = await admin.patch(f"/projets/{projet}/acces/{abo['id']}", json={"quotas": [quota]})
    assert regle.status_code == 200, regle.text
    assert any(str(second) in str(a) for a in pilote.appels)
    assert "humain.acces.limites_de_la_cle" in await journal(fabrique, second)
    async with fabrique() as bd, bd.begin():
        for p, a, quantite in ((projet, abo["id"], D(4)), (second, ici["id"], D("5.5"))):
            bd.add(
                Cout(
                    organisation_id=organisation,
                    projet_id=p,
                    acces_id=uuid.UUID(a),
                    fournisseur="anthropic",
                    modele="opus-x",
                    source="MESURE",
                    unite="usd_cli",
                    quantite=quantite,
                    montant_eur=D(0),
                )
            )
    for p, part in ((projet, D(4)), (second, D("5.5"))):
        (lu,) = (await admin.get(f"/projets/{p}/consommation")).json()
        (jauge,) = lu["jauges"]
        assert (D(jauge["consomme"]), D(jauge["quantite_projet"])) == (D("9.5"), part)
        assert jauge["partagee"] and jauge["atteinte"] and lu["arrets"]
        assert (await acces_de(admin, p))["claude"]["etat"]["etat"] == "LIMITE_ATTEINTE"
    # Une limite sur un modèle que seul l'autre projet sert reste acceptée.
    ajout = {"quotas": [{**quota, "modele": "opus-x"}]}
    assert (
        await admin.patch(f"/projets/{second}/acces/{ici['id']}", json=ajout)
    ).status_code == 200


@pytest.mark.parametrize("role", ["RELECTEUR"])
async def test_seul_un_administrateur_choisit(
    connexion: Connexion,
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    second: uuid.UUID,
    role: str,
) -> None:
    cle = await cle_api(admin, projet)
    autre = await connexion("autre", role=role)
    assert (await autre.get("/acces")).status_code == 200
    assert (await reutiliser(autre, second, cle["cle_id"])).status_code == 403
    assert (await autre.delete(f"/projets/{projet}/acces/{cle['id']}")).status_code == 403


async def test_cloisonnement_entre_projets_et_organisations(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    second: uuid.UUID,
    fabrique: Fabrique,
) -> None:
    """Critère 4 : l'accès d'un autre projet ne s'atteint pas par celui-ci ; la clé d'une autre
    organisation n'existe pas, et la base elle-même refuse de la rattacher."""
    cle = await cle_api(admin, projet)
    ailleurs = f"/projets/{second}/acces/{cle['id']}"
    for reponse in (
        await admin.delete(ailleurs),
        await admin.delete(f"{ailleurs}/cle"),
        await admin.put(f"{ailleurs}/cle", json={"valeur": AUTRE_CLE}),
        await admin.post(f"{ailleurs}/cle/tester"),
        await admin.patch(ailleurs, json={"plafond_mensuel_eur": "1"}),
        await admin.get(f"{ailleurs}/tarifs"),
    ):
        assert reponse.status_code == 404
    etrangere = uuid7()
    async with fabrique() as bd, bd.begin():
        autre = uuid.uuid4()
        chez_eux = Projet(organisation_id=autre, nom="Ailleurs", depot="autre/depot")
        bd.add(chez_eux)
        await bd.flush()
        bd.add(
            Acces(
                id=etrangere,
                organisation_id=autre,
                projet_id=chez_eux.id,
                nom="ailleurs",
                fournisseur="openai",
                type_acces="cle_api",
                modeles=["modele-a"],
            )
        )
    assert "ailleurs" not in (await admin.get("/acces")).text
    assert (await reutiliser(admin, second, str(etrangere))).status_code == 404
    organisation = await _organisation(fabrique, second)
    async with fabrique() as bd:
        with pytest.raises(Exception, match="fk_acces_cle_id_cle_acces"):
            await bd.execute(
                text(
                    "INSERT INTO acces (id, organisation_id, projet_id, nom, fournisseur, "
                    "type_acces, cle_id) VALUES (gen_random_uuid(), :o, :p, 'x', 'openai', "
                    "'cle_api', :c)"
                ),
                {"o": organisation, "p": second, "c": etrangere},
            )


async def test_aucune_valeur_rendue_ni_consignee(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    second: uuid.UUID,
    fabrique: Fabrique,
    organisation: uuid.UUID,
) -> None:
    cle, abo = await cle_api(admin, projet), await abonnement(admin, projet)
    textes = [(await reutiliser(admin, second, c["cle_id"])).text for c in (cle, abo)]
    textes += [
        (await admin.get(c)).text
        for c in ("/acces", f"/projets/{second}/acces", f"/projets/{second}/secrets")
    ]
    noms = {s["nom"] for s in (await admin.get(f"/projets/{second}/secrets")).json()}
    assert noms == {"acces/openai", "acces/claude"}
    async with fabrique() as bd:
        for table in ("evenement", "audit", "acces", "cle_acces", "secret_ref", "secret_valeur"):
            lignes = await bd.scalars(text(f'SELECT row_to_json(t)::text FROM "{table}" t'))  # noqa: S608
            textes += lignes.all()
        # Une seule valeur chiffrée par clé, quel que soit le nombre de projets.
        refs = await bd.scalars(
            select(SecretValeur.id)
            .join(SecretRef, SecretRef.id == SecretValeur.secret_ref_id)
            .where(SecretRef.organisation_id == organisation)
        )
        assert len(refs.all()) == 2
    assert CLE not in "".join(textes) and JETON not in "".join(textes)


async def test_registres_de_paquets_du_projet(
    connexion: Connexion,
    projet: uuid.UUID,  # noqa: F811
    pilote: FauxPilote,
) -> None:
    """Le réglage du serveur vaut tant que rien n'est choisi ; un écran d'avant ne l'efface pas."""
    admin = await connexion("admin")
    lus = (await admin.get(f"/projets/{projet}/reglages")).json()
    assert (lus["registres_paquets"], lus["registres_du_serveur"]) == (None, ["pypi"])
    saisie = {k: v for k, v in lus.items() if k != "registres_du_serveur"}
    ouvert = await admin.put(
        f"/projets/{projet}/reglages", json={**saisie, "registres_paquets": ["npm"]}
    )
    assert ouvert.status_code in (200, 202), ouvert.text
    del saisie["registres_paquets"]
    await admin.put(f"/projets/{projet}/reglages", json=saisie)
    lus = (await admin.get(f"/projets/{projet}/reglages")).json()
    assert lus["registres_paquets"] == ["npm"]
    refus = await admin.put(
        f"/projets/{projet}/reglages", json={**saisie, "registres_paquets": ["ailleurs.test"]}
    )
    assert refus.status_code == 422


async def test_derniere_version_de_main(
    connexion: Connexion,
    projet: uuid.UUID,  # noqa: F811
    pilote: FauxPilote,
) -> None:
    admin = await connexion("admin")
    adresse = f"/projets/{projet}/specification/main"
    lue = (await admin.get(adresse)).json()
    assert (lue["etat"], lue["commit_sha"], lue["controles"]) == ("LUE", "a" * 40, "PRETS")
    assert lue["artefact"] == "junit" and lue["date"].startswith("2026-12-30")
    assert pilote.appels[-1][0] == "version_main" and pilote.appels[-1][2] == "spec/"
    for chemin in ("../ailleurs", "a/../../b", "/", "x?ref=y", "x%2e", "x#y"):
        assert (await admin.get(adresse, params={"chemin": chemin})).status_code == 422, chemin
    pilote.version = None
    muet = await admin.get(adresse)
    assert muet.status_code == 503 and "réessayez" in muet.json()["detail"]
    assert (await (await connexion("relecteur", "RELECTEUR")).get(adresse)).status_code == 403


@pytest.mark.parametrize(
    ("fournisseur_", "type_acces", "modele"),
    [
        ("mistral", "abonnement", "claude-x"),
        ("anthropic", "abonnement", "devstral-x"),
        ("mistral", "cle_api", "claude-x"),
    ],
)
async def test_modele_d_un_autre_editeur_refuse_partout(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    second: uuid.UUID,
    fabrique: Fabrique,
    pilote: FauxPilote,
    fournisseur_: str,
    type_acces: str,
    modele: str,
) -> None:
    """À la saisie, à l'ajout d'un modèle, au test et à la reprise ; un accès déjà enregistré ainsi
    se voit dans les réglages et se corrige."""
    saisie = {
        "nom": "melange",
        "fournisseur": fournisseur_,
        "type_acces": type_acces,
        "modeles": [modele],
        "valeur": JETON,
        **({"origine_cle": "CONSOLE"} if type_acces == "cle_api" else {}),
    }
    refus = await admin.post(f"/projets/{projet}/acces", json=saisie)
    assert refus.status_code == 422 and "n'est pas un modèle de" in refus.json()["detail"]
    assert await acces_de(admin, projet) == {}

    ok = await admin.post(f"/projets/{projet}/acces", json={**saisie, "modeles": ["nom-libre"]})
    assert ok.status_code == 201, ok.text
    chemin = f"/projets/{projet}/acces/{ok.json()['id']}"
    ajout = await admin.patch(chemin, json={"modeles_ajoutes": [modele]})
    assert ajout.status_code == 422 and "n'est pas un modèle de" in ajout.json()["detail"]
    if type_acces == "abonnement":
        essai = await admin.post(f"{chemin}/essai", json={"modele": modele})
        assert essai.status_code == 422
        assert not any(a[0] == "essai" for a in pilote.appels)

    # Enregistré avant ce contrôle.
    async def declarer(modeles: list[str]) -> dict[str, Any]:
        async with fabrique() as bd, bd.begin():
            await bd.execute(update(Acces).values(modeles=modeles))
        return dict((await acces_de(admin, projet))["melange"]["etat"])

    etat = await declarer([modele])
    assert etat["etat"] == "PAS_EN_SERVICE" and f"« {modele} »" in etat["message"]
    repris = await reutiliser(admin, second, ok.json()["cle_id"])
    assert repris.status_code == 422 and "n'est pas un modèle de" in repris.json()["detail"]
    assert await acces_de(admin, second) == {}
    if type_acces == "abonnement":
        etat = await declarer(["nom-libre", modele])
        assert etat["etat"] == "A_VERIFIER" and f"« {modele} »" in etat["message"]
    else:
        await declarer(["nom-libre", modele])
    retire = await admin.patch(chemin, json={"modeles_retires": [modele]})
    assert retire.status_code == 200 and retire.json()["modeles"] == ["nom-libre"]


async def test_modele_annonce_par_l_outil_d_un_autre_editeur(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    organisation: uuid.UUID,
    fabrique: Fabrique,
) -> None:
    """Un nom qui ne dit pas son éditeur, mais que seule la liste de l'autre connaît."""
    instant = datetime.now(UTC)
    lus = [ModeleDecouvert("anthropic", "nom-neutre", None, True, False)]
    async with fabrique() as bd, bd.begin():
        bd.add(
            ListeModeles(
                organisation_id=organisation,
                fournisseur="anthropic",
                type_acces="abonnement",
                etat="LUE",
                verifiee_le=instant,
                lue_le=instant,
                modeles=etat_en_json(comparer(None, lus, instant).etat),
            )
        )
    saisie = {"nom": "vibe", "type_acces": "abonnement", "modeles": ["nom-neutre"], "valeur": JETON}
    chemin = f"/projets/{projet}/acces"
    refus = await admin.post(chemin, json={**saisie, "fournisseur": "mistral"})
    assert refus.status_code == 422 and "« nom-neutre »" in refus.json()["detail"]
    bon = await admin.post(chemin, json={**saisie, "fournisseur": "anthropic"})
    assert bon.status_code == 201, bon.text


async def test_revenir_au_jeton_du_serveur(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    second: uuid.UUID,
    fabrique: Fabrique,
) -> None:
    """Le jeton saisi est effacé ; celui du serveur sert de nouveau, dans tous les projets."""
    cle, abo = await cle_api(admin, projet), await abonnement(admin, projet)
    await reutiliser(admin, second, abo["cle_id"])
    chemin = f"/projets/{projet}/acces/{abo['id']}"
    assert (await admin.post(f"{chemin}/cle/tester")).status_code == 200
    revenu = await admin.post(f"{chemin}/jeton-serveur")
    assert revenu.status_code == 200, revenu.text
    for p in (projet, second):
        lu = (await acces_de(admin, p))["claude"]
        assert lu["jeton_serveur"] and not lu["cle_enregistree"] and not lu["revoquee"]
        assert lu["verification"] is None
        assert "humain.acces.jeton_serveur" in await journal(fabrique, p)
    async with fabrique() as bd:
        ref = (await bd.get_one(CleAcces, uuid.UUID(abo["cle_id"]))).secret_ref_id
        assert (
            await bd.scalar(select(SecretValeur.id).where(SecretValeur.secret_ref_id == ref))
            is None
        )
    assert (await admin.post(f"{chemin}/jeton-serveur")).status_code == 409  # déjà fait
    # Révoqué, puis remis en service avec celui du serveur ; ou avec un nouveau jeton.
    assert (await admin.delete(f"{chemin}/cle")).status_code == 200
    assert not (await admin.post(f"{chemin}/jeton-serveur")).json()["revoquee"]
    neuf = await admin.put(f"{chemin}/cle", json={"valeur": JETON})
    assert not neuf.json()["jeton_serveur"]
    # Une clé d'API n'est pas concernée.
    autre = await admin.post(f"/projets/{projet}/acces/{cle['id']}/jeton-serveur")
    assert autre.status_code == 409


@pytest.mark.parametrize("blanc", [" ", "\n", "\r\n", "\t"])
async def test_jeton_coupe_en_deux_refuse(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,  # noqa: F811
    fabrique: Fabrique,
    blanc: str,
) -> None:
    abo = await abonnement(admin, projet, valeur=f"  {JETON}\n")  # autour : retiré
    casse = f"{JETON[:9]}{blanc}{JETON[9:]}"
    chemin = f"/projets/{projet}/acces"
    for refus in (
        await admin.put(f"{chemin}/{abo['id']}/cle", json={"valeur": casse}),
        await admin.post(
            chemin,
            json={
                "nom": "autre",
                "fournisseur": "mistral",
                "type_acces": "abonnement",
                "valeur": casse,
            },
        ),
    ):
        assert refus.status_code == 422 and JETON[:9] not in refus.text
        assert "contient un espace ou un retour à la ligne" in refus.json()["detail"][0]["msg"]
    vide = await admin.put(f"{chemin}/{abo['id']}/cle", json={"valeur": " " * 12})
    assert vide.status_code == 422 and "trop courte" in vide.json()["detail"][0]["msg"]
