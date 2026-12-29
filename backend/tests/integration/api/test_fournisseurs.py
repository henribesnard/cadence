"""Ajouter une clé d'API depuis l'interface (session 34) : routes, refus, isolation, secret.

Le fournisseur est simulé ici (`FauxVerificateur`) ; le parcours entier contre la vraie passerelle
est dans `tests/integration/pilotage/test_fournisseurs_litellm.py`.
"""

import uuid
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.api import FauxPilote, application_de_test
from aides.passerelle import FaussePasserelle
from cadence.adaptateurs.taux_change import Taux
from cadence.adaptateurs.verification_acces import ResultatVerification, Verification
from cadence.catalogue.fournisseurs import FournisseurCle
from cadence.catalogue.sources import ListeInvalide, ModeleDecouvert, Prix
from cadence.config import Configuration
from cadence.domaine.budgets import GrilleTarifaire
from cadence.persistance.modeles import (
    Acces,
    Agent,
    Evenement,
    Projet,
    ServiceCompatible,
    TarifModele,
)
from integration.api.conftest import Connexion

D = Decimal
CLE = "essai-cle-s34-a1b2c3d4"
AUTRE_CLE = "essai-cle-s34-remplacee-z9"
Fabrique = async_sessionmaker[AsyncSession]


@dataclass
class Fournisseur:
    """Fournisseur simulé : réponse au test, modèles, et clés reçues."""

    resultat: ResultatVerification = ResultatVerification.VALIDE
    message: str = "Réponse simulée."
    noms: tuple[str, ...] = ("modele-a", "modele-b")
    panne: Exception | None = None
    prix: Prix | None = None
    vus: list[tuple[str, str]] = field(default_factory=list)

    async def verifier(
        self, fournisseur: str | FournisseurCle, type_acces: str, valeur: str
    ) -> Verification:
        nom = fournisseur if isinstance(fournisseur, str) else fournisseur.identifiant
        self.vus.append((nom, valeur))
        return Verification(self.resultat, self.message)

    async def modeles(self, f: FournisseurCle, valeur: str) -> tuple[ModeleDecouvert, ...]:
        if self.panne is not None:
            raise self.panne
        lus = [ModeleDecouvert(f.identifiant, n, 1000, True, prix=self.prix) for n in self.noms]
        return (*lus, ModeleDecouvert(f.identifiant, "sans-outils", None, False, proposable=False))


@pytest.fixture
def fournisseur() -> Fournisseur:
    return Fournisseur()


@pytest.fixture
def passerelle() -> FaussePasserelle:
    return FaussePasserelle(GrilleTarifaire(date(2026, 12, 8), D(1), {}))


@pytest.fixture
def application(
    config_api: Configuration,
    fabrique: Fabrique,
    pilote: FauxPilote,
    fournisseur: Fournisseur,
    passerelle: FaussePasserelle,
) -> FastAPI:
    application = application_de_test(config_api, fabrique, pilote, fournisseur, passerelle)

    async def taux() -> tuple[Taux, ...]:
        return (Taux("USD", D("1.25"), date(2026, 12, 24)),)

    application.state.contexte.taux = taux
    return application


async def _projet(fabrique: Fabrique, organisation: uuid.UUID, nom: str = "Jouet") -> uuid.UUID:
    async with fabrique() as bd, bd.begin():
        projet = Projet(organisation_id=organisation, nom=nom, depot=f"exemple/{nom.lower()}")
        bd.add(projet)
        await bd.flush()
        return projet.id


@pytest.fixture
async def projet(fabrique: Fabrique, organisation: uuid.UUID) -> uuid.UUID:
    return await _projet(fabrique, organisation)


def tarif(modele: str = "modele-a", **autres: Any) -> dict[str, Any]:
    return {"modele": modele, "entree": "1", "sortie": "2.5", "devise": "EUR", **autres}


def corps(**autres: Any) -> dict[str, Any]:
    return {
        "fournisseur": "openai",
        "nom": "openai",
        "modeles": ["modele-a"],
        "tarifs": [tarif()],
        "plafond_mensuel_eur": "20.00",
        "valeur": CLE,
        **autres,
    }


