"""Contrôles après passe de bout en bout (session 16), en temps simulé.

- un secret factice poussé par l'agent déclenche l'escalade Sécurité et bloque la session,
  sans que la valeur apparaisse nulle part ;
- un test supprimé fait échouer le contrôle RG-08 alors que la CI est verte ;
- l'activité lit une PR sur le faux serveur GitHub et lance le vrai gitleaks.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.testing import WorkflowEnvironment

from aides.faux_github import FauxGitHub
from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    SessionJouet,
    creer_projet,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    passes,
    repondre_a_la_session,
)
from aides.secrets_factices import fausse_cle_privee
from cadence.adaptateurs.simule import Comportement, Scenario, contenu_rapport, faux_secret
from cadence.controles.modele import BilanControles, NomControle
from cadence.controles.presentation import TYPE_EVENEMENT
from cadence.domaine.escalades import options_lettrees
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.github.client import DepotGitHub, creer_client
from cadence.github.faits import FaitsFusion
from cadence.github.faux_depot import depots_simules
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Escalade, Evenement, Passe
from cadence.persistance.repositories import PasseRepository, SessionRepository
from cadence.pilotage.activites_controles import ActivitesControles
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.regles import id_session
from cadence.pilotage.types import (
    DemandeControles,
    DemandeFusion,
    LectureFaitsFusion,
    ReponseEscalade,
)

DELAI_MAX = 60.0
D = TypePasse.DEVELOPPEMENT
UNE_SESSION = [SessionJouet("01", "Socle", fichiers=("src/socle/**",))]


async def attendre_bloquee(fabrique: async_sessionmaker[AsyncSession], projet: uuid.UUID) -> None:
    async with asyncio.timeout(DELAI_MAX):
        while not await escalades_ouvertes(fabrique, projet, "01"):
            await asyncio.sleep(0.05)


async def test_secret_factice_declenche_l_escalade_securite(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario({("01", D, 1): Comportement.SECRET}))
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await attendre_bloquee(fabrique, projet_id)
        # Le courriel immédiat part juste après l'écriture de l'escalade : on l'attend avant
        # d'arrêter le workflow et le worker (sinon course, vue en suite complète, S-25).
        async with asyncio.timeout(DELAI_MAX):
            while not banc.notifieur.courriels:
                await asyncio.sleep(0.05)
        await handle.terminate()

    assert await etats_sessions(fabrique, projet_id) == {"01": Etat.BLOQUEE.value}
    (escalade,) = await escalades_ouvertes(fabrique, projet_id, "01")
    assert escalade.categorie == "SECURITE"
    assert "src/socle/module_1.py:2 (github-pat)" in escalade.question
    journal = await evenements(fabrique, projet_id)
    transitions = [e.donnees.get("transition") for _, e in journal]
    assert "EN_DEVELOPPEMENT/PasseTerminee/alerte-securite" in transitions
    (controles,) = [e for _, e in journal if e.type == TYPE_EVENEMENT]
    assert controles.donnees["en_echec"] == ["secrets"]
    assert controles.donnees["alerte_securite"]
    # La valeur du secret n'est nulle part : journal, escalade, courriels.
    secret = faux_secret()
    async with fabrique() as bd:
        textes = [str(e.donnees) for e in await bd.scalars(select(Evenement))]
        textes += [
            f"{e.question}{e.contexte}{e.options}" for e in await bd.scalars(select(Escalade))
        ]
    textes += [str(c) for c in banc.notifieur.courriels]
    assert banc.notifieur.courriels, "escalade Sécurité envoyée immédiatement"
    assert not any(secret in t for t in textes)


async def repondre_alerte(
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
    projet_id: uuid.UUID,
    libelle: str,
) -> str:
    """Attend l'alerte de la session 01, y répond par l'option donnée ; rend sa question."""
    await attendre_bloquee(fabrique, projet_id)
    escalade = (await escalades_ouvertes(fabrique, projet_id, "01"))[-1]
    assert escalade.categorie == "SECURITE"
    (choix,) = [c for c, texte in options_lettrees(escalade.options) if texte.startswith(libelle)]
    await repondre_a_la_session(env.client, fabrique, projet_id, "01", ReponseEscalade(choix))
    return escalade.question


async def alertes(fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID) -> list[bool]:
    """Pour chaque passe contrôlée, dans l'ordre : alerte Sécurité ou non."""
    journal = await evenements(fabrique, projet_id)
    return [bool(e.donnees["alerte_securite"]) for _, e in journal if e.type == TYPE_EVENEMENT]


