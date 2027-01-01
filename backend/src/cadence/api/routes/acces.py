"""Clés et abonnements de l'organisation, pour les réutiliser d'un projet à l'autre (session 38)."""

import uuid

from fastapi import APIRouter

from cadence.api.contexte import BdDep, ConnecteDep, CtxDep
from cadence.api.etat_acces import avec_etats
from cadence.api.partage import CleConnue, cles_connues
from cadence.api.routes.projets import acces_lu, projets_servis
from cadence.api.schemas import CleReutilisable, EtatAccesLu

routeur = APIRouter(tags=["accès"])


@routeur.get("/acces", summary="Clés et abonnements déjà enregistrés dans l'organisation")
async def lister_cles(bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> list[CleReutilisable]:
    """Ceux des projets archivés compris, et ceux que plus aucun projet n'utilise. Une clé révoquée
    n'y est pas. La valeur n'est jamais lue."""
    par_projet: dict[uuid.UUID, list[CleConnue]] = {}
    for connue in await cles_connues(bd, ctx.organisation_id):
        par_projet.setdefault(connue.reference.projet_id, []).append(connue)
    cles = []
    for projet_id, connues in par_projet.items():
        references = [c.reference for c in connues]
        lus = await avec_etats(
            bd,
            ctx,
            projet_id,
            references,
            [await acces_lu(bd, ctx, a) for a in references],
            cles_seules=True,
        )
        cles += [
            CleReutilisable(
                cle_id=c.cle.id,
                nom=c.cle.nom,
                fournisseur=c.cle.fournisseur,
                fournisseur_nom=lu.fournisseur_nom,
                type_acces=c.cle.type_acces,
                modeles=list(c.modeles),
                etat=lu.etat or EtatAccesLu(etat="A_VERIFIER"),
                verifie_le=c.cle.verifie_le,
                projets=projets_servis(c.projets, None),
            )
            for c, lu in zip(connues, lus, strict=True)
        ]
    return sorted(cles, key=lambda c: (c.nom, c.cle_id))
