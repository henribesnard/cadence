"""Actions de la liste fermée : préparer, confirmer, vérifier (session 33, ADR 0027).

Préparer ne change rien : le code résout l'objet visé dans le projet et l'organisation du porteur,
contrôle la valeur et écrit la carte (avant, après, effet). Confirmer rejoue la préparation, refuse
si la valeur a changé depuis, puis appelle **les commandes existantes de l'API** avec la session et
les droits du porteur. Aucune n'est réécrite ici.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import assert_never

from fastapi import HTTPException, status
from pydantic import TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.assistant.reponses import (
    FUSEAU,
    escalades_ouvertes,
    rythme,
)
from cadence.api.attente import attente_du_projet
from cadence.api.contexte import Connecte, Contexte
from cadence.api.limites import (
    SUITE_REPREND,
    controler_relevement,
    limites_des_escalades,
    limites_du_projet,
    suite_du_relevement,
)
from cadence.api.routes import administration, escalades, projets
from cadence.api.schemas import (
    ActionAttente,
    ActionDemandee,
    AgentModification,
    CarteAction,
    ChangerHeureRecapitulatif,
    ExclureModele,
    MettreEnPause,
    Reglages,
    ReintegrerModele,
    ReleverLimite,
    ReponseEscaladeEntree,
    Reprendre,
    SuiviAction,
    ValeurCarte,
)
from cadence.domaine.assistant import heure_fr, jour_fr, quantite_fr
from cadence.domaine.budgets import (
    CENT,
    EUR,
    BudgetInvalide,
    Enveloppe,
    Perimetre,
    PlafondsProjet,
    TypeAcces,
    enveloppe_bloquante,
)
from cadence.domaine.limites import Relevement, limite_a_relever
from cadence.notifications.masquage import masquer
from cadence.persistance.modeles import Acces, Agent, Passe, Projet, Session
from cadence.persistance.repositories import AgentRepository, JournalRepository
from cadence.pilotage.commandes import arrete
from cadence.pilotage.limites import LimiteEnBase, relever

SCHEMA: TypeAdapter[ActionDemandee] = TypeAdapter(ActionDemandee)
CENTIME = Decimal("0.01")


class ActionRefusee(Exception):
    """Rien n'est préparé ou rien n'est fait ; le message, en français, dit pourquoi."""


@dataclass(frozen=True)
class ActionPreparee:
    demande: ActionDemandee
    """Résolue par le code : montant calculé, objet trouvé dans le projet."""
    carte: CarteAction


def _exiger_admin(connecte: Connecte) -> None:
    if not connecte.est_admin:
        raise ActionRefusee("Seul un administrateur peut changer un réglage du projet.")


async def preparer(
    bd: AsyncSession, ctx: Contexte, connecte: Connecte, projet: Projet, demande: ActionDemandee
) -> ActionPreparee:
    """Contrôle la demande et décrit son effet ; ne change rien."""
    _exiger_admin(connecte)
    if projet.archive_le is not None:
        raise ActionRefusee("Le projet est archivé : restaurez-le avant de le modifier.")
    match demande:
        case ReleverLimite():
            return (await _relevement(bd, ctx, projet, demande)).preparee
        case MettreEnPause():
            return _pause(projet, demande)
        case Reprendre():
            return _reprise(projet, demande)
        case ExclureModele() | ReintegrerModele():
            return await _modele(bd, ctx, demande)
        case ChangerHeureRecapitulatif():
            return _heure(projet, demande)
        case _:
            assert_never(demande)


# --- Relever une limite ou un seuil d'arrêt ---------------------------------------------


@dataclass(frozen=True)
class _Relevement:
    preparee: ActionPreparee
    relevement: Relevement
    escalade_id: uuid.UUID | None
    option: str | None


async def _limite_visee(
    bd: AsyncSession, ctx: Contexte, projet: Projet, cle: str
) -> tuple[LimiteEnBase, PlafondsProjet, Sequence[Enveloppe], uuid.UUID | None]:
    """La limite dans **ce** projet, et la question ouverte qui propose déjà de la relever."""
    donnees, liste = await limites_du_projet(ctx, projet.id, datetime.now(UTC))
    visee = next(
        (
            e
            for e in liste
            if e.cle_sans_periode == cle and e.perimetre is not Perimetre.QUOTA_EPUISE
        ),
        None,
    )
    if visee is None:
        raise ActionRefusee("Cette limite n'existe pas dans ce projet. Voyez l'écran Réglages.")
    ouvertes = await escalades_ouvertes(bd, projet)
    for escalade_id, limite in (await limites_des_escalades(bd, ctx, ouvertes)).items():
        if limite.enveloppe.cle_sans_periode == cle:
            return limite, donnees.plafonds, liste, escalade_id
    acces_id = None
    if visee.acces is not None:
        acces = await bd.execute(
            select(Acces.id, Acces.nom).where(
                Acces.organisation_id == ctx.organisation_id, Acces.projet_id == projet.id
            )
        )
        acces_id = next(i for i, nom in acces if masquer(nom, ctx.valeurs_secretes) == visee.acces)
    limite = LimiteEnBase(limite_a_relever("", visee, donnees.plafonds), visee, acces_id)
    return limite, donnees.plafonds, liste, None


async def _relevement(
    bd: AsyncSession, ctx: Contexte, projet: Projet, demande: ReleverLimite
) -> _Relevement:
    if (demande.montant is None) == (demande.multiplier is None):
        raise ActionRefusee("Dites la nouvelle limite, ou par combien la multiplier.")
    visee, plafonds, liste, escalade_id = await _limite_visee(bd, ctx, projet, demande.limite)
    limite, e = visee.limite, visee.enveloppe
    montant = demande.montant
    if montant is None:
        assert demande.multiplier is not None  # noqa: S101 (vérifié ci-dessus)
        montant = (limite.actuelle * demande.multiplier).quantize(CENTIME, ROUND_HALF_UP)
    try:
        relevement = await controler_relevement(ctx, projet.id, visee, montant, None)
    except HTTPException as refus:
        raise ActionRefusee(str(refus.detail)) from None
    effets = await _effets(bd, ctx, projet, plafonds, liste, e, relevement)
    if escalade_id is not None:
        effets.append("Votre réponse est aussi enregistrée à la question ouverte sur cette limite.")
    quoi = "le seuil d'arrêt" if limite.seuil else "la limite"
    precision = "du forfait" if limite.seuil else rythme(e)
    if e.cible is not None:
        precision += f", modèle {e.cible}"
    return _Relevement(
        ActionPreparee(
            ReleverLimite(limite=demande.limite, montant=montant),
            CarteAction(
                titre=f"Relever {quoi}",
                cible=e.acces or "Budget du projet",
                avant=ValeurCarte(
                    valeur=quantite_fr(limite.actuelle, e.unite), precision=precision
                ),
                apres=ValeurCarte(valeur=quantite_fr(montant, e.unite), precision=precision),
                effets=effets,
            ),
        ),
        relevement,
        escalade_id,
        limite.option or None,
    )


async def _effets(
    bd: AsyncSession,
    ctx: Contexte,
    projet: Projet,
    plafonds: PlafondsProjet,
    liste: Sequence[Enveloppe],
    e: Enveloppe,
    r: Relevement,
) -> list[str]:
    """Ce que le relèvement change vraiment, d'après les mêmes règles que le pilotage."""
    apres = replace(e, arret=r.apres) if r.seuil else replace(e, limite=r.apres)
    autre = enveloppe_bloquante(
        [apres if x.cle == e.cle else x for x in liste], e.acces, Decimal(0), e.cible
    )
    effets = []
    if arrete(projet):
        effets.append("Le projet reste en pause : rien ne repart avant que vous le repreniez.")
    elif not e.atteinte:
        effets.append("Cette limite n'arrête rien aujourd'hui.")
    elif autre is not None:
        effets.append(f"Rien ne repart encore : autre limite atteinte, {autre.libelle}.")
    else:
        attente = await attente_du_projet(bd, ctx, projet)
        numeros = [s.numero for s in attente.sessions] if attente is not None else []
        if attente is not None and attente.action is ActionAttente.RELEVER_LIMITE and numeros:
            qui = "La session" if len(numeros) == 1 else "Les sessions"
            effets.append(
                f"{qui} {', '.join(numeros)} "
                f"{'pourra' if len(numeros) == 1 else 'pourront'} repartir : Cadence vérifie "
                "la reprise après votre confirmation."
            )
        else:
            effets.append("Les lancements arrêtés par cette limite pourront repartir.")
    reste = max(apres.plafond - e.consomme, Decimal(0))
    fin = (
        f" jusqu'au {jour_fr(e.reinitialisation, FUSEAU)}"
        if e.reinitialisation is not None and e.reinitialisation > datetime.now(UTC)
        else ""
    )
    effets.append(
        f"Nouvel arrêt à {quantite_fr(apres.plafond, e.unite)} : il restera "
        f"{quantite_fr(reste, e.unite)}{fin}."
    )
    acces = next((a for a in plafonds.acces if a.nom == e.acces), None)
    if acces is not None and acces.type_acces is TypeAcces.ABONNEMENT:
        effets.append("Votre forfait chez votre fournisseur ne change pas.")
    elif e.unite == EUR:
        plus = quantite_fr(r.apres * e.arret / CENT - e.plafond, EUR)
        effets.append(f"Vous autorisez jusqu'à {plus} de dépense en plus.")
    return effets


