"""Clés d'API portées dans la passerelle (session 34) : activité, workflow et planification.

La passerelle est en mémoire ; la vraie est éprouvée dans `test_fournisseurs_litellm.py`.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
import yaml
from cryptography.fernet import Fernet
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity, workflow
from temporalio.client import (
    Client,
    ScheduleActionExecutionStartWorkflow,
    ScheduleOverlapPolicy,
)
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

from aides.passerelle import FaussePasserelle
from aides.pilotage import Banc, SessionJouet, creer_projet, passes
from cadence.api.attente import attentes_des_sessions
from cadence.api.contexte import Contexte
from cadence.api.pilote import PiloteTemporal
from cadence.domaine.budgets import GrilleTarifaire
from cadence.domaine.budgets import TarifModele as Tarif
from cadence.passerelle import configurer
from cadence.passerelle.client import ErreurPasserelle
from cadence.passerelle.regles import nom_gere
from cadence.passerelle.sortie_sure import sceller
from cadence.persistance.coffre import Coffre
from cadence.persistance.modeles import (
    Acces,
    CleAcces,
    Cout,
    Evenement,
    Passe,
    Projet,
    SecretRef,
    ServiceCompatible,
    Session,
    TarifModele,
)
from cadence.pilotage import synchro_passerelle
from cadence.pilotage.activites_synchro import AGE_MAX_CLE, INJOIGNABLE, ActivitesSynchro
from cadence.pilotage.regles import id_projet
from cadence.pilotage.synchro_passerelle import (
    SynchroPasserelleWorkflow,
    planifier_synchro,
)
from cadence.pilotage.types import BilanSynchro, ProjetServi, ReglagesModifies
from integration.pilotage.test_budgets import GRILLE_GRATUITE, attendre, regler_budget
from integration.pilotage.test_quotas_par_acces import GARDE_ESPACEE, RECETTES, abonnement

Fabrique = async_sessionmaker[AsyncSession]
D = Decimal
CLE = "valeur-d-essai-de-la-synchro"
GRILLE = GrilleTarifaire(date(2026, 12, 8), D(1), {"du-fichier": Tarif("openai", D(1), D(2))})


@dataclass
class Monde:
    fabrique: Fabrique
    passerelle: FaussePasserelle
    coffre: Coffre
    organisation: uuid.UUID
    projet: uuid.UUID
    passes: int = 0

    @property
    def activites(self) -> ActivitesSynchro:
        return ActivitesSynchro(self.fabrique, GRILLE, self.passerelle, self.coffre)

    async def passer(self) -> BilanSynchro:
        return await self.activites.synchroniser_passerelle()

    async def acces(
        self, nom: str, fournisseur: str = "openai", cle: str | None = CLE, **valeurs: Any
    ) -> uuid.UUID:
        async with self.fabrique() as bd, bd.begin():
            if cle is not None:
                ref = SecretRef(
                    organisation_id=self.organisation,
                    projet_id=self.projet,
                    nom=f"acces/{nom}",
                    coffre_chemin="x",
                )
                bd.add(ref)
                await bd.flush()
                await self.coffre.ranger(bd, self.organisation, ref.id, cle)
                valeurs["secret_ref_id"] = ref.id
            acces = Acces(
                organisation_id=self.organisation,
                projet_id=self.projet,
                nom=nom,
                fournisseur=fournisseur,
                **{
                    "type_acces": "cle_api",
                    "modeles": ["du-fichier"],
                    "service_revision": 1,
                    "service_faite": 0,
                    **valeurs,
                },
            )
            bd.add(acces)
            await bd.flush()
            return acces.id

    async def changer(self, acces_id: uuid.UUID, **valeurs: Any) -> None:
        async with self.fabrique() as bd, bd.begin():
            await bd.execute(
                update(CleAcces)
                .where(CleAcces.id == acces_id)
                .values(service_revision=CleAcces.service_revision + 1, **valeurs)
            )

    async def lire(self, acces_id: uuid.UUID) -> Acces:
        async with self.fabrique() as bd:
            return await bd.get_one(Acces, acces_id)

    async def tarif(self, modele: str, fournisseur: str = "openai", prix: int = 3) -> None:
        async with self.fabrique() as bd, bd.begin():
            bd.add(
                TarifModele(
                    organisation_id=self.organisation,
                    fournisseur=fournisseur,
                    modele=modele,
                    entree=D(prix),
                    sortie=D(prix),
                    devise="EUR",
                    taux=D(1),
                    entree_eur=D(prix),
                    sortie_eur=D(prix),
                    confirme_le=datetime.now(UTC),
                    confirme_par="essai",
                )
            )

    async def service(self, adresse: str) -> None:
        async with self.fabrique() as bd, bd.begin():
            bd.add(
                ServiceCompatible(
                    organisation_id=self.organisation,
                    identifiant="service-essai",
                    nom="Essai",
                    adresse=adresse,
                )
            )

    async def passe(self, acces: str, il_y_a: timedelta = timedelta(0)) -> uuid.UUID:
        """Une passe qui vient d'ouvrir sa clé sur cet accès."""
        self.passes += 1
        async with self.fabrique() as bd, bd.begin():
            session = await bd.scalar(select(Session.id).where(Session.projet_id == self.projet))
            passe = Passe(
                organisation_id=self.organisation,
                session_id=session,
                numero=self.passes,
                type="DEVELOPPEMENT",
            )
            bd.add(passe)
            await bd.flush()
            passe_id = passe.id
        await self.evenement("passerelle.cle_ouverte", acces, passe_id, il_y_a)
        return passe_id

    async def evenement(
        self, type_: str, acces: str, passe: uuid.UUID, il_y_a: timedelta = timedelta(0)
    ) -> None:
        async with self.fabrique() as bd, bd.begin():
            bd.add(
                Evenement(
                    organisation_id=self.organisation,
                    projet_id=self.projet,
                    passe_id=passe,
                    type=type_,
                    acteur="orchestrateur",
                    donnees={"acces": acces},
                    cree_le=datetime.now(UTC) - il_y_a,
                )
            )

    def noms(self) -> set[str]:
        return {m.nom for m in self.passerelle.poses.values()}


