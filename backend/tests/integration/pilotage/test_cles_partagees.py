"""Une clé, plusieurs projets, côté pilotage (session 38, ADR 0033) : jeton d'abonnement du coffre,
quotas communs, passes simultanées, passerelle."""

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.client import Client
from temporalio.service import RPCError
from temporalio.testing import WorkflowEnvironment

from aides.faux_runner import FauxRunner
from aides.passerelle import SEL_ESSAI, AgentConsommateur, FaussePasserelle
from aides.pilotage import REGLAGES_ESSAI, Banc, evenements, passes
from cadence.adaptateurs.claude_code import AdaptateurClaudeCode
from cadence.adaptateurs.cli_abonnement import JetonAbonnement, ParametresCli
from cadence.adaptateurs.conteneur import AccesDepot
from cadence.adaptateurs.interface import IssueEssai, OrdreDePasse
from cadence.adaptateurs.simule import AdaptateurSimule, Scenario
from cadence.api.passes import passes_lues
from cadence.api.pilote import PiloteTemporal
from cadence.api.schemas import PasseLue
from cadence.bac_a_sable.runner import OrdreInvalide, Runner
from cadence.catalogue.veille import ModeleSuivi, etat_en_json
from cadence.domaine.budgets import GrilleTarifaire, TarifModele, enveloppes
from cadence.domaine.etats import Etat, TypePasse
from cadence.domaine.etats.modele import CategorieEscalade
from cadence.github.faits import EtatVersion, VersionMain
from cadence.github.faux_depot import FauxDepot
from cadence.persistance.coffre import Coffre
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    Acces,
    Agent,
    CleAcces,
    Cout,
    Escalade,
    ListeModeles,
    Passe,
    Plan,
    Projet,
    SecretRef,
    Session,
)
from cadence.pilotage.activites import ActivitesAgent
from cadence.pilotage.activites_budget import ActivitesBudget
from cadence.pilotage.activites_essai import ActivitesEssai
from cadence.pilotage.activites_passerelle import (
    ActivitesPasserelle,
    ClePasseRefusee,
    MargeReservee,
)
from cadence.pilotage.activites_selection import ActivitesSelection
from cadence.pilotage.jetons import JetonsDuCoffre
from cadence.pilotage.regles import id_passe, id_session
from cadence.pilotage.types import (
    ClePasse,
    ContexteChoix,
    DemandeClePasse,
    DemandeSelection,
    DemandeVersionMain,
    EntreeEssaiAcces,
    OrdreEssai,
)
from integration.pilotage.test_budgets import GRILLE_GRATUITE, attendre
from integration.pilotage.test_passerelle import GRILLE as GRILLE_JOUET
from integration.pilotage.test_passerelle import MODELES, banc_passerelle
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
        self,
        type_acces: str,
        modeles: list[str],
        valeur: str | None = None,
        fournisseur: str | None = None,
        **valeurs: Any,
    ) -> tuple[uuid.UUID, uuid.UUID]:
        """Accès des deux projets à une même clé."""
        fournisseur = fournisseur or ("openai" if type_acces == "cle_api" else "anthropic")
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


@pytest.mark.parametrize(
    ("fournisseur", "modele", "outil"),
    [
        ("mistral", "claude-x", "claude_code"),
        ("mistral", "claude-x", "vibe"),
        ("mistral", "nom-sans-editeur", "claude_code"),
        ("anthropic", "devstral-x", "vibe"),
        ("anthropic", "devstral-x", "claude_code"),
        ("anthropic", "nom-sans-editeur", "vibe"),
        ("autre", "nom-sans-editeur", "vibe"),
    ],
)
@pytest.mark.parametrize("serveur", [False, True])
async def test_un_abonnement_ne_sert_que_dans_l_outil_de_son_editeur(
    monde: Monde, fournisseur: str, modele: str, outil: str, serveur: bool
) -> None:
    """Accès enregistré avant ce contrôle : rien n'est lu ni envoyé, jeton du serveur compris."""
    premier, _ = await monde.cle(
        "abonnement", [modele], SAISI, fournisseur=fournisseur, jeton_serveur=serveur
    )
    jetons = JetonsDuCoffre(monde.fabrique, monde.coffre)
    demande = ordre(passe_id=await monde.passe(monde.projets[0], modele), modele=modele)
    with pytest.raises(OrdreInvalide) as refus:
        await jetons.de_la_passe(outil, demande)
    assert SAISI not in str(refus.value)
    async with monde.fabrique() as bd:
        cle = (await bd.get_one(Acces, premier)).cle
        with pytest.raises(OrdreInvalide):
            await jetons.de_la_cle(bd, outil, cle, modele)


