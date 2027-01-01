"""Consommation par accès, réglage des limites et essai d'un abonnement (session 30)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.api import FauxPilote
from cadence.api.pilote import EtatEssai
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    Acces,
    CleAcces,
    Cout,
    Evenement,
    Plan,
    Projet,
    ReleveForfait,
)
from integration.api.conftest import Connexion

D = Decimal


@pytest.fixture
async def projet(fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID) -> uuid.UUID:
    async with fabrique() as bd, bd.begin():
        ligne = Projet(organisation_id=organisation, nom="Jouet", depot="exemple/jouet")
        bd.add(ligne)
        await bd.flush()
        return ligne.id


async def declarer(
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet: uuid.UUID,
    **valeurs: Any,
) -> uuid.UUID:
    acces_id = uuid7()
    base = {
        "nom": "claude",
        "fournisseur": "anthropic",
        "type_acces": "abonnement",
        "modeles": ["opus-x", "sonnet-x"],
    }
    async with fabrique() as bd, bd.begin():
        bd.add(
            Acces(
                id=acces_id, organisation_id=organisation, projet_id=projet, **{**base, **valeurs}
            )
        )
    return acces_id


async def depenser(
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet: uuid.UUID,
    acces: uuid.UUID,
    quantite: str | None,
    unite: str | None = "usd_cli",
    modele: str = "opus-x",
    montant: str = "0",
) -> None:
    async with fabrique() as bd, bd.begin():
        bd.add(
            Cout(
                organisation_id=organisation,
                projet_id=projet,
                acces_id=acces,
                fournisseur="x",
                montant_eur=D(montant),
                quantite=None if quantite is None else D(quantite),
                unite=unite,
                source="MESURE",
                modele=modele,
            )
        )


async def test_jauges_mesurees_estimees_publiees_et_non_mesurees(
    connexion: Connexion,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet: uuid.UUID,
) -> None:
    claude = await declarer(
        fabrique,
        organisation,
        projet,
        quotas=[
            {"unite": "usd_cli", "limite": "30", "fenetre": "SEMAINE", "nb": 1},
            {"mode": "FORFAIT", "fenetre": "HEURE", "nb": 5, "arret": "80"},
            {
                "mode": "FORFAIT",
                "fenetre": "MOIS",
                "nb": 1,
                "unite": "usd_cli",
                "limite": "50",
                "modele": "opus-x",
            },
        ],
    )
    vibe = await declarer(
        fabrique,
        organisation,
        projet,
        nom="vibe",
        modeles=["devstral"],
        quotas=[{"mode": "FORFAIT", "fenetre": "MOIS", "nb": 1}],
    )
    await depenser(fabrique, organisation, projet, claude, "12")
    await depenser(fabrique, organisation, projet, claude, "3", modele="sonnet-x")
    await depenser(fabrique, organisation, projet, vibe, None, None, modele="devstral")
    reprise = datetime.now(UTC) + timedelta(hours=2)
    async with fabrique() as bd, bd.begin():
        for fenetre, nb, taux in (("HEURE", 5, "81"), ("SEMAINE", 1, "40")):
            bd.add(
                ReleveForfait(
                    organisation_id=organisation,
                    projet_id=projet,
                    acces_id=claude,
                    fenetre=fenetre,
                    nb=nb,
                    taux=D(taux),
                    reinitialisation=reprise,
                    releve_le=datetime.now(UTC),
                    source="claude_code",
                )
            )
    relecteur = await connexion("relecteur", role="RELECTEUR")
    reponse = await relecteur.get(f"/projets/{projet}/consommation")
    assert reponse.status_code == 200, reponse.text
    lu_claude, lu_vibe = reponse.json()
    semaine, cinq_heures, mois_opus = lu_claude["jauges"]
    assert (D(semaine["consomme"]), semaine["source"]) == (D(15), "MESURE")
    assert (D(cinq_heures["consomme"]), cinq_heures["source"]) == (D(81), "PUBLIE")
    # R1 : quand le pourcentage publié a été lu.
    lu_le = datetime.fromisoformat(cinq_heures["releve_le"])
    assert timedelta(0) <= datetime.now(UTC) - lu_le < timedelta(minutes=1)
    assert semaine["releve_le"] is None and mois_opus["releve_le"] is None
    assert cinq_heures["atteinte"] is True and D(cinq_heures["seuil"]) == 80
    assert (D(mois_opus["consomme"]), mois_opus["source"]) == (D(24), "ESTIME")
    assert mois_opus["modele"] == "opus-x" and D(mois_opus["allocation"]) == 50
    [arret] = lu_claude["arrets"]
    assert arret["modele"] is None
    assert datetime.fromisoformat(arret["reprise"]) == reprise
    # Fenêtre hebdomadaire publiée, sans limite en pourcentage : pour information.
    [publie] = lu_claude["publies"]
    assert (publie["fenetre"], D(publie["taux"])) == ("SEMAINE", D(40))
    assert [(m["modele"], D(m["quantite"])) for m in lu_claude["par_modele"]] == [
        ("opus-x", D(12)),
        ("sonnet-x", D(3)),
    ]
    [non_mesuree] = lu_vibe["jauges"]
    assert non_mesuree["consomme"] is None and non_mesuree["source"] == "NON_MESURE"
    assert lu_vibe["par_modele"][0]["quantite"] is None


async def test_reglage_des_limites_d_un_abonnement(
    connexion: Connexion,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet: uuid.UUID,
    pilote: FauxPilote,
) -> None:
    admin = await connexion("porteur")
    acces_id = await declarer(
        fabrique,
        organisation,
        projet,
        quotas=[{"unite": "usd_cli", "limite": "30", "fenetre": "SEMAINE", "nb": 1}],
    )
    url = f"/projets/{projet}/acces/{acces_id}"
    limites: list[dict[str, Any]] = [
        {
            "mode": "FORFAIT",
            "fenetre": "SEMAINE",
            "nb": 1,
            "arret": "80",
            "ancre": "2026-12-21T09:00:00",
            "etalon": {"taux": "20", "instant": "2026-12-22T10:00:00+01:00"},
        },
        {"unite": "usd_cli", "limite": "30", "fenetre": "SEMAINE", "nb": 1},
        {"unite": "usd_cli", "limite": "10", "fenetre": "SEMAINE", "modele": "opus-x"},
    ]
    reponse = await admin.patch(url, json={"quotas": limites})
    assert reponse.status_code == 200, reponse.text
    forfait, quantite, modele = reponse.json()["quotas"]
    assert forfait["ancre"] == "2026-12-21T09:00:00" and D(forfait["arret"]) == 80
    # Une limite sans réglage nouveau garde sa forme d'origine.
    assert set(quantite) == {"unite", "limite", "fenetre", "nb"}
    assert modele["modele"] == "opus-x"
    assert any(a[2] == "reglages_modifies" for a in pilote.appels)

    refus: list[tuple[dict[str, Any], str]] = [
        ({"quotas": [{"unite": "x", "limite": "1", "modele": "inconnu"}]}, "n'est pas servi"),
        ({"quotas": [{"unite": "EUR", "limite": "1"}]}, "pas en euros"),
        ({"quotas": [{"unite": "x"}]}, "Quota invalide"),
        ({"quotas": [{**limites[0], "fenetre": "HEURE", "nb": 5}]}, "glissante"),
        ({"quotas": [limites[1], limites[1]]}, "deux fois"),
        ({"plafond_mensuel_eur": "10"}, "quotas"),
        ({}, "Aucun réglage"),
    ]
    for corps, message in refus:
        reponse = await admin.patch(url, json=corps)
        assert reponse.status_code == 422 and message in reponse.json()["detail"], reponse.text
    # Fuseau interdit dans l'ancre (heure du porteur), exigé dans l'étalon ; seuil borné.
    for faux in (
        {**limites[0], "ancre": "2026-12-21T09:00:00+01:00"},
        {**limites[0], "etalon": {"taux": "20", "instant": "2026-12-22T10:00:00"}},
        {**limites[0], "arret": "0"},
        {**limites[0], "arret": "101"},
    ):
        assert (await admin.patch(url, json={"quotas": [faux]})).status_code == 422
    assert len((await admin.get(f"/projets/{projet}/acces")).json()[0]["quotas"]) == 3


async def test_seuil_d_arret_d_une_cle_d_api(
    connexion: Connexion,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet: uuid.UUID,
) -> None:
    admin = await connexion("porteur")
    acces_id = await declarer(
        fabrique,
        organisation,
        projet,
        nom="studio",
        type_acces="cle_api",
        modeles=["m"],
        plafond_mensuel_eur=D(15),
    )
    await depenser(fabrique, organisation, projet, acces_id, None, None, "m", "13.60")
    url = f"/projets/{projet}/acces/{acces_id}"
    reponse = await admin.patch(url, json={"arret_pct": "90"})
    assert reponse.status_code == 200 and D(reponse.json()["plafond_mensuel_eur"]) == 15
    [lu] = (await admin.get(f"/projets/{projet}/consommation")).json()
    [jauge] = lu["jauges"]
    assert (jauge["unite"], D(jauge["seuil"]), jauge["atteinte"]) == ("EUR", D("13.5"), True)
    par_semaine = {"unite": "EUR", "limite": "5", "fenetre": "SEMAINE"}
    assert (await admin.patch(url, json={"quotas": [par_semaine]})).status_code == 200
    assert (
        await admin.patch(url, json={"quotas": [{**par_semaine, "unite": "jetons"}]})
    ).status_code == 422


async def test_essai_demande_suivi_et_reserve_a_l_administrateur(
    connexion: Connexion,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet: uuid.UUID,
    pilote: FauxPilote,
) -> None:
    acces_id = await declarer(fabrique, organisation, projet)
    url = f"/projets/{projet}/acces/{acces_id}/essai"
    relecteur = await connexion("relecteur", role="RELECTEUR")
    assert (await relecteur.post(url)).status_code == 403
    admin = await connexion("porteur")
    assert (await admin.get(url)).json()["etat"] == "AUCUN"
    # Moteur injoignable : rien n'est lancé, et le journal ne dit pas le contraire.
    pilote.injoignable = True
    assert (await admin.post(url)).status_code == 503
    async with fabrique() as bd:
        types = select(Evenement.type).where(Evenement.projet_id == projet)
        assert "humain.acces.essai_demande" not in list(await bd.scalars(types))
    pilote.injoignable = False
    pilote.appels.clear()
    lance = await admin.post(url)
    assert lance.status_code == 202 and lance.json()["etat"] == "EN_COURS"
    assert (await admin.post(url)).status_code == 409
    assert [a[1].acces_id for a in pilote.appels if a[0] == "essai"] == [acces_id, acces_id]
    pilote.essai = EtatEssai.SANS_REPONSE
    assert "worker" in (await admin.get(url)).json()["message"]
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(CleAcces)
            .where(CleAcces.id == acces_id)
            .values(
                verification="QUOTA_EPUISE",
                verification_detail="Quota épuisé.",
                verifie_le=datetime.now(UTC),
            )
        )
    pilote.essai = EtatEssai.TERMINE
    fini = (await admin.get(url)).json()
    assert (fini["resultat"], fini["message"]) == ("QUOTA_EPUISE", "Quota épuisé.")
    async with fabrique() as bd:
        cle = await declarer(
            fabrique, organisation, projet, nom="api", type_acces="cle_api", modeles=[]
        )
        assert await bd.scalar(select(Acces.nom).where(Acces.id == cle)) == "api"
    refus: httpx.Response = await admin.post(f"/projets/{projet}/acces/{cle}/essai")
    assert refus.status_code == 409


async def test_depenses_par_jour_en_euros(
    connexion: Connexion,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet: uuid.UUID,
) -> None:
    """Le jour est celui du porteur (Europe/Paris) ; un abonnement ne coûte rien en euros."""
    client = await connexion("relecteur", role="RELECTEUR")
    acces = await declarer(fabrique, organisation, projet)
    await depenser(fabrique, organisation, projet, acces, "0.42")
    lu = await client.get(f"/projets/{projet}/couts")
    assert (lu.status_code, lu.json()) == (200, [])

    await depenser(fabrique, organisation, projet, acces, "1", montant="1.25")
    await depenser(fabrique, organisation, projet, acces, "1", montant="0.50")
    await depenser(fabrique, organisation, projet, acces, "1", montant="9")
    async with fabrique() as bd, bd.begin():
        # 23 h 30 UTC : déjà le lendemain à Paris.
        hier = datetime.now(UTC).replace(hour=23, minute=30) - timedelta(days=5)
        await bd.execute(update(Cout).where(Cout.montant_eur == 9).values(cree_le=hier))
    jours = (await client.get(f"/projets/{projet}/couts")).json()
    assert [(j["jour"], {f: D(m) for f, m in j["par_fournisseur"].items()}) for j in jours] == [
        ((hier + timedelta(days=1)).date().isoformat(), {"x": D(9)}),
        (datetime.now(ZoneInfo("Europe/Paris")).date().isoformat(), {"x": D("1.75")}),
    ]
    assert len((await client.get(f"/projets/{projet}/couts?jours=2")).json()) == 1


async def test_forfait_montre_par_vibe_et_unite_differente(
    connexion: Connexion,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet: uuid.UUID,
) -> None:
    """D3 : Vibe montre un pourcentage que Cadence ne lit pas, et l'API dit pourquoi ; R2 :
    une limite dans une autre unité que celle de la CLI est signalée."""
    vibe = await declarer(
        fabrique,
        organisation,
        projet,
        nom="vibe",
        fournisseur="mistral",
        modeles=["devstral"],
        quotas=[
            {"mode": "FORFAIT", "fenetre": "MOIS", "nb": 1, "unite": "jetons", "limite": "9"},
            {"unite": "requetes", "limite": "9", "fenetre": "SEMAINE", "nb": 1},
            {"unite": "usd_cli", "limite": "9", "fenetre": "SEMAINE", "nb": 1},
        ],
    )
    await declarer(
        fabrique,
        organisation,
        projet,
        nom="zapi",
        fournisseur="mistral",
        type_acces="cle_api",
        modeles=[],
        plafond_mensuel_eur=D(5),
    )
    await depenser(fabrique, organisation, projet, vibe, "2", modele="devstral")
    admin = await connexion("porteur")
    lu, cle = (await admin.get(f"/projets/{projet}/consommation")).json()
    assert "/usage" in lu["note_forfait"] and "console.mistral.ai" in lu["note_forfait"]
    assert cle["note_forfait"] is None
    par_unite = {(j["source"], j["unite_rapportee"]) for j in lu["jauges"]}
    assert par_unite == {("NON_MESURE", "usd_cli"), ("MESURE", None)}


async def test_essai_refuse_sur_un_acces_arrete(
    connexion: Connexion,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet: uuid.UUID,
    pilote: FauxPilote,
) -> None:
    """D1 : le test d'un abonnement est aussi un appel ; aucun au-delà du seuil réglé. Un seul
    modèle arrêté n'empêche pas d'essayer l'autre, seul transmis au worker (RQ-4)."""
    quota = {"unite": "usd_cli", "limite": "10", "fenetre": "HEURE", "nb": 5, "arret": "80"}
    acces_id = await declarer(fabrique, organisation, projet, quotas=[quota])
    await depenser(fabrique, organisation, projet, acces_id, "8")
    admin = await connexion("porteur")
    url = f"/projets/{projet}/acces/{acces_id}/essai"
    refus = await admin.post(url)
    assert refus.status_code == 409
    assert "Reprise automatique le " in refus.json()["detail"]
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(CleAcces)
            .where(CleAcces.id == acces_id)
            .values(quotas=[{**quota, "modele": m} for m in ("opus-x", "sonnet-x")])
        )
    await depenser(fabrique, organisation, projet, acces_id, "8", modele="sonnet-x")
    assert (await admin.post(url)).status_code == 409  # les deux sont arrêtés
    assert [a for a in pilote.appels if a[0] == "essai"] == []
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(CleAcces)
            .where(CleAcces.id == acces_id)
            .values(quotas=[{**quota, "modele": "opus-x"}])
        )
    assert (await admin.post(url)).status_code == 202
    [(_, entree)] = [a for a in pilote.appels if a[0] == "essai"]
    assert entree.modeles_arretes == ("opus-x",)
    pilote.appels.clear()
    pilote.essai = EtatEssai.AUCUN
    releve = await admin.patch(
        f"/projets/{projet}/acces/{acces_id}",
        json={"quotas": [{**quota, "limite": "20", "arret": "90"}]},
    )
    assert releve.status_code == 200, releve.text
    assert (await admin.post(url)).status_code == 202


