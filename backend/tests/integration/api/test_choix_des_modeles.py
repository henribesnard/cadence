"""Choix des modèles (session 35), sur l'état du poste du porteur : rien n'est perdu, un modèle
tient en une ligne, et « pour l'assistant seulement » vaut dès l'ajout. Services simulés."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.api import FauxPilote, application_de_test
from aides.dialogue import Jeu
from aides.modele import FauxModele, outil, texte
from aides.passerelle import FaussePasserelle
from aides.poste import CLE, DECLARES, PETIT, Poste, creer_poste, liste
from cadence.config import Configuration
from cadence.domaine.budgets import GrilleTarifaire
from cadence.domaine.etats.modele import TypePasse
from cadence.passerelle.regles import nom_gere
from cadence.persistance.modeles import (
    Acces,
    Agent,
    AnnonceModele,
    Audit,
    Base,
    CleAcces,
    Cout,
    Evenement,
    ListeModeles,
    Projet,
    Session,
    TarifModele,
)
from cadence.pilotage.activites_budget import ActivitesBudget
from cadence.pilotage.activites_selection import ActivitesSelection
from cadence.pilotage.types import ChoixModele, DemandeSelection
from integration.api.test_assistant import config_api, demander, depenses, grille, modele

__all__ = ["config_api", "grille", "modele"]

D = Decimal
Fabrique = async_sessionmaker[AsyncSession]
NEUF, NEUF_ALIAS = "mistral-neuf", "mistral-neuf-0"
GRILLE = GrilleTarifaire(datetime(2026, 12, 29, tzinfo=UTC).date(), D(1), {})


@pytest.fixture
def passerelle() -> FaussePasserelle:
    return FaussePasserelle(GRILLE)


@pytest.fixture
def application(
    config_api: Configuration,
    fabrique: Fabrique,
    pilote: FauxPilote,
    passerelle: FaussePasserelle,
    modele: FauxModele,
) -> FastAPI:
    return application_de_test(
        config_api, fabrique, pilote, passerelle=passerelle, inference=modele
    )


@pytest.fixture
async def poste(fabrique: Fabrique, organisation: uuid.UUID, passerelle: FaussePasserelle) -> Poste:
    p = await creer_poste(fabrique, organisation)
    passerelle.servis = p.servis()
    return p


async def publier(fabrique: Fabrique, poste: Poste, declares: dict[str, Any]) -> None:
    """Ce que la dernière lecture du fournisseur a donné."""
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(ListeModeles)
            .where(ListeModeles.organisation_id == poste.organisation)
            .values(modeles=liste(declares))
        )


async def modifier(
    admin: httpx.AsyncClient,
    poste: Poste,
    statut: int = 200,
    acces: uuid.UUID | None = None,
    **c: Any,
) -> dict[str, Any]:
    r = await admin.patch(f"/projets/{poste.projet}/acces/{acces or poste.cle}", json=c)
    assert r.status_code == statut, r.text
    return dict(r.json())


async def agents(admin: httpx.AsyncClient) -> dict[tuple[str, str], dict[str, Any]]:
    return {(a["type_acces"], a["modele"]): a for a in (await admin.get("/agents")).json()}


async def modeles(admin: httpx.AsyncClient, poste: Poste) -> dict[str, dict[str, Any]]:
    lus = (await admin.get(f"/projets/{poste.projet}/acces/{poste.cle}/modeles")).json()
    return {m["modele"]: m for m in lus["modeles"]}


async def conversation(admin: httpx.AsyncClient, poste: Poste) -> dict[str, Any]:
    return dict((await admin.get(f"/projets/{poste.projet}/assistant")).json())


async def selection(
    fabrique: Fabrique, poste: Poste, passerelle: FaussePasserelle, complexite: int = 1
) -> ChoixModele:
    """La vraie règle de sélection d'une passe, telle que le pilotage l'applique."""
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Session).where(Session.id == poste.session).values(complexite=complexite)
        )
    activites = ActivitesSelection(
        fabrique, GRILLE, ActivitesBudget(fabrique, GRILLE), True, passerelle
    )
    return await activites.choisir_modele(
        DemandeSelection(
            poste.projet,
            poste.organisation,
            "90",
            TypePasse.DEVELOPPEMENT,
            datetime.now(UTC),
            adaptateur_projet="reel",
        )
    )


async def photo(fabrique: Fabrique, organisation: uuid.UUID, *tables: str) -> dict[str, list[str]]:
    lues = {}
    async with fabrique() as bd:
        for nom in tables:
            t = Base.metadata.tables[nom]
            lignes = await bd.execute(select(t).where(t.c.organisation_id == organisation))
            lues[nom] = sorted(str(tuple(ligne)) for ligne in lignes)
    return lues


# --- Un modèle, une ligne --------------------------------------------------------------------


async def test_poste_existant_reuni_sans_rien_perdre(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique
) -> None:
    """Recette, point 2 : ouvrir les écrans ne change rien, et chaque nom garde le sien."""
    tables = ("acces", "agent", "tarif_modele", "cout", "passe", "liste_modeles")
    avant = await photo(fabrique, poste.organisation, *tables)
    lus = await agents(admin)
    groupes: dict[tuple[str, str], list[str]] = {}
    for (type_acces, nom), a in lus.items():
        if a["fournisseur"] == "mistral":
            groupes.setdefault((type_acces, a["nom_principal"]), []).append(nom)
    assert groupes == {
        ("cle_api", PETIT): [PETIT],
        ("cle_api", "mistral-large-4"): ["mistral-large-4", "mistral-large-4-0"],
        ("cle_api", "mistral-5-flash"): ["mistral-5-0-flash", "mistral-5-flash"],
        ("cle_api", "mistral-5-nano"): ["mistral-5-0-nano", "mistral-5-nano"],
        ("abonnement", "mistral-large-4-0"): ["mistral-large-4-0"],
    }
    # L'abonnement garde son propre nom : les alias de la clé d'API ne le touchent pas.
    assert lus[("abonnement", "mistral-large-4-0")]["autres_noms"] == []
    assert lus[("cle_api", "mistral-large-4")]["autres_noms"] == [
        "mistral-large-4-0",
        "mistral-large-latest",
    ]
    assert {n for (t, n), a in lus.items() if a["exclu"] and t == "cle_api"} == {
        PETIT,
        "mistral-5-0-flash",
    }
    assert [
        D(lus[("cle_api", n)]["depense_par_session"]["montant_eur"])
        for n in ("mistral-5-flash", "mistral-5-0-flash")
    ] == [D("0.4"), D("0.6")]

    offerts = await modeles(admin, poste)
    assert set(offerts) == set(CLE)  # aucun doublon proposé, aucun nom déclaré caché
    assert offerts["mistral-5-0-flash"]["nom_principal"] == "mistral-5-flash"
    tarifs = (await admin.get(f"/projets/{poste.projet}/acces/{poste.cle}/tarifs")).json()
    flash = [m for m in tarifs["modeles"] if m["nom_principal"] == "mistral-5-flash"]
    assert {m["modele"]: D(m["actuel"]["entree_eur"]) for m in flash} == {
        "mistral-5-0-flash": D("0.10"),
        "mistral-5-flash": D("0.08"),
    }
    assert tarifs["fournisseur"]["devise"] == "USD"
    assert await photo(fabrique, poste.organisation, *tables) == avant


async def test_noms_proches_non_declares_jamais_reunis(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique
) -> None:
    """Recette, point 3."""
    await publier(fabrique, poste, {m: () for m in CLE})
    lus = await agents(admin)
    assert all(a["nom_principal"] == nom for (_, nom), a in lus.items())
    assert all(a["autres_noms"] == [] for a in lus.values())
    choix = (await conversation(admin, poste))["choix"]
    assert {c["modele"] for c in choix} == set(CLE)
    large = poste.agents[("cle_api", "mistral-large-4")]
    assert (await admin.patch(f"/agents/{large}", json={"exclu": True})).status_code == 200
    lus = await agents(admin)
    assert not lus[("cle_api", "mistral-large-4-0")]["exclu"]


async def test_exclure_vaut_sous_tous_les_noms_du_meme_acces(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique, passerelle: FaussePasserelle
) -> None:
    large = poste.agents[("cle_api", "mistral-large-4")]
    assert (await admin.patch(f"/agents/{large}", json={"exclu": True})).status_code == 200
    lus = await agents(admin)
    assert lus[("cle_api", "mistral-large-4-0")]["exclu"]
    assert not lus[("abonnement", "mistral-large-4-0")]["exclu"]
    async with fabrique() as bd:
        audit = await bd.scalar(
            select(Audit.donnees).where(
                Audit.organisation_id == poste.organisation, Audit.action == "agent.modifie"
            )
        )
    assert audit == {
        "modele": "mistral-large-4",
        "exclu": True,
        "autres_noms": ["mistral-large-4-0"],
    }
    # Un seul nom était exclu : l'interrupteur met les deux dans le même état.
    flash = poste.agents[("cle_api", "mistral-5-flash")]
    assert (await admin.patch(f"/agents/{flash}", json={"exclu": True})).status_code == 200
    assert (await selection(fabrique, poste, passerelle)).modele not in (
        "mistral-5-flash",
        "mistral-5-0-flash",
        "mistral-large-4",
    )
    assert (await admin.patch(f"/agents/{flash}", json={"exclu": False})).status_code == 200
    lus = await agents(admin)
    assert not lus[("cle_api", "mistral-5-0-flash")]["exclu"]


async def test_exclure_refuse_si_un_autre_nom_est_impose(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique
) -> None:
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Session)
            .where(Session.id == poste.session)
            .values(modele_impose=poste.agents[("cle_api", "mistral-large-4-0")])
        )
    large = poste.agents[("cle_api", "mistral-large-4")]
    refus = await admin.patch(f"/agents/{large}", json={"exclu": True})
    assert refus.status_code == 409 and "session 90" in refus.json()["detail"]
    assert not (await agents(admin))[("cle_api", "mistral-large-4")]["exclu"]


async def test_un_nouveau_modele_une_ligne_et_un_seul_nom(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique
) -> None:
    await publier(fabrique, poste, {**DECLARES, NEUF_ALIAS: (NEUF,), NEUF: (NEUF_ALIAS,)})
    lus = await modeles(admin, poste)
    assert NEUF_ALIAS not in lus
    assert lus[NEUF]["autres_noms"] == [NEUF_ALIAS]
    double = await modifier(admin, poste, 409, modeles_ajoutes=[NEUF, NEUF_ALIAS])
    assert "deux noms du même modèle" in double["detail"]
    await modifier(admin, poste, modeles_ajoutes=[NEUF])
    jumeau = await modifier(admin, poste, 409, modeles_ajoutes=[NEUF_ALIAS])
    assert f"« {NEUF} »" in jumeau["detail"]
    # Garder l'autre nom reste possible : l'un remplace l'autre dans la même demande.
    change = await modifier(admin, poste, modeles_ajoutes=[NEUF_ALIAS], modeles_retires=[NEUF])
    assert NEUF_ALIAS in change["modeles"] and NEUF not in change["modeles"]


async def test_retirer_le_nom_en_trop_garde_son_historique(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique
) -> None:
    avant = await photo(fabrique, poste.organisation, "agent", "tarif_modele", "cout", "passe")
    await modifier(admin, poste, modeles_retires=["mistral-5-0-flash"])
    assert (
        await photo(fabrique, poste.organisation, "agent", "tarif_modele", "cout", "passe") == avant
    )
    lus = await modeles(admin, poste)
    assert "mistral-5-0-flash" not in lus  # il ne revient pas parmi les modèles à ajouter
    assert lus["mistral-5-flash"]["autres_noms"] == ["mistral-5-0-flash"]


async def test_nouveaute_deja_servie_sous_un_autre_nom(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique
) -> None:
    await publier(
        fabrique, poste, {**DECLARES, "mistral-5-0-flash": ("mistral-5-flash",), NEUF: ()}
    )
    async with fabrique() as bd, bd.begin():
        for m in ("mistral-5-0-flash", NEUF):
            bd.add(
                AnnonceModele(
                    organisation_id=poste.organisation,
                    fournisseur="mistral",
                    type_acces="cle_api",
                    modele=m,
                    nature="NOUVEAU",
                    donnees={},
                )
            )
        await bd.execute(
            update(Agent).where(Agent.organisation_id == poste.organisation).values(exclu=False)
        )
        acces = await bd.get_one(Acces, poste.cle)
        acces.modeles = [m for m in acces.modeles if m != "mistral-5-0-flash"]
    annonces = (await admin.get("/modeles/veille")).json()["annonces"]
    assert {a["modele"]: a["ajoutable"] for a in annonces} == {
        "mistral-5-0-flash": False,
        NEUF: True,
    }


# --- Pour l'assistant seulement --------------------------------------------------------------


async def test_ajout_pour_l_assistant_seul_puis_question(
    admin: httpx.AsyncClient,
    poste: Poste,
    fabrique: Fabrique,
    modele: FauxModele,
    passerelle: FaussePasserelle,
) -> None:
    """Recette, point 1 : ajouté, choisi, il répond ; aucun agent ne peut le prendre."""
    await publier(fabrique, poste, {**DECLARES, NEUF: (NEUF_ALIAS,)})
    await modifier(admin, poste, modeles_ajoutes=[NEUF], modeles_assistant_seulement=[NEUF])
    tarif = {"modele": NEUF, "entree": "0.001", "sortie": "0.001", "devise": "EUR"}
    url = f"/projets/{poste.projet}/acces/{poste.cle}/tarifs"
    assert (await admin.put(url, json={"tarifs": [tarif]})).status_code == 200
    async with fabrique() as bd, bd.begin():
        acces = await bd.get_one(Acces, poste.cle)
        acces.service_faite = acces.service_revision
        evenement = await bd.scalar(
            select(Evenement.donnees).where(
                Evenement.projet_id == poste.projet, Evenement.type == "humain.acces.modifie"
            )
        )
    assert evenement is not None and evenement["modeles_assistant_seulement"] == [NEUF]
    passerelle.servis = {nom_gere(poste.cle, m) for m in (*CLE, NEUF)}
    assert (await agents(admin))[("cle_api", NEUF)]["exclu"]

    # Le moins cher de tous, et pourtant jamais pris par un agent ni par « Automatique ».
    choix = await selection(fabrique, poste, passerelle)
    assert choix.modele is not None and choix.modele != NEUF, choix
    assert {e.modele: e.motif for e in choix.ecartes}[NEUF] == "EXCLU"
    lue = await conversation(admin, poste)
    assert lue["automatique"] != NEUF
    [ligne] = [c for c in lue["choix"] if c["modele"] == NEUF]
    assert (ligne["exclu"], ligne["raison"], ligne["selectionnable"]) == (True, None, True)

    url = f"/projets/{poste.projet}/assistant/modele"
    assert (await admin.put(url, json={"modele": NEUF})).status_code == 200
    modele.scenario = [outil("consulter", sections=["avancement"]), texte("Une session.")]
    jeu = Jeu(
        poste.organisation,
        poste.projet,
        poste.session,
        poste.claude,
        poste.cle,
        uuid.uuid4(),
        datetime.now(UTC),
    )
    assert (await demander(admin, jeu, "Raconte-moi la suite"))["fin"] == "FIN"
    assert {a.modele for a in modele.appels} == {nom_gere(poste.cle, NEUF)}
    [cout] = await depenses(fabrique, jeu)
    assert (cout.modele, cout.acces_id) == (NEUF, poste.cle)


async def test_un_modele_exclu_s_ajoute_pour_l_assistant_et_reste_exclu(
    admin: httpx.AsyncClient, poste: Poste
) -> None:
    await modifier(admin, poste, modeles_retires=[PETIT])
    refus = await modifier(admin, poste, 409, modeles_ajoutes=[PETIT])
    assert "réintégrez-le" in refus["detail"]
    await modifier(admin, poste, modeles_ajoutes=[PETIT], modeles_assistant_seulement=[PETIT])
    assert (await agents(admin))[("cle_api", PETIT)]["exclu"]


async def test_reserver_a_l_assistant_refuse_sans_rien_changer(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique, organisation: uuid.UUID
) -> None:
    await publier(fabrique, poste, {**DECLARES, NEUF: (NEUF_ALIAS,)})
    hors = await modifier(admin, poste, 422, modeles_assistant_seulement=[NEUF])
    assert "n'est pas ajouté" in hors["detail"]
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(ListeModeles)
            .where(ListeModeles.organisation_id == organisation)
            .values(type_acces="abonnement")
        )
    abonnement = await modifier(
        admin,
        poste,
        422,
        poste.vibe,
        modeles_ajoutes=[NEUF],
        modeles_assistant_seulement=[NEUF],
    )
    assert "jamais un abonnement" in abonnement["detail"]
    # Déjà au travail dans un autre projet, sous son autre nom : l'exclure l'y arrêterait.
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(ListeModeles)
            .where(ListeModeles.organisation_id == organisation)
            .values(type_acces="cle_api")
        )
        autre = Projet(organisation_id=organisation, nom="Autre", depot="exemple/autre")
        bd.add(autre)
        await bd.flush()
        bd.add(
            Acces(
                organisation_id=organisation,
                projet_id=autre.id,
                nom="autre-api",
                fournisseur="mistral",
                type_acces="cle_api",
                modeles=[NEUF_ALIAS],
                quotas=[],
            )
        )
        bd.add(
            Agent(
                organisation_id=organisation,
                adaptateur="moteur_neutre",
                fournisseur="mistral",
                modele=NEUF_ALIAS,
                type_acces="cle_api",
            )
        )
    refus = await modifier(
        admin, poste, 409, modeles_ajoutes=[NEUF], modeles_assistant_seulement=[NEUF]
    )
    assert "« autre-api »" in refus["detail"] and "« Autre »" in refus["detail"]
    lus = await agents(admin)
    assert not lus[("cle_api", NEUF_ALIAS)]["exclu"] and ("cle_api", NEUF) not in lus


# --- Modèle de l'assistant -------------------------------------------------------------------


async def test_choix_de_l_assistant_niveau_prix_et_acces(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique
) -> None:
    """Recette, point 4 : ce qui s'affiche est ce que disent la base et la grille."""
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Agent)
            .where(Agent.id == poste.agents[("cle_api", PETIT)])
            .values(taux_validation=D("0.8"), niveau_par_role={"DEVELOPPEMENT": 2, "RECETTE": 1})
        )
    lue = await conversation(admin, poste)
    par_nom = {c["modele"]: c for c in lue["choix"]}
    # « Automatique » : le moins cher non exclu, sous le nom que donnent les autres écrans (L6-5).
    assert lue["automatique"] == "mistral-5-nano"
    assert set(par_nom) == {PETIT, "mistral-large-4", "mistral-5-flash", "mistral-5-nano"}
    assert set(par_nom) == {
        a["nom_principal"] for (t, _), a in (await agents(admin)).items() if t == "cle_api"
    }
    petit = par_nom[PETIT]
    assert (petit["niveau_developpement"], petit["niveau_recette"]) == (2, 1)
    assert (petit["exclu"], petit["raison"], petit["acces"]) == (True, None, "mistral-api")
    # 24 000 jetons lus à 0,12 € et 1 600 écrits à 0,48 € par million.
    assert D(petit["cout_max_eur"]) == D("0.003648")
    large = par_nom["mistral-large-4"]
    assert large["niveau_developpement"] is None and large["niveau_recette"] is None
    # Un seul des deux noms est exclu : le modèle sert encore aux agents.
    assert par_nom["mistral-5-flash"]["exclu"] is False
    assert [c["cout_max_eur"] for c in lue["choix"]] == sorted(
        (c["cout_max_eur"] for c in lue["choix"]), key=D
    )