async def test_le_jeton_porte_l_outil_de_son_editeur(monde: Monde) -> None:
    """Deux abonnements déclarent le même nom : chaque outil ne reçoit que le jeton du sien."""
    await monde.cle("abonnement", ["commun"], SAISI)
    async with monde.fabrique() as bd, bd.begin():
        ref = SecretRef(
            organisation_id=monde.organisation,
            projet_id=monde.projets[0],
            nom="acces/autre",
            coffre_chemin="y",
        )
        bd.add(ref)
        await bd.flush()
        await monde.coffre.ranger(bd, monde.organisation, ref.id, "jeton-de-l-autre-editeur")
        bd.add(
            Acces(
                organisation_id=monde.organisation,
                projet_id=monde.projets[0],
                nom="autre",
                fournisseur="mistral",
                type_acces="abonnement",
                modeles=["commun"],
                cle=CleAcces(
                    organisation_id=monde.organisation,
                    nom="autre",
                    fournisseur="mistral",
                    type_acces="abonnement",
                    secret_ref_id=ref.id,
                ),
            )
        )
    jetons = JetonsDuCoffre(monde.fabrique, monde.coffre)
    demande = ordre(passe_id=await monde.passe(monde.projets[0], "commun"), modele="commun")
    attendus = {"claude_code": SAISI, "vibe": "jeton-de-l-autre-editeur"}
    async with monde.fabrique() as bd:
        for outil, editeur in (("claude_code", "anthropic"), ("vibe", "mistral")):
            de_la_veille = await jetons.du_fournisseur(bd, monde.organisation, editeur)
            for jeton in (await jetons.de_la_passe(outil, demande), de_la_veille):
                assert jeton is not None and jeton.adaptateur == outil
                assert jeton.valeur.get_secret_value() == attendus[outil]


async def test_essai_d_un_acces_incoherent_n_envoie_rien(monde: Monde) -> None:
    premier, _ = await monde.cle("abonnement", ["claude-x"], SAISI, fournisseur="mistral")
    async with monde.fabrique() as bd, bd.begin():
        bd.add(
            Agent(
                organisation_id=monde.organisation,
                adaptateur="claude_code",
                fournisseur="mistral",
                modele="claude-x",
                type_acces="abonnement",
                appel_outils=True,
            )
        )
    cli, runner = _cli(monde)
    activites = ActivitesEssai(
        monde.fabrique, {cli.nom: cli}, JetonsDuCoffre(monde.fabrique, monde.coffre)
    )
    resultat = await activites.essayer_acces(
        OrdreEssai(EntreeEssaiAcces(monde.projets[0], monde.organisation, premier), uuid7())
    )
    assert resultat.issue is IssueEssai.INVALIDE and "de son éditeur" in resultat.message
    assert runner.lances == []


