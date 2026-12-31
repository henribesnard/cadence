"""Clés d'API ajoutées depuis l'interface, contre la vraie LiteLLM (session 34, ADR 0030).

Critères d'acceptation de `sessions/34-fournisseurs-cle-api.md` : un accès de chaque fournisseur
ajouté par l'API de l'écran sert à une passe sans commande ni redémarrage, à son tarif ; l'ancienne
installation par fichier continue ; clé remplacée ou retirée pendant un appel ; adresses internes,
redirections et DNS changeant refusés ; aucune clé en clair. Banc : `aides/passerelle_tls.py`.
"""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.api import FauxPilote, application_de_test, client_http, configuration_api, connecter
from aides.passerelle import SEL_ESSAI, AgentConsommateur, AppelRefuse
from aides.passerelle_tls import AUTRE_LIBRE, LIBRE, Banc34, banc_tls
from aides.pilotage import Banc, SessionJouet, creer_projet, passes
from cadence.adaptateurs.interface import OrdreDePasse
from cadence.adaptateurs.simule import Scenario
from cadence.adaptateurs.taux_change import Taux
from cadence.adaptateurs.verification_acces import VerificateurHttp
from cadence.domaine.budgets import GrilleTarifaire, TarifModele
from cadence.domaine.etats.modele import Etat
from cadence.passerelle.client import ErreurPasserelle
from cadence.passerelle.inference import ClientInference, Texte
from cadence.passerelle.regles import (
    AccesCleApi,
    cle_de_passe,
    generer_configuration,
    modele_passerelle,
    nom_gere,
    variable_cle,
)
from cadence.passerelle.sortie_sure import sceller
from cadence.persistance.coffre import Coffre
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, CleAcces, Passe, Session, Utilisateur
from cadence.pilotage.activites_passerelle import (
    ActivitesPasserelle,
    ClePasseRefusee,
    MesureIncomplete,
)
from cadence.pilotage.activites_synchro import ActivitesSynchro
from cadence.pilotage.types import (
    ClePasse,
    DemandeClePasse,
    FermetureCle,
    LectureMesure,
    MesurePasserelle,
)

D = Decimal
ANCIEN = "mistral-poste"
GRILLE_FICHIER = """\
date: "2026-12-08"
cout_defaut_passe_eur: "0.10"
modeles:
  mistral-ancien:
    fournisseur: mistral
    entree_eur_par_million: "1"
    sortie_eur_par_million: "2"
"""
"""Grille du fichier : le seul modèle que le poste réglait avant la session 34."""
GRILLE = GrilleTarifaire(
    date(2026, 12, 8), D("0.10"), {"mistral-ancien": TarifModele("mistral", D(1), D(2))}
)
TAUX_USD = Taux("USD", D("1.25"), date(2026, 12, 24))
CLE_DU_FICHIER = "essai-bonne-fichier"


@pytest.fixture(scope="module")
def tls(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Banc34]:
    configuration = generer_configuration(
        [AccesCleApi(ANCIEN, "mistral", ("mistral-ancien",))], GRILLE
    )
    with banc_tls(
        tmp_path_factory.mktemp("s34"), configuration, {variable_cle(ANCIEN): CLE_DU_FICHIER}
    ) as banc:
        yield banc


