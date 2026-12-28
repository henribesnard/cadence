"""Ce que le projet attend quand rien ne peut avancer (RP-24, RQ-1).

La base fait foi : le pilotage écrit au journal pourquoi rien ne part (`projet.en_attente`,
`planification.en_attente_acces`, `cloture.en_attente_acces`) et quand cela reprend. L'API relit
la fin du journal et l'état des sessions ; elle ne recalcule aucune règle de budget.
"""

import uuid
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import array
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.contexte import Contexte
from cadence.api.limites import limites_des_escalades, limites_du_projet
from cadence.api.schemas import (
    ActionAttente,
    AttenteProjet,
    AttenteSessionLue,
    SessionEnAttente,
)
from cadence.domaine.attentes import CauseAttente, SituationProjet, attente_de
from cadence.domaine.budgets import Enveloppe, arrete_la_passe
from cadence.domaine.etats.modele import ETATS_FINAUX, CategorieEscalade, Etat
from cadence.domaine.etats.table import ETATS_EN_ATTENTE_DE_PASSE
from cadence.domaine.ordonnancement import (
    SessionPlan,
    cle_numero,
    est_reparation,
    sessions_en_attente_de_jalon,
)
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
LIMITES_CHANGEES = (
    "limite.relevee",
    "humain.limite.relevee",
    "humain.acces.modifie",
    "acces.repris",
)
"""Après l'un d'eux, le pilotage réévalue : s'il refuse encore, il écrit un nouveau refus."""
PLAFONDS_DU_PROJET = ("budget_total_eur", "budget_mensuel_eur", "plafond_passe_eur")
LIMITE_ATTEINTE = "Attend un accès aux modèles : la limite réglée ne laisse pas assez de marge."


async def attente_du_projet(
    bd: AsyncSession, ctx: Contexte, projet: Projet, *, dernier_mot: bool = False
) -> AttenteProjet | None:
    """`None` : le travail avance, ou l'arrêt vient du porteur (pause, arrêt d'urgence).

    `dernier_mot` : le dernier motif écrit par le pilotage, même si une limite a changé depuis
    (suivi d'une hausse qui n'a rien relancé)."""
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
        await _attente_des_sessions(bd, ctx, projet, ouvertes, dernier_mot=dernier_mot)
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


async def _limite_changee_depuis(bd: AsyncSession, projet: Projet, instant: datetime) -> bool:
    change = await _dernier(
        bd,
        projet,
        or_(
            Evenement.type.in_(LIMITES_CHANGEES),
            and_(
                Evenement.type == "humain.reglages.modifies",
                Evenement.donnees.has_any(array(PLAFONDS_DU_PROJET)),
            ),
        ),
    )
    return change is not None and change.cree_le > instant


async def _encore_retenues(
    bd: AsyncSession, ctx: Contexte, projet: Projet, attente: Evenement
) -> list[Mapping[str, Any]]:
    """Sessions d'un `projet.en_attente` que leur limite retient toujours.

    Une limite relevée pendant l'arrêt de l'exécuteur ne retient plus rien, mais il ne l'écrira
    qu'à son retour : « relevez la limite » serait faux d'ici là (réserve A3 du lot 3). La règle
    reste celle du pilotage, appliquée à ses propres enveloppes."""
    sessions: list[Mapping[str, Any]] = list(attente.donnees.get("sessions", []))
    if not sessions or not await _limite_changee_depuis(bd, projet, attente.cree_le):
        return sessions
    _, liste = await limites_du_projet(ctx, projet.id, datetime.now(UTC))
    estimations = attente.donnees.get("estimations", {})

    def bloque(s: Mapping[str, Any]) -> bool:
        limites = s.get("limites")
        if not limites:  # attente ancienne : ses limites ne sont pas connues
            return True
        cout = Decimal(str(estimations.get(str(s["numero"]), 0)))
        return any(e.cle_sans_periode in limites and arrete_la_passe(e, cout) for e in liste)

    return [s for s in sessions if bloque(s)]


