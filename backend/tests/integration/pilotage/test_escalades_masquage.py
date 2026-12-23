"""Correction n° 1 (B1) : aucune valeur de secret ne sort par une escalade, sortie par sortie.

Un même scénario, rejoué par chaque test : un projet dont la session 01 est bloquée par son
agent, plus une escalade Sécurité de projet dont la question, le contexte, les options et la
recommandation citent deux secrets factices (un jeton au format GitHub et une valeur de la
configuration). Le porteur répond aux deux en recopiant ces secrets dans son commentaire.

Sorties vérifiées : nom du fichier de décision (commité), contenu du fichier, base
(`escalade`, `decision`), journal `evenement`, décision renvoyée à la session, prompt et
fichiers prioritaires de la passe suivante, courriels.
"""

import asyncio
import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import (
    Banc,
    NotifieurMemoire,
    SessionJouet,
    creer_projet,
    escalades_ouvertes,
    evenements,
    passes,
)
from cadence.adaptateurs.interface import OrdreDePasse
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import CategorieEscalade, Etat, TypePasse
from cadence.notifications.masquage import MASQUE, masquer
from cadence.persistance.modeles import Decision, Escalade
from cadence.pilotage.activites_escalade import ParametresCourriel
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.types import DecisionConsignee, DemandeEscalade, ReponseEscalade
from integration.pilotage.test_escalades import attendre, demarrer_avec_escalade

# Construits par concaténation : le dépôt ne contient aucun jeton complet (gitleaks).
JETON = "gh" + "p_" + "Ab1" * 12
SECRET_CONFIGURATION = "valeur-secrete-" + "factice-de-recette"
SECRETS = (JETON, SECRET_CONFIGURATION)
FRAGMENTS = ("Ab1Ab1", "ab1ab1", "secrete-factice", "secrete_factice")
"""Morceaux reconnaissables, y compris après passage en minuscules dans un nom de fichier."""


@dataclass
class Sorties:
    decisions: list[DecisionConsignee]
    fichiers: dict[str, str]
    fusionnes: set[str]
    escalades: list[Escalade]
    lignes_decision: list[Decision]
    journal: list[str]
    ordre_reprise: OrdreDePasse
    courriels: list[str]


def sans_secret(texte: str) -> bool:
    return not any(s in texte for s in (*SECRETS, *FRAGMENTS))


async def scenario(env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]) -> Sorties:
    projet_id, organisation = await creer_projet(
        fabrique, [SessionJouet("01", "Socle", fichiers=("src/**",))]
    )
    banc = Banc(
        env.client,
        fabrique,
        Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.BLOQUE}),
        parametres=ParametresCourriel(
            "http://tableau.exemple.test",
            destinataire_defaut="porteur@exemple.test",
            secrets=(SECRET_CONFIGURATION,),
        ),
    )
    securite = DemandeEscalade(
        categorie=CategorieEscalade.SECURITE,
        question=f"Le jeton {JETON} et {SECRET_CONFIGURATION} ont fuité : révoquer ?",
        contexte=f"Trouvés dans le journal : {JETON} / {SECRET_CONFIGURATION}.",
        bloque=f"Rien n'est bloqué ({SECRET_CONFIGURATION}).",
        options=(f"Révoquer {JETON}", f"Garder {SECRET_CONFIGURATION}"),
        recommandation=f"Révoquer {JETON}",
    )
    commentaire = f"Révoqué : {JETON}, remplacé {SECRET_CONFIGURATION}."
    async with banc.worker():
        handle = await demarrer_avec_escalade(banc, projet_id, organisation, securite)

        async def deux_ouvertes() -> bool:
            return len(await escalades_ouvertes(fabrique, projet_id)) == 2

        await attendre(deux_ouvertes)
        decisions = [
            await repondre_escalade(
                env.client, projet_id, escalade.id, ReponseEscalade("A", commentaire)
            )
            for escalade in await escalades_ouvertes(fabrique, projet_id)
        ]
        bilan = await asyncio.wait_for(handle.result(), 60)
    assert bilan.etats == {"01": Etat.FUSIONNEE}

    async with fabrique() as bd:
        escalades = list(await bd.scalars(select(Escalade).where(Escalade.projet_id == projet_id)))
        lignes_decision = list(
            await bd.scalars(
                select(Decision).where(Decision.escalade_id.in_([e.id for e in escalades]))
            )
        )
    journal = [
        json.dumps({"type": e.type, "donnees": e.donnees}, ensure_ascii=False)
        for _, e in await evenements(fabrique, projet_id)
    ]
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert isinstance(banc.notifieur, NotifieurMemoire)
    return Sorties(
        decisions=decisions,
        fichiers=dict(banc.depot.fichiers_main),
        fusionnes={c for b in banc.depot.branches.values() for c in b.contenus},
        escalades=escalades,
        lignes_decision=lignes_decision,
        journal=journal,
        ordre_reprise=banc.adaptateur.passes[lignes[1].id].ordre,
        courriels=[f"{c.sujet}\n{c.corps}" for c in banc.notifieur.courriels],
    )


