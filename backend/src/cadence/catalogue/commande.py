"""`cadence-catalogue` : construit le catalogue des modèles (table `agent`, session 21).

    uv run cadence-catalogue construire [--organisation <uuid>] [--liste fournisseur=fichier.json]
    uv run cadence-catalogue evaluer --organisation <uuid> --modele <modèle>
    uv run cadence-catalogue niveaux --organisation <uuid>

Lit en base les accès déclarés de tous les projets, télécharge la liste des modèles de
chaque fournisseur joint par clé d'API (Mistral, OpenRouter) et met à jour le catalogue de
chaque organisation : fenêtre de contexte et appel d'outils. Les niveaux mesurés, taux de
validation et exclusions ne sont pas modifiés. Un modèle neuf est mis à l'essai si un autre a déjà
fait ses preuves. Rien n'est supprimé : un modèle retiré par
son fournisseur reste au catalogue (son historique y est rattaché) et un avertissement le
signale ; l'exclure est une décision du porteur.

`evaluer` fait passer les sessions de référence au modèle et range son niveau par rôle ;
`niveaux` recalcule les niveaux de tout le catalogue d'après les résultats réels (ce que le
pilotage fait aussi après chaque verdict de recette).

Clé d'API : la commande lit la variable de la passerelle qui porte la clé de l'accès
(`CADENCE_PASSERELLE_CLE_<ACCÈS>`, `passerelle.regles.variable_cle`). Elle se lance donc là
où ces variables existent (conteneur de la passerelle) ; elle n'affiche ni n'écrit jamais
la valeur. Sans clé, ou hors réseau, `--liste` fournit une réponse enregistrée.
"""

import argparse
import asyncio
import json
import os
import sys
import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.catalogue.construction import (
    AccesDeclare,
    EntreeCatalogue,
    PlanCatalogue,
    construire,
)
from cadence.catalogue.evaluation import (
    EvaluateurSimule,
    evaluation_du_json,
    evaluer_modele,
)
from cadence.catalogue.fournisseurs import REGISTRE, FournisseurCle, lire
from cadence.catalogue.niveaux import actualiser_niveaux, enregistrer_evaluation
from cadence.catalogue.sources import ListeInvalide, ModeleDecouvert, ReponseRefusee
from cadence.config import ConfigurationInvalide, charger_configuration
from cadence.passerelle.regles import variable_cle
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.cles import ACTIF
from cadence.persistance.modeles import Acces, Agent, Passe
from cadence.prompts.references import charger

DELAI_S = 30.0


async def lire_acces(bd: AsyncSession) -> dict[uuid.UUID, list[AccesDeclare]]:
    par_org: dict[uuid.UUID, list[AccesDeclare]] = defaultdict(list)
    acces = await bd.scalars(
        select(Acces).where(ACTIF).order_by(Acces.organisation_id, Acces.nom, Acces.id)
    )
    for a in acces:
        # Le nom de la clé, pas celui du projet : il désigne sa variable.
        par_org[a.organisation_id].append(
            AccesDeclare(a.cle.nom, a.fournisseur, a.type_acces, tuple(a.modeles))
        )
    return dict(par_org)


async def telecharger(
    fournisseur: str | FournisseurCle, cle: str | None, client: httpx.AsyncClient
) -> tuple[ModeleDecouvert, ...]:
    """Liste des modèles d'un fournisseur ; la clé ne sort que dans l'en-tête HTTP.

    `DELAI_S` vaut pour toute la réponse : le délai de `httpx` ne court qu'entre deux morceaux, et
    une réponse au compte-gouttes ne finirait jamais."""
    f = REGISTRE[fournisseur] if isinstance(fournisseur, str) else fournisseur
    entetes = {"Authorization": f"Bearer {cle}"} if cle else {}
    try:
        async with asyncio.timeout(DELAI_S):
            reponse = await client.get(f.url_modeles, headers=entetes, timeout=DELAI_S)
    except TimeoutError:
        raise httpx.ReadTimeout(f"{f.identifiant} : réponse trop lente") from None
    if reponse.status_code != httpx.codes.OK:
        raise ReponseRefusee(f.identifiant, reponse.status_code)
    return lire(f, reponse.json())