async def test_un_autre_nom_moins_cher_ne_change_pas_le_nom_affiche(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique
) -> None:
    """L6-5 : un prix mal saisi sur l'autre nom ne le fait pas passer devant."""
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(TarifModele)
            .where(
                TarifModele.modele == "mistral-5-0-nano",
                TarifModele.organisation_id == poste.organisation,
            )
            .values(entree_eur=D("0.01"), sortie_eur=D("0.01"))
        )
    url = f"/projets/{poste.projet}/assistant/modele"
    assert (await admin.put(url, json={"modele": None})).status_code == 200
    lue = await conversation(admin, poste)
    assert lue["automatique"] == lue["texte_libre"]["modele"] == "mistral-5-nano"
    # Le nom principal exclu seul : l'autre, permis, répond, et c'est lui qui est nommé.
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Agent)
            .where(Agent.id == poste.agents[("cle_api", "mistral-5-nano")])
            .values(exclu=True)
        )
    assert (await conversation(admin, poste))["texte_libre"]["modele"] == "mistral-5-0-nano"


async def test_un_modele_qui_ne_repond_pas_dit_pourquoi(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique, passerelle: FaussePasserelle
) -> None:
    passerelle.servis = poste.servis(*(m for m in CLE if "large" not in m))
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(TarifModele)
            .where(TarifModele.modele == PETIT, TarifModele.organisation_id == poste.organisation)
            .values(modele="ailleurs")
        )
        await bd.execute(
            update(Agent)
            .where(
                Agent.organisation_id == poste.organisation,
                Agent.type_acces == "cle_api",
                Agent.modele.contains("flash"),
            )
            .values(retire_le=datetime.now(UTC))
        )

    async def raisons() -> dict[str, tuple[Any, Any]]:
        lue = await conversation(admin, poste)
        return {c["modele"]: (c["raison"], c["selectionnable"]) for c in lue["choix"]}

    lues = await raisons()
    assert lues[PETIT] == ("Tarif à confirmer", True)
    assert lues["mistral-large-4"] == ("Pas encore servi par la passerelle", True)
    assert lues["mistral-5-flash"] == ("Retiré par son fournisseur", False)
    [petit] = [c for c in (await conversation(admin, poste))["choix"] if c["modele"] == PETIT]
    assert petit["cout_max_eur"] is None  # inconnu, jamais 0

    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Acces).where(Acces.id == poste.cle).values(plafond_mensuel_eur=D("0.5"))
        )
    lue = await conversation(admin, poste)
    assert lue["automatique"] is None
    assert "Limite de la clé atteinte" in {c["raison"] for c in lue["choix"]}
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(CleAcces).where(CleAcces.id == poste.cle).values(verification="INVALIDE")
        )
    assert {r for r, _ in (await raisons()).values()} == {"Clé refusée par le fournisseur"}
    passerelle.injoignable = True
    assert {r for r, _ in (await raisons()).values()} == {"La passerelle ne répond pas"}