async def test_jeton_deja_enregistre_avec_un_blanc(monde: Monde) -> None:
    """Enregistré avant ce contrôle : la passe le dit au lieu d'être relancée sans fin."""
    await monde.cle("abonnement", ["opus-x"], "jeton-coupe\nen-deux")
    with pytest.raises(OrdreInvalide, match="contient un espace ou un retour"):
        await _jeton_pose(monde, monde.projets[0])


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
    issues = await asyncio.gather(
        *(activites.ouvrir_cle_passe(d) for d in demandes), return_exceptions=True
    )
    [rang] = [i for i, c in enumerate(issues) if isinstance(c, ClePasse)]
    ouverte, premiere, troisieme = issues[rang], demandes[rang], demandes[1 - rang]
    assert isinstance(ouverte, ClePasse) and ouverte.budget_eur == D(5)
    # Il reste 2 € : pas de part rognée, la suivante attend, avec la raison écrite une seule fois.
    for _ in range(3):
        with pytest.raises(MargeReservee, match="partira seule") as attente:
            await activites.ouvrir_cle_passe(troisieme)
        assert not attente.value.non_retryable
    assert await _attentes_affichees(monde) == {
        troisieme.passe_id: "D'autres passes ont réservé la limite de la clé "
        f"« {'commune-2' if rang == 0 else 'commune'} » : il n'en reste pas assez. Celle-ci "
        "partira seule dès que l'une d'elles sera finie. Pour les mener ensemble, réglez un "
        "plafond par passe."
    }
    # Une activité rejouée retrouve la même part.
    rejouee = await activites.ouvrir_cle_passe(premiere)
    assert rejouee is not None and rejouee.budget_eur == D(5)
    # Un plafond qui tient dans le reste : les deux avancent ensemble.
    petite = _demande(
        monde, monde.projets[0], await monde.passe(monde.projets[0], "du-fichier"), "2"
    )
    ensemble = await activites.ouvrir_cle_passe(petite)
    assert ensemble is not None and ensemble.budget_eur == D(2)
    await _finir(monde, petite.passe_id)
    # Une passe finit sans rien dépenser : sa part revient à celle qui attend.
    await _finir(monde, premiere.passe_id)
    partie = await activites.ouvrir_cle_passe(troisieme)
    assert partie is not None and partie.budget_eur == D(5)
    assert await _attentes_affichees(monde) == {}
    # Une passe déjà partie ne s'annonce plus en attente, même par une tentative en retard.
    async with monde.fabrique() as bd:
        acces = await bd.get_one(Acces, premier)
    await activites._dire_l_attente(acces, troisieme, "en retard")
    assert await _attentes_affichees(monde) == {}
    # Limite vraiment consommée : la suivante est refusée, relancer n'y changerait rien.
    await monde.depenser(premier, montant_eur=D(7))
    derniere = _demande(
        monde, monde.projets[0], await monde.passe(monde.projets[0], "du-fichier"), "5"
    )
    with pytest.raises(ClePasseRefusee, match="est atteinte"):
        await activites.ouvrir_cle_passe(derniere)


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


async def _finir(monde: Monde, passe_id: uuid.UUID) -> None:
    async with monde.fabrique() as bd, bd.begin():
        (await bd.get_one(Passe, passe_id)).etat = "TERMINEE"


async def _attentes_affichees(monde: Monde) -> dict[uuid.UUID, str]:
    """Ce que l'écran montre des passes en cours."""
    async with monde.fabrique() as bd:
        lignes = list(await bd.scalars(select(Passe)))
        return {
            p.id: p.attente
            for p in await passes_lues(bd, monde.organisation, lignes, PasseLue)
            if p.attente is not None
        }


# --- Attente d'une marge réservée, dans les workflows ---------------------------------------

LIMITE_EUROS = {"unite": "EUR", "limite": "5", "fenetre": "MOIS", "nb": 1}


def _banc_limite(env: WorkflowEnvironment, monde: Monde) -> Banc:
    banc, passerelle, _ = banc_passerelle(env, monde.fabrique)
    banc.passerelle = ActivitesPasserelle(
        monde.fabrique, GRILLE_JOUET, passerelle, SEL_ESSAI, timedelta(milliseconds=200)
    )
    return banc


async def _reserver_tout(monde: Monde, banc: Banc) -> tuple[uuid.UUID, uuid.UUID]:
    """Une passe du second projet a ouvert sa clé et réservé toute la marge."""
    premier, _ = await monde.cle("cle_api", list(MODELES), quotas=[LIMITE_EUROS])
    assert banc.passerelle is not None
    tenante = await monde.passe(monde.projets[1], MODELES[0])
    demande = replace(_demande(monde, monde.projets[1], tenante, "99"), modele=MODELES[0])
    ouverte = await banc.passerelle.ouvrir_cle_passe(demande)
    assert ouverte is not None and ouverte.budget_eur == D(5)
    return premier, tenante


async def _attend(monde: Monde, nombre: int = 1) -> None:
    async def attente() -> bool:
        return len(await _attentes_affichees(monde)) == nombre

    await attendre(attente)


async def _bilan(monde: Monde, projet: uuid.UUID) -> tuple[list[str], int]:
    """États des passes du projet, et nombre d'escalades. Le nom de la livraison, demandé à tout
    projet dont le plan est terminé, n'en est pas une : il arrive selon l'ordre des passes."""
    async with monde.fabrique() as bd:
        escalades = await bd.scalars(
            select(Escalade).where(
                Escalade.projet_id == projet,
                Escalade.categorie != CategorieEscalade.LIVRAISON.value,
            )
        )
        return [p.etat for _, p in await passes(monde.fabrique, projet)], len(list(escalades))