def libre(adresse: str = "https://llm.exemple.fr/v1", nom: str = "Mon service") -> dict[str, Any]:
    return {"fournisseur": None, "service": {"nom": nom, "adresse": adresse}}


async def _nombre(fabrique: Fabrique, table: Any, organisation: uuid.UUID) -> int:
    async with fabrique() as bd:
        requete = select(func.count()).select_from(table)
        return await bd.scalar(requete.where(table.organisation_id == organisation)) or 0


async def test_liste_dit_ou_vont_les_donnees(admin: httpx.AsyncClient) -> None:
    lus = {f["identifiant"]: f for f in (await admin.get("/fournisseurs")).json()}
    assert list(lus) == ["mistral", "openai", "deepseek", "moonshot", "openrouter"]
    assert lus["deepseek"]["lieu"] == "République populaire de Chine."
    assert lus["moonshot"]["lieu"] is None
    assert lus["mistral"]["abonnement_aussi"] and not lus["openai"]["abonnement_aussi"]
    assert all(f["conditions"] and f["releve_le"] == "2026-12-28" for f in lus.values())


async def test_ajout_complet_sans_commande(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,
    organisation: uuid.UUID,
    fabrique: Fabrique,
    pilote: FauxPilote,
) -> None:
    prepare = await admin.post(
        f"/projets/{projet}/acces-cle/preparation", json={"fournisseur": "openai", "valeur": CLE}
    )
    lue = prepare.json()
    assert (lue["resultat"], lue["taux"][0]["valeur"]) == ("VALIDE", "1.25")
    assert [(m["modele"], m["tarif"]) for m in lue["modeles"]][:1] == [("modele-a", None)]
    assert "outils" in lue["modeles"][2]["refus"]
    assert await _nombre(fabrique, Acces, organisation) == 0  # rien n'est enregistré

    tarifs = [
        tarif("modele-a", entree="2", sortie="10", devise="USD", taux="1.25", taux_le="2026-12-24"),
        tarif("modele-b", seuil_long=272_000, entree_long="3", sortie_long="4"),
    ]
    reponse = await admin.post(
        f"/projets/{projet}/acces-cle",
        json=corps(modeles=["modele-b", "modele-a"], tarifs=tarifs),
    )
    assert reponse.status_code == 201, reponse.text
    cree = reponse.json()
    assert (cree["service"]["etat"], cree["cle_enregistree"]) == ("EN_COURS", True)
    assert cree["modeles"] == ["modele-a", "modele-b"] and cree["fournisseur_nom"] == "OpenAI"
    assert ("synchro",) in pilote.appels
    async with fabrique() as bd:
        lignes = {
            t.modele: t
            for t in await bd.scalars(
                select(TarifModele).where(TarifModele.organisation_id == organisation)
            )
        }
        assert (lignes["modele-a"].entree_eur, lignes["modele-a"].sortie_eur) == (D("1.6"), D(8))
        assert lignes["modele-a"].taux_le == date(2026, 12, 24)
        assert lignes["modele-a"].confirme_par == "porteur"
        assert lignes["modele-b"].sortie_long_eur == D(4)
        # Nouveaux modèles : à l'essai au niveau 1, jamais davantage sans accord (session 32).
        agents = list(await bd.scalars(select(Agent).where(Agent.organisation_id == organisation)))
    assert {a.modele for a in agents} == {"modele-a", "modele-b"}
    assert all(a.ajoute_le is not None for a in agents)

    tarifs_lus = (await admin.get(f"/projets/{projet}/acces/{cree['id']}/tarifs")).json()
    a, b = tarifs_lus["modeles"]
    assert (a["actuel"]["origine"], a["actuel"]["entree_eur"]) == ("CONFIRME", "1.600000")
    assert b["actuel"]["seuil_long"] == 272_000