# --- Pause, reprise, modèle, heure ------------------------------------------------------

EN_PAUSE, EN_MARCHE = ValeurCarte(valeur="En pause"), ValeurCarte(valeur="En marche")


def _pause(projet: Projet, demande: MettreEnPause) -> ActionPreparee:
    if arrete(projet):
        raise ActionRefusee("Le projet est déjà en pause.")
    return ActionPreparee(
        demande,
        CarteAction(
            titre="Mettre le projet en pause",
            cible=projet.nom,
            avant=EN_MARCHE,
            apres=EN_PAUSE,
            effets=[
                "Aucune nouvelle passe ne démarre.",
                "Les passes en cours se terminent.",
                "Rien n'est perdu : vous reprenez quand vous voulez.",
            ],
        ),
    )


def _reprise(projet: Projet, demande: Reprendre) -> ActionPreparee:
    if not projet.pause and not projet.arret_urgence:
        raise ActionRefusee(
            "Le projet n'est pas en pause. S'il n'avance pas, demandez « Pourquoi c'est arrêté ? »."
        )
    return ActionPreparee(
        demande,
        CarteAction(
            titre="Reprendre le projet",
            cible=projet.nom,
            avant=ValeurCarte(valeur="À l'arrêt") if projet.arret_urgence else EN_PAUSE,
            apres=EN_MARCHE,
            effets=[
                "Les lancements sont de nouveau permis, dans vos limites actuelles.",
                "Cadence vérifie la reprise après votre confirmation.",
            ],
        ),
    )


