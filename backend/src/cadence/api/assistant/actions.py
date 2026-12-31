"""Actions de la liste fermée : préparer, confirmer, vérifier (session 33, ADR 0027).

Préparer ne change rien : le code résout l'objet visé dans le projet et l'organisation du porteur,
contrôle la valeur et écrit la carte (avant, après, effet). Confirmer rejoue la préparation, refuse
si la valeur a changé depuis, puis appelle **les commandes existantes de l'API** avec la session et
les droits du porteur. Aucune n'est réécrite ici.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import assert_never

from fastapi import HTTPException, status
from pydantic import BaseModel, TypeAdapter
from sqlalchemy import String, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.assistant.acces import choisir, lire_reglage
from cadence.api.assistant.reponses import (
    FUSEAU,
    escalades_ouvertes,
    rythme,
)
from cadence.api.attente import (
    attente_du_projet,
    estimations_des_attentes,
    sessions_arretees_par,
)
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
    TexteLibre,
    ValeurCarte,
)
from cadence.domaine.assistant import heure_fr, jour_fr, moment_fr, quantite_fr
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
from cadence.persistance.cles import ACTIF
from cadence.persistance.modeles import Acces, Agent, Evenement, Passe, Projet, Session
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


class Arretees(BaseModel):
    """Ce qu'une limite arrêtait au moment où le porteur a confirmé son relèvement."""

    sessions: list[str]
    acces: str | None
    """`None` : limite du projet, quel que soit l'accès."""
    modeles: list[str] | None = None
    """`None` : tous les modèles de l'accès."""
    renouvelee_le: datetime | None = None
    """Fin de la période au moment de la confirmation : passé cet instant, une session repart
    sans rien devoir au relèvement (RL-22)."""

    def sert_a(self, depart: "_Depart") -> bool:
        return self.acces in (None, depart.acces) and (
            self.modeles is None or depart.modele in self.modeles
        )

    def apres_renouvellement(self, depart: "_Depart") -> bool:
        return (
            self.renouvelee_le is not None
            and depart.debut is not None
            and depart.debut >= self.renouvelee_le
        )


def _exiger_admin(connecte: Connecte) -> None:
    if not connecte.est_admin:
        raise ActionRefusee("Seul un administrateur peut changer un réglage du projet.")


async def preparer(
    bd: AsyncSession,
    ctx: Contexte,
    connecte: Connecte,
    projet: Projet,
    demande: ActionDemandee,
    vue: ValeurCarte | None = None,
) -> ActionPreparee:
    """Contrôle la demande et décrit son effet ; ne change rien. `vue` : la valeur « avant » de
    la carte que le porteur confirme ; refuse si elle n'est plus la bonne."""
    _exiger_admin(connecte)
    if projet.archive_le is not None:
        raise ActionRefusee("Le projet est archivé : restaurez-le avant de le modifier.")
    match demande:
        case ReleverLimite():
            return (await _relevement(bd, ctx, projet, demande, vue)).preparee
        case MettreEnPause():
            return _pause(projet, demande)
        case Reprendre():
            return _reprise(projet, demande)
        case ExclureModele() | ReintegrerModele():
            return await _modele(bd, ctx, projet, demande)
        case ChangerHeureRecapitulatif():
            return _heure(projet, demande)
        case _:
            assert_never(demande)


# --- Relever une limite ou un seuil d'arrêt ---------------------------------------------


@dataclass(frozen=True)
class _Relevement:
    preparee: ActionPreparee
    relevement: Relevement
    enveloppe: Enveloppe
    arretees: list[str]
    """Sessions que cette limite arrête en ce moment, si Cadence le sait."""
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
                Acces.organisation_id == ctx.organisation_id, Acces.projet_id == projet.id, ACTIF
            )
        )
        acces_id = next(i for i, nom in acces if masquer(nom, ctx.valeurs_secretes) == visee.acces)
    limite = LimiteEnBase(limite_a_relever("", visee, donnees.plafonds), visee, acces_id)
    return limite, donnees.plafonds, liste, None


