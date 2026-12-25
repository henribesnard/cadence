"""Quel accès répond au texte libre, et ce qu'il reste à dépenser (session 33, ADR 0027).

Un accès par clé d'API du projet, jamais un abonnement : son jeton reste à la CLI officielle de
son éditeur. Le choix est une règle : parmi les modèles permis dont l'accès n'est pas arrêté, le
moins cher de la grille tarifaire. La dépense compte sur le plafond de l'assistant **et** sur les
limites de la clé et du projet, comme toute dépense.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.assistant.reponses import FUSEAU
from cadence.api.contexte import Contexte
from cadence.api.limites import limites_du_projet
from cadence.api.routes.systeme import grille_tarifaire
from cadence.api.schemas import TexteLibre
from cadence.domaine.assistant import DUREE_MAX_REPONSE, jour_fr, quantite_fr
from cadence.domaine.budgets import (
    EUR,
    TarifModele,
    arrets,
    cout_jetons,
    debut_mois_suivant,
    enveloppe_bloquante,
)
from cadence.domaine.fenetres import Fenetre, bornes
from cadence.notifications.masquage import masquer
from cadence.persistance.assistant import espace_assistant
from cadence.persistance.modeles import (
    Acces,
    Agent,
    Cout,
    EchangeAssistant,
    Projet,
    ReglageAssistant,
)

JETONS_CONTEXTE_MAX = 12_000
JETONS_REPONSE_MAX = 800
APPELS_MAX = 2
"""Un appel pour comprendre la demande, un pour répondre : jamais de boucle."""


@dataclass(frozen=True)
class AccesRetenu:
    acces_id: uuid.UUID
    nom: str
    fournisseur: str
    modele: str
    tarif: TarifModele
    cout_max: Decimal
    """Ce qu'une question peut coûter au plus : retenu sur le plafond avant tout appel."""


def _indisponible(titre: str, motif: str) -> TexteLibre:
    return TexteLibre(disponible=False, titre=titre, motif=motif)


SANS_ACCES = "Questions libres indisponibles"


async def choisir(bd: AsyncSession, ctx: Contexte, projet: Projet) -> AccesRetenu | TexteLibre:
    """L'accès et le modèle, ou pourquoi il n'y en a pas."""
    if (
        ctx.passerelle is None
        or ctx.inference is None
        or ctx.configuration.passerelle_sel_cles is None
    ):
        return _indisponible(
            SANS_ACCES,
            "La passerelle vers les modèles n'est pas configurée sur ce poste.",
        )
    lignes = (
        await bd.execute(
            select(Acces, Agent.modele)
            .join(
                Agent,
                (Agent.organisation_id == Acces.organisation_id)
                & (Agent.fournisseur == Acces.fournisseur)
                & (Agent.type_acces == Acces.type_acces)
                & (Agent.modele == Acces.modeles.any_()),
            )
            .where(
                Acces.organisation_id == ctx.organisation_id,
                Acces.projet_id == projet.id,
                Acces.type_acces == "cle_api",
                Acces.verification.is_distinct_from("INVALIDE"),
                Agent.exclu.is_(False),
                Agent.appel_outils.is_(True),
            )
        )
    ).tuples()
    grille = grille_tarifaire(ctx.configuration.grille_tarifaire)
    candidats: list[AccesRetenu] = []
    for acces, modele in lignes:
        tarif = grille.modeles.get(modele)
        cout = (
            cout_jetons(tarif, JETONS_CONTEXTE_MAX * APPELS_MAX, JETONS_REPONSE_MAX * APPELS_MAX)
            if tarif is not None
            else None
        )
        if tarif is not None and cout is not None:
            candidats.append(
                AccesRetenu(acces.id, acces.nom, acces.fournisseur, modele, tarif, cout)
            )
    if not candidats:
        return _indisponible(
            SANS_ACCES,
            "Il faut un accès par clé d'API vérifié, avec un modèle permis et son tarif. Vos "
            "abonnements ne servent qu'aux agents.",
        )
    _, liste = await limites_du_projet(ctx, projet.id, datetime.now(UTC))
    for c in sorted(candidats, key=lambda c: (c.cout_max, c.nom, c.modele)):
        nom = masquer(c.nom, ctx.valeurs_secretes)
        if enveloppe_bloquante(liste, nom, c.cout_max, c.modele) is None:
            return c
    noms = {masquer(c.nom, ctx.valeurs_secretes) for c in candidats}
    reprises = [a.reprise for a in arrets(liste) if a.acces in noms]
    connues = [r for r in reprises if r is not None]
    if any(e.acces is None and e.atteinte for e in liste):
        motif = "Le budget du projet est atteint."
    else:
        motif = "La clé d'API utilisée par l'assistant a atteint sa limite."
        if connues:
            motif += f" Retour prévu le {jour_fr(min(connues), FUSEAU)}."
    return _indisponible(SANS_ACCES, motif)