@dataclass
class Monde:
    """L'API de l'écran, l'activité de synchronisation et les activités d'une passe."""

    tls: Banc34
    fabrique: async_sessionmaker[AsyncSession]
    api: httpx.AsyncClient
    organisation: uuid.UUID
    projet: uuid.UUID
    synchro: ActivitesSynchro
    passe: ActivitesPasserelle
    cles: set[str] = field(default_factory=set)
    numero: int = 0

    async def ajouter(
        self, nom: str, choix: dict[str, Any], modeles: list[str], **autres: Any
    ) -> dict[str, Any]:
        """Le parcours de l'écran : préparer, reprendre les tarifs proposés, confirmer."""
        cle = autres.pop("cle", f"essai-bonne-{nom}-{uuid.uuid4().hex}")
        self.cles.add(cle)
        prepare = await self.api.post(
            f"/projets/{self.projet}/acces-cle/preparation", json={**choix, "valeur": cle}
        )
        assert prepare.status_code == 200, prepare.text
        lue = prepare.json()
        assert lue["resultat"] == "VALIDE", lue["message"]
        proposes = {m["modele"]: m["tarif"] for m in lue["modeles"]}
        tarifs = []
        for modele in modeles:
            t = proposes[modele] or {"entree": "1", "sortie": "2", "devise": "EUR"}
            tarif = {
                champ: t.get(champ)
                for champ in ("entree", "sortie", "seuil_long", "entree_long", "sortie_long")
            }
            tarif |= {"modele": modele, "devise": t["devise"]}
            if t["devise"] == "USD":
                tarif |= {"taux": lue["taux"][0]["valeur"], "taux_le": lue["taux"][0]["le"]}
            tarifs.append(tarif)
        corps = {
            **choix,
            "nom": nom,
            "modeles": modeles,
            "tarifs": tarifs,
            "plafond_mensuel_eur": "20.00",
            "origine_cle": "CONSOLE",
            "valeur": cle,
            **autres,
        }
        reponse = await self.api.post(f"/projets/{self.projet}/acces-cle", json=corps)
        assert reponse.status_code == 201, reponse.text
        cree: dict[str, Any] = reponse.json()
        return cree

    async def acces(self, acces_id: str) -> dict[str, Any]:
        lus = (await self.api.get(f"/projets/{self.projet}/acces")).json()
        [lu] = [a for a in lus if a["id"] == acces_id]
        return dict(lu)

    async def ouvrir(self, modele: str, budget: str = "5") -> tuple[ClePasse, str]:
        passe_id = uuid7()
        self.numero += 1
        async with self.fabrique() as bd, bd.begin():
            session_id = await bd.scalar(select(Session.id).where(Session.projet_id == self.projet))
            bd.add(
                Passe(
                    id=passe_id,
                    organisation_id=self.organisation,
                    session_id=session_id,
                    numero=self.numero,
                    type="DEVELOPPEMENT",
                )
            )
        cle = await self.passe.ouvrir_cle_passe(
            DemandeClePasse(
                passe_id=passe_id,
                projet_id=self.projet,
                organisation_id=self.organisation,
                session_numero="01",
                modele=modele,
                budget_eur=D(budget),
                duree_max=timedelta(hours=1),
                instant=datetime.now(UTC),
                evenement_id=uuid7(),
            )
        )
        assert cle is not None
        return cle, cle_de_passe(SEL_ESSAI, passe_id)

    async def fermer(self, cle: ClePasse) -> MesurePasserelle:
        fin = await self.passe.revoquer_cle_passe(
            FermetureCle(
                cle=cle,
                projet_id=self.projet,
                organisation_id=self.organisation,
                session_numero="01",
                instant=datetime.now(UTC),
                evenement_id=uuid7(),
            )
        )
        async with asyncio.timeout(40):
            while True:
                try:
                    return await self.passe.mesurer_cle_passe(LectureMesure(cle, fin))
                except MesureIncomplete:
                    await asyncio.sleep(0.5)

    async def converser(self, cle: ClePasse, valeur: str, texte: str = "un deux") -> httpx.Response:
        return await converser(self.tls.url, valeur, cle.modele_passerelle, texte)


async def converser(url: str, cle: str, modele: str, texte: str = "un deux") -> httpx.Response:
    async with httpx.AsyncClient(base_url=url, timeout=60) as client:
        return await client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {cle}"},
            json={
                "model": modele,
                "messages": [{"role": "user", "content": texte}],
                "max_tokens": 5,
            },
        )


