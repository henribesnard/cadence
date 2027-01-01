"""Fournisseurs, tarifs et noms servis, lus en base (session 34, ADR 0030)."""

import uuid
from collections.abc import Collection
from dataclasses import replace

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.catalogue.fournisseurs import (
    PREFIXE_SERVICE,
    REGISTRE,
    FournisseurCle,
    service_compatible,
)
from cadence.domaine.budgets import GrilleTarifaire, TarifLong
from cadence.domaine.budgets import TarifModele as Tarif
from cadence.passerelle.regles import modele_passerelle, nom_gere
from cadence.persistance.modeles import Acces, ServiceCompatible, TarifModele


async def fournisseur_de(
    bd: AsyncSession, organisation_id: uuid.UUID, identifiant: str
) -> FournisseurCle | None:
    """Fournisseur d'un accès par clé d'API ; `None` : Cadence ne le connaît pas."""
    if not identifiant.startswith(PREFIXE_SERVICE):
        return REGISTRE.get(identifiant)
    ligne = await bd.scalar(
        select(ServiceCompatible).where(
            ServiceCompatible.organisation_id == organisation_id,
            ServiceCompatible.identifiant == identifiant,
        )
    )
    return service_compatible(ligne.identifiant, ligne.nom, ligne.adresse) if ligne else None


def tarif_du_domaine(t: TarifModele) -> Tarif:
    long = None
    if t.seuil_long is not None and t.entree_long_eur is not None and t.sortie_long_eur is not None:
        long = TarifLong(t.seuil_long, t.entree_long_eur, t.sortie_long_eur)
    return Tarif(t.fournisseur, t.entree_eur, t.sortie_eur, long=long)


async def grille_de(
    bd: AsyncSession,
    organisation_id: uuid.UUID,
    grille: GrilleTarifaire,
    fournisseurs: Collection[str] | None = None,
) -> GrilleTarifaire:
    """La grille du fichier, et les tarifs que le porteur a confirmés dans l'interface."""
    requete = select(TarifModele).where(TarifModele.organisation_id == organisation_id)
    if fournisseurs is not None:
        requete = requete.where(TarifModele.fournisseur.in_(fournisseurs))
    lignes = await bd.scalars(requete)
    return replace(
        grille, confirmes={(t.fournisseur, t.modele): tarif_du_domaine(t) for t in lignes}
    )


def nom_servi(acces: Acces, modele: str) -> str | None:
    """Nom de ce modèle dans la passerelle ; `None` : sa clé a été retirée, il ne sert plus.

    C'est celui de la clé : le même pour tous les projets qui s'en servent.

    Un accès réglé par fichier garde son nom tant que Cadence n'a pas posé le sien : rien n'est
    interrompu pendant qu'elle le prend en charge."""
    if acces.retrait_le is not None:
        return None
    if acces.service_faite is not None:
        return nom_gere(acces.cle.id, modele)
    return modele_passerelle(acces.cle.nom, modele)


def demander_reglage(acces: Acces) -> None:
    """Un changement (clé, modèles, tarif) attend d'être porté dans la passerelle."""
    if acces.service_revision is not None:
        acces.service_revision += 1
        acces.service_erreur = None