async def listes(
    acces: Sequence[AccesDeclare],
    fichiers: Mapping[str, Path],
    environ: Mapping[str, str],
    client: httpx.AsyncClient,
) -> tuple[dict[str, tuple[ModeleDecouvert, ...]], list[str]]:
    """Listes des fournisseurs des accès `cle_api` : fichier fourni, sinon téléchargement."""
    resultat: dict[str, tuple[ModeleDecouvert, ...]] = {}
    erreurs: list[str] = []
    tentes: set[str] = set()
    for a in acces:
        if a.type_acces != "cle_api" or a.fournisseur in tentes:
            continue
        tentes.add(a.fournisseur)
        try:
            if a.fournisseur in fichiers:
                contenu: Any = json.loads(fichiers[a.fournisseur].read_text(encoding="utf-8"))
                resultat[a.fournisseur] = lire(a.fournisseur, contenu)
            elif a.fournisseur in REGISTRE:
                cle = environ.get(variable_cle(a.nom))
                resultat[a.fournisseur] = await telecharger(a.fournisseur, cle, client)
            else:
                erreurs.append(f"{a.fournisseur} : aucune liste de modèles connue")
        except (ListeInvalide, httpx.HTTPError, ValueError) as erreur:
            erreurs.append(f"{a.fournisseur} : liste illisible ({type(erreur).__name__}: {erreur})")
    return resultat, erreurs


async def enregistrer(bd: AsyncSession, organisation_id: uuid.UUID, plan: PlanCatalogue) -> int:
    """Ajoute ou met à jour les entrées (contexte, outils) ; ne touche à rien d'autre."""
    for e in plan.entrees:
        await bd.execute(
            insert(Agent)
            .values(
                organisation_id=organisation_id,
                adaptateur=e.adaptateur,
                fournisseur=e.fournisseur,
                modele=e.modele,
                type_acces=e.type_acces,
                contexte_max=e.contexte_max,
                appel_outils=e.appel_outils,
            )
            .on_conflict_do_update(
                index_elements=[
                    Agent.organisation_id,
                    Agent.adaptateur,
                    Agent.fournisseur,
                    Agent.modele,
                    Agent.type_acces,
                ],
                set_={"contexte_max": e.contexte_max, "appel_outils": e.appel_outils},
            )
        )
    return len(plan.entrees)


def _cle(e: EntreeCatalogue | Agent) -> tuple[str, str, str, str]:
    return (e.adaptateur, e.fournisseur, e.modele, e.type_acces)


async def nouveaux_a_eprouver(
    bd: AsyncSession, organisation_id: uuid.UUID, plan: PlanCatalogue
) -> list[EntreeCatalogue]:
    """Entrées à mettre à l'essai : jamais vues, jamais employées, alors qu'un autre modèle a déjà
    fait ses preuves et peut garder la planification (réserve V1 de S-32)."""
    agents = list(await bd.scalars(select(Agent).where(Agent.organisation_id == organisation_id)))
    if not any(a.taux_validation or evaluation_du_json(a.niveau_par_role) for a in agents):
        return []
    connus = {_cle(a) for a in agents}
    neuves = [e for e in plan.entrees if _cle(e) not in connus]
    employes = set(
        await bd.scalars(
            select(Passe.modele)
            .where(
                Passe.organisation_id == organisation_id,
                Passe.modele.in_({e.modele for e in neuves}),
            )
            .distinct()
        )
    )
    return [e for e in neuves if e.modele not in employes]