@pytest.fixture
async def monde(fabrique: Fabrique) -> AsyncIterator[Monde]:
    projet, organisation = await creer_projet(
        fabrique, [SessionJouet("01", "Socle", fichiers=("src/a/**",))]
    )
    yield Monde(
        fabrique,
        FaussePasserelle(GRILLE, servis=set()),
        Coffre(Fernet.generate_key().decode()),
        organisation,
        projet,
    )
    async with fabrique() as bd, bd.begin():  # l'activité lit toutes les organisations
        await bd.execute(update(CleAcces).values(service_revision=None))


async def test_pose_puis_plus_rien_a_faire(monde: Monde) -> None:
    acces_id = await monde.acces("oa")
    bilan = await monde.passer()
    assert [(p.projet_id, p.reglages) for p in bilan.servis] == [
        (monde.projet, bilan.servis[0].reglages)
    ]
    [pose] = monde.passerelle.poses.values()
    assert pose.nom == nom_gere(acces_id, "du-fichier") and not pose.adresse_libre
    assert pose.parametres == {
        "model": "openai/du-fichier",
        "api_base": "https://api.openai.com/v1",
        "input_cost_per_token": 0.000001,
        "output_cost_per_token": 0.000002,
        "api_key": CLE,
    }
    lu = await monde.lire(acces_id)
    assert (lu.service_faite, lu.service_erreur) == (1, None)
    assert await monde.passer() == BilanSynchro()
    assert len(monde.passerelle.operations) == 1
    # Une passerelle repartie de zéro est remplie de nouveau, à l'identique.
    monde.passerelle.poses.clear()
    await monde.passer()
    assert set(monde.passerelle.poses) == {pose.id}