async def _modele(
    bd: AsyncSession, ctx: Contexte, demande: ExclureModele | ReintegrerModele
) -> ActionPreparee:
    agent: Agent | None = await AgentRepository(bd, ctx.organisation_id).obtenir(demande.agent_id)
    if agent is None:
        raise ActionRefusee("Ce modèle n'est pas au catalogue de votre organisation.")
    exclure = isinstance(demande, ExclureModele)
    if agent.exclu == exclure:
        raise ActionRefusee(f"Ce modèle est déjà {'exclu' if exclure else 'utilisable'}.")
    utilisable, exclu = ValeurCarte(valeur="Utilisable"), ValeurCarte(valeur="Exclu")
    acces = "clé d'API" if agent.type_acces == "cle_api" else "abonnement"
    return ActionPreparee(
        demande,
        CarteAction(
            titre="Exclure un modèle" if exclure else "Réintégrer un modèle",
            cible=f"{agent.modele} ({acces})",
            avant=utilisable if exclure else exclu,
            apres=exclu if exclure else utilisable,
            effets=[
                "Cadence ne le choisit plus pour les prochaines passes."
                if exclure
                else "Cadence peut de nouveau le choisir pour les prochaines passes.",
                "Vaut pour tous les projets de votre organisation.",
                "Les passes en cours se terminent.",
            ],
        ),
    )