async def test_deux_projets_sans_plafond_de_passe_avancent_tour_a_tour(
    env: WorkflowEnvironment, monde: Monde
) -> None:
    """Réglage par défaut : la première passe réserve toute la marge ; l'autre projet attend, sans
    échec compté ni question posée, puis avance seul."""
    await monde.cle("cle_api", list(MODELES), quotas=[LIMITE_EUROS])
    banc = _banc_limite(env, monde)
    liberer = asyncio.Event()

    async def appeler(cle: str, _: OrdreDePasse) -> None:
        await liberer.wait()

    banc.agent = AgentConsommateur(banc.adaptateur, appeler)
    async with banc.worker():
        suivis = [await banc.demarrer(p, monde.organisation, REGLAGES_ESSAI) for p in monde.projets]
        await _attend(monde)
        await asyncio.sleep(1)  # plusieurs relances
        for p in monde.projets:
            assert await _bilan(monde, p) == (["EN_COURS"], 0)
        liberer.set()
        bilans = [await asyncio.wait_for(s.result(), 90) for s in suivis]
    assert [b.etats for b in bilans] == [{"01": Etat.FUSIONNEE}] * 2
    # La vérification finale, hors session, peut encore attendre son tour à cet instant.
    types = [
        e.type for p in monde.projets for numero, e in await evenements(monde.fabrique, p) if numero
    ]
    assert types.count("passe.en_attente") == types.count("passe.attente_finie") >= 1
    for p in monde.projets:
        assert await _bilan(monde, p) == (["TERMINEE", "TERMINEE"], 0)


async def test_deux_passes_d_un_meme_projet_attendent_leur_tour(
    env: WorkflowEnvironment, monde: Monde
) -> None:
    projet = monde.projets[0]
    await monde.cle("cle_api", list(MODELES), quotas=[LIMITE_EUROS])
    async with monde.fabrique() as bd, bd.begin():
        bd.add(
            Session(
                organisation_id=monde.organisation,
                projet_id=projet,
                numero="02",
                nom="Voisine",
                fichiers_declares=["src/b/**"],
            )
        )
    banc = _banc_limite(env, monde)
    liberer = asyncio.Event()

    async def appeler(cle: str, _: OrdreDePasse) -> None:
        await liberer.wait()

    banc.agent = AgentConsommateur(banc.adaptateur, appeler)
    async with banc.worker():
        suivi = await banc.demarrer(projet, monde.organisation, REGLAGES_ESSAI)
        await _attend(monde)
        assert await _bilan(monde, projet) == (["EN_COURS", "EN_COURS"], 0)
        liberer.set()
        bilan = await asyncio.wait_for(suivi.result(), 90)
    assert bilan.etats == {"01": Etat.FUSIONNEE, "02": Etat.FUSIONNEE}
    etats, escalades = await _bilan(monde, projet)
    assert set(etats) == {"TERMINEE"} and escalades == 0


async def test_l_attente_survit_a_l_arret_du_worker(
    env: WorkflowEnvironment, client: Client, monde: Monde
) -> None:
    """Sur le vrai serveur Temporal : celui des essais ne rend pas les tâches d'un worker arrêté."""
    banc = _banc_limite(env, monde)
    banc.client = client
    _, tenante = await _reserver_tout(monde, banc)
    async with banc.worker():
        suivi = await banc.demarrer(monde.projets[0], monde.organisation, REGLAGES_ESSAI)
        await _attend(monde)
    await _finir(monde, tenante)  # la marge se libère pendant l'arrêt
    async with banc.worker():
        bilan = await asyncio.wait_for(suivi.result(), 90)
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert await _bilan(monde, monde.projets[0]) == (["TERMINEE", "TERMINEE"], 0)


@pytest.mark.parametrize("signal", ["abandon", "arreter"])
async def test_l_attente_s_interrompt(env: WorkflowEnvironment, monde: Monde, signal: str) -> None:
    """Session abandonnée ou projet archivé pendant l'attente : la passe se ferme sans attendre la
    marge, et aucune clé n'est ouverte."""
    projet = monde.projets[0]
    banc = _banc_limite(env, monde)
    await _reserver_tout(monde, banc)
    async with banc.worker():
        suivi = await banc.demarrer(projet, monde.organisation, REGLAGES_ESSAI)
        await _attend(monde)
        if signal == "abandon":
            session = env.client.get_workflow_handle(id_session(projet, "01"))
            await session.signal("abandon", "porteur")
        else:
            await env.client.get_workflow_handle(id_passe(projet, "01", 1)).signal("arreter")

        async def fermee() -> bool:
            return (await _bilan(monde, projet))[0][:1] == ["ANNULEE"]

        await attendre(fermee)
        types = [e.type for _, e in await evenements(monde.fabrique, projet)]
        assert "passerelle.cle_ouverte" not in types
        with contextlib.suppress(RPCError):  # le projet d'une session abandonnée est fini
            await suivi.terminate()


