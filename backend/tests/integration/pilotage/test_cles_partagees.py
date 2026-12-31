"""Une clé, plusieurs projets, côté pilotage (session 38, ADR 0033) : jeton d'abonnement du coffre,
quotas communs, passes simultanées, passerelle."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.testing import WorkflowEnvironment

from aides.faux_runner import FauxRunner
from aides.passerelle import SEL_ESSAI, FaussePasserelle
from aides.pilotage import REGLAGES_ESSAI, Banc, evenements, passes
from cadence.adaptateurs.claude_code import AdaptateurClaudeCode
from cadence.adaptateurs.cli_abonnement import JetonAbonnement, ParametresCli
from cadence.adaptateurs.conteneur import AccesDepot
from cadence.adaptateurs.simule import AdaptateurSimule, Scenario
from cadence.api.pilote import PiloteTemporal
from cadence.bac_a_sable.runner import OrdreInvalide, Runner
from cadence.domaine.budgets import enveloppes
from cadence.domaine.etats import TypePasse
from cadence.github.faits import EtatVersion, VersionMain
from cadence.github.faux_depot import FauxDepot
from cadence.persistance.coffre import Coffre
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    Acces,
    CleAcces,
    Cout,
    Passe,
    Plan,
    Projet,
    SecretRef,
    Session,
)
from cadence.pilotage.activites import ActivitesAgent
from cadence.pilotage.activites_budget import ActivitesBudget
from cadence.pilotage.activites_passerelle import ActivitesPasserelle, ClePasseRefusee
from cadence.pilotage.jetons import JetonsDuCoffre
from cadence.pilotage.types import DemandeClePasse, DemandeVersionMain
from integration.pilotage.test_budgets import GRILLE_GRATUITE, attendre
from integration.pilotage.test_synchro_passerelle import GRILLE
from unitaires.adaptateurs.test_cli_abonnement import ordre

Fabrique = async_sessionmaker[AsyncSession]
D = Decimal
SERVEUR = JetonAbonnement("claude_code", SecretStr("jeton-installe-sur-le-serveur"))
SAISI = "jeton-saisi-dans-l-interface"


@dataclass
class Monde:
    """Une organisation, deux projets, une clé commune."""

    fabrique: Fabrique
    coffre: Coffre
    organisation: uuid.UUID
    projets: tuple[uuid.UUID, uuid.UUID]

    async def cle(
        self, type_acces: str, modeles: list[str], valeur: str | None = None, **valeurs: Any
    ) -> tuple[uuid.UUID, uuid.UUID]:
        """Accès des deux projets à une même clé."""
        fournisseur = "openai" if type_acces == "cle_api" else "anthropic"
        async with self.fabrique() as bd, bd.begin():
            if valeur is not None:
                ref = SecretRef(
                    organisation_id=self.organisation,
                    projet_id=self.projets[0],
                    nom="acces/commune",
                    coffre_chemin="x",
                )
                bd.add(ref)
                await bd.flush()
                await self.coffre.ranger(bd, self.organisation, ref.id, valeur)
                valeurs["secret_ref_id"] = ref.id
            cle = CleAcces(
                organisation_id=self.organisation,
                nom="commune",
                fournisseur=fournisseur,
                type_acces=type_acces,
                **valeurs,
            )
            siens = [
                Acces(
                    id=uuid7(),
                    organisation_id=self.organisation,
                    projet_id=p,
                    # Chaque projet la nomme comme il veut.
                    nom=f"commune-{n}",
                    fournisseur=fournisseur,
                    type_acces=type_acces,
                    modeles=modeles,
                    cle=cle,
                )
                for n, p in enumerate(self.projets, 1)
            ]
            bd.add_all(siens)
        return siens[0].id, siens[1].id

    async def passe(self, projet: uuid.UUID, modele: str) -> uuid.UUID:
        async with self.fabrique() as bd, bd.begin():
            passe = Passe(
                id=uuid7(),
                organisation_id=self.organisation,
                session_id=await bd.scalar(select(Session.id).where(Session.projet_id == projet)),
                numero=1,
                type="DEVELOPPEMENT",
                modele=modele,
                etat="EN_COURS",
                debut=datetime.now(UTC),
            )
            bd.add(passe)
            return passe.id

    async def changer(self, acces_id: uuid.UUID, **valeurs: Any) -> None:
        async with self.fabrique() as bd, bd.begin():
            acces = await bd.get_one(Acces, acces_id)
            for champ, valeur in valeurs.items():
                setattr(acces.cle if champ == "jeton_serveur" else acces, champ, valeur)

    async def depenser(self, acces_id: uuid.UUID, **valeurs: Any) -> None:
        async with self.fabrique() as bd, bd.begin():
            acces = await bd.get_one(Acces, acces_id)
            bd.add(
                Cout(
                    organisation_id=self.organisation,
                    projet_id=acces.projet_id,
                    acces_id=acces_id,
                    fournisseur=acces.fournisseur,
                    source="MESURE",
                    **{"montant_eur": D(0), **valeurs},
                )
            )


@pytest.fixture
async def monde(fabrique: Fabrique) -> AsyncIterator[Monde]:
    organisation, projets = uuid7(), (uuid7(), uuid7())
    async with fabrique() as bd, bd.begin():
        for n, projet in enumerate(projets, 1):
            bd.add(
                Projet(
                    id=projet,
                    organisation_id=organisation,
                    nom=f"P{n}",
                    depot=f"exemple/p{n}",
                    etat="EXECUTION",
                )
            )
            await bd.flush()
            bd.add_all(
                [
                    Plan(
                        organisation_id=organisation,
                        projet_id=projet,
                        version=1,
                        etat="APPROUVE",
                        approuve_par="porteur",
                    ),
                    Session(
                        organisation_id=organisation,
                        projet_id=projet,
                        numero="01",
                        nom="Socle",
                        fichiers_declares=["src/a/**"],
                    ),
                ]
            )
    yield Monde(fabrique, Coffre(Fernet.generate_key().decode()), organisation, projets)


async def _depot(_: str) -> AccesDepot:
    return AccesDepot(url="https://github.com/exemple/p1.git", secrets=())


def _cli(monde: Monde) -> tuple[AdaptateurClaudeCode, FauxRunner]:
    runner = FauxRunner(sorties=[""] * 9)
    cli = AdaptateurClaudeCode(
        cast(Runner, runner), ParametresCli(image="image:essai"), SERVEUR, _depot
    )
    cli.jeton_de_la_passe = JetonsDuCoffre(monde.fabrique, monde.coffre).de_la_passe
    return cli, runner


async def _jeton_pose(monde: Monde, projet: uuid.UUID, modele: str = "opus-x") -> str:
    """Ce que le proxy de la passe pose vers le fournisseur."""
    cli, runner = _cli(monde)
    passe_id = await monde.passe(projet, modele)
    poignee = await cli.demarrer(ordre(passe_id=passe_id, modele=modele))
    if not runner.lances:  # rien ne part, et la passe dit pourquoi
        raise OrdreInvalide((await cli.resultat(poignee)).motif_echec or "")
    [lance] = runner.lances
    assert SAISI not in repr(lance) and SAISI not in "".join(lance.variables.values())
    [secret] = [s for s in lance.secrets if s.domaine == "api.anthropic.com"]
    return secret.valeur.get_secret_value().removeprefix("Bearer ")


async def test_les_deux_projets_se_servent_du_jeton_saisi(monde: Monde) -> None:
    """Critères 1 et 2 : jeton commun, remplacé une fois pour les deux, puis révoqué."""
    premier, _ = await monde.cle("abonnement", ["opus-x"], SAISI)
    for projet in monde.projets:
        assert await _jeton_pose(monde, projet) == SAISI
    async with monde.fabrique() as bd, bd.begin():
        ref = (await bd.get_one(Acces, premier)).secret_ref_id
        assert ref is not None
        await monde.coffre.ranger(bd, monde.organisation, ref, f"{SAISI}-neuf")
    for projet in monde.projets:
        assert await _jeton_pose(monde, projet) == f"{SAISI}-neuf"
    await monde.changer(premier, retrait_le=datetime.now(UTC))
    for projet in monde.projets:
        with pytest.raises(OrdreInvalide, match="a été révoqué dans Réglages"):
            await _jeton_pose(monde, projet)


async def test_abonnement_d_avant_garde_le_jeton_du_serveur(monde: Monde) -> None:
    """Critère 7 : la mise à jour ne change rien, même si le coffre a déjà une valeur."""
    premier, _ = await monde.cle("abonnement", ["opus-x"], SAISI, jeton_serveur=True)
    assert await _jeton_pose(monde, monde.projets[0]) == SERVEUR.valeur.get_secret_value()
    await monde.changer(premier, jeton_serveur=False)
    assert await _jeton_pose(monde, monde.projets[0]) == SAISI


async def test_un_projet_qui_n_a_pas_choisi_l_abonnement_ne_s_en_sert_pas(monde: Monde) -> None:
    """Critère 4, côté passe ; un accès retiré pendant la passe la laisse finir."""
    _, second = await monde.cle("abonnement", ["opus-x"], SAISI)
    with pytest.raises(OrdreInvalide, match="n'a plus d'abonnement pour ce modèle"):
        await _jeton_pose(monde, monde.projets[1], "autre-modele")
    await monde.changer(second, retire_le=datetime.now(UTC) - timedelta(minutes=5))
    with pytest.raises(OrdreInvalide, match="n'a plus d'abonnement"):
        await _jeton_pose(monde, monde.projets[1])
    assert await _jeton_pose(monde, monde.projets[0]) == SAISI
    await monde.changer(second, retire_le=datetime.now(UTC) + timedelta(minutes=5))
    assert await _jeton_pose(monde, monde.projets[1]) == SAISI


async def test_jeton_illisible_ou_absent(monde: Monde) -> None:
    await monde.cle("abonnement", ["opus-x"], SAISI)
    autre = replace(monde, coffre=Coffre(Fernet.generate_key().decode()))
    with pytest.raises(OrdreInvalide, match="illisible sur ce serveur") as refus:
        await _jeton_pose(autre, monde.projets[0])
    assert SAISI not in str(refus.value)


QUOTA = {"unite": "requetes", "limite": "2", "fenetre": "MOIS", "nb": 1}


async def test_deux_projets_sur_un_forfait_s_arretent_a_la_somme(
    env: WorkflowEnvironment, monde: Monde
) -> None:
    """Critère 3 : deux projets pilotés ensemble, une limite de deux requêtes pour les deux. Leurs
    passes simultanées comptent toutes, et chacun s'arrête à la somme."""
    modeles = ["simule-dev-a", "simule-dev-b", "simule-dev-c"]
    recettes = ["simule-recette-a", "simule-recette-b", "simule-recette-c"]
    await monde.cle("abonnement", modeles + recettes, quotas=[QUOTA])
    banc = Banc(
        env.client,
        monde.fabrique,
        scenario=Scenario(quota_par_passe=(D(1), "requetes")),
        grille=GRILLE_GRATUITE,
    )
    async with banc.worker():
        suivis = [await banc.demarrer(p, monde.organisation, REGLAGES_ESSAI) for p in monde.projets]

        async def arretes() -> bool:
            return all(
                [
                    any(e.type == "acces.arrete" for _, e in await evenements(monde.fabrique, p))
                    for p in monde.projets
                ]
            )

        await attendre(arretes)
        faites = [len(await passes(monde.fabrique, p)) for p in monde.projets]
        for suivi in suivis:
            await suivi.terminate()
    # Chacun n'a fait que son développement ; seul, il aurait pu aller jusqu'à sa recette.
    assert faites == [1, 1]
    for p in monde.projets:
        lu = await ActivitesBudget(monde.fabrique, GRILLE_GRATUITE).lire(
            monde.organisation, p, datetime.now(UTC) + timedelta(seconds=1)
        )
        [env_] = [
            e
            for e in enveloppes(lu.plafonds, lu.depenses, datetime.now(UTC), UTC)
            if e.acces is not None
        ]
        assert (env_.consomme, env_.quantite_projet, env_.partagee) == (D(2), D(1), True)