async def test_nom_du_fichier_de_decision_sans_secret(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    sorties = await scenario(env, fabrique)
    chemins = [d.fichier for d in sorties.decisions]
    assert len(chemins) == 2
    for chemin in [*chemins, *sorties.fichiers, *(d.fichier_adr for d in sorties.lignes_decision)]:
        assert sans_secret(chemin), chemin
    # Le titre est calculé sur la question masquée.
    assert any("-le-jeton-valeur-masquee-et-valeur-masquee-ont-fuite" in c for c in chemins)


async def test_contenu_du_fichier_de_decision_sans_secret(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    sorties = await scenario(env, fabrique)
    for chemin, contenu in sorties.fichiers.items():
        assert sans_secret(contenu)
        # Les fichiers fusionnés par la session n'ont rien à masquer ; ceux de Cadence, si.
        assert MASQUE in contenu or chemin in sorties.fusionnes
    assert not sorties.fusionnes & {d.fichier for d in sorties.decisions}


async def test_base_sans_secret(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    sorties = await scenario(env, fabrique)
    assert len(sorties.escalades) == 2
    for escalade in sorties.escalades:
        colonnes: list[Any] = [
            escalade.question,
            escalade.contexte,
            escalade.bloque,
            escalade.recommandation,
            escalade.reponse,
            *escalade.options,
        ]
        for valeur in colonnes:
            assert valeur is None or sans_secret(str(valeur)), valeur
    securite = next(e for e in sorties.escalades if e.categorie == "SECURITE")
    assert securite.question.startswith(f"Le jeton {MASQUE} et {MASQUE} ont fuité")


async def test_journal_sans_secret(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    sorties = await scenario(env, fabrique)
    types = {json.loads(ligne)["type"] for ligne in sorties.journal}
    assert {"escalade.creee", "decision.consignee", "session.transition"} <= types
    for ligne in sorties.journal:
        assert sans_secret(ligne), ligne


async def test_decision_et_prompt_de_la_passe_suivante_sans_secret(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    sorties = await scenario(env, fabrique)
    for decision in sorties.decisions:
        assert sans_secret(decision.texte) and MASQUE in decision.texte
    ordre = sorties.ordre_reprise
    assert "Décisions du porteur à appliquer" in ordre.prompt
    assert sans_secret(ordre.prompt)
    assert ordre.fichiers_prioritaires and all(sans_secret(f) for f in ordre.fichiers_prioritaires)


async def test_courriels_sans_secret(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    sorties = await scenario(env, fabrique)
    assert sorties.courriels  # au moins le courriel immédiat de l'escalade Sécurité
    for courriel in sorties.courriels:
        assert sans_secret(courriel), courriel


def test_les_secrets_factices_sont_bien_masques() -> None:
    """Garde-fou de l'essai : les deux secrets factices sont des valeurs que l'on masque."""
    assert masquer(JETON) == MASQUE
    assert masquer(SECRET_CONFIGURATION, SECRETS) == MASQUE
