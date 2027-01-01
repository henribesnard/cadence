"""Relever une limite depuis son escalade Budget, côté API (RP-23, ADR 0026).

L'API montre la limite telle que le pilotage l'applique, contrôle la saisie, puis dit ce qui
retient encore l'accès. La limite elle-même est écrite avec la décision (`pilotage.limites`).
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.contexte import Connecte, Contexte
from cadence.api.metriques import FUSEAU_BUDGET
from cadence.api.routes.systeme import grille_tarifaire
from cadence.api.schemas import LimiteLue, ReponseEscaladeEntree
from cadence.domaine.budgets import (
    BudgetInvalide,
    Enveloppe,
    PlafondsProjet,
    enveloppe_bloquante,
    enveloppes,
    montant_fr,
)
from cadence.domaine.escalades import EtatEscalade
from cadence.domaine.etats.modele import CategorieEscalade
from cadence.domaine.limites import (
    MESSAGE_LIMITE_RETIREE,
    MESSAGE_MONTANT_AILLEURS,
    MESSAGE_SANS_MONTANT,
    Relevement,
    RelevementRefuse,
    controler_montant,
    lettre_relever,
)
from cadence.notifications.masquage import masquer
from cadence.persistance.cles import ACTIF
from cadence.persistance.modeles import Acces, Escalade, Projet
from cadence.pilotage.activites_budget import (
    ActivitesBudget,
    DonneesBudget,
    seuils_des_escalades,
)
from cadence.pilotage.limites import LimiteEnBase, limite_de_l_escalade, relever

SUITE_REPREND = "La limite est relevée : le travail en attente reprend seul."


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


def _options(escalade: Escalade) -> list[str]:
    return [str(o) for o in escalade.options]


def _a_relever(escalade: Escalade) -> str | None:
    if escalade.categorie != CategorieEscalade.BUDGET.value or escalade.session_id is not None:
        return None
    return lettre_relever(_options(escalade))


async def _enveloppes(
    ctx: Contexte, projet_id: uuid.UUID
) -> tuple[PlafondsProjet, Sequence[Enveloppe]]:
    donnees, liste = await limites_du_projet(ctx, projet_id, datetime.now(UTC))
    return donnees.plafonds, liste


async def limites_des_escalades(
    bd: AsyncSession, ctx: Contexte, escalades: Iterable[Escalade]
) -> dict[uuid.UUID, LimiteEnBase]:
    """La limite que chaque escalade encore ouverte propose de relever."""
    par_projet: dict[uuid.UUID, list[Escalade]] = defaultdict(list)
    for e in escalades:
        if e.etat == EtatEscalade.OUVERTE.value and _a_relever(e) is not None:
            par_projet[e.projet_id].append(e)
    trouvees: dict[uuid.UUID, LimiteEnBase] = {}
    for projet_id, siennes in par_projet.items():
        seuils = await seuils_des_escalades(bd, ctx.organisation_id, projet_id, siennes)
        plafonds, liste = await _enveloppes(ctx, projet_id)
        acces = await bd.execute(
            select(Acces.nom, Acces.id).where(
                Acces.organisation_id == ctx.organisation_id, Acces.projet_id == projet_id, ACTIF
            )
        )
        identifiants = {masquer(a.nom, ctx.valeurs_secretes): a.id for a in acces}
        for e in siennes:
            if e.id in seuils and (
                limite := limite_de_l_escalade(
                    _options(e), seuils[e.id], liste, plafonds, identifiants
                )
            ):
                trouvees[e.id] = limite
    return trouvees


def limite_lue(limite: LimiteEnBase) -> LimiteLue:
    return LimiteLue.model_validate(limite.limite, from_attributes=True)


def _refus(message: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, message)


async def controler_relevement(
    ctx: Contexte,
    projet_id: uuid.UUID,
    trouvee: LimiteEnBase,
    montant: Decimal,
    vue: Decimal | None,
) -> Relevement:
    """Contrôle la nouvelle valeur, puis l'essaie à blanc ; refuse (409) en disant pourquoi.
    Partagé par la réponse à une escalade et par l'assistant (session 33)."""
    try:
        controler_montant(trouvee.limite, montant, vue)
        relevement = trouvee.relevement(montant)
        async with ctx.fabrique() as essai:  # à blanc : jamais validé
            await relever(essai, ctx.organisation_id, projet_id, relevement, datetime.now(UTC))
    except (RelevementRefuse, BudgetInvalide) as refus:
        raise _refus(str(refus)) from None
    return relevement


async def relevement_demande(
    bd: AsyncSession,
    ctx: Contexte,
    connecte: Connecte,
    escalade: Escalade,
    corps: ReponseEscaladeEntree,
) -> Relevement | None:
    """La nouvelle limite que porte cette réponse ; refuse ce qui n'aurait pas l'effet annoncé."""
    lettre = _a_relever(escalade)
    if corps.choix is None or corps.choix.strip().upper() != lettre:
        if corps.nouvelle_limite is not None:
            raise _refus(MESSAGE_MONTANT_AILLEURS)
        return None
    if escalade.etat != EtatEscalade.OUVERTE.value:
        return None  # l'escalade refusera elle-même, en disant pourquoi
    if not connecte.est_admin:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Seul un administrateur peut relever une limite : choisissez une autre option.",
        )
    if corps.nouvelle_limite is None:
        raise _refus(MESSAGE_SANS_MONTANT)
    trouvee = (await limites_des_escalades(bd, ctx, [escalade])).get(escalade.id)
    if trouvee is None:
        raise _refus(MESSAGE_LIMITE_RETIREE)
    return await controler_relevement(
        ctx, escalade.projet_id, trouvee, corps.nouvelle_limite, corps.limite_vue
    )


async def suite_du_relevement(
    bd: AsyncSession, ctx: Contexte, projet_id: uuid.UUID, relevement: Relevement
) -> str | None:
    """Ce qui retient encore les lancements une fois la limite relevée, relu en base."""
    _, liste = await _enveloppes(ctx, projet_id)
    visee = next(
        (
            e
            for e in liste
            if (e.perimetre, e.acces, e.unite, e.fenetre, e.nb, e.cible)
            == (
                relevement.perimetre,
                relevement.acces,
                relevement.unite,
                relevement.fenetre,
                relevement.nb,
                relevement.modele,
            )
        ),
        None,
    )
    if visee is None or (visee.arret if relevement.seuil else visee.limite) < relevement.apres:
        return (
            "La limite n'a pas été relevée : vos réglages ont changé au même moment. Vérifiez-la "
            "dans Réglages."
        )
    autre = enveloppe_bloquante(liste, relevement.acces, Decimal(0), relevement.modele)
    if autre is not None:
        qui = f"l'accès « {relevement.acces} »" if autre.acces is not None else "le projet"
        return (
            f"La limite est relevée, mais {qui} reste arrêté par une autre : {autre.libelle}, "
            f"{montant_fr(autre.consomme, autre.unite)} sur "
            f"{montant_fr(autre.plafond, autre.unite)}."
        )
    projet = await bd.scalar(
        select(Projet).where(Projet.organisation_id == ctx.organisation_id, Projet.id == projet_id)
    )
    if projet is not None and (projet.pause or projet.arret_urgence):
        return "La limite est relevée. Le projet reste en pause : reprenez-le quand vous voulez."
    return SUITE_REPREND
