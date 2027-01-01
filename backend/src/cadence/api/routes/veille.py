"""Veille des modèles (session 32) : ce qui a changé chez les fournisseurs, et ce que chaque
accès pourrait servir. Aucune route n'appelle un fournisseur : le worker le fait."""

import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from cadence.api.contexte import AdminDep, BdDep, ConnecteDep, CtxDep, auditer
from cadence.api.modeles import liste_de, modeles_proposes, nombre_de_references, prix_lu
from cadence.api.pilote import EtatEssai, PilotageInjoignable
from cadence.api.routes.projets import projet_ou_404
from cadence.api.schemas import (
    AccesDeSource,
    AnnonceModeleLue,
    ModelesDeLAcces,
    SourceModelesLue,
    VeilleLue,
)
from cadence.catalogue.equivalences import Equivalences
from cadence.catalogue.usages import Usage, usages, utilisateurs
from cadence.catalogue.veille import (
    NATURES_MENACE,
    EtatListe,
    Nature,
    etat_du_json,
    prix_du_json,
    trouver,
)
from cadence.persistance.cles import ACTIF
from cadence.persistance.modeles import Acces, Agent, AnnonceModele, ListeModeles
from cadence.pilotage.activites_veille import AGE_MAX_ANNONCE

routeur = APIRouter(tags=["modèles"])

ANNONCES_MAX = 100
JAMAIS_LUE = "Cette liste n'a pas encore été vérifiée."


def _source(
    cle: tuple[str, str], ligne: ListeModeles | None, acces: list[Usage]
) -> SourceModelesLue:
    return SourceModelesLue(
        fournisseur=cle[0],
        type_acces=cle[1],
        etat=ligne.etat if ligne is not None else "JAMAIS_LUE",  # type: ignore[arg-type]
        message=ligne.message if ligne is not None else JAMAIS_LUE,
        verifiee_le=ligne.verifiee_le if ligne is not None else None,
        lue_le=ligne.lue_le if ligne is not None else None,
        acces=[
            AccesDeSource(
                projet_id=u.projet_id,
                projet=u.projet,
                acces_id=u.acces_id,
                acces=u.acces,
                modeles=list(u.modeles),
            )
            for u in acces
        ],
    )


def _annonce(
    a: AnnonceModele, liste: EtatListe, acces: list[Usage], exclus: set[tuple[str, ...]]
) -> AnnonceModeleLue:
    d = a.donnees
    utilisee_par = utilisateurs(acces, [a.modele, *d.get("alias", ())])
    suivi, memes = trouver(liste, a.modele), Equivalences.de_l_etat(liste)
    exclu = any(
        (a.fournisseur, a.type_acces, nom) in exclus
        for nom in (a.modele, *(suivi.alias if suivi is not None else ()), *memes.autres(a.modele))
    )
    return AnnonceModeleLue(
        id=a.id,
        nature=a.nature,  # type: ignore[arg-type]
        modele=a.modele,
        nom=d.get("nom"),
        fournisseur=a.fournisseur,
        type_acces=a.type_acces,
        constatee_le=a.cree_le,
        retrait_le=date.fromisoformat(d["retrait_le"]) if d.get("retrait_le") else None,
        remplacant=d.get("remplacant"),
        revenu=bool(d.get("revenu")),
        prix=prix_lu(prix_du_json(d.get("apres") or d.get("prix"))),
        prix_avant=prix_lu(prix_du_json(d.get("avant"))),
        projets=list(dict.fromkeys(u.projet for u in utilisee_par)),
        ajoutable=a.nature == Nature.NOUVEAU.value
        and suivi is not None
        and suivi.present
        and not exclu
        and any(memes.noms(a.modele).isdisjoint(u.modeles) for u in acces),
    )


