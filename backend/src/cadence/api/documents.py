"""Documents d'une session dans le dépôt : chemins réels et référence qui les contient (RP-15).

Le planificateur nomme ses fichiers comme il veut (`sessions/01-socle.md`) : le chemin ne se
déduit ni du titre ni de la branche. Il vient du plan contrôlé ; pour un plan contrôlé avant que
Cadence ne garde les chemins, du prompt remis à l'agent. Un chemin inconnu n'est pas affiché.
"""

import re
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.schemas import DocumentSession
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.domaine.ordonnancement import est_reparation
from cadence.persistance.modeles import Evenement, Passe, Plan, Session
from cadence.pilotage.regles import fichier_de_session

PRINCIPALE = "main"
_FICHIER_CITE = re.compile(r"sessions/[^\s`'\"()]+?\.md\b")


async def _chemin_du_plan(bd: AsyncSession, session: Session) -> tuple[str, str] | None:
    """(chemin, commit du plan) d'après le dernier plan approuvé qui contient la session."""
    plans = await bd.scalars(
        select(Plan)
        .where(
            Plan.organisation_id == session.organisation_id,
            Plan.projet_id == session.projet_id,
            Plan.sha_fusion.is_not(None),
        )
        .order_by(Plan.version.desc())
    )
    for plan in plans:
        for lue in (plan.resume or {}).get("sessions", []):
            if lue.get("numero") == session.numero and lue.get("chemin"):
                return str(lue["chemin"]), str(plan.sha_fusion)
    return None


async def documents_de_session(
    bd: AsyncSession, session: Session, passes: Sequence[Passe]
) -> tuple[list[DocumentSession], str | None]:
    """Documents à ouvrir, et commit de fusion de la session s'il existe."""
    evenements = list(
        await bd.scalars(
            select(Evenement)
            .where(
                Evenement.organisation_id == session.organisation_id,
                Evenement.session_id == session.id,
                Evenement.type.in_(("session.fusionnee", "session.transition")),
            )
            .order_by(Evenement.xact.desc(), Evenement.rang.desc())
        )
    )
    fusion = next(
        (
            str(e.donnees["commit"])
            for e in evenements
            if e.type == "session.fusionnee" and e.donnees.get("commit")
        ),
        None,
    )
    documents: list[DocumentSession] = []

    reparation = est_reparation(session.numero)
    du_plan = None if reparation else await _chemin_du_plan(bd, session)
    chemin = du_plan[0] if du_plan is not None else None
    if chemin is None and not reparation:
        for passe in reversed(passes):
            chemin = fichier_de_session(_FICHIER_CITE.findall(passe.prompt or ""), session.numero)
            if chemin is not None:
                break
    if chemin is not None:
        # Fusionnée : ce commit la contient pour toujours. Abandonnée : un plan suivant a pu
        # retirer ses fichiers de `main`. Sinon `main`, où le porteur peut l'avoir précisée.
        ref = fusion or PRINCIPALE
        if session.etat == Etat.ABANDONNEE.value and du_plan is not None:
            ref = du_plan[1]
        documents += [
            DocumentSession(type="SESSION", chemin=chemin, ref=ref),
            DocumentSession(
                type="RECETTE", chemin=f"{chemin.removesuffix('.md')}.recette.md", ref=ref
            ),
        ]

    ref_rapports = fusion or session.branche
    if ref_rapports is not None:
        documents += [
            DocumentSession(
                type="RAPPORT_RECETTE" if r.endswith(".recette.md") else "RAPPORT",
                chemin=r,
                ref=ref_rapports,
            )
            for r in _rapports(session, passes, evenements, chemin)
        ]
    return documents, fusion


def _rapports(
    session: Session, passes: Sequence[Passe], evenements: Sequence[Evenement], chemin: str | None
) -> list[str]:
    """Rapports constatés sur la branche à la fin de la dernière passe. Pour une passe finie avant
    que Cadence ne les note : ceux que son prompt demandait et sans lesquels elle est rejetée."""
    for evenement in evenements:
        if (rapports := evenement.donnees.get("rapports")) is not None:
            return sorted(str(r) for r in rapports)
    base = chemin or f"sessions/{(session.branche or '').removeprefix('session/')}.md"
    nom = base.removeprefix("sessions/").removesuffix(".md")
    finies = {p.type for p in passes if p.etat == "TERMINEE"}
    demandes = []
    if finies - {TypePasse.RECETTE.value}:
        demandes.append(f"rapports/{nom}.md")
    if TypePasse.RECETTE.value in finies:
        demandes.append(f"rapports/{nom}.recette.md")
    return demandes


__all__ = ["documents_de_session"]