async def _relevement(
    bd: AsyncSession,
    ctx: Contexte,
    projet: Projet,
    demande: ReleverLimite,
    vue: ValeurCarte | None = None,
) -> _Relevement:
    if (demande.montant is None) == (demande.multiplier is None):
        raise ActionRefusee("Dites la nouvelle limite, ou par combien la multiplier.")
    visee, plafonds, liste, escalade_id = await _limite_visee(bd, ctx, projet, demande.limite)
    limite, e = visee.limite, visee.enveloppe
    precision = "du forfait" if limite.seuil else rythme(e)
    if e.cible is not None:
        precision += f", modèle {e.cible}"
    avant = ValeurCarte(valeur=quantite_fr(limite.actuelle, e.unite), precision=precision)
    if vue is not None and vue != avant:
        raise ActionRefusee(PERIMEE.format(avant=avant.valeur))
    montant = demande.montant
    if montant is None:
        assert demande.multiplier is not None  # noqa: S101 (vérifié ci-dessus)
        montant = (limite.actuelle * demande.multiplier).quantize(CENTIME, ROUND_HALF_UP)
    try:
        relevement = await controler_relevement(ctx, projet.id, visee, montant, None)
    except HTTPException as refus:
        raise ActionRefusee(str(refus.detail)) from None
    # Une limite qui n'est plus atteinte n'arrête plus rien, même si le pilotage ne l'a pas encore
    # écrit ; en euros, le reste peut être trop petit pour la passe : le pilotage seul le sait.
    arretees = (
        await sessions_arretees_par(bd, ctx, projet, e.cle_sans_periode)
        if e.atteinte or e.unite == EUR
        else []
    )
    estimations = await estimations_des_attentes(bd, projet) if e.unite == EUR else {}
    effets = _effets(projet, plafonds, liste, e, relevement, arretees, estimations)
    if escalade_id is not None:
        effets.append("Votre réponse est aussi enregistrée à la question ouverte sur cette limite.")
    quoi = "le seuil d'arrêt" if limite.seuil else "la limite"
    return _Relevement(
        ActionPreparee(
            ReleverLimite(limite=demande.limite, montant=montant),
            CarteAction(
                titre=f"Relever {quoi}",
                cible=e.acces or "Budget du projet",
                avant=avant,
                apres=ValeurCarte(valeur=quantite_fr(montant, e.unite), precision=precision),
                effets=effets,
            ),
        ),
        relevement,
        e,
        arretees,
        escalade_id,
        limite.option or None,
    )


def _effets(
    projet: Projet,
    plafonds: PlafondsProjet,
    liste: Sequence[Enveloppe],
    e: Enveloppe,
    r: Relevement,
    numeros: Sequence[str],
    estimations: Mapping[str, Decimal],
) -> list[str]:
    """Ce que le relèvement change vraiment, d'après les mêmes règles que le pilotage."""
    apres = replace(e, arret=r.apres) if r.seuil else replace(e, limite=r.apres)
    autre = enveloppe_bloquante(
        [apres if x.cle == e.cle else x for x in liste], e.acces, Decimal(0), e.cible
    )
    reste = max(apres.plafond - e.consomme, Decimal(0))
    trop_cheres = [n for n in numeros if estimations.get(n, Decimal(0)) > reste]
    effets = []
    if arrete(projet):
        effets.append("Le projet reste en pause : rien ne repart avant que vous le repreniez.")
    elif not e.atteinte and not numeros:
        effets.append("Cette limite n'est pas atteinte aujourd'hui.")
    elif autre is not None:
        effets.append(f"Rien ne repart encore : autre limite atteinte, {autre.libelle}.")
    elif trop_cheres:
        effets.append(
            "Cette hausse ne suffira sans doute pas : la prochaine passe de la session "
            f"{trop_cheres[0]} est estimée à {quantite_fr(estimations[trop_cheres[0]], EUR)}."
        )
    elif numeros:
        qui = "La session" if len(numeros) == 1 else "Les sessions"
        effets.append(
            f"{qui} {', '.join(numeros)} "
            f"{'pourra' if len(numeros) == 1 else 'pourront'} repartir : Cadence vérifie "
            "la reprise après votre confirmation."
        )
    else:
        # Une autre session travaille, ou le pilotage n'a rien écrit : on ne sait pas si quelqu'un
        # l'attend, et on ne l'affirme pas (RL-23).
        effets.append("Elle ne retiendra plus les prochaines passes.")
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