@pytest.fixture
async def monde(
    tls: Banc34,
    fabrique: async_sessionmaker[AsyncSession],
    environnement: dict[str, str],
    tmp_path: Path,
) -> AsyncIterator[Monde]:
    projet, organisation = await creer_projet(
        fabrique, [SessionJouet("01", "Socle", fichiers=("src/a/**",))]
    )
    async with fabrique() as bd, bd.begin():
        bd.add(Utilisateur(organisation_id=organisation, login="porteur", role="ADMIN"))
    fichier = tmp_path / "grille.yaml"
    fichier.write_text(GRILLE_FICHIER, encoding="utf-8")
    configuration = configuration_api(
        environnement, organisation, CADENCE_GRILLE_TARIFAIRE=str(fichier)
    )
    transport = tls.transport()

    async def taux() -> tuple[Taux, ...]:
        return (TAUX_USD,)

    application = application_de_test(
        configuration, fabrique, FauxPilote(), VerificateurHttp(transport=transport), tls.client()
    )
    contexte = application.state.contexte
    contexte.taux = taux
    async with client_http(application) as api:
        await connecter(api, "porteur")
        coffre = contexte.coffre_secrets
        assert isinstance(coffre, Coffre)
        yield Monde(
            tls,
            fabrique,
            api,
            organisation,
            projet,
            ActivitesSynchro(fabrique, GRILLE, tls.client(), coffre),
            ActivitesPasserelle(fabrique, GRILLE, tls.client(), SEL_ESSAI),
        )
    # Un essai ne laisse ni accès à régler ni modèle dans la passerelle partagée.
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(CleAcces).values(service_revision=None))
    for pose in await tls.client().modeles_poses():
        await tls.client().oter_modele(pose.id)


FOURNISSEURS: list[tuple[dict[str, Any], str, str, str, str, str]] = [
    # (choix, modèle, hôte, prix lu et prix écrit dans la devise publiée, taux)
    ({"fournisseur": "mistral"}, "mistral-5-flash", "api.mistral.ai", "0.21", "0.60", "1"),
    ({"fournisseur": "openai"}, "gpt-6.2-sol", "api.openai.com", "2", "10", "1.25"),
    ({"fournisseur": "deepseek"}, "deepseek-flash", "api.deepseek.com", "0.30", "1.20", "1.25"),
    ({"fournisseur": "moonshot"}, "kimi-k3", "api.moonshot.ai", "3", "15", "1.25"),
    ({"fournisseur": "openrouter"}, "editeur/modele-ouvert", "openrouter.ai", "3", "15", "1.25"),
    (
        {"service": {"nom": "Service libre", "adresse": f"https://{LIBRE}/v1"}},
        "simule-dev-a",
        LIBRE,
        "1",
        "2",
        "1",
    ),
]


async def test_chaque_fournisseur_ajoute_depuis_l_ecran_sert_a_une_passe(monde: Monde) -> None:
    """Critère 1, sans commande ni redémarrage : six accès, chacun à son tarif et avec sa clé."""
    ajoutes = []
    for i, (choix, modele, *_) in enumerate(FOURNISSEURS):
        cree = await monde.ajouter(f"acces-{i}", choix, [modele])
        assert cree["service"]["etat"] == "EN_COURS"
        ajoutes.append(cree["id"])
    bilan = await monde.synchro.synchroniser_passerelle()
    assert [p.projet_id for p in bilan.servis] == [monde.projet] and not bilan.a_reprendre
    for i, (_, modele, hote, entree, sortie, taux) in enumerate(FOURNISSEURS):
        assert (await monde.acces(ajoutes[i]))["service"]["etat"] == "PRET"
        cle, valeur = await monde.ouvrir(modele)
        reponse = await monde.converser(cle, valeur)
        assert reponse.status_code == 200, reponse.text
        recue = monde.tls.recues()[-1]
        assert (recue["hote"], recue["modele"]) == (hote, modele)
        assert recue["authorization"].startswith(f"Bearer essai-bonne-acces-{i}-")
        mesure = await monde.fermer(cle)
        assert (mesure.jetons_entree, mesure.jetons_sortie) == (2, 5)
        euros = [
            (D(prix) / D(taux)).quantize(D("0.000001")) * jetons / 1_000_000
            for prix, jetons in ((entree, 2), (sortie, 5))
        ]
        assert mesure.cout_eur == sum(euros, D(0)).quantize(D("0.000001")), modele
    # Rejouée, la synchronisation ne change plus rien.
    avant = {p.id for p in await monde.tls.client().modeles_poses()}
    assert (await monde.synchro.synchroniser_passerelle()).servis == ()
    assert {p.id for p in await monde.tls.client().modeles_poses()} == avant and len(avant) == 6