async def test_faux_positif_verifie_ne_revient_pas_a_la_passe_suivante(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Réserve R2 de la recette de #40 : la ligne signalée reste dans la PR, l'alerte non."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario({("01", D, 1): Comportement.SECRET}))
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await repondre_alerte(env, fabrique, projet_id, "Faux positif vérifié")
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert await alertes(fabrique, projet_id) == [True, False]
    journal = await evenements(fabrique, projet_id)
    dernier = [e for _, e in journal if e.type == TYPE_EVENEMENT][-1]
    (secrets,) = [c for c in dernier.donnees["resultats"] if c["nom"] == "secrets"]
    assert "écartée(s) par le porteur" in secrets["motif"]
    assert "src/socle/module_1.py:2 (github-pat)" in secrets["motif"]


async def test_un_nouveau_secret_apres_un_faux_positif_alerte_encore(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    scenario = Scenario({("01", D, n): Comportement.SECRET for n in (1, 2)})
    banc = Banc(env.client, fabrique, scenario)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await repondre_alerte(env, fabrique, projet_id, "Faux positif vérifié")
        question = await repondre_alerte(env, fabrique, projet_id, "Faux positif vérifié")
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert "1 secret(s) détecté(s)" in question
    assert "(src/socle/module_2.py:2 (github-pat), 1 alerte(s) déjà écartée(s)" in question
    # Les deux décisions restent acquises.
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert await alertes(fabrique, projet_id) == [True, True, False]


async def attendre(condition: Callable[[], Awaitable[Any]]) -> Any:
    """Attend une valeur vraie et la rend."""
    async with asyncio.timeout(DELAI_MAX):
        while not (valeur := await condition()):
            await asyncio.sleep(0.05)
    return valeur


class Alertes:
    """Escalades Sécurité de la session 01, dans leur ordre d'ouverture, et leurs réponses."""

    def __init__(
        self,
        env: WorkflowEnvironment,
        fabrique: async_sessionmaker[AsyncSession],
        projet_id: uuid.UUID,
    ) -> None:
        self.env, self.fabrique, self.projet_id = env, fabrique, projet_id
        self.vues: dict[int, uuid.UUID] = {}

    async def toutes(self, categorie: str = "SECURITE") -> list[Escalade]:
        requete = select(Escalade).where(
            Escalade.projet_id == self.projet_id, Escalade.categorie == categorie
        )
        async with self.fabrique() as bd:
            return list(await bd.scalars(requete))

    async def numero(self, rang: int) -> Escalade:
        """Attend l'ouverture de l'alerte de ce rang (la suivante de celles déjà vues)."""

        async def ouverte() -> Escalade | None:
            return next((e for e in await self.toutes() if e.id not in self.vues.values()), None)

        assert rang == len(self.vues) + 1
        escalade: Escalade = await attendre(ouverte)
        self.vues[rang] = escalade.id
        return escalade

    async def etat(self, rang: int) -> Escalade:
        (escalade,) = [e for e in await self.toutes() if e.id == self.vues[rang]]
        return escalade

    async def repondre(self, escalade: Escalade, libelle: str) -> None:
        (choix,) = [c for c, t in options_lettrees(escalade.options) if t.startswith(libelle)]
        await repondre_escalade(
            self.env.client, self.projet_id, escalade.id, ReponseEscalade(choix)
        )

    async def reprendre_sans_repondre(self) -> None:
        """Fait reprendre la session bloquée en laissant son alerte ouverte.

        Une demande de blocage sur une session déjà bloquée ouvre une escalade Technique,
        dont la réponse fait reprendre la session.
        """
        session = self.env.client.get_workflow_handle(id_session(self.projet_id, "01"))
        await session.signal("blocage", "changement de spécification")

        async def technique() -> list[Escalade]:
            return [e for e in await self.toutes("TECHNIQUE") if e.etat == "OUVERTE"]

        (escalade,) = await attendre(technique)
        await repondre_escalade(
            self.env.client, self.projet_id, escalade.id, ReponseEscalade(commentaire="Reprendre")
        )

    async def transition(self, suffixe: str) -> None:
        async def vue() -> bool:
            journal = await evenements(self.fabrique, self.projet_id)
            return any(str(e.donnees.get("transition")).endswith(suffixe) for _, e in journal)

        await attendre(vue)


REGLAGES_ATTENTE = replace(
    REGLAGES_ESSAI,
    intervalle_ordonnancement=timedelta(hours=2),
    intervalle_fusion=timedelta(minutes=10),
    delai_alerte_fusion=timedelta(minutes=5),
)
"""Peu de tours pendant le saut de temps : l'essai porte sur l'attente de la réponse."""
FAUX_POSITIF, REEL = "Faux positif vérifié", "Secret réel"


async def test_une_reponse_n_ecarte_que_les_alertes_de_son_escalade(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """B1 de la recette n° 1 de #42 : deux alertes ouvertes, réponse à la plus ancienne."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    scenario = Scenario({("01", D, n): Comportement.SECRET for n in (1, 2)})
    banc = Banc(env.client, fabrique, scenario)
    suivi = Alertes(env, fabrique, projet_id)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        premiere = await suivi.numero(1)
        await suivi.reprendre_sans_repondre()
        seconde = await suivi.numero(2)
        assert "module_1.py" in seconde.question and "module_2.py" in seconde.question
        # La première alerte ne nommait que `module_1.py` : `module_2.py` reste à juger.
        await suivi.repondre(premiere, FAUX_POSITIF)
        troisieme = await suivi.numero(3)
        assert "(src/socle/module_2.py:2 (github-pat), 1 alerte(s) déjà" in troisieme.question
        await suivi.repondre(troisieme, FAUX_POSITIF)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert await alertes(fabrique, projet_id) == [True, True, True, False]
    # La deuxième ne nommait que des alertes jugées ailleurs : close avec cette raison.
    assert (await suivi.etat(2)).etat == "ANNULEE"


@pytest.mark.parametrize("ordre", [(FAUX_POSITIF, REEL), (REEL, FAUX_POSITIF)])
async def test_secret_reel_l_emporte_quel_que_soit_l_ordre(
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
    ordre: tuple[str, str],
) -> None:
    """B3 de la recette n° 2 de #42 : deux réponses contraires pour le même secret.

    Le secret reste dans la PR à chaque passe : il doit alerter encore, sans que « Faux
    positif vérifié » soit de nouveau proposé, jusqu'à ce que l'agent le retire.
    """
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    comportements = {("01", D, 1): Comportement.SECRET}
    banc = Banc(env.client, fabrique, Scenario(comportements))
    suivi = Alertes(env, fabrique, projet_id)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        premiere = await suivi.numero(1)
        await suivi.reprendre_sans_repondre()
        seconde = await suivi.numero(2)
        assert premiere.question == seconde.question
        await suivi.reprendre_sans_repondre()
        troisieme = await suivi.numero(3)
        # Les deux réponses arrivent d'abord ; la session reprend dès la première.
        for escalade, libelle in zip((premiere, seconde), ordre, strict=True):
            await suivi.repondre(escalade, libelle)
        await suivi.repondre(troisieme, FAUX_POSITIF)
        rang, nouvelle = 4, await suivi.numero(4)
        while any(o.startswith(FAUX_POSITIF) for o in nouvelle.options):
            # Alerte levée par une passe lancée entre les deux réponses.
            await suivi.repondre(nouvelle, FAUX_POSITIF)
            rang += 1
            nouvelle = await suivi.numero(rang)
        assert "module_1.py" in nouvelle.question
        assert "Déjà déclaré(s) réel(s)" in (nouvelle.contexte or "")
        # L'agent retire enfin la ligne, à la passe que cette réponse fait lancer.
        comportements |= {("01", D, n): Comportement.SECRET_RETIRE for n in range(2, 9)}
        await suivi.repondre(nouvelle, REEL)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    # La seule passe sans alerte est celle qui a retiré le secret.
    resultats = await alertes(fabrique, projet_id)
    assert resultats == [True] * rang + [False]
    contenus = banc.depot.branche("session/01-socle").contenus
    assert not any(faux_secret() in texte for texte in contenus.values())


async def test_secret_reel_vaut_pour_la_meme_valeur_sur_une_autre_ligne(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """B5 de la recette n° 3 de #42 : écarté dans un fichier, déclaré réel dans un autre.

    L'agent ne retire que la ligne déclarée réelle : l'autre porte la même valeur, elle doit
    alerter de nouveau, sans que « Faux positif vérifié » soit proposé.
    """
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    scenario = Scenario(
        {
            ("01", D, 1): Comportement.SECRET,
            ("01", D, 2): Comportement.SECRET_AUTRE_LIGNE,
            ("01", D, 4): Comportement.SECRET_RETIRE,
        }
    )
    banc = Banc(env.client, fabrique, scenario)
    suivi = Alertes(env, fabrique, projet_id)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await suivi.repondre(await suivi.numero(1), FAUX_POSITIF)
        seconde = await suivi.numero(2)
        assert "(src/socle/module_2.py:3 (github-pat), 1 alerte(s) déjà" in seconde.question
        contenus = banc.depot.branche("session/01-socle").contenus
        contenus["src/socle/module_2.py"] = "VALEUR_2 = 2\n"
        await suivi.repondre(seconde, REEL)
        troisieme = await suivi.numero(3)
        assert "module_1.py" in troisieme.question and "module_2.py" not in troisieme.question
        assert not any(o.startswith(FAUX_POSITIF) for o in troisieme.options)
        await suivi.repondre(troisieme, REEL)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert await alertes(fabrique, projet_id) == [True, True, True, False]
    assert not any(faux_secret() in texte for texte in contenus.values())


class ControlesObserves:
    """Les vrais contrôles après passe, avec un crochet avant et après chacun d'eux."""

    def __init__(self, banc: Banc) -> None:
        self.reels = ActivitesControles(banc.fabrique, depots_simules(banc.depot))
        self.passe = 0
        self.avant: Callable[[int], None] = lambda _n: None
        self.sans_empreinte: tuple[int, ...] = ()
        """Passes dont le résultat est rendu comme par l'ancien code, sans les alertes."""
        self.retenue: tuple[int, asyncio.Event, asyncio.Event] | None = None
        """(passe, « contrôles faits », « rendre le résultat »)."""
        banc.remplacements = (*banc.remplacements, self.activite())

    def activite(self) -> Callable[..., Any]:
        @activity.defn(name="controler_passe")
        async def controler_passe(demande: DemandeControles) -> BilanControles:
            self.passe += 1
            passe = self.passe
            self.avant(passe)
            bilan = await self.reels.controler_passe(demande)
            if self.retenue is not None and self.retenue[0] == passe:
                self.retenue[1].set()
                await self.retenue[2].wait()
            if passe in self.sans_empreinte:
                resultats = tuple(replace(r, alertes=()) for r in bilan.resultats)
                bilan = replace(bilan, resultats=resultats)
            return bilan

        return controler_passe


def sans_faux_positif(escalade: Escalade) -> bool:
    return not any(o.startswith(FAUX_POSITIF) for o in escalade.options)


NUE = fausse_cle_privee()
INDENTEE = "cle: |\n" + "".join(f"    {ligne}\n" for ligne in NUE.splitlines())


@pytest.mark.parametrize(("premiere", "seconde"), [(NUE, INDENTEE), (INDENTEE, NUE)])
@pytest.mark.parametrize("ordre", [(FAUX_POSITIF, REEL), (REEL, FAUX_POSITIF)])
async def test_cle_privee_indentee_autrement_est_la_meme(
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
    premiere: str,
    seconde: str,
    ordre: tuple[str, str],
) -> None:
    """B6 de la recette n° 4 de #42 : même clé dans deux fichiers, présentée autrement."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique)
    suivi, controles = Alertes(env, fabrique, projet_id), ControlesObserves(banc)
    un, deux = "src/socle/module_1.py", "src/socle/module_2.py"

    def contenus() -> dict[str, str]:
        return banc.depot.branche("session/01-socle").contenus

    def avant(passe: int) -> None:
        if passe == 1:
            contenus()[un] = premiere
        elif passe == 2:
            if ordre[0] == REEL:
                contenus()[un] = "VALEUR = 1\n"
            contenus()[deux] = seconde

    controles.avant = avant
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await suivi.repondre(await suivi.numero(1), ordre[0])
        alerte = await suivi.numero(2)
        assert "module_2.py" in alerte.question
        if ordre[0] == FAUX_POSITIF:
            # Seul le fichier déclaré réel est nettoyé : l'autre alerte de nouveau.
            contenus()[deux] = "VALEUR = 2\n"
            await suivi.repondre(alerte, REEL)
            alerte = await suivi.numero(3)
            assert "module_1.py" in alerte.question
        assert sans_faux_positif(alerte)
        contenus().update({un: "VALEUR = 1\n", deux: "VALEUR = 2\n"})
        await suivi.repondre(alerte, REEL)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


@pytest.mark.parametrize("ordre", [(FAUX_POSITIF, REEL), (REEL, FAUX_POSITIF)])
async def test_secret_reel_sur_une_alerte_de_l_ancien_code(
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
    ordre: tuple[str, str],
) -> None:
    """R1 de la recette n° 4 de #42 : la première alerte, sans empreinte, est déclarée réelle ;
    la seconde, pour la même ligne, est déclarée fausse, avant ou après."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    # L'agent laisse le secret en place, à la passe de correction aussi.
    scenario = Scenario({("01", t, 1): Comportement.SECRET for t in (D, TypePasse.CORRECTION)})
    banc = Banc(env.client, fabrique, scenario)
    suivi, controles = Alertes(env, fabrique, projet_id), ControlesObserves(banc)
    controles.sans_empreinte = (1,)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        ancienne = await suivi.numero(1)
        await suivi.reprendre_sans_repondre()
        recente = await suivi.numero(2)
        if ordre[0] == FAUX_POSITIF:
            await suivi.repondre(recente, FAUX_POSITIF)
            await suivi.transition("A_FUSIONNER/ConditionsFusionEvaluees/en-attente")
            await suivi.repondre(ancienne, REEL)
            derniere = await suivi.numero(3)
            await suivi.transition("A_FUSIONNER/ConditionsFusionEvaluees/alerte-retablie")
        else:
            await suivi.repondre(ancienne, REEL)
            assert sans_faux_positif(await suivi.numero(3))
            await suivi.repondre(recente, FAUX_POSITIF)
            derniere = await suivi.numero(4)
        assert "module_1.py" in derniere.question and sans_faux_positif(derniere)
        assert "ne dit pas de quel secret" in (derniere.contexte or "")
        banc.depot.branche("session/01-socle").contenus["src/socle/module_1.py"] = "x = 1\n"
        await suivi.repondre(derniere, REEL)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def test_secret_reel_repondu_pendant_une_passe_la_bloque(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Contrôles faits avec l'alerte écartée, puis « Secret réel » avant la fin de la passe."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario({("01", D, 1): Comportement.SECRET}))
    suivi, controles = Alertes(env, fabrique, projet_id), ControlesObserves(banc)
    faits, rendre = asyncio.Event(), asyncio.Event()
    controles.retenue = (3, faits, rendre)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        premiere = await suivi.numero(1)
        await suivi.reprendre_sans_repondre()
        await suivi.repondre(await suivi.numero(2), FAUX_POSITIF)
        async with asyncio.timeout(DELAI_MAX):
            await faits.wait()
        await suivi.repondre(premiere, REEL)
        rendre.set()
        troisieme = await suivi.numero(3)
        assert "encore dans la PR et plus écarté(s)" in troisieme.question
        assert sans_faux_positif(troisieme)
        banc.depot.branche("session/01-socle").contenus["src/socle/module_1.py"] = "x = 1\n"
        await suivi.repondre(troisieme, REEL)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def test_reponse_recue_pendant_la_fusion_est_au_journal(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """R1 de la recette n° 3 de #42 : trop tard pour retenir la fusion, mais le journal le dit."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario({("01", D, 1): Comportement.SECRET}))
    suivi = Alertes(env, fabrique, projet_id)
    en_fusion, liberer = asyncio.Event(), asyncio.Event()

    @activity.defn(name="fusionner")
    async def fusion_lente(demande: DemandeFusion) -> str:
        en_fusion.set()
        await liberer.wait()
        return banc.depot.fusionner(demande.branche, demande.sha)

    banc.remplacements = (fusion_lente,)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        premiere = await suivi.numero(1)
        await suivi.reprendre_sans_repondre()
        await suivi.repondre(await suivi.numero(2), FAUX_POSITIF)
        async with asyncio.timeout(DELAI_MAX):
            await en_fusion.wait()
        await suivi.repondre(premiere, REEL)
        liberer.set()
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    types = [e.type for _, e in await evenements(fabrique, projet_id)]
    assert types.count("securite.reponse_trop_tardive") == 1


async def test_reponse_recue_avant_la_fusion_n_est_pas_dite_trop_tardive(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """R2 de la recette n° 5 de #42 : reçue pendant la lecture des conditions, elle compte."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario({("01", D, 1): Comportement.SECRET}))
    suivi = Alertes(env, fabrique, projet_id)
    en_lecture, liberer = asyncio.Event(), asyncio.Event()

    @activity.defn(name="faits_fusion")
    async def lecture_lente(lecture: LectureFaitsFusion) -> FaitsFusion:
        en_lecture.set()
        await liberer.wait()
        return banc.depot.faits_fusion(lecture.branche, lecture.numero)

    banc.remplacements = (lecture_lente,)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        premiere = await suivi.numero(1)
        await suivi.reprendre_sans_repondre()
        await suivi.repondre(await suivi.numero(2), FAUX_POSITIF)
        async with asyncio.timeout(DELAI_MAX):
            await en_lecture.wait()
        await suivi.repondre(premiere, FAUX_POSITIF)
        liberer.set()
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    types = [e.type for _, e in await evenements(fabrique, projet_id)]
    assert "securite.reponse_trop_tardive" not in types


async def test_alerte_sans_reponse_reste_ouverte_et_retient_la_fusion(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """B2 de la recette n° 2 de #42 : l'agent retire la ligne, l'alerte reste à juger.

    Le secret a été poussé : il est peut-être à révoquer, même s'il n'est plus dans la PR.
    """
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    scenario = Scenario(
        {("01", D, 1): Comportement.SECRET, ("01", D, 2): Comportement.SECRET_RETIRE}
    )
    banc = Banc(env.client, fabrique, scenario)
    suivi = Alertes(env, fabrique, projet_id)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES_ATTENTE)
        alerte = await suivi.numero(1)
        await suivi.reprendre_sans_repondre()
        await suivi.transition("A_FUSIONNER/ConditionsFusionEvaluees/en-attente")
        # Au-delà du délai d'attente de fusion : le porteur est prévenu une fois, avec la cause.
        await env.sleep(timedelta(hours=3))
        techniques = [e for e in await suivi.toutes("TECHNIQUE") if e.etat == "OUVERTE"]
        (attente,) = techniques
        assert "une alerte de sécurité attend votre réponse" in (attente.contexte or "")
        assert "src/socle/module_1.py:2 (github-pat)" in (attente.contexte or "")
        assert await etats_sessions(fabrique, projet_id) == {"01": Etat.A_FUSIONNER.value}
        assert (await suivi.etat(1)).etat == "OUVERTE"
        assert not banc.depot.branche("session/01-socle").fusionnee
        await suivi.repondre(alerte, REEL)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert (await suivi.etat(1)).etat == "REPONDUE"
    # La réponse n'a pas ouvert d'escalade « transition interdite ».
    assert len(await suivi.toutes("TECHNIQUE")) == 2
    types = [e.type for _, e in await evenements(fabrique, projet_id)]
    assert types.count("securite.reponse_hors_blocage") == 1


async def test_secret_reel_repondu_avant_la_fusion_renvoie_en_correction(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Écarté puis déclaré réel alors que la recette est passée : la PR ne fusionne pas."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    scenario = Scenario(
        {
            ("01", D, 1): Comportement.SECRET,
            ("01", TypePasse.RECETTE, 1): Comportement.VALIDEE_PUIS_CI_ROUGE,
            ("01", TypePasse.CORRECTION, 1): Comportement.SECRET_RETIRE,
        }
    )
    banc = Banc(env.client, fabrique, scenario)
    suivi = Alertes(env, fabrique, projet_id)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        premiere = await suivi.numero(1)
        await suivi.reprendre_sans_repondre()
        seconde = await suivi.numero(2)
        await suivi.repondre(seconde, FAUX_POSITIF)
        await suivi.transition("A_FUSIONNER/ConditionsFusionEvaluees/en-attente")
        await suivi.repondre(premiere, REEL)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    await suivi.transition("A_FUSIONNER/ConditionsFusionEvaluees/alerte-retablie")
    types = [p.type for _, p in await passes(fabrique, projet_id)]
    assert types[-3:] == ["RECETTE", "CORRECTION", "RECETTE"]
    contenus = banc.depot.branche("session/01-socle").contenus
    assert not any(faux_secret() in texte for texte in contenus.values())


async def test_abandon_avec_une_alerte_sans_reponse_le_dit(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario({("01", D, 1): Comportement.SECRET}))
    suivi = Alertes(env, fabrique, projet_id)
    async with banc.worker():
        await banc.demarrer(projet_id, organisation)
        await suivi.numero(1)
        session = env.client.get_workflow_handle(id_session(projet_id, "01"))
        await session.signal("abandon", "porteur")

        async def close() -> bool:
            return (await suivi.etat(1)).etat == "ANNULEE"

        await attendre(close)
        journal = await evenements(fabrique, projet_id)
    annulations = [str(e.donnees) for _, e in journal if "annul" in e.type]
    assert any("sans votre réponse à cette alerte" in a for a in annulations)


async def test_une_autre_reponse_n_ecarte_pas_l_alerte(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Déclaré réel, un secret laissé dans la PR alerte encore, et ne s'écarte plus (B3)."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    scenario = Scenario(
        {("01", D, 1): Comportement.SECRET, ("01", D, 3): Comportement.SECRET_RETIRE}
    )
    banc = Banc(env.client, fabrique, scenario)
    suivi = Alertes(env, fabrique, projet_id)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        premiere = await suivi.numero(1)
        await suivi.repondre(premiere, REEL)
        seconde = await suivi.numero(2)
        await suivi.repondre(seconde, REEL)
        await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert premiere.question == seconde.question
    assert any(o.startswith(FAUX_POSITIF) for o in premiere.options)
    assert not any(o.startswith(FAUX_POSITIF) for o in seconde.options)
    assert await alertes(fabrique, projet_id) == [True, True, False]


async def test_test_supprime_echoue_au_controle_rg08_malgre_la_ci_verte(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario({("01", D, 1): Comportement.TEST_SUPPRIME}))
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert [(p.type, p.etat) for p in lignes][:2] == [
        ("DEVELOPPEMENT", "TERMINEE"),
        ("DEVELOPPEMENT", "TERMINEE"),
    ]
    async with fabrique() as bd:
        premiere = await PasseRepository(bd, organisation).controles(lignes[0].id)
        seconde = await PasseRepository(bd, organisation).controles(lignes[1].id)
        recette = await PasseRepository(bd, organisation).controles(lignes[2].id)
    assert premiere is not None and premiere.en_echec == ("nombre_de_tests",)
    assert premiere.resultat(NomControle.NOMBRE_DE_TESTS).motif.startswith("RG-08")
    assert seconde is not None and seconde.reussi
    assert recette is None  # pas de contrôles après une recette
    journal = await evenements(fabrique, projet_id)
    transitions = [e.donnees.get("transition") for _, e in journal]
    assert "EN_DEVELOPPEMENT/PasseTerminee/echec-relance" in transitions
    # La CI était verte : seul le contrôle a refusé la passe.
    assert banc.depot.branche("session/01-socle").ci_verte


async def test_activite_sur_une_pr_github_avec_un_secret(
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    serveur = FauxGitHub()
    orch = serveur.ajouter_app(101, 1001, "cadence-orchestrateur")
    depot = DepotGitHub(
        serveur.depot,
        creer_client(orch, serveur.depot, transport=serveur.transport()),
        login_orchestrateur=orch.login,
        login_agents="cadence-agents[bot]",
    )
    branche = "session/01-socle"
    serveur.pousser(
        branche,
        {
            "src/socle/a.py": f'x = 1\nJETON = "{faux_secret()}"\n',
            "ROADMAP.md": "journal modifié\n",
            "rapports/01-socle.md": contenu_rapport("01"),
        },
    )
    serveur.ouvrir_pr(branche)
    activites = ActivitesControles(fabrique, lambda _nom: depot)
    passe_id, evenement_id = uuid7(), uuid7()
    async with fabrique() as bd, bd.begin():
        session = await SessionRepository(bd, organisation).par_numero(projet_id, "01")
        assert session is not None
        await PasseRepository(bd, organisation).ajouter(
            Passe(id=passe_id, session_id=session.id, numero=1, type="DEVELOPPEMENT")
        )
    demande = DemandeControles(
        projet_id=projet_id,
        organisation_id=organisation,
        session_numero="01",
        passe_id=passe_id,
        evenement_id=evenement_id,
        horodatage=datetime.now(UTC),
        depot=serveur.depot,
        branche=branche,
        zones=("src/socle/**",),
    )
    bilan = await activites.controler_passe(demande)
    assert bilan.en_echec == ("perimetre", "plan_et_journal", "nombre_de_tests", "secrets")
    assert bilan.resultat(NomControle.SECRETS).details == ("src/socle/a.py:2 (github-pat)",)
    assert bilan.resultat(NomControle.RAPPORT).reussi
    # Rejouée (reprise Temporal), l'activité n'ajoute pas un second événement.
    await activites.controler_passe(demande)
    async with fabrique() as bd:
        enregistres = list(
            await bd.scalars(
                select(Evenement).where(
                    Evenement.type == TYPE_EVENEMENT, Evenement.passe_id == passe_id
                )
            )
        )
    assert [e.id for e in enregistres] == [evenement_id]
