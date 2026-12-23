"""Consommation par accès et par modèle (session 30, ADR 0011 § 10).

Une seule source de calcul : les enveloppes du domaine, celles qui arrêtent les lancements.
La Vue d'ensemble, l'écran Coûts et les Réglages montrent donc exactement ce que le pilotage
applique.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from sqlalchemy import Date, cast, func, select

from cadence.adaptateurs.notes_forfait import note_forfait
from cadence.api.contexte import BdDep, ConnecteDep, Contexte, CtxDep
from cadence.api.metriques import FUSEAU_BUDGET
from cadence.api.routes.projets import projet_ou_404
from cadence.api.routes.systeme import grille_tarifaire
from cadence.api.schemas import (
    ArretLu,
    ConsommationAcces,
    ConsommationModele,
    DepensesDuJour,
    ForfaitPublie,
    JaugeLue,
)
from cadence.domaine.budgets import (
    Enveloppe,
    Perimetre,
    SourceMesure,
    arrets,
    enveloppes,
    releves_sans_limite,
    suivi_par_modele,
)
from cadence.domaine.fenetres import Fenetre, bornes
from cadence.persistance.modeles import Acces, Cout
from cadence.pilotage.activites_budget import ActivitesBudget, DonneesBudget

routeur = APIRouter(tags=["consommation"])


def _jauge(e: Enveloppe) -> JaugeLue:
    fenetre = e.fenetre or Fenetre.MOIS
    return JaugeLue(
        cle=e.cle,
        unite=e.unite,
        consomme=None if e.source is SourceMesure.NON_MESURE else e.consomme,
        limite=e.limite,
        arret=e.arret,
        seuil=e.plafond,
        source=e.source.value,
        non_mesurees=e.non_mesurees,
        fenetre=fenetre.value,
        nb=e.nb,
        ancree=e.ancree,
        modele=e.cible,
        atteinte=e.atteinte,
        reinitialisation=e.reinitialisation,
        quantite=e.quantite,
        allocation=e.allocation,
        unite_quantite=e.unite_quantite,
        releve_le=e.releve_le,
        unite_rapportee=e.unite_rapportee,
    )


async def limites_du_projet(
    ctx: Contexte, projet_id: uuid.UUID, maintenant: datetime
) -> tuple[DonneesBudget, tuple[Enveloppe, ...]]:
    """Les enveloppes que le pilotage applique, à cet instant."""
    lecteur = ActivitesBudget(
        ctx.fabrique, grille_tarifaire(ctx.configuration.grille_tarifaire), ctx.valeurs_secretes
    )
    donnees = await lecteur.lire(ctx.organisation_id, projet_id, maintenant)
    return donnees, enveloppes(
        donnees.plafonds,
        donnees.depenses,
        maintenant,
        ZoneInfo(FUSEAU_BUDGET),
        donnees.signalements,
        donnees.releves,
    )


@routeur.get(
    "/projets/{projet_id}/consommation",
    summary="Jauges, arrêts et suivi par modèle de chaque accès",
)
async def lire_consommation(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep
) -> list[ConsommationAcces]:
    await projet_ou_404(bd, ctx, projet_id)
    lignes = list(
        await bd.scalars(
            select(Acces)
            .where(Acces.organisation_id == ctx.organisation_id, Acces.projet_id == projet_id)
            .order_by(Acces.nom)
        )
    )
    maintenant, fuseau = datetime.now(UTC), ZoneInfo(FUSEAU_BUDGET)
    donnees, liste = await limites_du_projet(ctx, projet_id, maintenant)
    arretes = arrets(liste)
    publies = releves_sans_limite(donnees.plafonds, donnees.releves, maintenant)
    mois = bornes(Fenetre.MOIS, 1, maintenant, fuseau).debut
    par_id = {a.nom: a.id for a in lignes}
    return [
        ConsommationAcces(
            acces_id=par_id[a.nom],
            nom=a.nom,
            fournisseur=a.fournisseur,
            type_acces=a.type_acces.value,
            jauges=[
                _jauge(e)
                for e in liste
                if e.acces == a.nom and e.perimetre is not Perimetre.QUOTA_EPUISE
            ],
            publies=[
                ForfaitPublie(
                    fenetre=r.fenetre.value,
                    nb=r.nb,
                    taux=r.taux,
                    releve_le=r.instant,
                    reinitialisation=r.reinitialisation,
                    famille=r.famille,
                )
                for r in publies
                if r.acces == a.nom
            ],
            arrets=[
                ArretLu(modele=x.cible, motif=x.enveloppe.libelle, reprise=x.reprise)
                for x in arretes
                if x.acces == a.nom
            ],
            par_modele=[
                ConsommationModele(
                    modele=s.modele,
                    appels=s.appels,
                    montant_eur=s.montant_eur,
                    quantite=s.quantite,
                    unite=s.unite,
                    non_mesures=s.non_mesures,
                )
                for s in suivi_par_modele(donnees.depenses, a.nom, mois)
            ],
            note_forfait=note_forfait(a.fournisseur, a.type_acces.value),
        )
        for a in donnees.plafonds.acces
        if a.nom in par_id
    ]


@routeur.get("/projets/{projet_id}/couts", summary="Dépenses en euros, jour par jour")
async def lire_couts(
    projet_id: uuid.UUID,
    bd: BdDep,
    ctx: CtxDep,
    _: ConnecteDep,
    jours: Annotated[int, Query(ge=1, le=366)] = 31,
) -> list[DepensesDuJour]:
    """Seuls les jours et les fournisseurs qui ont coûté des euros ; vide si le projet ne
    travaille qu'avec des abonnements."""
    await projet_ou_404(bd, ctx, projet_id)
    aujourd_hui = datetime.now(ZoneInfo(FUSEAU_BUDGET)).date()
    jour = cast(func.timezone(FUSEAU_BUDGET, Cout.cree_le), Date).label("jour")
    lignes = await bd.execute(
        select(jour, Cout.fournisseur, func.sum(Cout.montant_eur))
        .where(
            Cout.organisation_id == ctx.organisation_id,
            Cout.projet_id == projet_id,
            Cout.montant_eur > 0,
            jour > aujourd_hui - timedelta(days=jours),
        )
        .group_by(jour, Cout.fournisseur)
        .order_by(jour, Cout.fournisseur)
    )
    par_jour: dict[date, dict[str, Decimal]] = {}
    for le, fournisseur, total in lignes:
        par_jour.setdefault(le, {})[fournisseur] = total
    return [DepensesDuJour(jour=le, par_fournisseur=d) for le, d in par_jour.items()]