async def test_passe_entiere_sur_un_service_libre(monde: Monde, env: WorkflowEnvironment) -> None:
    """Un projet mené de bout en bout avec le seul accès ajouté par son adresse."""
    modeles = ["simule-dev-a", "simule-dev-b", "simule-recette-a", "simule-recette-b"]
    cree = await monde.ajouter(
        "libre", {"service": {"nom": "Service", "adresse": f"https://{LIBRE}/v1"}}, modeles
    )
    await monde.synchro.synchroniser_passerelle()
    banc = Banc(env.client, monde.fabrique, Scenario(), grille=GRILLE, passerelle=monde.passe)

    async def appeler(cle: str, ordre: OrdreDePasse) -> None:
        nom = nom_gere(uuid.UUID(cree["id"]), ordre.modele or "")
        reponse = await converser(monde.tls.url, cle, nom, "mille-100")
        if reponse.status_code != 200:
            raise AppelRefuse(reponse.status_code, reponse.text)

    agent = AgentConsommateur(banc.adaptateur, appeler)
    banc.agent = agent
    async with banc.worker():
        suivi = await banc.demarrer(monde.projet, monde.organisation)
        bilan = await asyncio.wait_for(suivi.result(), 120)
    assert bilan.etats == {"01": Etat.FUSIONNEE} and agent.refus == []
    lignes = [p for _, p in await passes(monde.fabrique, monde.projet)]
    # 100 000 jetons à 1 €/M et 5 à 2 €/M = 0,10001 €, gardé à quatre décimales.
    assert [p.cout_eur for p in lignes] == [D("0.1000")] * len(lignes) and lignes


async def test_tarif_des_longs_appels(monde: Monde) -> None:
    """Au-delà de 272 000 jetons lus, tout l'appel est au tarif long, chez LiteLLM comme ici."""
    await monde.ajouter("openai", {"fournisseur": "openai"}, ["gpt-6.3-astra"])
    await monde.synchro.synchroniser_passerelle()
    cle, valeur = await monde.ouvrir("gpt-6.3-astra", "50")
    assert (await monde.converser(cle, valeur, "mille-272")).status_code == 200
    assert (await monde.converser(cle, valeur, "mille-300")).status_code == 200
    etat = await monde.tls.client().etat_cle(cle.empreinte)
    mesure = await monde.fermer(cle)
    # 8, 40, 16 et 60 dollars à 1,25 : 6,40, 32, 12,80 et 48 euros par million.
    attendu = (D(272_000) * D("6.4") + 5 * 32 + D(300_000) * D("12.8") + 5 * 48) / 1_000_000
    assert mesure.cout_eur == attendu
    assert etat is not None and etat.depense_temps_reel is not None
    assert abs(etat.depense_temps_reel - attendu) < D("1e-6")