async def test_un_nouvel_acces_previent_le_pilotage(
    connexion: Connexion, projet: uuid.UUID, pilote: FauxPilote
) -> None:
    admin = await connexion("porteur")
    cree = await admin.post(
        f"/projets/{projet}/acces",
        json={
            "nom": "secours",
            "fournisseur": "mistral",
            "type_acces": "cle_api",
            "origine_cle": "CONSOLE",
            "modeles": ["devstral"],
            "valeur": "valeur-factice-de-test",
        },
    )
    assert cree.status_code == 201, cree.text
    assert [a[2] for a in pilote.appels if a[0] == "projet"] == ["reglages_modifies"]


async def test_plan_en_attente_d_un_acces(
    connexion: Connexion,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet: uuid.UUID,
) -> None:
    """L'écran du plan dit ce que la planification attend, et plus rien une fois repartie."""
    reprise = datetime.now(UTC) + timedelta(hours=3)

    async def journaliser(type_: str, donnees: dict[str, Any]) -> None:
        async with fabrique() as bd, bd.begin():
            bd.add(
                Evenement(
                    organisation_id=organisation,
                    projet_id=projet,
                    acteur="orchestrateur",
                    type=type_,
                    donnees={"plan_version": 1, **donnees},
                )
            )

    async with fabrique() as bd, bd.begin():
        bd.add(
            Plan(organisation_id=organisation, projet_id=projet, version=1, etat="EN_PREPARATION")
        )
    admin = await connexion("porteur")
    url = f"/projets/{projet}/plan"
    await journaliser("planification.demarree", {})
    assert (await admin.get(url)).json()["attente"] is None
    await journaliser(
        "planification.en_attente_acces",
        {"message": "Limite atteinte : forfait.", "reprise": reprise.isoformat()},
    )
    attente = (await admin.get(url)).json()["attente"]
    assert attente["message"] == "Limite atteinte : forfait."
    assert datetime.fromisoformat(attente["reprise"]) == reprise
    await journaliser("planification.acces_disponible", {})
    assert (await admin.get(url)).json()["attente"] is None