async def test_un_nom_sans_prix_laisse_repondre_l_autre(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique
) -> None:
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(TarifModele)
            .where(
                TarifModele.modele == "mistral-large-4",
                TarifModele.organisation_id == poste.organisation,
            )
            .values(modele="ailleurs")
        )
    choix = {c["modele"]: c for c in (await conversation(admin, poste))["choix"]}
    assert choix["mistral-large-4-0"]["raison"] is None
    assert choix["mistral-large-4-0"]["autres_noms"] == ["mistral-large-4", "mistral-large-latest"]
    # Le nom choisi par le porteur reste affiché, même s'il ne peut pas répondre.
    url = f"/projets/{poste.projet}/assistant/modele"
    assert (await admin.put(url, json={"modele": "mistral-large-4"})).status_code == 200
    choix = {c["modele"]: c for c in (await conversation(admin, poste))["choix"]}
    assert choix["mistral-large-4"]["raison"] == "Tarif à confirmer"


async def test_le_meme_nom_chez_deux_fournisseurs_laisse_l_assistant_repondre(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique, modele: FauxModele
) -> None:
    """Deux clés d'API peuvent servir un modèle du même nom : chacun reste désigné sans doute."""
    async with fabrique() as bd, bd.begin():
        double = Agent(
            organisation_id=poste.organisation,
            adaptateur="moteur_neutre",
            fournisseur="openai",
            modele=PETIT,
            type_acces="cle_api",
            appel_outils=True,
        )
        bd.add(double)
        await bd.flush()
        voulu = str(double.id)
    jeu = Jeu(
        poste.organisation,
        poste.projet,
        poste.session,
        poste.claude,
        poste.cle,
        uuid.uuid4(),
        datetime.now(UTC),
    )
    nom = f"{PETIT} (openai, cle_api, moteur_neutre)"
    modele.scenario = [outil("preparer_action", type="EXCLURE_MODELE", modele=nom)]
    echange = await demander(admin, jeu, f"Exclus {PETIT} d'OpenAI")
    assert echange["fin"] == "FIN" and echange["action"] is not None, echange
    r = await admin.post(f"{jeu.url}/actions/{echange['action']['id']}/confirmation")
    assert r.status_code == 200, r.text
    async with fabrique() as bd:
        assert (await bd.get_one(Agent, uuid.UUID(voulu))).exclu