async def test_cle_remplacee_puis_retiree_pendant_un_appel(monde: Monde) -> None:
    """Critère 3 : l'appel en cours finit, l'ancienne clé ne sert plus ensuite."""
    cree = await monde.ajouter("ds", {"fournisseur": "deepseek"}, ["deepseek-flash"])
    chemin = f"/projets/{monde.projet}/acces/{cree['id']}/cle"
    await monde.synchro.synchroniser_passerelle()
    cle, valeur = await monde.ouvrir("deepseek-flash")
    en_cours = asyncio.create_task(monde.converser(cle, valeur, "attendre-3"))
    await asyncio.sleep(1)
    # Refusée par le fournisseur : la clé qui sert reste en place.
    refus = await monde.api.put(chemin, json={"valeur": "mauvaise-cle-essai"})
    assert refus.status_code == 409 and "clé actuelle reste en place" in refus.json()["detail"]
    nouvelle = f"essai-bonne-nouvelle-{uuid.uuid4().hex}"
    monde.cles.add(nouvelle)
    change = await monde.api.put(chemin, json={"valeur": nouvelle})
    assert change.status_code == 200 and change.json()["service"]["etat"] == "EN_COURS"
    await monde.synchro.synchroniser_passerelle()
    assert (await en_cours).status_code == 200
    assert (await monde.converser(cle, valeur)).status_code == 200
    assert monde.tls.recues()[-1]["authorization"] == f"Bearer {nouvelle}"
    assert len(await monde.tls.client().modeles_poses()) == 1

    # Retrait : la passe ouverte finit son travail, aucune autre ne commence.
    en_cours = asyncio.create_task(monde.converser(cle, valeur, "attendre-3"))
    await asyncio.sleep(1)
    retire = await monde.api.delete(chemin)
    assert retire.json()["service"]["etat"] == "RETIRE"
    await monde.synchro.synchroniser_passerelle()
    assert (await en_cours).status_code == 200
    assert (await monde.converser(cle, valeur)).status_code == 200
    with pytest.raises(ClePasseRefusee, match="a été retirée"):
        await monde.ouvrir("deepseek-flash")
    mesure = await monde.fermer(cle)
    assert mesure.nb_appels == 4
    await monde.synchro.synchroniser_passerelle()
    assert await monde.tls.client().modeles_poses() == []
    apres = await converser(monde.tls.url, monde.tls.cle_maitre, cle.modele_passerelle)
    assert apres.status_code == 400

    # Une nouvelle clé remet l'accès en service.
    monde.cles.add("essai-bonne-de-retour")
    await monde.api.put(chemin, json={"valeur": "essai-bonne-de-retour"})
    await monde.synchro.synchroniser_passerelle()
    assert (await monde.acces(cree["id"]))["service"]["etat"] == "PRET"
    cle, valeur = await monde.ouvrir("deepseek-flash")
    assert (await monde.converser(cle, valeur)).status_code == 200


async def test_installation_par_fichier_puis_prise_en_charge(monde: Monde) -> None:
    """Critère 6 : l'accès du poste marche sans rien faire ; enregistrer sa clé le confie à
    Cadence, sans interruption et sans retomber sur la clé du fichier."""
    async with monde.fabrique() as bd, bd.begin():
        ancien = Acces(
            organisation_id=monde.organisation,
            projet_id=monde.projet,
            nom=ANCIEN,
            fournisseur="mistral",
            type_acces="cle_api",
            modeles=["mistral-ancien"],
        )
        bd.add(ancien)
        await bd.flush()
        acces_id = str(ancien.id)
    await monde.synchro.synchroniser_passerelle()
    assert (await monde.acces(acces_id))["service"]["etat"] == "SERVEUR"
    cle, valeur = await monde.ouvrir("mistral-ancien")
    assert cle.modele_passerelle == modele_passerelle(ANCIEN, "mistral-ancien")
    assert (await monde.converser(cle, valeur)).status_code == 200
    assert monde.tls.recues()[-1]["authorization"] == f"Bearer {CLE_DU_FICHIER}"

    monde.cles.add("essai-bonne-coffre")
    change = await monde.api.put(
        f"/projets/{monde.projet}/acces/{acces_id}/cle",
        json={"valeur": "essai-bonne-coffre", "origine_cle": "CONSOLE"},
    )
    assert change.json()["service"]["etat"] == "EN_COURS"
    # Avant la synchronisation, le nom du fichier sert encore.
    entre_deux, valeur_2 = await monde.ouvrir("mistral-ancien")
    assert (await monde.converser(entre_deux, valeur_2)).status_code == 200
    await monde.synchro.synchroniser_passerelle()
    nouvelle, valeur_3 = await monde.ouvrir("mistral-ancien")
    assert nouvelle.modele_passerelle == nom_gere(uuid.UUID(acces_id), "mistral-ancien")
    assert (await monde.converser(nouvelle, valeur_3)).status_code == 200
    assert monde.tls.recues()[-1]["authorization"] == "Bearer essai-bonne-coffre"
    # La passe commencée avant finit sur le réglage qu'elle connaît.
    assert (await monde.converser(cle, valeur)).status_code == 200