# --- Plafond mensuel de l'assistant ------------------------------------------------------


async def depense_du_mois(bd: AsyncSession, organisation_id: uuid.UUID) -> Decimal:
    debut = bornes(Fenetre.MOIS, 1, datetime.now(UTC), FUSEAU).debut
    total = await bd.scalar(
        select(func.coalesce(func.sum(Cout.montant_eur), 0)).where(
            Cout.organisation_id == organisation_id,
            Cout.assistant.is_(True),
            Cout.cree_le >= debut,
        )
    )
    return Decimal(total or 0)


async def _reglage(espace: AsyncSession, organisation_id: uuid.UUID) -> ReglageAssistant:
    """Le réglage de l'organisation, créé à sa première lecture (2 € par mois)."""
    await espace.execute(
        insert(ReglageAssistant)
        .values(organisation_id=organisation_id)
        .on_conflict_do_nothing(index_elements=[ReglageAssistant.organisation_id])
    )
    reglage = await espace.scalar(
        select(ReglageAssistant)
        .where(ReglageAssistant.organisation_id == organisation_id)
        .with_for_update()
    )
    assert reglage is not None  # noqa: S101 (vient d'être créé)
    return reglage


async def lire_plafond(ctx: Contexte) -> Decimal:
    async with espace_assistant(ctx.fabrique, ctx.organisation_id) as espace:
        return (await _reglage(espace, ctx.organisation_id)).plafond_mensuel_eur


async def changer_plafond(ctx: Contexte, plafond: Decimal) -> Decimal:
    """Rend l'ancien plafond."""
    async with espace_assistant(ctx.fabrique, ctx.organisation_id) as espace:
        reglage = await _reglage(espace, ctx.organisation_id)
        avant, reglage.plafond_mensuel_eur = reglage.plafond_mensuel_eur, plafond
        return avant


def plafond_atteint(plafond: Decimal, depense: Decimal) -> TexteLibre:
    suivant = debut_mois_suivant(datetime.now(UTC), FUSEAU)
    retour = jour_fr(datetime(suivant.year, suivant.month, 1, 12, tzinfo=FUSEAU), FUSEAU)
    if plafond == 0:
        return _indisponible(
            "Questions libres désactivées",
            "Le plafond de l'assistant est à 0 € dans Réglages. Les questions fréquentes restent "
            "disponibles.",
        )
    return _indisponible(
        "Plafond de l'assistant atteint",
        f"{quantite_fr(depense, EUR)} dépensés sur {quantite_fr(plafond, EUR)} ce mois-ci. Vous "
        f"pourrez de nouveau écrire vos questions le {retour}, ou plus tôt en relevant ce plafond "
        "dans Réglages.",
    )


async def reserver(
    bd: AsyncSession, ctx: Contexte, retenu: AccesRetenu, echange: EchangeAssistant
) -> TexteLibre | None:
    """Enregistre la question en retenant son coût maximal sur le plafond, ou dit pourquoi non.

    Le réglage est verrouillé : deux onglets ne peuvent pas dépenser le même reste. La dépense
    est relue sous ce verrou, après les réserves : une réponse qui se termine à cet instant
    écrit son coût avant de rendre sa réserve, elle est donc comptée au moins une fois."""
    async with espace_assistant(ctx.fabrique, ctx.organisation_id) as espace:
        plafond = (await _reglage(espace, ctx.organisation_id)).plafond_mensuel_eur
        reserves = await espace.scalar(
            select(func.coalesce(func.sum(EchangeAssistant.reserve_eur), 0)).where(
                EchangeAssistant.etat == "EN_COURS",
                EchangeAssistant.cree_le > datetime.now(UTC) - 2 * DUREE_MAX_REPONSE,
            )
        )
        depense = await depense_du_mois(bd, ctx.organisation_id)
        if depense + Decimal(reserves or 0) + retenu.cout_max > plafond:
            return plafond_atteint(plafond, depense)
        echange.reserve_eur = retenu.cout_max
        espace.add(echange)
    return None


async def texte_libre(
    bd: AsyncSession, ctx: Contexte, projet: Projet, plafond: Decimal, depense: Decimal
) -> TexteLibre:
    """Le texte libre est-il disponible, et sinon pourquoi ?"""
    if projet.archive_le is not None:
        return _indisponible(SANS_ACCES, "Le projet est archivé.")
    retenu = await choisir(bd, ctx, projet)
    if isinstance(retenu, TexteLibre):
        return retenu
    if depense + retenu.cout_max > plafond:
        return plafond_atteint(plafond, depense)
    return TexteLibre(disponible=True)