@pytest.mark.parametrize(
    ("resultat", "message"),
    [
        (ResultatVerification.INVALIDE, "Clé refusée par le fournisseur (code 401)."),
        (ResultatVerification.INJOIGNABLE, "Le fournisseur ne répond pas."),
    ],
)
async def test_cle_refusee_ou_injoignable_rien_n_est_ajoute(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,
    organisation: uuid.UUID,
    fabrique: Fabrique,
    fournisseur: Fournisseur,
    resultat: ResultatVerification,
    message: str,
) -> None:
    fournisseur.resultat, fournisseur.message = resultat, message
    prepare = (
        await admin.post(
            f"/projets/{projet}/acces-cle/preparation",
            json={"fournisseur": "openai", "valeur": CLE},
        )
    ).json()
    assert (prepare["resultat"], prepare["message"]) == (resultat.value, message)
    assert (prepare["modeles"], prepare["taux"]) == ([], [])
    refus = await admin.post(f"/projets/{projet}/acces-cle", json=corps(**libre()))
    assert refus.status_code == 409
    assert refus.json()["detail"] == f"Rien n'a été ajouté. {message}"
    for table in (Acces, TarifModele, ServiceCompatible, Agent):
        assert await _nombre(fabrique, table, organisation) == 0


@pytest.mark.parametrize("panne", [httpx.ConnectError("x"), ListeInvalide("illisible"), None])
async def test_liste_de_modeles_inutilisable(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,
    application: FastAPI,
    fournisseur: Fournisseur,
    panne: Exception | None,
) -> None:
    fournisseur.panne = panne

    async def vide(*_: Any) -> tuple[ModeleDecouvert, ...]:
        return ()

    if panne is None:
        application.state.contexte.verificateur.modeles = vide
    refus = await admin.post(f"/projets/{projet}/acces-cle", json=corps())
    assert refus.status_code == 409
    assert "OpenAI accepte la clé, mais sa liste de modèles" in refus.json()["detail"]


@pytest.mark.parametrize(
    ("change", "code", "message"),
    [
        ({"modeles": ["absent"], "tarifs": []}, 409, "« absent » n'est pas dans la liste"),
        ({"modeles": ["sans-outils"], "tarifs": []}, 409, "Il n'utilise pas d'outils"),
        ({"tarifs": [tarif("modele-b")]}, 422, "modèle non choisi : « modele-b »"),
        ({"fournisseur": "inconnu"}, 422, "ne connaît pas ce fournisseur"),
        ({"fournisseur": "mistral"}, 422, "Indiquez d'où vient cette clé"),
        ({"fournisseur": "mistral", "origine_cle": "OUTIL"}, 422, "déclarez un accès de type"),
        ({"fournisseur": None}, 422, "Valeur refusée."),
        ({"tarifs": [tarif(devise="USD")]}, 422, "Valeur refusée."),
        ({"tarifs": [tarif(taux="2")]}, 422, "Valeur refusée."),
        ({"tarifs": [tarif(entree="-1")]}, 422, "supérieure ou égale à"),
        ({"tarifs": [tarif(seuil_long=1000)]}, 422, "Valeur refusée."),
        (
            {"tarifs": [tarif(devise="USD", taux="0", taux_le="2026-12-24")]},
            422,
            "supérieure ou égale à",
        ),
        (libre("http://llm.exemple.fr/v1"), 422, "https://"),
        (libre("https://10.0.0.1/v1"), 422, "adresse IP"),
        (libre("https://localhost/v1"), 422, "interne"),
        (libre("https://api.openai.com/v1"), 422, "choisissez-le dans la liste"),
        (libre(nom="???"), 422, "des lettres"),
    ],
)
async def test_demande_refusee_sans_rien_ecrire(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,
    organisation: uuid.UUID,
    fabrique: Fabrique,
    change: dict[str, Any],
    code: int,
    message: str,
) -> None:
    reponse = await admin.post(f"/projets/{projet}/acces-cle", json=corps(**change))
    assert reponse.status_code == code, reponse.text
    assert message in reponse.text
    assert CLE not in reponse.text
    assert await _nombre(fabrique, Acces, organisation) == 0