async def test_adresse_libre_redirigee_ou_devenue_interne_refusee(monde: Monde) -> None:
    """Critère 4, à l'appel : la vérification à l'ajout ne suffit pas."""
    await monde.ajouter(
        "rebond",
        {"service": {"nom": "Rebond", "adresse": f"https://{AUTRE_LIBRE}/v1"}},
        ["simule-dev-a"],
    )
    await monde.synchro.synchroniser_passerelle()
    cle, valeur = await monde.ouvrir("simule-dev-a")
    assert (await monde.converser(cle, valeur)).status_code == 200
    flux = [
        f
        async for f in ClientInference(monde.tls.url).repondre(
            valeur, cle.modele_passerelle, [{"role": "user", "content": "un"}], jetons_max=3
        )
    ]
    assert any(isinstance(f, Texte) for f in flux)

    # Le DNS change de réponse : la connexion suivante est refusée avant de partir. Les connexions
    # déjà ouvertes, vers l'adresse vérifiée, se ferment au bout de cinq secondes.
    await asyncio.sleep(6)
    monde.tls.resoudre(AUTRE_LIBRE, monde.tls.adresse_interne)
    try:
        refus = await monde.converser(cle, valeur)
        assert refus.status_code >= 400
        assert monde.tls.recues_interne() == 0
        monde.tls.resoudre(AUTRE_LIBRE, "127.0.0.1")
        assert (await monde.converser(cle, valeur)).status_code >= 400
    finally:
        monde.tls.resoudre(AUTRE_LIBRE, monde.tls.adresse_faux)
    await asyncio.sleep(6)  # LiteLLM écarte quelques secondes un modèle qui vient d'échouer
    assert (await monde.converser(cle, valeur)).status_code == 200

    # Redirection : à l'ajout, puis à l'appel si le service se met à rediriger.
    prepare = await monde.api.post(
        f"/projets/{monde.projet}/acces-cle/preparation",
        json={
            "service": {"nom": "Dévié", "adresse": f"https://{LIBRE}/redirige"},
            "valeur": "essai-bonne-deviee",
        },
    )
    assert prepare.json()["resultat"] == "INJOIGNABLE"
    assert "renvoie vers une autre adresse" in prepare.json()["message"]
    [pose] = await monde.tls.client().modeles_poses()
    async with httpx.AsyncClient(
        base_url=monde.tls.url, headers={"Authorization": f"Bearer {monde.tls.cle_maitre}"}
    ) as admin:
        reponse = await admin.post(
            "/model/new",
            json={
                "model_name": "essai-devie",
                "litellm_params": {
                    "model": "openai/simule-dev-a",
                    "api_base": sceller(f"https://{LIBRE}/redirige"),
                    "api_key": "essai-bonne-appel-devie",
                },
                "model_info": {
                    "id": "essai-devie",
                    "cadence_acces": pose.acces_id,
                    "cadence_adresse_libre": True,
                },
            },
        )
        assert reponse.status_code == 200, reponse.text
    vues = monde.tls.cles_vues().get(LIBRE, [])
    devie = await converser(monde.tls.url, monde.tls.cle_maitre, "essai-devie")
    assert devie.status_code >= 400
    # Le service a bien reçu l'appel et répondu par une redirection, que rien n'a suivie.
    assert len(monde.tls.cles_vues()[LIBRE]) == len(vues) + 1
    assert monde.tls.recues_interne() == 0