async def mettre_a_l_essai(
    bd: AsyncSession, organisation_id: uuid.UUID, entrees: Sequence[EntreeCatalogue]
) -> None:
    if not entrees:
        return
    await bd.execute(
        update(Agent)
        .where(
            Agent.organisation_id == organisation_id,
            tuple_(Agent.adaptateur, Agent.fournisseur, Agent.modele, Agent.type_acces).in_(
                [_cle(e) for e in entrees]
            ),
        )
        .values(ajoute_le=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )


async def construire_organisation(
    bd: AsyncSession, organisation_id: uuid.UUID, plan: PlanCatalogue
) -> tuple[int, list[str]]:
    """Range le catalogue ; rend le nombre d'entrées et les modèles mis à l'essai."""
    essais = await nouveaux_a_eprouver(bd, organisation_id, plan)
    nombre = await enregistrer(bd, organisation_id, plan)
    await mettre_a_l_essai(bd, organisation_id, essais)
    return nombre, sorted({e.modele for e in essais})


def lire_fichier(texte: str) -> tuple[str, Path]:
    fournisseur, separateur, chemin = texte.partition("=")
    if not separateur or not fournisseur or not chemin:
        raise argparse.ArgumentTypeError(f"attendu fournisseur=fichier.json : {texte!r}")
    return fournisseur, Path(chemin)


async def _principal(arguments: Sequence[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(prog="cadence-catalogue", description=__doc__)
    commandes = analyseur.add_subparsers(dest="commande", required=True)
    construire_ = commandes.add_parser("construire", help="met à jour le catalogue des modèles")
    construire_.add_argument("--liste", type=lire_fichier, action="append", default=[])
    construire_.add_argument("--organisation", type=uuid.UUID, help="une seule organisation")
    evaluer_ = commandes.add_parser("evaluer", help="évalue un modèle (sessions de référence)")
    evaluer_.add_argument("--organisation", type=uuid.UUID, required=True)
    evaluer_.add_argument("--modele", required=True)
    niveaux_ = commandes.add_parser("niveaux", help="recalcule les niveaux (résultats réels)")
    niveaux_.add_argument("--organisation", type=uuid.UUID, required=True)
    options = analyseur.parse_args(arguments)
    try:
        configuration = charger_configuration()
    except ConfigurationInvalide as erreur:
        print(erreur, file=sys.stderr)
        return 2
    moteur = creer_moteur(configuration)
    if options.commande != "construire":
        try:
            async with fabrique_de_sessions(moteur)() as bd:
                code = await _niveaux(bd, options)
                await bd.commit()
            return code
        finally:
            await moteur.dispose()
    code = 0
    try:
        async with fabrique_de_sessions(moteur)() as bd, httpx.AsyncClient() as client:
            for organisation_id, acces in sorted((await lire_acces(bd)).items()):
                if options.organisation not in (None, organisation_id):
                    continue
                decouverts, erreurs = await listes(acces, dict(options.liste), os.environ, client)
                plan = construire(acces, decouverts)
                nombre, essais = await construire_organisation(bd, organisation_id, plan)
                print(f"Organisation {organisation_id} : {nombre} modèle(s) au catalogue.")
                if essais:
                    print(
                        f"  à l'essai, sessions simples seulement : {', '.join(essais)}. L'essai "
                        "finit à la première session validée dès sa première recette."
                    )
                for ligne in (*erreurs, *plan.avertissements):
                    print(f"  avertissement : {ligne}")
                code = 1 if erreurs else code
            await bd.commit()
    finally:
        await moteur.dispose()
    return code


async def _niveaux(bd: AsyncSession, options: argparse.Namespace) -> int:
    org: uuid.UUID = options.organisation
    if options.commande == "niveaux":
        nombre = await actualiser_niveaux(bd, org)
        print(f"Niveaux recalculés pour {nombre} entrée(s) du catalogue.")
        return 0
    adaptateurs = set(
        await bd.scalars(
            select(Agent.adaptateur).where(
                Agent.organisation_id == org, Agent.modele == options.modele
            )
        )
    )
    if not adaptateurs:
        print(f"Modèle absent du catalogue : {options.modele}", file=sys.stderr)
        return 2
    if adaptateurs != {"simule"}:
        print(
            "Évaluation par un agent réel non disponible : elle attend un dépôt bac à sable "
            "(jalon H01) et des identifiants de test (jalon H03). Voir le rapport de la "
            "session 21.",
            file=sys.stderr,
        )
        return 2
    resultats = await evaluer_modele(options.modele, charger(), EvaluateurSimule())
    await enregistrer_evaluation(bd, org, options.modele, resultats)
    for r in resultats:
        print(
            f"  {r.code} ({r.role.value}, complexité {r.complexite}) : "
            f"{'réussie' if r.reussie else 'échouée'}"
        )
    return 0


def main() -> None:
    """Point d'entrée de `uv run cadence-catalogue`."""
    raise SystemExit(asyncio.run(_principal()))