async def test_modele_exclu_ou_deja_servi(
    admin: httpx.AsyncClient, projet: uuid.UUID, organisation: uuid.UUID, fabrique: Fabrique
) -> None:
    async with fabrique() as bd, bd.begin():
        bd.add(
            Agent(
                organisation_id=organisation,
                adaptateur="moteur_neutre",
                fournisseur="openai",
                modele="modele-b",
                type_acces="cle_api",
                exclu=True,
            )
        )
    assert (await admin.post(f"/projets/{projet}/acces-cle", json=corps())).status_code == 201
    double = await admin.post(
        f"/projets/{projet}/acces-cle", json=corps(nom="second", modeles=["modele-a"])
    )
    assert double.status_code == 409 and "Un autre accès du projet" in double.json()["detail"]
    exclu = await admin.post(
        f"/projets/{projet}/acces-cle", json=corps(nom="second", modeles=["modele-b"], tarifs=[])
    )
    assert exclu.status_code == 409 and "Vous avez exclu" in exclu.json()["detail"]


async def test_nom_deja_pris(
    admin: httpx.AsyncClient, projet: uuid.UUID, organisation: uuid.UUID, fabrique: Fabrique
) -> None:
    assert (await admin.post(f"/projets/{projet}/acces-cle", json=corps())).status_code == 201
    pris = await admin.post(
        f"/projets/{projet}/acces-cle", json=corps(modeles=["modele-b"], tarifs=[])
    )
    assert pris.status_code == 409 and "« openai » existe déjà" in pris.json()["detail"]
    assert await _nombre(fabrique, Acces, organisation) == 1


async def test_service_libre_partage_et_adresse_immuable(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,
    organisation: uuid.UUID,
    fabrique: Fabrique,
    fournisseur: Fournisseur,
) -> None:
    un = await admin.post(f"/projets/{projet}/acces-cle", json=corps(nom="un", **libre()))
    assert un.status_code == 201, un.text
    assert un.json()["fournisseur"] == "service-mon-service"
    assert un.json()["service"]["adresse"] == "https://llm.exemple.fr/v1"
    # Même adresse sous un autre nom : le service déjà connu ; même nom ailleurs : refusé.
    deux = corps(
        nom="deux", modeles=["modele-b"], tarifs=[], **libre("https://LLM.exemple.fr/v1/", "Autre")
    )
    assert (await admin.post(f"/projets/{projet}/acces-cle", json=deux)).status_code == 201
    ailleurs = await admin.post(
        f"/projets/{projet}/acces-cle", json=corps(**libre("https://autre.exemple.fr/v1"))
    )
    assert ailleurs.status_code == 409 and "autre adresse" in ailleurs.json()["detail"]
    assert await _nombre(fabrique, ServiceCompatible, organisation) == 1
    [service] = [f for f in (await admin.get("/fournisseurs")).json() if f["adresse"]]
    assert (service["nom"], service["conditions"], service["lieu"]) == ("Mon service", None, None)
    # Le test d'une clé de service passe par son adresse, jamais par un nom inconnu.
    await admin.post(f"/projets/{projet}/acces/{un.json()['id']}/cle/tester")
    assert fournisseur.vus[-1] == ("service-mon-service", CLE)


async def test_prix_publies_en_dollars_par_la_liste(
    admin: httpx.AsyncClient, projet: uuid.UUID, fournisseur: Fournisseur
) -> None:
    fournisseur.prix = Prix(D("0.3"), D("1.5"))
    prepare = await admin.post(
        f"/projets/{projet}/acces-cle/preparation",
        json={"fournisseur": "openrouter", "valeur": CLE},
    )
    propose = prepare.json()["modeles"][0]["tarif"]
    assert (propose["entree"], propose["devise"], propose["origine"]) == (
        "0.300000",
        "USD",
        "PUBLIE",
    )
    assert propose["entree_eur"] is None  # aucun montant en euros sans taux confirmé


async def test_tarif_absent_puis_confirme(
    admin: httpx.AsyncClient, projet: uuid.UUID, pilote: FauxPilote
) -> None:
    cree = (await admin.post(f"/projets/{projet}/acces-cle", json=corps(tarifs=[]))).json()
    chemin = f"/projets/{projet}/acces/{cree['id']}"

    async def tarif_connu() -> bool:
        lus = (await admin.get(f"{chemin}/modeles")).json()["modeles"]
        [modele] = [m for m in lus if m["modele"] == "modele-a"]
        return bool(modele["tarif_connu"])

    assert not await tarif_connu()
    autre = await admin.put(f"{chemin}/tarifs", json={"tarifs": [tarif("modele-b")]})
    assert autre.status_code == 422 and "pas un modèle de cet accès" in autre.json()["detail"]
    pilote.appels.clear()
    pose = await admin.put(f"{chemin}/tarifs", json={"tarifs": [tarif()]})
    assert pose.status_code == 200 and ("synchro",) in pilote.appels
    assert await tarif_connu()


