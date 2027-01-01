"""Une clé de l'organisation, plusieurs projets (session 38, ADR 0033).

Un projet ne se sert que des clés qu'il a choisies ; rien n'est partagé d'office. Aucune fonction
d'ici ne lit la valeur d'une clé."""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.contexte import Contexte
from cadence.api.modeles import refuser_autre_editeur
from cadence.catalogue.equivalences import Equivalences, nom_principal
from cadence.catalogue.listes import equivalences_de
from cadence.persistance.cles import ACTIF, ProjetDeLaCle, modeles_de, projets_de
from cadence.persistance.fournisseurs import demander_reglage
from cadence.persistance.modeles import Acces, CleAcces, Projet, SecretValeur

REVOQUEE = "Cette clé a été révoquée : ajoutez-en une nouvelle."
LONGUEUR_NOM = 100


@dataclass(frozen=True)
class CleConnue:
    """Une clé qu'un projet peut choisir. `reference` : l'accès dont elle reprend les modèles."""

    cle: CleAcces
    reference: Acces
    projets: Sequence[ProjetDeLaCle]
    modeles: Sequence[str]


def _conflit(message: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, message)


async def cles_connues(bd: AsyncSession, organisation_id: uuid.UUID) -> list[CleConnue]:
    """Clés en service de l'organisation, y compris celles que plus aucun projet n'utilise."""
    cles = list(
        await bd.scalars(
            select(CleAcces)
            .outerjoin(SecretValeur, SecretValeur.secret_ref_id == CleAcces.secret_ref_id)
            .where(
                CleAcces.organisation_id == organisation_id,
                CleAcces.retrait_le.is_(None),
                # Une clé sans valeur au coffre ne sert que si le serveur la fournit.
                SecretValeur.id.is_not(None)
                | CleAcces.jeton_serveur
                | ((CleAcces.type_acces == "cle_api") & CleAcces.service_revision.is_(None)),
            )
            .order_by(CleAcces.nom, CleAcces.id)
        )
    )
    ids = [c.id for c in cles]
    projets = await projets_de(bd, organisation_id, ids)
    accueils: dict[uuid.UUID, list[Acces]] = {}
    for acces in await bd.scalars(
        select(Acces)
        .where(Acces.organisation_id == organisation_id, Acces.cle_id.in_(ids))
        .order_by(Acces.retire_le.desc().nulls_first(), Acces.id)
    ):
        accueils.setdefault(acces.cle_id, []).append(acces)
    connues = []
    for cle in cles:
        siens = projets.get(cle.id, [])
        if not (tous := accueils.get(cle.id)):
            continue
        # Un projet en cours d'abord : c'est chez lui que l'état se constate le mieux.
        vivant = next((p.acces for p in siens if p.projet.archive_le is None), None)
        reference = vivant or (siens[0].acces if siens else tous[0])
        modeles = {m for p in siens for m in p.acces.modeles} or set(tous[0].modeles)
        connues.append(CleConnue(cle, reference, siens, sorted(modeles)))
    return connues


async def _nom_libre(bd: AsyncSession, projet: Projet, nom: str) -> str:
    pris = set(await bd.scalars(select(Acces.nom).where(Acces.projet_id == projet.id, ACTIF)))
    essai, rang = nom, 2
    while essai in pris:
        suffixe = f"-{rang}"
        essai, rang = f"{nom[: LONGUEUR_NOM - len(suffixe)]}{suffixe}", rang + 1
    return essai


