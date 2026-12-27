"""Ce que le projet attend quand rien ne peut avancer (RP-24, RQ-1).

La base fait foi : le pilotage écrit au journal pourquoi rien ne part (`projet.en_attente`,
`planification.en_attente_acces`, `cloture.en_attente_acces`) et quand cela reprend. L'API relit
la fin du journal et l'état des sessions ; elle ne recalcule aucune règle de budget.
"""

import uuid
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.contexte import Contexte
from cadence.api.limites import limites_des_escalades
from cadence.api.schemas import ActionAttente, AttenteProjet, SessionEnAttente
from cadence.domaine.budgets import Enveloppe
from cadence.domaine.etats.modele import ETATS_FINAUX, CategorieEscalade, Etat
from cadence.domaine.ordonnancement import SessionPlan, cle_numero, sessions_en_attente_de_jalon
from cadence.persistance.modeles import (
    Dependance,
    Escalade,
    Evenement,
    Jalon,
    Passe,
    Plan,
    Projet,
    Session,
    SessionJalon,
)
from cadence.pilotage.commandes import arrete

EN_ATTENTE = "projet.en_attente"
ATTENTE_FINIE = "projet.attente_finie"


async def attente_du_projet(
    bd: AsyncSession, ctx: Contexte, projet: Projet
) -> AttenteProjet | None:
    """`None` : le travail avance, ou l'arrêt vient du porteur (pause, arrêt d'urgence)."""
    if arrete(projet):
        return None
    # Une seule passe en cours, et le projet avance.
    en_cours = await bd.scalar(
        select(Passe.id)
        .outerjoin(Session, Session.id == Passe.session_id)
        .outerjoin(Plan, Plan.id == Passe.plan_id)
        .where(
            Passe.organisation_id == ctx.organisation_id,
            Passe.etat == "EN_COURS",
            (Session.projet_id == projet.id) | (Plan.projet_id == projet.id),
        )
        .limit(1)
    )
    if en_cours is not None:
        return None
    ouvertes = list(
        await bd.scalars(
            select(Escalade)
            .where(
                Escalade.organisation_id == ctx.organisation_id,
                Escalade.projet_id == projet.id,
                Escalade.etat == "OUVERTE",
            )
            .order_by(Escalade.cree_le, Escalade.id)
        )
    )
    # Une planification peut accompagner l'exécution (plan différentiel) : les sessions d'abord.
    return (
        await _attente_des_sessions(bd, ctx, projet, ouvertes)
        or await _attente_hors_session(bd, ctx, projet, ouvertes, "planification", "PLANIFICATION")
        or await _attente_hors_session(bd, ctx, projet, ouvertes, "cloture", "VERIFICATION_FINALE")
    )


async def sessions_arretees_par(
    bd: AsyncSession, ctx: Contexte, projet: Projet, cle: str
) -> list[str]:
    """Sessions que cette limite (`Enveloppe.cle_sans_periode`) arrête, d'après le pilotage :
    il écrit au journal, avec chaque attente, les limites qui retiennent la prochaine passe.
    Aucune si le projet est en pause ou si le travail avance."""
    attente = await attente_du_projet(bd, ctx, projet)
    dernier = await _dernier(bd, projet, Evenement.type.in_((EN_ATTENTE, ATTENTE_FINIE)))
    if attente is None or dernier is None or dernier.type != EN_ATTENTE:
        return []
    visees = {
        str(s["numero"]) for s in dernier.donnees.get("sessions", []) if cle in s.get("limites", [])
    }
    return [s.numero for s in attente.sessions if s.numero in visees]


async def estimations_des_attentes(bd: AsyncSession, projet: Projet) -> dict[str, Decimal]:
    """Coût estimé de la prochaine passe des sessions en attente, tel que le pilotage l'a écrit
    avec cette attente ; vide s'il ne l'a pas écrit."""
    dernier = await _dernier(bd, projet, Evenement.type.in_((EN_ATTENTE, ATTENTE_FINIE)))
    donnees = dernier.donnees if dernier is not None and dernier.type == EN_ATTENTE else {}
    return {str(n): Decimal(str(m)) for n, m in donnees.get("estimations", {}).items()}