@routeur.get("/modeles/veille", summary="Changements chez les fournisseurs de modèles")
async def lire_veille(bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> VeilleLue:
    org = ctx.organisation_id
    try:
        etat = (await ctx.pilote.etat_veille(org)).value
    except PilotageInjoignable:
        etat = "MOTEUR_INJOIGNABLE"  # les listes déjà lues restent consultables
    par_source: dict[tuple[str, str], list[Usage]] = {}
    for u in await usages(bd, org):
        par_source.setdefault((u.fournisseur, u.type_acces), []).append(u)
    listes = {
        (li.fournisseur, li.type_acces): li
        for li in await bd.scalars(select(ListeModeles).where(ListeModeles.organisation_id == org))
    }
    etats = {cle: etat_du_json(li.modeles) for cle, li in listes.items()}
    exclus = {
        ligne
        for ligne in (
            await bd.execute(
                select(Agent.fournisseur, Agent.type_acces, Agent.modele).where(
                    Agent.organisation_id == org, Agent.exclu.is_(True)
                )
            )
        ).tuples()
    }
    annonces = await bd.scalars(
        select(AnnonceModele)
        .where(
            AnnonceModele.organisation_id == org,
            AnnonceModele.masquee_le.is_(None),
            AnnonceModele.cree_le > datetime.now(UTC) - AGE_MAX_ANNONCE,
        )
        .order_by(AnnonceModele.cree_le.desc(), AnnonceModele.modele, AnnonceModele.id)
        .limit(ANNONCES_MAX)
    )
    menaces = {n.value for n in NATURES_MENACE}
    lues = [
        _annonce(a, etats.get(cle, {}), par_source[cle], {tuple(e) for e in exclus})
        for a in annonces
        if (cle := (a.fournisseur, a.type_acces)) in par_source
    ]
    return VeilleLue(
        etat=etat,  # type: ignore[arg-type]
        sources=[_source(c, listes.get(c), par_source[c]) for c in sorted(par_source)],
        # Tri stable : utilisés d'abord, puis menaces, puis du plus récent au plus ancien.
        annonces=sorted(lues, key=lambda a: (not a.projets, a.nature not in menaces)),
    )


@routeur.post(
    "/modeles/veille/verification",
    status_code=202,
    summary="Vérifier maintenant les modèles des fournisseurs (sans appel facturé)",
)
async def verifier_maintenant(bd: BdDep, ctx: CtxDep, admin: AdminDep) -> VeilleLue:
    if not await usages(bd, ctx.organisation_id):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Aucun accès déclaré : il n'y a pas de modèle à vérifier."
        )
    if not await ctx.pilote.demarrer_veille(ctx.organisation_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Une vérification est déjà en cours.")
    await auditer(bd, ctx.organisation_id, admin.login, "modeles.verification_demandee")
    lue = await lire_veille(bd, ctx, admin)
    return lue.model_copy(update={"etat": EtatEssai.EN_COURS.value})


@routeur.post(
    "/modeles/annonces/{annonce_id}/masquage",
    status_code=204,
    summary="Ne plus afficher une annonce de modèle",
)
async def masquer_annonce(annonce_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep) -> None:
    annonce = await bd.scalar(
        select(AnnonceModele).where(
            AnnonceModele.organisation_id == ctx.organisation_id, AnnonceModele.id == annonce_id
        )
    )
    if annonce is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Annonce introuvable.")
    if annonce.masquee_le is None:
        annonce.masquee_le = datetime.now(UTC)
        await auditer(
            bd,
            ctx.organisation_id,
            admin.login,
            "modeles.annonce_masquee",
            cible=str(annonce_id),
            donnees={"modele": annonce.modele, "nature": annonce.nature},
        )


@routeur.get(
    "/projets/{projet_id}/acces/{acces_id}/modeles",
    summary="Modèles d'un accès : déclarés, et disponibles chez son fournisseur",
)
async def lister_modeles_de_l_acces(
    projet_id: uuid.UUID, acces_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep
) -> ModelesDeLAcces:
    await projet_ou_404(bd, ctx, projet_id)
    acces = await bd.scalar(
        select(Acces).where(
            Acces.organisation_id == ctx.organisation_id,
            Acces.projet_id == projet_id,
            Acces.id == acces_id,
            ACTIF,
        )
    )
    if acces is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Accès introuvable.")
    liste = await liste_de(bd, ctx.organisation_id, acces.fournisseur, acces.type_acces)
    return ModelesDeLAcces(
        etat=liste.etat if liste is not None else "JAMAIS_LUE",  # type: ignore[arg-type]
        message=liste.message if liste is not None else JAMAIS_LUE,
        lue_le=liste.lue_le if liste is not None else None,
        sessions_reference=nombre_de_references(),
        passerelle=ctx.passerelle is not None and acces.service_revision is None,
        modeles=await modeles_proposes(bd, ctx, acces, liste),
    )