def _demande(monde: Monde, projet: uuid.UUID, passe: uuid.UUID, budget: str) -> DemandeClePasse:
    return DemandeClePasse(
        evenement_id=uuid7(),
        projet_id=projet,
        organisation_id=monde.organisation,
        session_numero="01",
        passe_id=passe,
        modele="du-fichier",
        budget_eur=D(budget),
        duree_max=timedelta(hours=1),
        instant=datetime.now(UTC),
    )


async def test_passes_simultanees_sur_une_cle_limitee_en_euros(monde: Monde) -> None:
    """Critère 3 : deux passes qui partent au même instant ne se promettent pas la même marge."""
    quota = {"unite": "EUR", "limite": "10", "fenetre": "MOIS", "nb": 1}
    premier, _ = await monde.cle("cle_api", ["du-fichier"], quotas=[quota])
    await monde.depenser(premier, montant_eur=D(3))
    passerelle = FaussePasserelle(GRILLE)
    activites = ActivitesPasserelle(monde.fabrique, GRILLE, passerelle, SEL_ESSAI)
    demandes = [_demande(monde, p, await monde.passe(p, "du-fichier"), "5") for p in monde.projets]
    ouvertes = await asyncio.gather(*(activites.ouvrir_cle_passe(d) for d in demandes))
    budgets = [c.budget_eur for c in ouvertes if c is not None]
    assert sorted(b for b in budgets if b is not None) == [D(2), D(5)]
    # Tout est réservé : la suivante attend, avec la raison.
    troisieme = _demande(
        monde, monde.projets[1], await monde.passe(monde.projets[1], "du-fichier"), "5"
    )
    with pytest.raises(ClePasseRefusee, match="déjà réservée par les passes en cours"):
        await activites.ouvrir_cle_passe(troisieme)
    # Une activité rejouée retrouve la même part.
    rejouee = await activites.ouvrir_cle_passe(demandes[1])
    assert rejouee is not None and rejouee.budget_eur == budgets[1]