async def test_abonnement_sans_tarif(
    admin: httpx.AsyncClient, projet: uuid.UUID, organisation: uuid.UUID, fabrique: Fabrique
) -> None:
    async with fabrique() as bd, bd.begin():
        abonnement = Acces(
            organisation_id=organisation,
            projet_id=projet,
            nom="vibe",
            fournisseur="mistral",
            type_acces="abonnement",
            modeles=["m"],
        )
        inconnu = Acces(
            organisation_id=organisation,
            projet_id=projet,
            nom="ancien",
            fournisseur="disparu",
            type_acces="cle_api",
            modeles=["n"],
        )
        bd.add_all([abonnement, inconnu])
        await bd.flush()
        ids = abonnement.id, inconnu.id
    for acces_id, raison in zip(ids, ("Un abonnement", "ne connaît pas"), strict=True):
        refus = await admin.get(f"/projets/{projet}/acces/{acces_id}/tarifs")
        assert refus.status_code == 409 and raison in refus.json()["detail"]
    # Fournisseur inconnu : signalé, jamais supprimé, et les autres accès se lisent.
    lus = {a["nom"]: a for a in (await admin.get(f"/projets/{projet}/acces")).json()}
    assert lus["ancien"]["service"]["etat"] == "INCONNU"
    assert lus["ancien"]["modeles"] == ["n"] and lus["vibe"]["service"] is None


async def test_remplacement_refuse_garde_l_ancienne_cle(
    admin: httpx.AsyncClient, projet: uuid.UUID, fournisseur: Fournisseur, pilote: FauxPilote
) -> None:
    cree = (await admin.post(f"/projets/{projet}/acces-cle", json=corps())).json()
    chemin = f"/projets/{projet}/acces/{cree['id']}/cle"
    fournisseur.resultat = ResultatVerification.INVALIDE
    refus = await admin.put(chemin, json={"valeur": AUTRE_CLE})
    assert refus.status_code == 409 and "actuelle reste en place" in refus.json()["detail"]
    fournisseur.resultat = ResultatVerification.VALIDE
    await admin.post(f"{chemin}/tester")
    assert fournisseur.vus[-1] == ("openai", CLE)
    pilote.appels.clear()
    assert (await admin.put(chemin, json={"valeur": AUTRE_CLE})).status_code == 200
    assert ("synchro",) in pilote.appels
    await admin.post(f"{chemin}/tester")
    assert fournisseur.vus[-1] == ("openai", AUTRE_CLE)
    assert (await admin.delete(chemin)).json()["service"]["etat"] == "RETIRE"
    assert (await admin.delete(chemin)).status_code == 409


async def test_moteur_injoignable_l_acces_est_garde(
    admin: httpx.AsyncClient, projet: uuid.UUID, pilote: FauxPilote
) -> None:
    pilote.injoignable = True
    cree = await admin.post(f"/projets/{projet}/acces-cle", json=corps())
    assert cree.status_code == 201 and cree.json()["moteur_joignable"] is False


async def test_sans_passerelle(
    admin: httpx.AsyncClient, projet: uuid.UUID, application: FastAPI
) -> None:
    application.state.contexte = replace(application.state.contexte, passerelle=None)
    refus = await admin.post(f"/projets/{projet}/acces-cle", json=corps())
    assert refus.status_code == 409 and "n'est pas installée" in refus.json()["detail"]


async def test_acces_reserve_a_l_administrateur(connexion: Connexion, projet: uuid.UUID) -> None:
    lecteur = await connexion("lecteur", role="RELECTEUR")
    assert (await lecteur.get("/fournisseurs")).status_code == 200
    preparation = {"fournisseur": "openai", "valeur": CLE}
    for chemin, demande in (("acces-cle/preparation", preparation), ("acces-cle", corps())):
        reponse = await lecteur.post(f"/projets/{projet}/{chemin}", json=demande)
        assert reponse.status_code == 403


