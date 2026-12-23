"""Outils des essais de la clôture (session 29) : lecture de la livraison, réponses du porteur."""

import uuid
from dataclasses import replace
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import WorkflowHandle

from aides.historiques_passe_4 import attendre
from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    creer_projet_a_planifier,
    escalades_ouvertes,
    plan_propose_et_validation_ouverte,
)
from cadence.persistance.modeles import Cloture, Projet, Retour
from cadence.pilotage.cloture import ClotureWorkflow
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.planification import approuver_plan
from cadence.pilotage.regles import id_cloture
from cadence.pilotage.types import (
    ADAPTATEUR_SIMULE,
    DecisionConsignee,
    DemandeApprobation,
    EntreeCloture,
    ReponseEscalade,
)

Fabrique = async_sessionmaker[AsyncSession]

REGLAGES = replace(
    REGLAGES_ESSAI,
    intervalle_ci=timedelta(milliseconds=50),
    demarrage_ci_max=timedelta(milliseconds=200),
    intervalle_fusion=timedelta(milliseconds=200),
    # Tour de garde assez long pour ne jamais expirer à l'instant où un signal l'annule : le
    # serveur de temps simulé rejette alors la tâche (« invalid history builder state for
    # action ») et le workflow ne repart plus. Avec 1 s, un essai sur deux échouait sous charge.
    # Assez court pour qu'une fin de projet remarquée au tour suivant tienne dans les attentes.
    intervalle_ordonnancement=timedelta(seconds=15),
)
"""Minuteries courtes, en temps réel : les essais attendent des conditions."""

RETOURS_DU_PILOTE = (
    ("DEFAUT", "Exporter sur le carnet détruit toutes les notes",
     "`carnet exporter notes.json` avec le carnet lui-même remplace ses notes et annonce un "
     "succès.", "la commande refuse d'écrire sur le carnet et le laisse intact"),
    ("DEFAUT", "Deux ajouts simultanés perdent des notes",
     "Lancer vingt `carnet ajouter` en même temps : toutes les notes ne sont pas gardées.",
     "les vingt notes ajoutées en même temps sont toutes dans le carnet"),
    ("DEFAUT", "Un carnet en lien symbolique devient un fichier ordinaire",
     "Le lien est remplacé à la première écriture.",
     "le lien symbolique est conservé et le fichier cible est mis à jour"),
    ("DEFAUT", "Trace Python quand la sortie est fermée",
     "`carnet lister | head -1` affiche une trace.",
     "la commande `carnet lister | head -1` se termine sans trace Python"),
    ("DEFAUT", "Certains carnets invalides échappent au message en français",
     "Un JSON très imbriqué ou un nombre démesuré affiche une trace.",
     "un carnet illisible affiche un message en français et le code de sortie 1"),
    ("DEFAUT", "Un texte qui commence par un tiret est refusé",
     "`carnet ajouter -x` affiche un message trompeur ; `--` n'est pas documenté.",
     "la commande `carnet ajouter -- -x` enregistre la note `-x` et le README le dit"),
    ("AMELIORATION", "Garder les champs inconnus d'une note",
     "`carnet ajouter` efface sans le dire les champs ajoutés à la main.",
     "les champs inconnus d'une note sont conservés après un ajout"),
)  # fmt: skip
"""P1 à P7 de `rapports/26-pilote-reel.recette.md` : les premiers retours réels du porteur."""


async def cloture_courante(fabrique: Fabrique, projet_id: uuid.UUID) -> Cloture | None:
    async with fabrique() as bd:
        cloture: Cloture | None = await bd.scalar(
            select(Cloture)
            .where(Cloture.projet_id == projet_id)
            .order_by(Cloture.numero.desc())
            .limit(1)
        )
        return cloture


async def etat_projet(fabrique: Fabrique, projet_id: uuid.UUID) -> str:
    async with fabrique() as bd:
        etat = await bd.scalar(select(Projet.etat).where(Projet.id == projet_id))
    assert etat is not None
    return etat


async def attendre_question(
    fabrique: Fabrique, projet_id: uuid.UUID, etat: str, numero: int = 1, sauf: Any = None
) -> Cloture:
    """Attend que la livraison `numero` pose sa question dans cet état ; `sauf` : question
    précédente, à laquelle on vient de répondre. Une seule attente peut couvrir l'exécution
    de tout un plan : sa borne laisse la place à une machine chargée."""
    trouvee: list[Cloture] = []

    async def prete() -> bool:
        cloture = await cloture_courante(fabrique, projet_id)
        if (
            cloture is None
            or (cloture.numero, cloture.etat) != (numero, etat)
            or cloture.escalade_id in (None, sauf)
        ):
            return False
        ouvertes = {e.id for e in await escalades_ouvertes(fabrique, projet_id)}
        if cloture.escalade_id not in ouvertes:
            return False
        trouvee.append(cloture)
        return True

    await attendre(prete, delai=120)
    return trouvee[-1]


async def repondre(
    banc: Banc, cloture: Cloture, choix: str | None, commentaire: str | None = None
) -> DecisionConsignee:
    assert cloture.escalade_id is not None
    return await repondre_escalade(
        banc.client,
        cloture.projet_id,
        cloture.escalade_id,
        ReponseEscalade(choix=choix, commentaire=commentaire, auteur="porteur"),
    )


async def ajouter_retours(
    fabrique: Fabrique, cloture: Cloture, retours: Any = RETOURS_DU_PILOTE
) -> None:
    async with fabrique() as bd, bd.begin():
        for nature, titre, description, attendu in retours:
            bd.add(
                Retour(
                    organisation_id=cloture.organisation_id,
                    projet_id=cloture.projet_id,
                    cloture_id=cloture.id,
                    nature=nature,
                    titre=titre,
                    description=description,
                    attendu=attendu,
                    auteur="porteur",
                )
            )
            await bd.flush()


async def approuver_le_plan_propose(banc: Banc, projet_id: uuid.UUID) -> None:
    await attendre(lambda: plan_propose_et_validation_ouverte(banc.fabrique, projet_id))
    assert await approuver_plan(banc.client, projet_id, DemandeApprobation("porteur")) is not None


async def executer_le_plan(banc: Banc) -> tuple[uuid.UUID, uuid.UUID]:
    """Projet neuf mené du plan à la fin de toutes ses sessions (worker déjà démarré)."""
    projet_id, organisation = await creer_projet_a_planifier(banc.fabrique, banc.depot)
    await banc.planifier(projet_id, organisation, REGLAGES)
    await approuver_le_plan_propose(banc, projet_id)
    return projet_id, organisation


async def demarrer_cloture(
    banc: Banc, projet_id: uuid.UUID, organisation: uuid.UUID
) -> WorkflowHandle[ClotureWorkflow, Any]:
    return await banc.client.start_workflow(
        ClotureWorkflow.run,
        EntreeCloture(projet_id, organisation, banc.depot.nom, ADAPTATEUR_SIMULE, REGLAGES),
        id=id_cloture(projet_id),
        task_queue=banc.file,
    )