async def test_changement_pose_le_nouveau_avant_d_oter_l_ancien(monde: Monde) -> None:
    acces_id = await monde.acces("oa")
    await monde.passer()
    [ancien] = monde.passerelle.poses
    await monde.passe("oa")  # une passe s'en sert
    await monde.tarif("du-fichier")
    await monde.changer(acces_id)
    await monde.passer()
    [nouveau] = monde.passerelle.poses
    assert monde.passerelle.operations[1:] == [("poser", nouveau), ("oter", ancien)]
    assert nouveau != ancien
    assert monde.passerelle.poses[nouveau].parametres["input_cost_per_token"] == 0.000003


async def test_retrait_attend_la_fin_des_passes(monde: Monde) -> None:
    acces_id = await monde.acces("oa")
    await monde.passer()
    await monde.passe("autre")
    passe = await monde.passe("oa")
    async with monde.fabrique() as bd, bd.begin():
        await bd.execute(update(CleAcces).where(CleAcces.id == acces_id).values(secret_ref_id=None))
    await monde.changer(acces_id, retrait_le=datetime.now(UTC))
    await monde.passer()
    assert len(monde.passerelle.poses) == 1
    await monde.evenement("passerelle.cle_revoquee", "oa", passe)
    await monde.passer()
    assert monde.passerelle.poses == {}


async def test_une_passe_oubliee_ne_retient_pas_la_cle(monde: Monde) -> None:
    acces_id = await monde.acces("oa")
    await monde.passer()
    await monde.passe("oa", AGE_MAX_CLE + timedelta(hours=1))
    async with monde.fabrique() as bd, bd.begin():
        await bd.execute(update(Acces).where(Acces.id == acces_id).values(modeles=[]))
    await monde.changer(acces_id)
    await monde.passer()
    assert monde.passerelle.poses == {}


async def test_chaque_defaut_reste_sur_son_acces(monde: Monde) -> None:
    """Clé absente, coffre illisible, fournisseur inconnu, refus de la passerelle : l'accès fautif
    est nommé, le suivant est servi."""
    await monde.tarif("refuse")
    fautifs = {
        await monde.acces("sans-cle", cle=None): "Aucune clé enregistrée",
        await monde.acces("disparu", "fournisseur-disparu"): "ne connaît pas ce fournisseur",
        await monde.acces("refus", modeles=["refuse"]): r"refusé (400)",
        await monde.acces("service", "service-absent"): "ne connaît pas ce fournisseur",
    }
    monde.passerelle.refuses = {"openai/refuse"}
    bon = await monde.acces("bon")
    bilan = await monde.passer()
    assert len(bilan.servis) == 1 and not bilan.a_reprendre
    for acces_id, message in fautifs.items():
        lu = await monde.lire(acces_id)
        assert message in (lu.service_erreur or ""), lu.nom
        assert lu.service_faite == 0
    assert (await monde.lire(bon)).service_faite == 1
    assert monde.noms() == {nom_gere(bon, "du-fichier")}


@pytest.mark.parametrize("coffre", [None, Coffre(Fernet.generate_key().decode())])
async def test_coffre_du_worker_different(monde: Monde, coffre: Coffre | None) -> None:
    acces_id = await monde.acces("oa")
    await ActivitesSynchro(
        monde.fabrique, GRILLE, monde.passerelle, coffre
    ).synchroniser_passerelle()
    erreur = (await monde.lire(acces_id)).service_erreur or ""
    assert "CADENCE_COFFRE_CLE" in erreur and CLE not in erreur


async def test_modele_sans_tarif_laisse_de_cote(monde: Monde) -> None:
    acces_id = await monde.acces("oa", modeles=["du-fichier", "sans-prix"])
    await monde.passer()
    assert monde.noms() == {nom_gere(acces_id, "du-fichier")}
    assert (await monde.lire(acces_id)).service_erreur is None