async def _dernier(bd: AsyncSession, projet: Projet, critere: Any) -> Evenement | None:
    dernier: Evenement | None = await bd.scalar(
        select(Evenement)
        .where(
            Evenement.organisation_id == projet.organisation_id,
            Evenement.projet_id == projet.id,
            critere,
        )
        .order_by(Evenement.cree_le.desc(), Evenement.id.desc())
        .limit(1)
    )
    return dernier


def _instant(valeur: Any) -> datetime | None:
    return datetime.fromisoformat(str(valeur)) if valeur else None


async def _attente_hors_session(
    bd: AsyncSession,
    ctx: Contexte,
    projet: Projet,
    ouvertes: list[Escalade],
    famille: str,
    etape: Any,
) -> AttenteProjet | None:
    """Planification ou vérification finale qui attend un accès : la fin de son journal le dit."""
    dernier = await _dernier(bd, projet, Evenement.type.like(f"{famille}.%"))
    if dernier is None or dernier.type != f"{famille}.en_attente_acces":
        return None
    raison = str(dernier.donnees.get("message") or "Un accès est attendu.")
    # Rien ne se libère seul : la planification a posé sa question, qui attend une réponse.
    question = next(
        (
            e
            for e in ouvertes
            if e.categorie == CategorieEscalade.BUDGET.value
            and etape == "PLANIFICATION"
            and str(e.contexte or "").strip() == raison
        ),
        None,
    )
    escalade_id: uuid.UUID | None
    if question is not None:
        action, escalade_id = ActionAttente.REPONDRE, question.id
    else:
        action = ActionAttente.RELEVER_LIMITE
        acces = dernier.donnees.get("acces")
        escalade_id = await _escalade_a_relever(bd, ctx, ouvertes, {acces})
    return AttenteProjet(
        etape=etape,
        depuis=dernier.cree_le,
        raison=raison,
        reprise=_instant(dernier.donnees.get("reprise")),
        action=action,
        escalade_id=escalade_id,
    )


async def _escalade_a_relever(
    bd: AsyncSession, ctx: Contexte, ouvertes: list[Escalade], acces: set[str | None]
) -> uuid.UUID | None:
    """L'escalade d'où relever la limite qui arrête l'un de ces accès ; sinon, Réglages."""

    def concerne(enveloppe: Enveloppe) -> bool:
        return enveloppe.atteinte and (enveloppe.acces is None or enveloppe.acces in acces)

    limites = await limites_des_escalades(bd, ctx, ouvertes)
    return next(
        (
            e.id
            for e in ouvertes
            if e.id in limites
            and limites[e.id].limite.empechement is None
            and concerne(limites[e.id].enveloppe)
        ),
        None,
    )