async def _effet_sur_l_assistant(
    bd: AsyncSession, ctx: Contexte, projet: Projet, agents: Sequence[Agent], *, exclure: bool
) -> str:
    """Exclure un modèle vaut aussi pour l'assistant, sauf choix explicite du porteur (RP-30)."""
    noms = {a.modele for a in agents}
    if agents[0].type_acces != "cle_api":
        return "Rien ne change pour l'assistant : il n'utilise jamais un abonnement."
    choisi = (await lire_reglage(ctx)).modele
    if choisi in noms:
        return "L'assistant l'utilise toujours : vous l'avez choisi pour lui dans Réglages."
    if not exclure:
        return "L'assistant pourra de nouveau l'utiliser, s'il est le moins cher."
    if choisi is not None:
        return "Rien ne change pour l'assistant : vous avez choisi son modèle dans Réglages."
    avant = await choisir(bd, ctx, projet, None)
    if isinstance(avant, TexteLibre) or avant.modele not in noms:
        return "L'assistant ne l'utilisera pas non plus, sauf si vous le choisissez dans Réglages."
    apres = await choisir(bd, ctx, projet, None, ecartes=noms)
    if isinstance(apres, TexteLibre):
        return (
            "L'assistant ne répondra plus aux questions libres, car aucun autre modèle ne peut le "
            "faire. Pour le garder ici, choisissez-le dans Réglages, section Assistant."
        )
    return f"L'assistant répondra avec {apres.modele}."