async def _attente_des_sessions(
    bd: AsyncSession,
    ctx: Contexte,
    projet: Projet,
    ouvertes: list[Escalade],
    *,
    dernier_mot: bool,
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
    dites: list[Mapping[str, Any]] = budget.get("sessions", [])
    if dernier is not None and dites and not dernier_mot:
        dites = await _encore_retenues(bd, ctx, projet, dernier)
    retenues = {str(s["numero"]): s for s in dites if str(s["numero"]) in restantes}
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


async def attentes_des_sessions(
    bd: AsyncSession, ctx: Contexte, projet: Projet
) -> dict[str, AttenteSessionLue]:
    """Pourquoi chaque session non finie n'avance pas (RP-44) : seule source de la fiche, de la
    Vue d'ensemble et de l'assistant. Vide tant que le plan n'est pas approuvé."""
    org = projet.organisation_id
    sessions = {
        s.numero: s
        for s in await bd.scalars(
            select(Session).where(Session.organisation_id == org, Session.projet_id == projet.id)
        )
    }
    approuve = await bd.scalar(
        select(Plan.id)
        .where(
            Plan.organisation_id == org,
            Plan.projet_id == projet.id,
            Plan.etat.in_(("APPROUVE", "REMPLACE")),
        )
        .limit(1)
    )
    if approuve is None or all(Etat(s.etat) in ETATS_FINAUX for s in sessions.values()):
        return {}
    en_cours = set(
        await bd.scalars(
            select(Passe.session_id).where(
                Passe.organisation_id == org,
                Passe.etat == "EN_COURS",
                Passe.session_id.in_([s.id for s in sessions.values()]),
            )
        )
    )
    # Fichiers ajoutés au périmètre par le porteur (DP-12) : la zone de la session les compte.
    elargis: dict[uuid.UUID | None, list[str]] = {}
    for session_id, donnees in await bd.execute(
        select(Evenement.session_id, Evenement.donnees).where(
            Evenement.organisation_id == org,
            Evenement.projet_id == projet.id,
            Evenement.type == "session.perimetre_elargi",
        )
    ):
        elargis.setdefault(session_id, []).extend(donnees.get("fichiers", []))
    plan, jalons = await _plan_en_base(bd, projet, sessions)
    vues = {
        n: replace(
            p,
            fichiers=(*sessions[n].fichiers_declares, *elargis.get(sessions[n].id, ())),
            passe_en_cours=sessions[n].id in en_cours,
            reparation=est_reparation(n),
        )
        for n, p in plan.items()
    }
    questions = set(
        await bd.scalars(
            select(Escalade.session_id).where(
                Escalade.organisation_id == org,
                Escalade.projet_id == projet.id,
                Escalade.etat == "OUVERTE",
            )
        )
    )
    situation = SituationProjet(
        parallelisme_max=projet.parallelisme_max,
        pause=projet.pause or projet.archive_le is not None,
        arret_urgence=projet.arret_urgence,
    )
    limites = await _retenues_par_une_limite(bd, ctx, projet)
    lues: dict[str, AttenteSessionLue] = {}
    for n in vues:
        attente = attente_de(n, vues, situation)
        if attente is None:
            a_lancer = vues[n].etat in ETATS_EN_ATTENTE_DE_PASSE and not vues[n].passe_en_cours
            if a_lancer and n in limites:
                lues[n] = AttenteSessionLue(cause="LIMITE", raison=limites[n])
            continue
        raison = attente.raison
        if attente.cause is CauseAttente.JALON:
            raison = f"Attend une action de votre part : {', '.join(jalons[n])}."
        elif sessions[n].etat == Etat.BLOQUEE.value and sessions[n].id not in questions:
            raison = raison.replace(
                "Attend votre réponse.", "Bloquée : reprenez-la quand vous le voulez.", 1
            )
        lues[n] = AttenteSessionLue(
            cause=attente.cause.value, raison=raison, sessions=list(attente.sessions)
        )
    return lues


async def _retenues_par_une_limite(
    bd: AsyncSession, ctx: Contexte, projet: Projet
) -> dict[str, str]:
    """Dernier refus du pilotage faute de budget ou de quota, avec sa raison si rien n'avance.

    Le pilotage n'écrit rien quand un refus cesse : il ne vaut plus pour une session dont une
    passe a démarré depuis, ni après un relèvement (recette du lot 3, D4)."""
    dernier = await _dernier(bd, projet, Evenement.type.in_((EN_ATTENTE, ATTENTE_FINIE)))
    retenues: dict[str, str]
    if dernier is not None and dernier.type == EN_ATTENTE:
        depuis = dernier.cree_le
        retenues = {
            str(s["numero"]): str(s.get("raison") or LIMITE_ATTEINTE)
            for s in await _encore_retenues(bd, ctx, projet, dernier)
        }
    else:
        refus = await _dernier(bd, projet, Evenement.type == "budget.lancements_refuses")
        if refus is None or (dernier is not None and dernier.cree_le > refus.cree_le):
            return {}
        if await _limite_changee_depuis(bd, projet, refus.cree_le):
            return {}
        depuis = refus.cree_le
        retenues = {str(n): LIMITE_ATTEINTE for n in refus.donnees.get("sessions", [])}
    reparties = set(
        await bd.scalars(
            select(Session.numero)
            .join(Passe, Passe.session_id == Session.id)
            .where(
                Session.organisation_id == projet.organisation_id,
                Session.projet_id == projet.id,
                Passe.debut > depuis,
            )
        )
    )
    return {n: raison for n, raison in retenues.items() if n not in reparties}


async def _retenues_par_un_jalon(
    bd: AsyncSession, projet: Projet, sessions: Mapping[str, Session]
) -> dict[str, list[str]]:
    """Sessions que seul un jalon humain retient, avec ce jalon (même règle qu'au pilotage)."""
    plan, ouverts = await _plan_en_base(bd, projet, sessions)
    return {n: ouverts[n] for n in sessions_en_attente_de_jalon(plan)}


async def _plan_en_base(
    bd: AsyncSession, projet: Projet, sessions: Mapping[str, Session]
) -> tuple[dict[str, SessionPlan], dict[str, list[str]]]:
    """Le plan tel que l'ordonnancement le voit, et les jalons encore à lever par session."""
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
    return {
        n: SessionPlan(
            numero=n,
            etat=Etat(s.etat),
            dependances=frozenset(dependances[n]),
            jalons_leves=n not in ouverts,
        )
        for n, s in sessions.items()
    }, ouverts