async def _attente_des_sessions(
    bd: AsyncSession, ctx: Contexte, projet: Projet, ouvertes: list[Escalade]
) -> AttenteProjet | None:
    org = ctx.organisation_id
    approuve = await bd.scalar(
        select(Plan.id).where(
            Plan.organisation_id == org, Plan.projet_id == projet.id, Plan.etat == "APPROUVE"
        )
    )
    sessions = {
        s.numero: s
        for s in await bd.scalars(
            select(Session).where(Session.organisation_id == org, Session.projet_id == projet.id)
        )
    }
    restantes = {n: s for n, s in sessions.items() if Etat(s.etat) not in ETATS_FINAUX}
    if approuve is None or not restantes:
        return None
    dernier = await _dernier(bd, projet, Evenement.type.in_((EN_ATTENTE, ATTENTE_FINIE)))
    budget: Mapping[str, Any] = (
        dernier.donnees if dernier is not None and dernier.type == EN_ATTENTE else {}
    )
    retenues = {
        str(s["numero"]): s for s in budget.get("sessions", []) if str(s["numero"]) in restantes
    }
    if not retenues and any(
        Etat(s.etat) not in (Etat.BLOQUEE, Etat.PLANIFIEE) for s in restantes.values()
    ):
        return None  # une session est sur le point d'avancer
    lignes = [
        SessionEnAttente(
            numero=n,
            nom=restantes[n].nom,
            type_passe=retenues[n].get("type_passe"),
            raison=str(retenues[n].get("raison") or "Budget ou quota insuffisant."),
        )
        for n in sorted(retenues, key=cle_numero)
    ]
    questions = {e.session_id: e for e in reversed(ouvertes) if e.session_id is not None}
    bloquees = [s for s in restantes.values() if s.etat == Etat.BLOQUEE.value]
    for s in sorted(bloquees, key=lambda s: cle_numero(s.numero)):
        posee = questions.get(s.id)
        lignes.append(
            SessionEnAttente(
                numero=s.numero,
                nom=s.nom,
                type_passe=None,
                raison=f"Votre réponse est attendue : {posee.question}"
                if posee is not None
                else "Elle est restée bloquée après votre réponse : reprenez-la depuis sa fiche.",
            )
        )
    jalons = await _retenues_par_un_jalon(bd, projet, sessions)
    lignes += [
        SessionEnAttente(
            numero=n,
            nom=sessions[n].nom,
            type_passe=None,
            raison=f"Une action de votre part est attendue : {', '.join(libelles)}.",
        )
        for n, libelles in jalons.items()
    ]
    if not lignes:
        return None
    if retenues:
        action = ActionAttente.RELEVER_LIMITE
        acces: set[str | None] = set(budget.get("acces", []))
        escalade_id = await _escalade_a_relever(bd, ctx, ouvertes, acces)
    else:
        premiere = next((questions[s.id] for s in bloquees if s.id in questions), None)
        escalade_id = premiere.id if premiere is not None else None
        action = (
            ActionAttente.REPONDRE
            if premiere is not None
            else ActionAttente.LEVER_JALON
            if jalons
            else ActionAttente.REPRENDRE_SESSION
        )
    return AttenteProjet(
        etape="SESSIONS",
        depuis=_instant(budget.get("depuis")),
        raison=lignes[0].raison,
        sessions=lignes,
        reprise=_instant(budget.get("reprise")) if retenues else None,
        action=action,
        escalade_id=escalade_id,
    )


async def _retenues_par_un_jalon(
    bd: AsyncSession, projet: Projet, sessions: Mapping[str, Session]
) -> dict[str, list[str]]:
    """Sessions que seul un jalon humain retient, avec ce jalon (même règle qu'au pilotage)."""
    numeros = {s.id: n for n, s in sessions.items()}
    dependances: dict[str, set[str]] = {n: set() for n in sessions}
    for session_id, depend_de in await bd.execute(
        select(Dependance.session_id, Dependance.depend_de_session_id).where(
            Dependance.organisation_id == projet.organisation_id,
            Dependance.session_id.in_(numeros),
        )
    ):
        dependances[numeros[session_id]].add(numeros[depend_de])
    ouverts: dict[str, list[str]] = {}
    for session_id, code, libelle in await bd.execute(
        select(SessionJalon.session_id, Jalon.code, Jalon.libelle)
        .join(Jalon, Jalon.id == SessionJalon.jalon_id)
        .where(Jalon.organisation_id == projet.organisation_id, Jalon.projet_id == projet.id)
        .where(Jalon.etat != "LEVE")
        .order_by(Jalon.code)
    ):
        ouverts.setdefault(numeros[session_id], []).append(f"{code}, {libelle}")
    retenues = sessions_en_attente_de_jalon(
        {
            n: SessionPlan(
                numero=n,
                etat=Etat(s.etat),
                dependances=frozenset(dependances[n]),
                jalons_leves=n not in ouverts,
            )
            for n, s in sessions.items()
        }
    )
    return {n: ouverts[n] for n in retenues}