async def test_adresse_libre_seulement_derriere_la_garde(monde: Monde) -> None:
    await monde.service("https://llm.exemple.fr/v1")
    await monde.tarif("m", "service-essai")
    acces_id = await monde.acces("libre", "service-essai", modeles=["m"])
    monde.passerelle.garde = False
    await monde.passer()
    assert monde.passerelle.poses == {}
    assert "Mettre à jour la passerelle" in ((await monde.lire(acces_id)).service_erreur or "")
    monde.passerelle.garde = True
    await monde.passer()
    [pose] = monde.passerelle.poses.values()
    assert pose.adresse_libre and pose.parametres["api_base"] == sceller(
        "https://llm.exemple.fr/v1"
    )
    # Passerelle relancée sans sa garde : ôté, même si une passe s'en sert, et l'écran le dit.
    await monde.passe("libre")
    bon = await monde.acces("bon")
    monde.passerelle.garde = False
    await monde.passer()
    assert monde.noms() == {nom_gere(bon, "du-fichier")}
    assert "Mettre à jour la passerelle" in ((await monde.lire(acces_id)).service_erreur or "")
    monde.passerelle.garde = True
    await monde.passer()
    assert pose.id in monde.passerelle.poses
    assert (await monde.lire(acces_id)).service_erreur is None


async def test_cles_deja_emises_restreintes_a_chaque_passage(monde: Monde) -> None:
    """Sans attendre un accès réglé depuis l'interface : un poste réglé par fichier aussi."""
    assert await monde.passer() == BilanSynchro()
    assert monde.passerelle.restrictions == 1
    monde.passerelle.injoignable = True
    assert (await monde.passer()).a_reprendre
    monde.passerelle.injoignable = False

    async def refuser() -> int:
        raise ErreurPasserelle("restriction d'une clé refusée (400)")

    monde.passerelle.restreindre_cles = refuser  # type: ignore[method-assign]
    acces_id = await monde.acces("oa")
    await monde.passer()
    assert (await monde.lire(acces_id)).service_faite == 1  # les accès se règlent quand même


async def test_adresse_devenue_interdite_en_base(monde: Monde) -> None:
    """Une ligne écrite autrement que par l'API est refusée ici aussi."""
    await monde.service("https://169.254.169.254/v1")
    await monde.tarif("m", "service-essai")
    acces_id = await monde.acces("libre", "service-essai", modeles=["m"])
    await monde.passer()
    assert monde.passerelle.poses == {}
    assert "adresse IP" in ((await monde.lire(acces_id)).service_erreur or "")


async def test_passerelle_injoignable_puis_revenue(monde: Monde) -> None:
    acces_id = await monde.acces("oa")
    monde.passerelle.injoignable = True
    assert (await monde.passer()).a_reprendre
    assert (await monde.lire(acces_id)).service_erreur == INJOIGNABLE
    monde.passerelle.injoignable = False
    await monde.passer()
    assert (await monde.lire(acces_id)).service_erreur is None
    # Déjà en service : une coupure passagère n'inquiète personne.
    monde.passerelle.injoignable = True
    await monde.passer()
    assert (await monde.lire(acces_id)).service_erreur is None


async def test_changement_pendant_le_passage(monde: Monde) -> None:
    """L'état écrit ne vaut que pour le réglage porté : le changement suivant reste « en cours »."""
    acces_id = await monde.acces("oa")
    poser = monde.passerelle.poser_modele

    async def poser_puis_changer(modele: Any) -> None:
        await poser(modele)
        await monde.changer(acces_id)

    monde.passerelle.poser_modele = poser_puis_changer  # type: ignore[method-assign]
    assert (await monde.passer()).servis == ()
    lu = await monde.lire(acces_id)
    assert (lu.service_revision, lu.service_faite) == (2, 0)


async def test_sans_passerelle_ni_acces_gere(monde: Monde) -> None:
    await monde.acces("fichier", service_revision=None, service_faite=None)
    assert await monde.passer() == BilanSynchro()
    assert monde.passerelle.operations == []
    sans = ActivitesSynchro(monde.fabrique, GRILLE)
    assert await sans.synchroniser_passerelle() == BilanSynchro()