async def test_isolation_entre_organisations(
    admin: httpx.AsyncClient, projet: uuid.UUID, fabrique: Fabrique
) -> None:
    """Ni les services, ni les tarifs, ni les accès d'une autre organisation ne se voient."""
    async with fabrique() as bd, bd.begin():
        autre = uuid.uuid4()
        ailleurs = Projet(organisation_id=autre, nom="Ailleurs", depot="autre/depot")
        bd.add_all(
            [
                ailleurs,
                ServiceCompatible(
                    organisation_id=autre,
                    identifiant="service-mon-service",
                    nom="Secret d'ailleurs",
                    adresse="https://ailleurs.exemple.fr/v1",
                ),
                TarifModele(
                    organisation_id=autre,
                    fournisseur="openai",
                    modele="modele-a",
                    entree=D(9),
                    sortie=D(9),
                    devise="EUR",
                    taux=D(1),
                    entree_eur=D(9),
                    sortie_eur=D(9),
                    confirme_le=datetime.now(UTC),
                    confirme_par="autre",
                ),
            ]
        )
        await bd.flush()
        acces = Acces(
            organisation_id=autre,
            projet_id=ailleurs.id,
            nom="ailleurs",
            fournisseur="openai",
            type_acces="cle_api",
            modeles=["modele-a"],
        )
        bd.add(acces)
        await bd.flush()
        projet_ailleurs, acces_ailleurs = ailleurs.id, acces.id
    assert "ailleurs" not in (await admin.get("/fournisseurs")).text
    for chemin in (
        f"/projets/{projet_ailleurs}/acces/{acces_ailleurs}/tarifs",
        f"/projets/{projet}/acces/{acces_ailleurs}/tarifs",
    ):
        assert (await admin.get(chemin)).status_code == 404
        assert (await admin.put(chemin, json={"tarifs": [tarif()]})).status_code == 404
    etranger = await admin.post(f"/projets/{projet_ailleurs}/acces-cle", json=corps())
    assert etranger.status_code == 404
    prepare = await admin.post(
        f"/projets/{projet}/acces-cle/preparation", json={"fournisseur": "openai", "valeur": CLE}
    )
    assert prepare.json()["modeles"][0]["tarif"] is None
    # Le même nom de service, à une autre adresse, reste libre pour cette organisation.
    cree = await admin.post(f"/projets/{projet}/acces-cle", json=corps(**libre()))
    assert cree.status_code == 201, cree.text


async def test_aucune_cle_en_clair(
    admin: httpx.AsyncClient,
    projet: uuid.UUID,
    organisation: uuid.UUID,
    fabrique: Fabrique,
    fournisseur: Fournisseur,
) -> None:
    """Réponses, journal d'audit et base : la valeur n'est nulle part en clair."""
    reponses = [await admin.post(f"/projets/{projet}/acces-cle", json=corps())]
    acces_id = reponses[0].json()["id"]
    chemin = f"/projets/{projet}/acces/{acces_id}"
    reponses.append(await admin.put(f"{chemin}/cle", json={"valeur": AUTRE_CLE}))
    fournisseur.resultat = ResultatVerification.INVALIDE
    reponses.append(await admin.put(f"{chemin}/cle", json={"valeur": CLE}))
    reponses += [
        await admin.get(c) for c in (chemin.rsplit("/", 1)[0], f"{chemin}/tarifs", "/fournisseurs")
    ]
    # Saisie invalide : FastAPI rendrait d'ordinaire la valeur reçue.
    reponses.append(await admin.post(f"/projets/{projet}/acces-cle", json=corps(nom=12)))
    textes = [r.text for r in reponses]
    async with fabrique() as bd:
        types = set(
            await bd.scalars(
                select(Evenement.type).where(Evenement.organisation_id == organisation)
            )
        )
        tables = await bd.scalars(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        )
        for table in tables.all():
            lignes = await bd.scalars(text(f'SELECT row_to_json(t)::text FROM "{table}" t'))  # noqa: S608
            textes.extend(lignes.all())
    assert {"humain.acces.cree", "humain.acces.cle_enregistree"} <= types
    entier = "\n".join(textes)
    assert CLE not in entier and AUTRE_CLE not in entier