async def test_registres_de_chaque_projet(monde: Monde) -> None:
    """Critère 5 : npm ouvert pour un projet reste fermé pour l'autre, qui suit le serveur."""
    serveur = ("pypi.org", "files.pythonhosted.org", "miroir.exemple.test")
    simule = AdaptateurSimule(FauxDepot(), Scenario())
    activites = ActivitesAgent(
        {"simule": simule}, domaines_paquets=serveur, fabrique=monde.fabrique
    )
    avec_npm, suit_le_serveur = monde.projets
    async with monde.fabrique() as bd, bd.begin():
        (await bd.get_one(Projet, avec_npm)).registres_paquets = ["npm"]

    async def ouverts(projet: uuid.UUID, type_passe: TypePasse) -> tuple[str, ...]:
        demande = replace(
            ordre(passe_id=await monde.passe(projet, "m"), modele="m"),
            type_passe=type_passe,
            domaines_reseau=(),
        )
        await activites.demarrer_passe("simule", demande)
        return activites._domaines(
            type_passe, (), await activites._registres(passe_id=demande.passe_id)
        )

    dev = TypePasse.DEVELOPPEMENT
    assert await ouverts(avec_npm, dev) == ("registry.npmjs.org", "miroir.exemple.test")
    assert await ouverts(suit_le_serveur, dev) == serveur
    assert await ouverts(avec_npm, TypePasse.PLANIFICATION) == ()
    async with monde.fabrique() as bd, bd.begin():
        (await bd.get_one(Projet, avec_npm)).registres_paquets = []
    assert await ouverts(avec_npm, dev) == ("miroir.exemple.test",)