def _heure(projet: Projet, demande: ChangerHeureRecapitulatif) -> ActionPreparee:
    heure = demande.heure.replace(second=0, microsecond=0, tzinfo=None)
    if heure == projet.heure_recapitulatif:
        raise ActionRefusee("Le récapitulatif part déjà à cette heure.")

    def lisible(h: object) -> ValeurCarte:
        return ValeurCarte(valeur=f"{h:%H h %M}", precision="chaque jour")

    return ActionPreparee(
        ChangerHeureRecapitulatif(heure=heure),
        CarteAction(
            titre="Changer l'heure du récapitulatif",
            cible=projet.nom,
            avant=lisible(projet.heure_recapitulatif),
            apres=lisible(heure),
            effets=[
                f"Le prochain récapitulatif part à {heure:%H h %M}, heure de votre fuseau.",
                "Les alertes urgentes partent toujours tout de suite.",
            ],
        ),
    )


# --- Exécuter, après la confirmation du porteur -------------------------------------------

PERIMEE = (
    "Ce réglage a changé depuis que cette action a été préparée : {avant} maintenant. Rien n'a "
    "été fait, redemandez-la."
)
MOTEUR_ABSENT = " Le moteur de Cadence ne répond pas : il en tiendra compte à son retour."


async def executer(
    bd: AsyncSession,
    ctx: Contexte,
    connecte: Connecte,
    projet: Projet,
    demande: ActionDemandee,
    carte: CarteAction,
) -> str:
    """Applique l'action et rend ce qui est fait. Lève `ActionRefusee` si elle ne vaut plus."""
    connecte = replace(connecte, par_assistant=True)
    actuelle = await preparer(bd, ctx, connecte, projet, demande)
    if actuelle.carte.avant != carte.avant:
        raise ActionRefusee(PERIMEE.format(avant=actuelle.carte.avant.valeur))
    try:
        return await _appliquer(bd, ctx, connecte, projet, demande, carte)
    except HTTPException as refus:
        if refus.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
            raise
        raise ActionRefusee(str(refus.detail)) from None


async def _appliquer(
    bd: AsyncSession,
    ctx: Contexte,
    connecte: Connecte,
    projet: Projet,
    demande: ActionDemandee,
    carte: CarteAction,
) -> str:
    match demande:
        case ReleverLimite():
            return await _relever(bd, ctx, connecte, projet, demande)
        case MettreEnPause():
            etat = await projets.pause(projet.id, bd, ctx, connecte)
            return "Le projet est en pause." + ("" if etat.moteur_joignable else MOTEUR_ABSENT)
        case Reprendre():
            etat = await projets.reprendre(projet.id, bd, ctx, connecte)
            return "La pause est levée." + ("" if etat.moteur_joignable else MOTEUR_ABSENT)
        case ExclureModele() | ReintegrerModele():
            exclu = isinstance(demande, ExclureModele)
            agent = await administration.modifier_agent(
                demande.agent_id, AgentModification(exclu=exclu), bd, ctx, connecte
            )
            # L'écran des modèles n'écrit qu'à l'audit : le Journal du projet garde cette trace.
            await JournalRepository(bd, ctx.organisation_id).ajouter(
                projet.id,
                "humain.agent.modifie",
                connecte.acteur,
                {"modele": agent.modele, "exclu": exclu, "prepare_par": "assistant"},
            )
            await bd.commit()
            return f"{carte.cible} : {'exclu' if exclu else 'réintégré'}."
        case ChangerHeureRecapitulatif():
            reglages = Reglages.model_validate(projet, from_attributes=True)
            regle = await projets.modifier_reglages(
                projet.id,
                reglages.model_copy(update={"heure_recapitulatif": demande.heure}),
                bd,
                ctx,
                connecte,
            )
            return f"Le récapitulatif partira à {demande.heure:%H h %M}." + (
                "" if regle.moteur_joignable else MOTEUR_ABSENT
            )
        case _:
            assert_never(demande)