async def test_exclusion_par_l_assistant_dit_les_deux_noms(
    admin: httpx.AsyncClient, poste: Poste
) -> None:
    jeu = Jeu(
        poste.organisation,
        poste.projet,
        poste.session,
        poste.claude,
        poste.cle,
        uuid.uuid4(),
        datetime.now(UTC),
    )
    flash = str(poste.agents[("cle_api", "mistral-5-flash")])
    echange = await demander(
        admin, jeu, "Exclus", action={"type": "EXCLURE_MODELE", "agent_id": flash}
    )
    carte = echange["action"]["carte"]
    assert carte["avant"]["valeur"] == "Utilisable"
    assert "Vaut aussi pour son autre nom : mistral-5-0-flash." in carte["effets"]
    r = await admin.post(f"{jeu.url}/actions/{echange['action']['id']}/confirmation")
    assert r.status_code == 200, r.text
    lus = await agents(admin)
    assert lus[("cle_api", "mistral-5-flash")]["exclu"]
    assert lus[("cle_api", "mistral-5-0-flash")]["exclu"]


# --- État des accès --------------------------------------------------------------------------


async def test_etat_des_deux_types_d_acces(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique, passerelle: FaussePasserelle
) -> None:
    """Recette, point 5 : les mêmes mots pour une clé et un abonnement, d'après un constat."""

    async def etats() -> dict[str, tuple[str, str | None]]:
        lus = (await admin.get(f"/projets/{poste.projet}/acces")).json()
        return {a["nom"]: (a["etat"]["etat"], a["etat"]["message"]) for a in lus}

    async def regler(acces: uuid.UUID, **valeurs: Any) -> None:
        async with fabrique() as bd, bd.begin():
            for champ, valeur in valeurs.items():
                setattr(await bd.get_one(Acces, acces), champ, valeur)

    lus = await etats()
    assert lus["mistral-api"] == lus["claude-abonnement"] == ("EN_SERVICE", None)
    assert lus["vibe-abonnement"][0] == "A_VERIFIER"

    await regler(poste.cle, verification="INVALIDE")
    await regler(poste.claude, verification="INVALIDE")
    lus = await etats()
    assert lus["mistral-api"] == ("PAS_EN_SERVICE", "La clé a été refusée par le fournisseur.")
    assert lus["claude-abonnement"][0] == "PAS_EN_SERVICE"

    await regler(poste.cle, verification="VALIDE", service_revision=2)
    assert (await etats())["mistral-api"][0] == "MISE_EN_SERVICE"
    await regler(poste.cle, service_faite=2, plafond_mensuel_eur=D("0.5"))
    lus_bruts = (await admin.get(f"/projets/{poste.projet}/acces")).json()
    [cle] = [a for a in lus_bruts if a["nom"] == "mistral-api"]
    assert cle["etat"]["etat"] == "LIMITE_ATTEINTE" and cle["etat"]["reprise"] is not None

    passerelle.injoignable = True
    lus = await etats()
    assert lus["mistral-api"] == (
        "PAS_EN_SERVICE",
        "La passerelle des clés d'API ne répond pas.",
    )
    assert lus["vibe-abonnement"][0] == "A_VERIFIER"  # un abonnement ne passe pas par elle


async def test_une_passe_reussie_prouve_un_abonnement(
    admin: httpx.AsyncClient, poste: Poste, fabrique: Fabrique
) -> None:
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Cout).where(Cout.projet_id == poste.projet).values(acces_id=poste.vibe)
        )
    lus = (await admin.get(f"/projets/{poste.projet}/acces")).json()
    assert {a["nom"]: a["etat"]["etat"] for a in lus}["vibe-abonnement"] == "EN_SERVICE"
    # Un test plus récent que cette passe l'emporte.
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(CleAcces)
            .where(CleAcces.id == poste.vibe)
            .values(verification="INJOIGNABLE", verifie_le=datetime.now(UTC) - timedelta(hours=1))
        )
    lus = (await admin.get(f"/projets/{poste.projet}/acces")).json()
    assert {a["nom"]: a["etat"]["etat"] for a in lus}["vibe-abonnement"] == "A_VERIFIER"