async def test_derniere_version_de_main(env: WorkflowEnvironment, fabrique: Fabrique) -> None:
    """Le worker lit `main` pour l'API ; GitHub en panne et worker arrêté se distinguent."""
    banc = Banc(env.client, fabrique)
    banc.depot.fichiers_main["spec/README.md"] = "# Spec"
    pilote = PiloteTemporal(env.client, banc.file, None)
    async with banc.worker():
        lue = await pilote.version_main("exemple/x", "spec/")
        absent = await pilote.version_main("exemple/x", "ailleurs/")
    assert lue is not None and absent is not None
    assert (lue.etat, lue.commit_sha) == (EtatVersion.LUE, banc.depot.sha_main)
    assert absent.etat is EtatVersion.DOSSIER_ABSENT

    @activity.defn(name="lire_version_main")
    async def en_echec(_: DemandeVersionMain) -> VersionMain:
        raise TimeoutError

    en_panne = Banc(env.client, fabrique, remplacements=(en_echec,))
    async with en_panne.worker():
        lue = await PiloteTemporal(env.client, en_panne.file, None).version_main("exemple/y", "s")
    assert lue == VersionMain(EtatVersion.PANNE)
    assert await PiloteTemporal(env.client, "sans-worker", None).version_main("e/z", "s") is None