async def test_redemarrage_de_la_passerelle_et_aucune_cle_en_clair(monde: Monde) -> None:
    """La passerelle retrouve seule les accès ajoutés ; critère 5 : aucune clé hors du coffre."""
    cree = await monde.ajouter("oa", {"fournisseur": "openai"}, ["gpt-6.2-sol"])
    await monde.synchro.synchroniser_passerelle()
    await asyncio.to_thread(monde.tls.redemarrer)
    monde.passe.passerelle = monde.tls.client()
    monde.synchro.passerelle = monde.tls.client()
    cle, valeur = await monde.ouvrir("gpt-6.2-sol")
    assert (await monde.converser(cle, valeur)).status_code == 200
    [avant] = await monde.tls.client().modeles_poses()
    # Vidée, elle est remplie de nouveau, à l'identique, au passage suivant.
    await monde.tls.client().oter_modele(avant.id)
    await monde.synchro.synchroniser_passerelle()
    assert await monde.tls.client().modeles_poses() == [avant]

    traces = [monde.tls.journaux(), json.dumps(await monde.acces(cree["id"]))]
    async with httpx.AsyncClient(
        base_url=monde.tls.url, headers={"Authorization": f"Bearer {monde.tls.cle_maitre}"}
    ) as admin:
        traces.append((await admin.get("/model/info")).text)
    async with monde.fabrique() as bd:
        tables = await bd.scalars(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        )
        for table in tables.all():
            lignes = await bd.scalars(text(f'SELECT row_to_json(t)::text FROM "{table}" t'))  # noqa: S608
            traces.extend(lignes.all())
    entier = "\n".join(traces)
    assert monde.cles and not [c for c in monde.cles if c in entier]


async def test_cle_maitresse_changee(monde: Monde) -> None:
    """LiteLLM ne sait plus lire les clés chiffrées par l'ancienne : Cadence les pose de nouveau."""
    await monde.ajouter("oa", {"fournisseur": "openai"}, ["gpt-6.2-sol"])
    await monde.synchro.synchroniser_passerelle()
    await asyncio.to_thread(monde.tls.changer_la_cle_maitresse)
    monde.passe.passerelle = monde.synchro.passerelle = monde.tls.client()
    await monde.synchro.synchroniser_passerelle()
    assert len(await monde.tls.client().modeles_poses()) == 1
    cle, valeur = await monde.ouvrir("gpt-6.2-sol")
    reponse = await monde.converser(cle, valeur)
    assert reponse.status_code == 200, reponse.text


