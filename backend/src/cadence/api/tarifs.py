"""Fournisseurs et tarifs vus par l'écran : prix publiés, prix confirmés, euros (session 34)."""

import uuid
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.contexte import Contexte
from cadence.api.routes.systeme import grille_tarifaire
from cadence.api.schemas import FournisseurLu, PrixParMillion, TarifLu, TarifSaisi, TauxLu
from cadence.catalogue.construction import ADAPTATEURS_ABONNEMENT
from cadence.catalogue.fournisseurs import RELEVE, FournisseurCle
from cadence.catalogue.sources import Prix
from cadence.domaine.budgets import EUR, GrilleTarifaire
from cadence.persistance.fournisseurs import grille_de
from cadence.persistance.modeles import CleAcces, TarifModele

SIX_DECIMALES = Decimal("0.000001")


def arrondi(valeur: Decimal) -> Decimal:
    return valeur.quantize(SIX_DECIMALES, rounding=ROUND_HALF_UP)


def en_euros(prix: Decimal | None, taux: Decimal) -> Decimal | None:
    return None if prix is None else arrondi(prix / taux)


def fournisseur_lu(f: FournisseurCle) -> FournisseurLu:
    return FournisseurLu(
        identifiant=f.identifiant,
        nom=f.nom,
        adresse=f.api_base if f.libre else None,
        page_cles=f.page_cles,
        page_tarifs=f.page_tarifs,
        conditions=f.conditions,
        confidentialite=f.confidentialite,
        lieu=f.lieu,
        entrainement=f.entrainement,
        note_tarifs=f.note_tarifs,
        devise=None if f.libre else f.devise,
        releve_le=None if f.libre else RELEVE,
        abonnement_aussi=f.identifiant in ADAPTATEURS_ABONNEMENT,
    )


async def taux_lus(ctx: Contexte) -> list[TauxLu]:
    return [TauxLu(devise=t.devise, valeur=t.valeur, le=t.le) for t in await ctx.taux()]


async def grille_de_l_organisation(bd: AsyncSession, ctx: Contexte) -> GrilleTarifaire:
    return await grille_de(
        bd, ctx.organisation_id, grille_tarifaire(ctx.configuration.grille_tarifaire)
    )


def tarif_publie(f: FournisseurCle, modele: str, prix: Prix | None = None) -> TarifLu | None:
    """Prix de la liste du fournisseur s'il en donne, sinon de sa page de tarifs."""
    publie = f.modeles.get(modele)
    if prix is not None:
        valeurs = PrixParMillion(entree=arrondi(prix.entree), sortie=arrondi(prix.sortie))
    elif publie is not None and publie.entree is not None and publie.sortie is not None:
        valeurs = PrixParMillion(
            entree=publie.entree,
            sortie=publie.sortie,
            seuil_long=publie.seuil_long,
            entree_long=publie.entree_long,
            sortie_long=publie.sortie_long,
        )
    else:
        return None
    return TarifLu(
        **valeurs.model_dump(),
        devise=f.devise,
        entree_eur=None,
        sortie_eur=None,
        origine="PUBLIE",
    )


def tarif_propose(
    f: FournisseurCle, noms: Iterable[str], prix: Mapping[str, Prix | None]
) -> TarifLu | None:
    """Prix publié sous un des noms équivalents d'un modèle, le premier d'abord."""
    lus = (tarif_publie(f, nom, prix.get(nom)) for nom in noms)
    return next((t for t in lus if t is not None), None)


async def tarifs_confirmes(
    bd: AsyncSession, organisation_id: uuid.UUID, fournisseur: str
) -> dict[str, TarifLu]:
    lignes = await bd.scalars(
        select(TarifModele).where(
            TarifModele.organisation_id == organisation_id, TarifModele.fournisseur == fournisseur
        )
    )
    return {
        t.modele: TarifLu(
            entree=t.entree,
            sortie=t.sortie,
            seuil_long=t.seuil_long,
            entree_long=t.entree_long,
            sortie_long=t.sortie_long,
            devise=t.devise,
            entree_eur=t.entree_eur,
            sortie_eur=t.sortie_eur,
            origine="CONFIRME",
            taux=t.taux,
            taux_le=t.taux_le,
            confirme_le=t.confirme_le,
        )
        for t in lignes
    }


def tarif_du_fichier(grille: GrilleTarifaire, fournisseur: str, modele: str) -> TarifLu | None:
    tarif = grille.tarif(fournisseur, modele)
    if (
        tarif is None
        or tarif.entree_eur_par_million is None
        or tarif.sortie_eur_par_million is None
    ):
        return None
    entree, sortie = tarif.entree_eur_par_million, tarif.sortie_eur_par_million
    return TarifLu(
        entree=arrondi(entree),
        sortie=arrondi(sortie),
        devise=EUR,
        entree_eur=entree,
        sortie_eur=sortie,
        origine="FICHIER",
    )


async def confirmer_tarifs(
    bd: AsyncSession, ctx: Contexte, f: FournisseurCle, tarifs: Iterable[TarifSaisi], par: str
) -> None:
    """Range les prix confirmés par le porteur, et leur équivalent en euros. Ils valent pour toute
    l'organisation : chaque accès de ce fournisseur est réglé de nouveau."""
    maintenant = datetime.now(UTC)
    for t in tarifs:
        publie = tarif_publie(f, t.modele)
        identique = publie is not None and all(
            getattr(publie, champ) == getattr(t, champ)
            for champ in (*PrixParMillion.model_fields, "devise")
        )
        valeurs = {
            **{champ: getattr(t, champ) for champ in PrixParMillion.model_fields},
            "devise": t.devise,
            "taux": t.taux,
            "taux_le": t.taux_le,
            "entree_eur": en_euros(t.entree, t.taux),
            "sortie_eur": en_euros(t.sortie, t.taux),
            "entree_long_eur": en_euros(t.entree_long, t.taux),
            "sortie_long_eur": en_euros(t.sortie_long, t.taux),
            "source": f.page_tarifs if identique else None,
            "confirme_le": maintenant,
            "confirme_par": par,
        }
        cle = {
            "organisation_id": ctx.organisation_id,
            "fournisseur": f.identifiant,
            "modele": t.modele,
        }
        await bd.execute(
            insert(TarifModele)
            .values(**cle, **valeurs)
            .on_conflict_do_update(index_elements=list(cle), set_=valeurs)
        )
    await bd.execute(
        update(CleAcces)
        .where(
            CleAcces.organisation_id == ctx.organisation_id,
            CleAcces.fournisseur == f.identifiant,
            CleAcces.type_acces == "cle_api",
            CleAcces.service_revision.is_not(None),
        )
        .values(service_revision=CleAcces.service_revision + 1, service_erreur=None)
        .execution_options(synchronize_session=False)
    )
