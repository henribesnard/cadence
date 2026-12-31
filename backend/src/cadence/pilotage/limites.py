"""La limite d'une escalade Budget : la lire et la relever en base (RP-23, ADR 0026).

L'API montre la limite et contrôle la saisie ; c'est l'activité `consigner_decision` qui
l'applique, dans la même transaction que la décision (RG-11). Les deux passent par `relever`, avec
les mêmes contrôles que l'écran Réglages.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.domaine.budgets import (
    BudgetInvalide,
    Enveloppe,
    ModeQuota,
    Perimetre,
    PlafondsProjet,
    verifier_acces_saisi,
    verifier_saisie,
)
from cadence.domaine.limites import (
    MESSAGE_LIMITE_RETIREE,
    LimiteARelever,
    Relevement,
    lettre_relever,
    limite_a_relever,
)
from cadence.persistance.cles import ACTIF
from cadence.persistance.modeles import Acces, Projet
from cadence.pilotage.activites_budget import (
    acces_du_domaine,
    quota_du_json,
)


class LimiteIntrouvable(BudgetInvalide):
    """Retirée dans Réglages depuis que le porteur a vu l'escalade."""

    def __init__(self) -> None:
        super().__init__(MESSAGE_LIMITE_RETIREE)


@dataclass(frozen=True)
class LimiteEnBase:
    """La limite d'une escalade, et l'enveloppe qu'elle borne."""

    limite: LimiteARelever
    enveloppe: Enveloppe
    acces_id: uuid.UUID | None

    def relevement(self, montant: Decimal) -> Relevement:
        e = self.enveloppe
        return Relevement(
            perimetre=e.perimetre,
            avant=self.limite.actuelle,
            apres=montant,
            unite=e.unite,
            acces_id=str(self.acces_id) if self.acces_id is not None else None,
            acces=e.acces,
            seuil=self.limite.seuil,
            fenetre=e.fenetre,
            nb=e.nb,
            modele=e.cible,
        )


def limite_de_l_escalade(
    options: Sequence[str],
    seuil: Mapping[str, Any],
    liste: Sequence[Enveloppe],
    plafonds: PlafondsProjet,
    acces_ids: Mapping[str, uuid.UUID],
) -> LimiteEnBase | None:
    """`None` : l'escalade ne propose rien à relever, ou la limite a été retirée."""
    lettre = lettre_relever(options)
    if lettre is None:
        return None
    cle = str(seuil.get("cle")).rpartition("@")[0].removesuffix(str(seuil.get("periode")))
    for e in liste:
        # Sans la période : une question ouverte le mois dernier porte sur la même limite.
        if e.cle_sans_periode == cle and e.perimetre is not Perimetre.QUOTA_EPUISE:
            besoin = Decimal(str(seuil.get("estime") or 0))
            return LimiteEnBase(
                limite_a_relever(lettre, e, plafonds, besoin),
                e,
                acces_ids.get(e.acces) if e.acces is not None else None,
            )
    return None


async def relever(
    bd: AsyncSession,
    organisation_id: uuid.UUID,
    projet_id: uuid.UUID,
    relevement: Relevement,
    maintenant: datetime,
) -> Decimal | None:
    """Écrit la nouvelle limite et rend l'ancienne ; `None` si elle était déjà aussi haute.

    Jamais à la baisse : rejouée, ou devancée par un changement plus large dans Réglages, l'activité
    ne défait rien. Lève `BudgetInvalide` si la limite n'existe plus ou si l'ensemble des plafonds
    deviendrait incohérent (mêmes contrôles que Réglages)."""
    # `FOR NO KEY UPDATE` : bloque les autres changements de limite, pas une écriture au journal,
    # qui verrouille la clé du projet en tenant déjà l'accès (interblocage, RL-24).
    projet = await bd.scalar(
        select(Projet)
        .where(Projet.id == projet_id, Projet.organisation_id == organisation_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)  # déjà lu avant le verrou : le relire
    )
    acces = list(
        await bd.scalars(
            select(Acces)
            .where(Acces.projet_id == projet_id, Acces.organisation_id == organisation_id, ACTIF)
            # Le verrou prend aussi les clés, communes à plusieurs projets : toujours dans le même
            # ordre, d'où qu'il vienne.
            .order_by(Acces.cle_id)
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        )
    )
    vise = next((a for a in acces if str(a.id) == relevement.acces_id), None)
    avant = _poser(projet, vise, relevement)
    if avant is None:
        return None
    assert projet is not None  # noqa: S101 (`_poser` l'a exigé)
    if vise is not None:
        verifier_acces_saisi(acces_du_domaine(vise), maintenant)
    verifier_saisie(
        PlafondsProjet(
            total_eur=projet.budget_total_eur,
            mensuel_eur=projet.budget_mensuel_eur,
            passe_eur=projet.plafond_passe_eur,
            seuils=tuple(Decimal(s) for s in projet.seuils_alerte),
            acces=tuple(acces_du_domaine(a) for a in acces),
        )
    )
    return avant


def _poser(projet: Projet | None, acces: Acces | None, r: Relevement) -> Decimal | None:
    colonne: tuple[Any, str] | None = {
        Perimetre.PROJET_TOTAL: (projet, "budget_total_eur"),
        Perimetre.PROJET_MENSUEL: (projet, "budget_mensuel_eur"),
        Perimetre.ACCES_MENSUEL: (acces, "plafond_mensuel_eur"),
    }.get(r.perimetre)
    if projet is None:
        raise LimiteIntrouvable
    if colonne is not None:
        ligne, champ = colonne
        actuelle: Decimal | None = getattr(ligne, champ, None)
        if actuelle is None:
            raise LimiteIntrouvable
        if actuelle >= r.apres:
            return None
        setattr(ligne, champ, r.apres)
        return actuelle
    quotas = list(acces.quotas) if acces is not None else []
    for rang, brut in enumerate(quotas):
        quota = quota_du_json(brut)
        if (quota.fenetre, quota.nb, quota.modele) != (r.fenetre, r.nb, r.modele) or (
            quota.mode is not ModeQuota.FORFAIT if r.seuil else quota.unite != r.unite
        ):
            continue
        actuelle = quota.arret if r.seuil else quota.limite
        if actuelle is None:
            continue
        if actuelle >= r.apres:
            return None
        quotas[rang] = {**brut, "arret" if r.seuil else "limite": f"{r.apres:f}"}
        assert acces is not None  # noqa: S101 (ses quotas viennent d'être lus)
        acces.quotas = quotas
        return actuelle
    raise LimiteIntrouvable


__all__ = [
    "LimiteEnBase",
    "LimiteIntrouvable",
    "limite_de_l_escalade",
    "relever",
]
