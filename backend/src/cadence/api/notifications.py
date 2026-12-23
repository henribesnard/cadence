"""Ce que l'interface dit des notifications : jamais une promesse, toujours un constat.

Lu dans le journal (`escalade.creee`, `notification.*`) et dans la configuration du
déploiement ; aucune table ne le recopie (DP-9 et DP-11 de l'essai du poste, ADR 0020).
"""

import uuid
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import get_args
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.contexte import Contexte
from cadence.api.schemas import (
    CanalNotification,
    CanalProjet,
    EnvoiConstate,
    EscaladeLue,
    NotificationEscaladeLue,
    NotificationsProjet,
)
from cadence.config import Configuration
from cadence.domaine.escalades import REGLES, ModeEnvoi, mode_envoi, prochain_recapitulatif
from cadence.domaine.etats.modele import CategorieEscalade
from cadence.domaine.notifications import (
    COURRIEL,
    EVENEMENTS_ENVOI,
    ISSUE_GITHUB,
    MOBILE,
    WEBHOOK,
    Abonnement,
    EtatCanal,
    ResultatEnvoi,
    canaux_retenus,
    etat_de_l_annonce,
    etat_du_canal,
)
from cadence.persistance.modeles import AbonnementNotif, Evenement, Projet
from cadence.pilotage.types import Reglages

CANAUX_LUS: tuple[CanalNotification, ...] = get_args(CanalNotification)
ABSENT = EtatCanal.NON_CONFIGURE
FUSEAU = ZoneInfo(Reglages().fuseau)


def _configure(configuration: Configuration, canal: str, destinataires: Sequence[str]) -> bool:
    return {
        COURRIEL: configuration.smtp_host is not None and bool(destinataires),
        MOBILE: configuration.notif_mobile_url is not None,
        WEBHOOK: configuration.notif_webhook_url is not None,
        ISSUE_GITHUB: True,  # ouverte dans le dépôt du projet
    }[canal]


def _instant(evenement: Evenement) -> datetime:
    """Heure de l'envoi : celle du pilotage, à défaut celle de l'écriture."""
    lue = evenement.donnees.get("horodatage")
    return datetime.fromisoformat(lue) if isinstance(lue, str) else evenement.cree_le


async def _abonnements(bd: AsyncSession, ctx: Contexte) -> list[Abonnement]:
    lignes = await bd.execute(
        select(AbonnementNotif.categorie, AbonnementNotif.canal, AbonnementNotif.cible).where(
            AbonnementNotif.organisation_id == ctx.organisation_id
        )
    )
    return [Abonnement(categorie, canal, cible) for categorie, canal, cible in lignes]


async def _envois(
    bd: AsyncSession, ctx: Contexte, projets: Iterable[uuid.UUID]
) -> dict[uuid.UUID, list[Evenement]]:
    """Événements d'envoi de chaque projet, du plus ancien au plus récent."""
    par_projet: dict[uuid.UUID, list[Evenement]] = {}
    for evenement in await bd.scalars(
        select(Evenement)
        .where(
            Evenement.organisation_id == ctx.organisation_id,
            Evenement.projet_id.in_(list(projets)),
            Evenement.type.in_(list(EVENEMENTS_ENVOI)),
        )
        .order_by(Evenement.cree_le, Evenement.id)
    ):
        par_projet.setdefault(evenement.projet_id, []).append(evenement)
    return par_projet


def _canaux(
    ctx: Contexte,
    abonnements: Sequence[Abonnement],
    categories: Sequence[str],
    envois: Sequence[Evenement],
) -> dict[str, EtatCanal]:
    derniers = {e.donnees.get("canal", COURRIEL): EVENEMENTS_ENVOI[e.type] for e in envois}
    retenus = canaux_retenus(abonnements, categories, ctx.configuration.email_to)
    return {
        canal: etat_du_canal(
            _configure(ctx.configuration, canal, destinataires), derniers.get(canal)
        )
        for canal, destinataires in retenus.items()
    }


async def decrire_escalades(bd: AsyncSession, ctx: Contexte, escalades: list[EscaladeLue]) -> None:
    """Complète chaque escalade ouverte ou close par ce qui a été fait pour l'annoncer."""
    if not escalades:
        return
    projets = {e.projet_id for e in escalades}
    abonnements, envois = await _abonnements(bd, ctx), await _envois(bd, ctx, projets)
    heures = {
        projet_id: heure
        for projet_id, heure in await bd.execute(
            select(Projet.id, Projet.heure_recapitulatif).where(Projet.id.in_(projets))
        )
    }
    modes = {
        donnees.get("escalade"): donnees.get("envoi")
        for donnees in await bd.scalars(
            select(Evenement.donnees).where(
                Evenement.organisation_id == ctx.organisation_id,
                Evenement.projet_id.in_(projets),
                Evenement.type == "escalade.creee",
            )
        )
    }
    maintenant = datetime.now(UTC)
    for escalade in escalades:
        du_projet = envois.get(escalade.projet_id, [])
        siens = [e for e in du_projet if str(escalade.id) in e.donnees.get("escalades", ())]
        constats = {
            str(e.donnees.get("canal", COURRIEL)): EnvoiConstate(
                canal=e.donnees.get("canal", COURRIEL),
                resultat=EVENEMENTS_ENVOI[e.type],
                le=_instant(e),
                motif=e.donnees.get("motif"),
            )
            for e in siens
        }
        mode = modes.get(str(escalade.id)) or mode_envoi(CategorieEscalade(escalade.categorie))
        immediate = mode == ModeEnvoi.IMMEDIAT
        heure = heures[escalade.projet_id]
        attendue = (
            escalade.cree_le
            if immediate
            else prochain_recapitulatif(escalade.cree_le, heure, FUSEAU)
        )
        canaux = _canaux(ctx, abonnements, [escalade.categorie], du_projet)
        escalade.notification = NotificationEscaladeLue(
            etat=etat_de_l_annonce(
                [ResultatEnvoi(c.resultat) for c in constats.values()],
                canaux.values(),
                attendue,
                maintenant,
                immediate,
            ),
            immediate=immediate,
            prevue_le=None if immediate else attendue,
            canaux=[c for c in CANAUX_LUS if canaux.get(c, ABSENT) is not ABSENT],
            envois=list(constats.values()),
        )


async def notifications_du_projet(
    bd: AsyncSession, ctx: Contexte, projet: Projet
) -> NotificationsProjet:
    """Canaux qui préviendraient le porteur, et catégories qu'aucun ne couvre."""
    abonnements = await _abonnements(bd, ctx)
    envois = (await _envois(bd, ctx, [projet.id])).get(projet.id, [])
    canaux: dict[str, EtatCanal] = {}
    sans_canal: list[str] = []
    for categorie, regle in REGLES.items():
        retenus = _canaux(ctx, abonnements, [categorie.value], envois)
        canaux |= retenus
        if EtatCanal.PRET not in retenus.values():
            sans_canal.append(regle.libelle)
    return NotificationsProjet(
        canaux=[CanalProjet(canal=c, etat=canaux[c]) for c in CANAUX_LUS if c in canaux],
        categories_sans_canal=sans_canal,
        heure_recapitulatif=projet.heure_recapitulatif,
    )