async def _relever(
    bd: AsyncSession, ctx: Contexte, connecte: Connecte, projet: Projet, demande: ReleverLimite
) -> str:
    r = await _relevement(bd, ctx, projet, demande)
    nouvelle = r.preparee.carte.apres
    fait = f"Limite à {nouvelle.valeur} {nouvelle.precision}."
    if r.escalade_id is not None:
        # Une question ouverte porte déjà cette décision : c'est elle qui applique la limite, et
        # qui la consigne (RG-11). Une seule voie, la même qu'à l'écran.
        decision = await escalades.repondre(
            r.escalade_id,
            ReponseEscaladeEntree(
                choix=r.option,
                nouvelle_limite=r.relevement.apres,
                limite_vue=r.relevement.avant,
            ),
            bd,
            ctx,
            connecte,
        )
        return _sans_promesse(decision.suite, fait)
    try:
        avant = await relever(bd, ctx.organisation_id, projet.id, r.relevement, datetime.now(UTC))
    except BudgetInvalide as refus:
        raise ActionRefusee(str(refus)) from None
    if avant is None:
        raise ActionRefusee("Cette limite est déjà aussi haute : rien n'a été changé.")
    await projets.consigner(
        bd,
        ctx,
        connecte,
        "limite.relevee",
        projet.id,
        {
            "acces": r.relevement.acces,
            "limite": demande.limite,
            "avant": f"{avant:f}",
            "apres": f"{r.relevement.apres:f}",
            "unite": r.relevement.unite,
            "seuil": r.relevement.seuil,
        },
    )
    await bd.commit()
    joignable = await projets.annoncer_reglages(ctx, projet)
    suite = await suite_du_relevement(bd, ctx, projet.id, r.relevement)
    return _sans_promesse(suite, fait) + ("" if joignable else MOTEUR_ABSENT)


def _sans_promesse(suite: str | None, fait: str) -> str:
    """La reprise n'est annoncée qu'une fois constatée (`suivre`), jamais d'avance."""
    return fait if suite is None or suite == SUITE_REPREND else suite


# --- Vérifier la reprise réelle -----------------------------------------------------------

DELAI_CONSTAT = timedelta(seconds=30)
"""Le pilotage a ce délai pour refaire son tour avant qu'on dise que rien n'est reparti."""


async def suivre(
    bd: AsyncSession,
    ctx: Contexte,
    projet: Projet,
    demande: ActionDemandee,
    confirmee_le: datetime,
) -> SuiviAction | None:
    """« A repris » n'est dit que si une passe a démarré depuis la confirmation ; pour un accès,
    une passe qui se sert d'un de ses modèles."""
    if not isinstance(demande, ReleverLimite | Reprendre):
        return None
    requete = (
        select(Session.numero, Passe.debut)
        .join(Session, Session.id == Passe.session_id)
        .where(
            Passe.organisation_id == ctx.organisation_id,
            Session.projet_id == projet.id,
            func.coalesce(Passe.debut, Passe.cree_le) >= confirmee_le,
        )
        .order_by(func.coalesce(Passe.debut, Passe.cree_le))
        .limit(1)
    )
    if isinstance(demande, ReleverLimite):
        _, liste = await limites_du_projet(ctx, projet.id, datetime.now(UTC))
        visee = next((e for e in liste if e.cle_sans_periode == demande.limite), None)
        if visee is not None and visee.acces is not None:
            lignes = await bd.execute(
                select(Acces.nom, Acces.modeles).where(
                    Acces.organisation_id == ctx.organisation_id, Acces.projet_id == projet.id
                )
            )
            modeles = next(
                (m for nom, m in lignes if masquer(nom, ctx.valeurs_secretes) == visee.acces), []
            )
            requete = requete.where(Passe.modele.in_(modeles))
    repartie = (await bd.execute(requete)).tuples().first()
    if repartie is not None:
        numero, debut = repartie
        quand = f" à {heure_fr(debut, FUSEAU)}" if debut is not None else ""
        return SuiviAction(etat="REPRISE", message=f"La session {numero} a repris{quand}.")
    attente = await attente_du_projet(bd, ctx, projet)
    if attente is not None and datetime.now(UTC) - confirmee_le > DELAI_CONSTAT:
        raison = masquer(attente.raison, ctx.valeurs_secretes)
        return SuiviAction(
            etat="EN_ATTENTE", message=f"Rien n'est reparti pour l'instant. {raison}"
        )
    return SuiviAction(
        etat="ENREGISTREE",
        message="Votre demande est enregistrée. Reprise en cours de vérification.",
    )