# --- Session 35 : un modèle, une ligne ; pour l'assistant seulement ; devise ----------------------


def _alias(fournisseur: Fournisseur, declares: dict[str, tuple[str, ...]]) -> None:
    """La liste de la clé publie ces modèles, avec leurs alias."""

    async def modeles(f: FournisseurCle, valeur: str) -> tuple[ModeleDecouvert, ...]:
        return tuple(
            ModeleDecouvert(f.identifiant, n, 1000, True, alias=a) for n, a in declares.items()
        )

    fournisseur.modeles = modeles  # type: ignore[method-assign]


async def test_preparation_une_ligne_par_modele(
    admin: httpx.AsyncClient, projet: uuid.UUID, fournisseur: Fournisseur
) -> None:
    _alias(
        fournisseur,
        {
            "mistral-5-0-flash": ("mistral-5-flash",),
            "mistral-5-flash": ("mistral-5-0-flash",),
            "mistral-large-4": (),
            "mistral-large-4-0": (),
        },
    )
    lue = (
        await admin.post(
            f"/projets/{projet}/acces-cle/preparation",
            json={"fournisseur": "mistral", "valeur": CLE},
        )
    ).json()
    assert {m["modele"]: m["autres_noms"] for m in lue["modeles"]} == {
        "mistral-5-flash": ["mistral-5-0-flash"],
        "mistral-large-4": [],
        "mistral-large-4-0": [],
    }
    assert lue["fournisseur"]["devise"] == "USD"
    double = await admin.post(
        f"/projets/{projet}/acces-cle",
        json=corps(
            fournisseur="mistral",
            origine_cle="CONSOLE",
            modeles=["mistral-5-flash", "mistral-5-0-flash"],
            tarifs=[],
        ),
    )
    assert double.status_code == 409, double.text
    assert "deux noms du même modèle" in double.json()["detail"]


async def test_ajout_pour_l_assistant_seulement(
    admin: httpx.AsyncClient, projet: uuid.UUID, organisation: uuid.UUID, fabrique: Fabrique
) -> None:
    hors = await admin.post(
        f"/projets/{projet}/acces-cle", json=corps(modeles_assistant_seulement=["modele-b"])
    )
    assert hors.status_code == 422 and "« modele-b »" in hors.json()["detail"]
    assert await _nombre(fabrique, Acces, organisation) == 0
    cree = await admin.post(
        f"/projets/{projet}/acces-cle",
        json=corps(modeles=["modele-a", "modele-b"], modeles_assistant_seulement=["modele-b"]),
    )
    assert cree.status_code == 201, cree.text
    agents = {a["modele"]: a["exclu"] for a in (await admin.get("/agents")).json()}
    assert agents == {"modele-a": False, "modele-b": True}


async def test_modele_exclu_ajoutable_pour_l_assistant_seulement(
    admin: httpx.AsyncClient, projet: uuid.UUID, organisation: uuid.UUID, fabrique: Fabrique
) -> None:
    async with fabrique() as bd, bd.begin():
        bd.add(
            Agent(
                organisation_id=organisation,
                adaptateur="moteur_neutre",
                fournisseur="openai",
                modele="modele-a",
                type_acces="cle_api",
                exclu=True,
            )
        )
    lue = (
        await admin.post(
            f"/projets/{projet}/acces-cle/preparation",
            json={"fournisseur": "openai", "valeur": CLE},
        )
    ).json()
    etats = {m["modele"]: (m["refus"], m["exclu"]) for m in lue["modeles"]}
    assert etats["modele-a"] == ("Vous avez exclu ce modèle.", True)
    assert etats["sans-outils"][1] is False
    cree = await admin.post(
        f"/projets/{projet}/acces-cle", json=corps(modeles_assistant_seulement=["modele-a"])
    )
    assert cree.status_code == 201, cree.text
    assert (await admin.get("/agents")).json()[0]["exclu"] is True


async def test_devise_inconnue_d_un_service_par_adresse(
    admin: httpx.AsyncClient, projet: uuid.UUID
) -> None:
    lue = (
        await admin.post(
            f"/projets/{projet}/acces-cle/preparation", json={**libre(), "valeur": CLE}
        )
    ).json()
    assert lue["fournisseur"]["devise"] is None