async def test_deux_passages_ne_se_melangent_pas(monde: Monde) -> None:
    await monde.acces("oa")
    await asyncio.gather(monde.passer(), monde.passer())
    assert [o for o, _ in monde.passerelle.operations] == ["poser"]


async def test_configurer_laisse_les_acces_geres_et_signale_les_inconnus(
    monde: Monde,
    monkeypatch: pytest.MonkeyPatch,
    url_pilotage: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Un accès inconnu n'empêche plus la commande ; un accès pris en charge y reste jusqu'à son
    premier réglage réussi, puis en sort."""
    async with monde.fabrique() as bd, bd.begin():
        await bd.execute(update(CleAcces).values(type_acces="abonnement"))
    grille = tmp_path / "grille.yaml"
    grille.write_text(
        'date: "2026-12-08"\ncout_defaut_passe_eur: "1.00"\nmodeles:\n  du-fichier: '
        '{fournisseur: mistral, entree_eur_par_million: "1", sortie_eur_par_million: "2"}\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("CADENCE_DATABASE_URL", url_pilotage)
    monkeypatch.setenv("CADENCE_TEMPORAL_ADDRESS", "127.0.0.1:7233")
    monkeypatch.setenv("CADENCE_GRILLE_TARIFAIRE", str(grille))
    await monde.acces("gere", "mistral")
    await monde.acces("en-reprise", "mistral", service_faite=None)
    await monde.acces("ancien", "disparu", service_revision=None, service_faite=None)
    sortie = tmp_path / "litellm.yaml"
    assert await configurer._principal(["configurer", "--sortie", str(sortie)]) == 0
    noms = [m["model_name"] for m in yaml.safe_load(sortie.read_text("utf-8"))["model_list"]]
    assert noms == ["en-reprise/du-fichier"]
    assert "accès ancien (fournisseur disparu)" in capsys.readouterr().err


# --- Workflow et planification ----------------------------------------------------------------


@workflow.defn(name="ProjetTemoin")
class ProjetTemoin:
    """Reçoit le signal d'un projet, rien d'autre."""

    def __init__(self) -> None:
        self.recu: ReglagesModifies | None = None

    @workflow.run
    async def run(self) -> int:
        await workflow.wait_condition(lambda: self.recu is not None)
        assert self.recu is not None
        return self.recu.parallelisme_max

    @workflow.signal
    def reglages_modifies(self, reglages: ReglagesModifies) -> None:
        self.recu = reglages


async def test_workflow_reessaie_et_previent_les_projets(env: WorkflowEnvironment) -> None:
    projet, file = uuid.uuid4(), f"synchro-{uuid.uuid4()}"
    appels: list[int] = []

    @activity.defn(name="synchroniser_passerelle")
    async def synchroniser() -> BilanSynchro:
        appels.append(1)
        if len(appels) < 3:
            return BilanSynchro(a_reprendre=True)
        return BilanSynchro((ProjetServi(projet, ReglagesModifies(4, dtime(18))),))

    async with Worker(
        env.client,
        task_queue=file,
        workflows=[SynchroPasserelleWorkflow, ProjetTemoin],
        activities=[synchroniser],
        workflow_runner=UnsandboxedWorkflowRunner(),
    ):
        temoin = await env.client.start_workflow(
            ProjetTemoin.run, id=id_projet(projet), task_queue=file
        )
        # Ni la clôture ni la planification de ce projet ne tournent : sans effet.
        await env.client.execute_workflow(
            SynchroPasserelleWorkflow.run, id=f"s-{file}", task_queue=file
        )
        assert await temoin.result() == 4
        assert len(appels) == 3

    # Passerelle absente : le passage finit, le suivant prendra le relais.
    @activity.defn(name="synchroniser_passerelle")
    async def jamais() -> BilanSynchro:
        appels.append(1)
        return BilanSynchro(a_reprendre=True)

    appels.clear()
    async with Worker(
        env.client,
        task_queue=file,
        workflows=[SynchroPasserelleWorkflow],
        activities=[jamais],
        workflow_runner=UnsandboxedWorkflowRunner(),
    ):
        await env.client.execute_workflow(
            SynchroPasserelleWorkflow.run, id=f"t-{file}", task_queue=file
        )
    assert len(appels) == synchro_passerelle.ESSAIS


async def test_une_nouvelle_cle_en_service_leve_l_attente(
    monde: Monde, env: WorkflowEnvironment
) -> None:
    """La seule limite est atteinte et la session dit pourquoi ; la clé ajoutée entre-temps est
    mise en service, la session repart sans autre geste et n'affiche plus de raison."""
    quota = {"unite": "requetes", "limite": "1", "fenetre": "MOIS"}
    await regler_budget(
        monde.fabrique, monde.projet, monde.organisation, acces=(abonnement([quota], RECETTES),)
    )
    async with monde.fabrique() as bd, bd.begin():
        ancien = await bd.scalar(select(Acces.id).where(Acces.nom == "vibe"))
        bd.add(
            Cout(
                organisation_id=monde.organisation,
                projet_id=monde.projet,
                acces_id=ancien,
                fournisseur="mistral",
                montant_eur=D(0),
                quantite=D(1),
                unite="requetes",
                source="MESURE",
                cree_le=await env.get_current_time(),
            )
        )

    async def raisons() -> dict[str, str]:
        async with monde.fabrique() as bd:
            projet = await bd.get_one(Projet, monde.projet)
            ctx = cast(Contexte, SimpleNamespace(organisation_id=monde.organisation))
            return {n: a.raison for n, a in (await attentes_des_sessions(bd, ctx, projet)).items()}

    async def retenue() -> bool:
        return "vibe" in (await raisons()).get("01", "")

    banc = Banc(env.client, monde.fabrique, grille=GRILLE_GRATUITE)
    async with banc.worker():
        handle = await banc.demarrer(monde.projet, monde.organisation, GARDE_ESPACEE)
        await attendre(retenue)
        await monde.tarif("simule-recette-b")
        acces_id = await monde.acces("neuve", modeles=["simule-recette-b"])
        [servi] = (await monde.passer()).servis
        assert (await raisons())["01"]  # rien n'est effacé avant que le projet soit prévenu
        await handle.signal("reglages_modifies", servi.reglages)
        await asyncio.wait_for(handle.result(), 60)
    assert await raisons() == {}
    [recette] = [p for _, p in await passes(monde.fabrique, monde.projet) if p.type == "RECETTE"]
    assert (recette.compte_rendu or {}).get("agent") == "simule-recette-b"
    async with monde.fabrique() as bd:
        payes = await bd.scalars(select(Cout.acces_id).where(Cout.passe_id == recette.id))
        assert set(payes) <= {acces_id}


async def test_planification_creee_une_fois_et_declenchee_par_l_api(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    identifiant = f"essai-synchro-{uuid.uuid4()}"
    pilote = PiloteTemporal(client, identifiant, None)
    monkeypatch.setattr(synchro_passerelle.demander_synchro, "__defaults__", (identifiant,))
    assert await pilote.synchroniser_passerelle() is False  # worker jamais démarré
    assert await planifier_synchro(client, identifiant, identifiant) is True
    planification = client.get_schedule_handle(identifiant)
    try:
        assert await planifier_synchro(client, identifiant, identifiant) is False
        assert await pilote.synchroniser_passerelle() is True
        description = await planification.describe()
        assert description.schedule.spec.intervals[0].every == timedelta(minutes=5)
        assert description.schedule.policy.overlap is ScheduleOverlapPolicy.SKIP
    finally:
        lances = (await planification.describe()).info.running_actions
        await planification.delete()
        for lance in lances:
            assert isinstance(lance, ScheduleActionExecutionStartWorkflow)
            await client.get_workflow_handle(lance.workflow_id).terminate()