async def test_un_acces_defectueux_n_arrete_pas_les_autres(monde: Monde) -> None:
    """Critère 2 et livrable 6 : l'erreur nomme l'accès fautif, les autres servent."""
    bon = await monde.ajouter("bon", {"fournisseur": "deepseek"}, ["deepseek-flash"])
    casse = await monde.ajouter("casse", {"fournisseur": "openai"}, ["gpt-6.2-sol"])
    sans_tarif = await monde.ajouter("kimi", {"fournisseur": "moonshot"}, ["kimi-k3"], tarifs=[])
    async with monde.fabrique() as bd, bd.begin():
        await bd.execute(
            update(CleAcces)
            .where(CleAcces.id == uuid.UUID(casse["id"]))
            .values(fournisseur="fournisseur-disparu")
        )
    await monde.synchro.synchroniser_passerelle()
    assert (await monde.acces(bon["id"]))["service"]["etat"] == "PRET"
    lu = await monde.acces(casse["id"])
    assert lu["service"]["etat"] == "INCONNU" and lu["modeles"] == ["gpt-6.2-sol"]
    cle, valeur = await monde.ouvrir("deepseek-flash")
    assert (await monde.converser(cle, valeur)).status_code == 200
    # Sans tarif confirmé, le modèle n'est pas porté dans la passerelle et l'écran le dit.
    modeles = (
        await monde.api.get(f"/projets/{monde.projet}/acces/{sans_tarif['id']}/modeles")
    ).json()["modeles"]
    [kimi] = [m for m in modeles if m["modele"] == "kimi-k3"]
    assert (kimi["servi"], kimi["tarif_connu"]) == (False, False)
    with pytest.raises(ClePasseRefusee, match="ne sert pas encore"):
        await monde.ouvrir("kimi-k3")
    # Le tarif confirmé suffit, sans commande.
    pose = await monde.api.put(
        f"/projets/{monde.projet}/acces/{sans_tarif['id']}/tarifs",
        json={"tarifs": [{"modele": "kimi-k3", "entree": "1", "sortie": "4", "devise": "EUR"}]},
    )
    assert pose.status_code == 200, pose.text
    await monde.synchro.synchroniser_passerelle()
    cle, valeur = await monde.ouvrir("kimi-k3")
    assert (await monde.converser(cle, valeur)).status_code == 200


async def test_passerelle_relancee_sans_sa_garde(monde: Monde) -> None:
    """Un service déjà en service ne sert plus sans la garde, dès la passe suivante."""
    cree = await monde.ajouter(
        "libre",
        {"service": {"nom": "Sans garde", "adresse": f"https://{AUTRE_LIBRE}/v1"}},
        ["simule-dev-a"],
    )
    await monde.ajouter("oa", {"fournisseur": "openai"}, ["gpt-6.2-sol"])
    await monde.synchro.synchroniser_passerelle()
    cle, valeur = await monde.ouvrir("simule-dev-a")
    assert (await monde.converser(cle, valeur)).status_code == 200

    def suivre() -> None:
        monde.passe.passerelle = monde.synchro.passerelle = monde.tls.client()

    await asyncio.to_thread(monde.tls.recreer, False)
    try:
        suivre()
        monde.tls.resoudre(AUTRE_LIBRE, monde.tls.adresse_interne)
        assert (await monde.converser(cle, valeur)).status_code >= 400
        with pytest.raises(ClePasseRefusee, match="Mettre à jour la passerelle"):
            await monde.ouvrir("simule-dev-a")
        await monde.synchro.synchroniser_passerelle()
        assert [p.nom for p in await monde.tls.client().modeles_poses()] != []
        assert not [p for p in await monde.tls.client().modeles_poses() if p.acces_id == cree["id"]]
        assert (await monde.acces(cree["id"]))["service"]["etat"] == "ERREUR"
        # Les autres accès ne dépendent pas de la garde.
        autre, sienne = await monde.ouvrir("gpt-6.2-sol")
        assert (await monde.converser(autre, sienne)).status_code == 200
        assert monde.tls.recues_interne() == 0
    finally:
        await asyncio.to_thread(monde.tls.recreer, True)
        suivre()
    await monde.synchro.synchroniser_passerelle()
    assert (await monde.converser(cle, valeur)).status_code == 200


async def test_garde_verifiee_avant_une_adresse_libre(monde: Monde) -> None:
    assert await monde.tls.client().garde_active()
    with pytest.raises(ErreurPasserelle):
        await type(monde.tls.client())(monde.tls.url, "sk-essai-mauvaise").garde_active()
    async with monde.fabrique() as bd:
        assert await bd.scalar(select(Acces.id).where(Acces.projet_id == monde.projet)) is None