async def test_limite_consommee_pendant_l_attente(env: WorkflowEnvironment, monde: Monde) -> None:
    """L'autre passe a tout dépensé : celle-ci s'arrête, une fois, et le porteur est prévenu de la
    limite, pas d'une panne."""
    projet = monde.projets[0]
    banc = _banc_limite(env, monde)
    premier, tenante = await _reserver_tout(monde, banc)
    async with banc.worker():
        suivi = await banc.demarrer(projet, monde.organisation, REGLAGES_ESSAI)
        await _attend(monde)
        await monde.depenser(premier, montant_eur=D(5))
        await _finir(monde, tenante)

        async def prevenu() -> bool:
            return (await _bilan(monde, projet))[1] > 0

        await attendre(prevenu)
        await asyncio.sleep(1)
        await suivi.terminate()
    assert (await _bilan(monde, projet))[0] == ["ECHEC"]  # une seule passe, jamais relancée
    async with monde.fabrique() as bd:
        categories = await bd.scalars(
            select(Escalade.categorie).where(Escalade.projet_id == projet)
        )
        assert set(categories) == {"BUDGET"}


async def test_cle_reprise_d_un_projet_ne_fait_pas_relire_un_modele_par_lui_meme(
    monde: Monde,
) -> None:
    """RG-02 (session 39) : « grand-latest » vient d'une clé reprise de l'autre projet. C'est le
    modèle qui a développé ici sous le nom « grand-1 », avec la clé propre à ce projet."""
    projet = monde.projets[1]
    async with monde.fabrique() as bd, bd.begin():
        for modele, fournisseur in (
            ("grand-1", "mistral"),
            ("grand-latest", "mistral"),
            ("autre", "openrouter"),
        ):
            bd.add(
                Agent(
                    organisation_id=monde.organisation,
                    adaptateur="moteur_neutre",
                    fournisseur=fournisseur,
                    modele=modele,
                    type_acces="cle_api",
                    appel_outils=True,
                    niveau_par_role={"developpement": 3, "recette": 3},
                )
            )
        for modele, fournisseur in (("grand-1", "mistral"), ("autre", "openrouter")):
            bd.add(
                Acces(
                    organisation_id=monde.organisation,
                    projet_id=projet,
                    nom=f"propre-{modele}",
                    fournisseur=fournisseur,
                    type_acces="cle_api",
                    modeles=[modele],
                )
            )
        bd.add(
            ListeModeles(
                organisation_id=monde.organisation,
                fournisseur="mistral",
                type_acces="cle_api",
                etat="LUE",
                verifiee_le=datetime.now(UTC),
                modeles=etat_en_json(
                    {"grand-1": ModeleSuivi("grand-1", alias=("grand-latest",))},
                ),
            )
        )
    await monde.cle("cle_api", ["grand-latest"], fournisseur="mistral")
    grille = GrilleTarifaire(
        date(2026, 12, 14),
        D(1),
        {
            m: TarifModele(f, cout_defaut_passe_eur=D(1))
            for m, f in (
                ("grand-1", "mistral"),
                ("grand-latest", "mistral"),
                ("autre", "openrouter"),
            )
        },
    )
    activites = ActivitesSelection(monde.fabrique, grille, ActivitesBudget(monde.fabrique, grille))
    choix = await activites.choisir_modele(
        DemandeSelection(
            projet_id=projet,
            organisation_id=monde.organisation,
            session_numero="01",
            type_passe=TypePasse.RECETTE,
            instant=datetime.now(UTC),
            adaptateur_projet="catalogue",
            contexte=ContexteChoix(developpeurs=("grand-1",)),
        )
    )
    assert choix.modele == "autre"
    assert {e.modele: e.motif for e in choix.ecartes} == {
        "grand-1": "A_DEVELOPPE",
        "grand-latest": "A_DEVELOPPE",
    }