async def _modele(
    bd: AsyncSession, ctx: Contexte, projet: Projet, demande: ExclureModele | ReintegrerModele
) -> ActionPreparee:
    agent: Agent | None = await AgentRepository(bd, ctx.organisation_id).obtenir(demande.agent_id)
    if agent is None:
        raise ActionRefusee("Ce modèle n'est pas au catalogue de votre organisation.")
    exclure = isinstance(demande, ExclureModele)
    concernes = await administration.meme_modele(bd, ctx.organisation_id, agent)
    if all(a.exclu == exclure for a in concernes):
        raise ActionRefusee(f"Ce modèle est déjà {'exclu' if exclure else 'utilisable'}.")
    utilisable, exclu = ValeurCarte(valeur="Utilisable"), ValeurCarte(valeur="Exclu")
    autres = ", ".join(a.modele for a in concernes[1:])
    acces = "clé d'API" if agent.type_acces == "cle_api" else "abonnement"
    return ActionPreparee(
        demande,
        CarteAction(
            titre="Exclure un modèle" if exclure else "Réintégrer un modèle",
            cible=f"{agent.modele} ({acces})",
            avant=exclu if agent.exclu else utilisable,
            apres=exclu if exclure else utilisable,
            effets=[
                "Cadence ne le choisit plus pour les prochaines passes."
                if exclure
                else "Cadence peut de nouveau le choisir pour les prochaines passes.",
                *([f"Vaut aussi pour son autre nom : {autres}."] if autres else []),
                "Vaut pour tous les projets de votre organisation.",
                "Les passes en cours se terminent.",
                await _effet_sur_l_assistant(bd, ctx, projet, concernes, exclure=exclure),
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


async def _verrouiller(bd: AsyncSession, ctx: Contexte, projet: Projet) -> None:
    """Une confirmation à la fois dans l'organisation, jusqu'à ce que son effet soit validé : la
    suivante relit la valeur qu'elle a laissée. Le verrou tient aussi quand la limite est écrite
    par le pilotage, en réponse à l'escalade."""
    cle = int.from_bytes(ctx.organisation_id.bytes[:8], "big", signed=True)
    await bd.execute(select(func.pg_advisory_xact_lock(cle)))
    await bd.refresh(projet)


async def executer(
    bd: AsyncSession,
    ctx: Contexte,
    connecte: Connecte,
    projet: Projet,
    demande: ActionDemandee,
    carte: CarteAction,
) -> tuple[str, Arretees | None]:
    """Applique l'action ; rend ce qui est fait et les sessions dont suivre la reprise. Lève
    `ActionRefusee` si elle ne vaut plus."""
    connecte = replace(connecte, par_assistant=True)
    await _verrouiller(bd, ctx, projet)
    actuelle = await preparer(bd, ctx, connecte, projet, demande, carte.avant)
    if actuelle.carte.avant != carte.avant:
        raise ActionRefusee(PERIMEE.format(avant=actuelle.carte.avant.valeur))
    try:
        if isinstance(demande, ReleverLimite):
            return await _relever(bd, ctx, connecte, projet, demande, carte)
        return await _appliquer(bd, ctx, connecte, projet, demande, carte), None
    except HTTPException as refus:
        if refus.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
            raise
        raise ActionRefusee(str(refus.detail)) from None


async def _appliquer(
    bd: AsyncSession,
    ctx: Contexte,
    connecte: Connecte,
    projet: Projet,
    demande: MettreEnPause
    | Reprendre
    | ExclureModele
    | ReintegrerModele
    | ChangerHeureRecapitulatif,
    carte: CarteAction,
) -> str:
    match demande:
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
    bd: AsyncSession,
    ctx: Contexte,
    connecte: Connecte,
    projet: Projet,
    demande: ReleverLimite,
    carte: CarteAction,
) -> tuple[str, Arretees | None]:
    r = await _relevement(bd, ctx, projet, demande, carte.avant)
    e = r.enveloppe
    arretees = (
        Arretees(
            sessions=r.arretees,
            acces=e.acces,
            modeles=sorted(e.modeles) if e.modeles is not None else None,
            renouvelee_le=e.reinitialisation,
        )
        if r.arretees
        else None
    )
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
        return _constat(decision.suite, fait, arretees)
    try:
        avant = await relever(bd, ctx.organisation_id, projet.id, r.relevement, datetime.now(UTC))
    except BudgetInvalide as refus:
        raise ActionRefusee(str(refus)) from None
    if avant is None:
        raise ActionRefusee("Cette limite est déjà aussi haute : rien n'a été changé.")
    if avant != r.relevement.avant:  # changée dans Réglages entre la lecture et le verrou
        raise ActionRefusee(PERIMEE.format(avant=quantite_fr(avant, r.relevement.unite)))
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
    joignable = await projets.annoncer_aux_projets(bd, ctx, projet.id, r.relevement.acces)
    suite = await suite_du_relevement(bd, ctx, projet.id, r.relevement)
    dit, suivies = _constat(suite, fait, arretees)
    return dit + ("" if joignable else MOTEUR_ABSENT), suivies


def _constat(
    suite: str | None, fait: str, arretees: Arretees | None
) -> tuple[str, Arretees | None]:
    """La reprise n'est annoncée qu'une fois constatée (`suivre`), jamais d'avance. Si autre chose
    retient encore l'accès, il n'y a pas de reprise à suivre : la limite n'a pas suffi."""
    return (fait, arretees) if suite is None or suite == SUITE_REPREND else (suite, None)


# --- Vérifier la reprise réelle -----------------------------------------------------------

DELAI_CONSTAT = timedelta(seconds=30)
"""Le pilotage a ce délai pour refaire son tour avant qu'on dise que rien n'est reparti."""


@dataclass(frozen=True)
class _Depart:
    """Première passe d'une session depuis la confirmation."""

    debut: datetime | None
    modele: str | None
    acces: str | None
    """Accès réellement employé, tel que consigné au lancement (`modele.choisi`)."""


async def _departs(
    bd: AsyncSession, ctx: Contexte, projet: Projet, depuis: datetime
) -> dict[str, _Depart]:
    """Par session, dans l'ordre des départs."""
    debut = func.coalesce(Passe.debut, Passe.cree_le)
    acces = (
        select(Evenement.donnees["acces"].astext)
        .where(
            Evenement.organisation_id == ctx.organisation_id,
            Evenement.session_id == Passe.session_id,
            Evenement.type == "modele.choisi",
            Evenement.donnees["numero_passe"].astext == cast(Passe.numero, String),
        )
        .order_by(Evenement.xact.desc(), Evenement.rang.desc())
        .limit(1)
        .correlate(Passe)
        .scalar_subquery()
    )
    lignes = await bd.execute(
        select(Session.numero, Passe.debut, Passe.modele, acces)
        .join(Session, Session.id == Passe.session_id)
        .where(
            Passe.organisation_id == ctx.organisation_id,
            Session.projet_id == projet.id,
            debut >= depuis,
        )
        .order_by(debut)
    )
    departs: dict[str, _Depart] = {}
    for numero, commence, modele, nom in lignes.tuples():
        departs.setdefault(numero, _Depart(commence, modele, nom))
    return departs


def _a(debut: datetime | None) -> str:
    """« à 9 h » aujourd'hui, « le 1er janvier à 0 h 17 » un autre jour."""
    if debut is None:
        return ""
    if debut.astimezone(FUSEAU).date() == datetime.now(FUSEAU).date():
        return f" à {heure_fr(debut, FUSEAU)}"
    return f" le {moment_fr(debut, FUSEAU)}"


async def suivre(
    bd: AsyncSession,
    ctx: Contexte,
    projet: Projet,
    demande: ActionDemandee,
    confirmee_le: datetime,
    arretees: Arretees | None,
) -> SuiviAction | None:
    """Ce qui a vraiment redémarré. Pour une limite, seules comptent les sessions qu'elle arrêtait
    à la confirmation, et leur premier départ : « a repris » exige qu'il se soit servi de cette
    limite. Aucune session arrêtée par elle : aucune reprise n'est évoquée."""
    if isinstance(demande, Reprendre):
        departs = await _departs(bd, ctx, projet, confirmee_le)
        if departs:  # en pause, aucune passe ne démarre : la première vient de la reprise
            numero, premier = next(iter(departs.items()))
            return SuiviAction(
                etat="REPRISE",
                message=f"Le projet a repris : une passe de la session {numero} a démarré"
                f"{_a(premier.debut)}.",
            )
        return await _rien_encore(bd, ctx, projet, confirmee_le, [], [])
    if not isinstance(demande, ReleverLimite) or arretees is None:
        return None
    departs = await _departs(bd, ctx, projet, confirmee_le)
    reprises, autrement, attendues = [], [], []
    for numero in arretees.sessions:
        depart = departs.get(numero)
        if depart is None:
            attendues.append(numero)
        elif arretees.apres_renouvellement(depart):
            autrement.append(
                f"La session {numero} est repartie{_a(depart.debut)}, après le renouvellement de "
                "cette limite."
            )
        elif arretees.sert_a(depart):
            reprises.append(f"La session {numero} a repris{_a(depart.debut)}.")
        else:
            par = f", par l'accès « {depart.acces} »" if depart.acces else ""
            autrement.append(
                f"La session {numero} est repartie{_a(depart.debut)} sans se servir de cette "
                f"limite{par}."
            )
    dites = reprises + autrement
    if attendues:
        return await _rien_encore(bd, ctx, projet, confirmee_le, attendues, dites)
    return SuiviAction(etat="REPRISE" if reprises else "AUTREMENT", message=" ".join(dites))


async def _rien_encore(
    bd: AsyncSession,
    ctx: Contexte,
    projet: Projet,
    confirmee_le: datetime,
    attendues: Sequence[str],
    dites: Sequence[str],
) -> SuiviAction:
    """`attendues` : sessions pas encore reparties ; `dites` : ce qui est déjà constaté."""
    attente = await attente_du_projet(bd, ctx, projet, dernier_mot=True)
    en_pause = arrete(projet)
    if not en_pause and datetime.now(UTC) - confirmee_le <= DELAI_CONSTAT:
        return SuiviAction(
            etat="ENREGISTREE",
            message=" ".join(
                (*dites, "Votre demande est enregistrée. Reprise en cours de vérification.")
            ),
        )
    if en_pause:
        raison = "Le projet est en pause : reprenez-le quand vous voulez."
    elif attente is not None:
        siennes = [s.raison for s in attente.sessions if s.numero in attendues]
        raison = masquer((siennes or [attente.raison])[0], ctx.valeurs_secretes)
    else:
        raison = ""
    if dites:
        plusieurs = len(attendues) > 1
        constat = (
            f"{'Les sessions' if plusieurs else 'La session'} {', '.join(attendues)} "
            f"{'attendent' if plusieurs else 'attend'} encore."
        )
    else:
        constat = "Rien n'est reparti pour l'instant."
    return SuiviAction(
        etat="EN_ATTENTE", message=" ".join(t for t in (*dites, constat, raison) if t)
    )