async def _modeles_a_reprendre(
    bd: AsyncSession, projet: Projet, cle: CleAcces, modeles: Collection[str]
) -> list[str]:
    """Dans un projet, un modèle n'a qu'un accès de chaque type : ceux déjà servis restent où ils
    sont."""
    memes = (await equivalences_de(bd, projet.organisation_id)).get(
        (cle.fournisseur, cle.type_acces), Equivalences.de_l_etat({})
    )
    lignes = await bd.execute(
        select(Acces.nom, Acces.fournisseur, Acces.modeles).where(
            Acces.projet_id == projet.id, Acces.type_acces == cle.type_acces, ACTIF
        )
    )
    occupes: set[str] = set()
    noms = []
    for nom, fournisseur, servis in lignes:
        siens = memes.etendre(servis) if fournisseur == cle.fournisseur else set(servis)
        if siens & set(modeles):
            noms.append(nom)
        occupes |= siens
    libres = sorted(set(modeles) - occupes)
    if modeles and not libres:
        raise _conflit(
            f"Les modèles de « {cle.nom} » sont déjà servis dans ce projet par « {min(noms)} »."
        )
    # Deux noms du même modèle, pris dans deux projets : un seul suffit.
    return sorted({nom_principal(memes.noms(m) & set(libres)) for m in libres})


async def rattacher(
    bd: AsyncSession,
    ctx: Contexte,
    projet: Projet,
    cle_id: uuid.UUID,
    plafond_mensuel_eur: Decimal | None,
) -> Acces:
    """Le projet se sert désormais de cette clé, avec ses modèles et tarifs déjà confirmés.

    Une clé d'une autre organisation n'existe pas (404). Le nom est celui de la clé, suivi d'un
    numéro s'il est déjà pris dans ce projet."""
    cle = await bd.scalar(
        select(CleAcces)
        .where(CleAcces.id == cle_id, CleAcces.organisation_id == ctx.organisation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if cle is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Clé introuvable.")
    connue = next(
        (c for c in await cles_connues(bd, ctx.organisation_id) if c.cle.id == cle_id), None
    )
    if connue is None:
        raise _conflit(REVOQUEE)
    if cle.type_acces != "cle_api" and plafond_mensuel_eur is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Un abonnement n'a pas de limite en euros."
        )
    if any(p.projet.id == projet.id for p in connue.projets):
        raise _conflit(f"Ce projet se sert déjà de « {cle.nom} ».")
    modeles = await _modeles_a_reprendre(bd, projet, cle, connue.modeles)
    if not modeles:
        raise _conflit(f"« {cle.nom} » n'a aucun modèle : ajoutez-les d'abord là où elle sert.")
    if not set(modeles) <= set(await modeles_de(bd, cle.id)):
        # Plus aucun projet ne s'en servait : la passerelle l'avait oubliée.
        demander_reglage(connue.reference)
    await refuser_autre_editeur(bd, ctx.organisation_id, cle.fournisseur, cle.type_acces, modeles)
    nom = await _nom_libre(bd, projet, cle.nom)
    acces = await bd.scalar(
        select(Acces).where(Acces.projet_id == projet.id, Acces.cle_id == cle.id)
    )
    if acces is None:
        acces = Acces(
            organisation_id=ctx.organisation_id,
            projet_id=projet.id,
            nom=nom,
            cle=cle,
            fournisseur=cle.fournisseur,
            type_acces=cle.type_acces,
        )
        bd.add(acces)
    acces.nom, acces.modeles, acces.retire_le = nom, modeles, None
    acces.plafond_mensuel_eur, acces.arret_pct = plafond_mensuel_eur, Decimal(100)
    await bd.flush()
    return acces


async def retirer(bd: AsyncSession, acces: Acces) -> None:
    """Le projet ne se sert plus de cette clé ; les autres projets et la clé ne changent pas.
    L'accès reste en base pour ses dépenses passées ; une passe en cours finit avec lui."""
    avant = await modeles_de(bd, acces.cle_id)
    acces.retire_le = datetime.now(UTC)
    await bd.flush()
    if await modeles_de(bd, acces.cle_id) != avant:
        demander_reglage(acces)
    await bd.flush()


async def projets_partageant(
    bd: AsyncSession, organisation_id: uuid.UUID, acces: Acces
) -> list[ProjetDeLaCle]:
    """Tous les projets qui se servent de la clé de cet accès, le sien compris."""
    return (await projets_de(bd, organisation_id, [acces.cle_id])).get(acces.cle_id, [])
