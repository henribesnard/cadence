"""Réponses calculées : les mêmes données et les mêmes règles que les écrans, sans modèle.

Les causes d'attente viennent d'`attente_du_projet`, les limites et les arrêts des enveloppes que
le pilotage applique : rien n'est recalculé ici.
"""

from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.attente import attente_du_projet, attentes_des_sessions
from cadence.api.contexte import Contexte
from cadence.api.journal import masquer_modele
from cadence.api.limites import limites_du_projet
from cadence.api.metriques import FUSEAU_BUDGET
from cadence.api.schemas import (
    ActionAttente,
    AttenteProjet,
    LienEcran,
    LigneReponse,
    ReleverLimite,
    ReponseAssistant,
    Reprendre,
    SuggestionAction,
)
from cadence.domaine.assistant import (
    REFUS,
    DecisionReservee,
    QuestionFrequente,
    moment_fr,
    quantite_fr,
)
from cadence.domaine.budgets import (
    EUR,
    Enveloppe,
    Perimetre,
    PlafondsProjet,
    SourceMesure,
    TypeAcces,
    arrets,
)
from cadence.domaine.cloture import EtatCloture
from cadence.domaine.depenses import depense, texte_depense
from cadence.domaine.fenetres import Fenetre, bornes
from cadence.domaine.limites import RelevementRefuse, controler_montant, limite_a_relever
from cadence.domaine.ordonnancement import cle_numero
from cadence.notifications.masquage import masquer
from cadence.persistance.depenses import lire_lignes
from cadence.persistance.modeles import Cloture, Escalade, Passe, Plan, Projet, Session
from cadence.pilotage.commandes import arrete

FUSEAU = ZoneInfo(FUSEAU_BUDGET)

COUTS = LienEcran(libelle="Coûts", ecran="COUTS")
PLAN = LienEcran(libelle="Plan", ecran="PLAN")
REGLAGES = LienEcran(libelle="Réglages", ecran="REGLAGES")
ESCALADES = LienEcran(libelle="Escalades", ecran="ESCALADES")
JOURNAL = LienEcran(libelle="Journal", ecran="JOURNAL")

ECRANS_RESERVES: dict[DecisionReservee, LienEcran | None] = {
    DecisionReservee.PLAN: LienEcran(libelle="Lire et décider", ecran="APPROBATION"),
    DecisionReservee.LIVRAISON: LienEcran(libelle="Ouvrir la livraison", ecran="LIVRAISON"),
    DecisionReservee.FUSION: LienEcran(libelle="Ouvrir le plan", ecran="PLAN"),
    DecisionReservee.JALON: LienEcran(libelle="Ouvrir le plan", ecran="PLAN"),
    DecisionReservee.CLE: LienEcran(libelle="Ouvrir Réglages", ecran="REGLAGES"),
    DecisionReservee.PROTECTION: LienEcran(libelle="Ouvrir Réglages", ecran="REGLAGES"),
    DecisionReservee.REPONSE: LienEcran(libelle="Ouvrir les escalades", ecran="ESCALADES"),
}


def lien_session(numero: str) -> LienEcran:
    return LienEcran(libelle=f"Session {numero}", ecran="SESSION", cle=numero)


def lien_escalade(escalade: Escalade, libelle: str = "Cette question") -> LienEcran:
    return LienEcran(libelle=libelle, ecran="ESCALADE", cle=str(escalade.id))


def refuser(decision: DecisionReservee) -> ReponseAssistant:
    titre, texte = REFUS[decision]
    return ReponseAssistant(
        provenance="REGLE",
        titre=titre,
        texte=texte,
        bouton=ECRANS_RESERVES[decision],
        lu_le=datetime.now(UTC),
    )


def maintenant() -> datetime:
    return datetime.now(UTC)


def annonce() -> ReponseAssistant:
    """Accompagne une action préparée : la carte dit tout."""
    return ReponseAssistant(provenance="REGLE", lu_le=maintenant())


def cle_ecartee() -> ReponseAssistant:
    return ReponseAssistant(
        provenance="REGLE",
        titre="Votre message semble contenir une clé.",
        texte="Je ne l'ai ni gardé ni envoyé à un modèle. Une clé se saisit dans Réglages.",
        bouton=ECRANS_RESERVES[DecisionReservee.CLE],
        avertissement=JAMAIS_DE_CLE,
        lu_le=maintenant(),
    )


def refus_d_action(message: str) -> ReponseAssistant:
    """Le code a refusé l'action demandée : rien n'est préparé, et la raison est dite."""
    return ReponseAssistant(
        provenance="REGLE",
        titre="Je n'ai rien préparé.",
        texte=message,
        lu_le=datetime.now(UTC),
    )


async def repondre(
    bd: AsyncSession, ctx: Contexte, projet: Projet, question: QuestionFrequente
) -> ReponseAssistant:
    match question:
        case QuestionFrequente.AVANCEMENT:
            return await _avancement(bd, ctx, projet)
        case QuestionFrequente.ARRET:
            return await _arret(bd, ctx, projet)
        case QuestionFrequente.DEPENSES:
            return await _depenses(bd, ctx, projet)
        case QuestionFrequente.A_FAIRE:
            return await _a_faire(bd, ctx, projet)


# --- Avancement -------------------------------------------------------------------------


async def sessions_du_projet(bd: AsyncSession, projet: Projet) -> list[Session]:
    lignes = await bd.scalars(
        select(Session).where(
            Session.organisation_id == projet.organisation_id, Session.projet_id == projet.id
        )
    )
    return sorted(lignes, key=lambda s: cle_numero(s.numero))


async def _passes_en_cours(bd: AsyncSession, projet: Projet) -> list[tuple[str | None, str]]:
    """(numéro de session ou `None`, type) de chaque passe en cours."""
    lignes = await bd.execute(
        select(Session.numero, Passe.type)
        .select_from(Passe)
        .outerjoin(Session, Session.id == Passe.session_id)
        .outerjoin(Plan, Plan.id == Passe.plan_id)
        .where(
            Passe.organisation_id == projet.organisation_id,
            Passe.etat == "EN_COURS",
            (Session.projet_id == projet.id) | (Plan.projet_id == projet.id),
        )
        .order_by(Passe.debut)
    )
    return [(numero, type_) for numero, type_ in lignes.tuples()]


ETATS_LISIBLES = {
    "EN_DEVELOPPEMENT": "en développement",
    "EN_RECETTE": "en recette",
    "A_CORRIGER": "à corriger",
    "A_FUSIONNER": "à fusionner",
    "BLOQUEE": "bloquée",
    "PRETE": "prête",
    "PLANIFIEE": "planifiée",
    "FUSIONNEE": "fusionnée",
    "ABANDONNEE": "abandonnée",
}
ETATS_ACTIFS = ("EN_DEVELOPPEMENT", "EN_RECETTE", "A_CORRIGER", "A_FUSIONNER", "BLOQUEE", "PRETE")

SANS_SESSION = {
    "CREATION": "Le projet vient d'être créé : déclarez sa spécification.",
    "ANALYSE": "La spécification est en cours d'analyse. Le plan n'existe pas encore.",
    "PLANIFICATION": "Le plan est en préparation. Aucune session n'existe encore.",
}


def _pluriel(nombre: int, singulier: str, pluriel: str) -> str:
    return f"{nombre} {singulier if nombre < 2 else pluriel}"


async def _avancement(bd: AsyncSession, ctx: Contexte, projet: Projet) -> ReponseAssistant:
    sessions = await sessions_du_projet(bd, projet)
    if not sessions:
        return ReponseAssistant(
            provenance="CALCUL",
            titre=SANS_SESSION.get(projet.etat, "Le projet n'a pas encore de session."),
            sources=[PLAN],
            lu_le=datetime.now(UTC),
        )
    comptes = Counter(s.etat for s in sessions)
    utiles = len(sessions) - comptes["ABANDONNEE"]
    faites = comptes["FUSIONNEE"]
    actives = [s for s in sessions if s.etat in ETATS_ACTIFS]
    attentes = await attentes_des_sessions(bd, ctx, projet)
    planifiees = [s for s in sessions if s.etat == "PLANIFIEE"]
    texte = None
    if projet.etat == "CLOTURE":
        texte = "Le projet est clos."
    elif planifiees:
        texte = (
            f"{_pluriel(len(planifiees), 'session attend', 'sessions attendent')} "
            "la fin d'une autre ou une action de votre part."
        )
    elif faites == utiles:
        texte = "Toutes les sessions sont faites : la suite se passe à l'écran Livraison."
    return ReponseAssistant(
        provenance="CALCUL",
        titre=f"{_pluriel(faites, 'session fusionnée', 'sessions fusionnées')} sur {utiles}.",
        lignes=[
            LigneReponse(
                titre=f"Session {s.numero}, {masquer(s.nom, ctx.valeurs_secretes)}",
                detail=". ".join(
                    (
                        ETATS_LISIBLES[s.etat].capitalize(),
                        *((masquer(a.raison, ctx.valeurs_secretes),) if a else ()),
                    )
                ),
            )
            for s in actives[:6]
            for a in (attentes.get(s.numero),)
        ],
        texte=texte,
        sources=[PLAN],
        lu_le=datetime.now(UTC),
    )


# --- Limites ----------------------------------------------------------------------------


def _duree(e: Enveloppe) -> tuple[str, str]:
    """(« cette semaine », « par semaine ») : la période écoulée et le rythme de la limite."""
    match e.fenetre:
        case Fenetre.HEURE:
            return (
                "cette dernière heure" if e.nb == 1 else f"ces {e.nb} dernières heures"
            ), f"par {e.nb} h"
        case Fenetre.SEMAINE if e.nb == 1:
            return ("cette semaine" if e.ancree else "ces 7 derniers jours"), "par semaine"
        case Fenetre.SEMAINE:
            return f"ces {e.nb} dernières semaines", f"par {e.nb} semaines"
        case Fenetre.MOIS:
            return "ce mois-ci", "par mois"
        case _:
            return "au total", "au total"


def rythme(e: Enveloppe) -> str:
    return _duree(e)[1]


def usage(e: Enveloppe) -> str:
    """« 26,04 $ utilisés sur 25 $ cette semaine »."""
    if e.perimetre is Perimetre.QUOTA_EPUISE:
        return "Forfait épuisé, d'après l'outil de votre fournisseur"
    if e.source is SourceMesure.NON_MESURE:
        return f"Consommation non mesurée, limite de {quantite_fr(e.plafond, e.unite)}"
    modele = f", modèle {e.cible}" if e.cible is not None else ""
    estime = ", estimé" if e.source is SourceMesure.ESTIME else ""
    return (
        f"{quantite_fr(e.consomme, e.unite)} utilisés sur {quantite_fr(e.plafond, e.unite)} "
        f"{_duree(e)[0]}{modele}{estime}"
    )


def phrase(texte: str) -> str:
    return texte[:1].upper() + texte[1:]


def nom_de_limite(e: Enveloppe) -> str:
    return e.acces if e.acces is not None else "Budget du projet"


def _ligne_limite(e: Enveloppe) -> LigneReponse:
    return LigneReponse(
        titre=nom_de_limite(e),
        detail=usage(e),
        alerte="Limite atteinte" if e.atteinte else None,
        code=e.acces is not None,
    )


def suggestion_de_relevement(
    liste: Sequence[Enveloppe], plafonds: PlafondsProjet
) -> SuggestionAction | None:
    """« Double la limite… » pour la première limite atteinte qui s'y prête ; pour un seuil
    d'arrêt, la valeur que l'escalade proposerait."""
    for e in liste:
        if not e.atteinte or e.perimetre is Perimetre.QUOTA_EPUISE:
            continue
        limite = limite_a_relever("", e, plafonds)
        if limite.proposee is None:
            continue
        cible = f"de {e.acces}" if e.acces is not None else "du projet"
        if limite.seuil:
            montant = limite.proposee
            libelle = f"Relève le seuil d'arrêt {cible} à {quantite_fr(montant, e.unite)}"
        else:
            montant, libelle = limite.actuelle * 2, f"Double la limite {cible}"
        try:
            controler_montant(limite, montant, None)
        except RelevementRefuse:
            montant = limite.proposee
            libelle = f"Relève la limite {cible} à {quantite_fr(montant, e.unite)}"
        return SuggestionAction(
            libelle=libelle, action=ReleverLimite(limite=e.cle_sans_periode, montant=montant)
        )
    return None


# --- Pourquoi c'est arrêté ? ------------------------------------------------------------

BOUTONS_ATTENTE = {
    ActionAttente.LEVER_JALON: LienEcran(libelle="Ouvrir le plan", ecran="PLAN"),
    ActionAttente.REPONDRE: LienEcran(libelle="Ouvrir les escalades", ecran="ESCALADES"),
    ActionAttente.REPRENDRE_SESSION: LienEcran(libelle="Ouvrir le plan", ecran="PLAN"),
}


def bouton_d_attente(attente: AttenteProjet) -> LienEcran | None:
    if attente.escalade_id is not None:
        return LienEcran(
            libelle="Répondre à la question", ecran="ESCALADE", cle=str(attente.escalade_id)
        )
    if attente.action is ActionAttente.REPRENDRE_SESSION and attente.sessions:
        numero = attente.sessions[0].numero
        return LienEcran(libelle=f"Ouvrir la session {numero}", ecran="SESSION", cle=numero)
    return BOUTONS_ATTENTE.get(attente.action)


def _qui_attend(attente: AttenteProjet) -> str:
    match attente.etape:
        case "PLANIFICATION":
            return "Le plan attend"
        case "VERIFICATION_FINALE":
            return "La vérification finale attend"
    numeros = [s.numero for s in attente.sessions]
    if len(numeros) == 1:
        return f"La session {numeros[0]} attend"
    return f"Les sessions {', '.join(numeros[:-1])} et {numeros[-1]} attendent"


ATTENDU = {
    ActionAttente.RELEVER_LIMITE: "un accès aux modèles",
    ActionAttente.REPONDRE: "votre réponse",
    ActionAttente.LEVER_JALON: "une action de votre part",
    ActionAttente.REPRENDRE_SESSION: "que vous la repreniez",
}


async def _arret(bd: AsyncSession, ctx: Contexte, projet: Projet) -> ReponseAssistant:
    instant = maintenant()
    if projet.archive_le is not None:
        return ReponseAssistant(
            provenance="CALCUL",
            titre="Le projet est archivé.",
            texte="Rien n'y démarre. Restaurez-le depuis la liste des projets.",
            lu_le=instant,
        )
    if arrete(projet):
        nombre = len(await _passes_en_cours(bd, projet))
        reste = _pluriel(nombre, "passe en cours se termine", "passes en cours se terminent")
        return ReponseAssistant(
            provenance="CALCUL",
            titre="Le projet est à l'arrêt, à votre demande."
            if projet.arret_urgence
            else "Le projet est en pause, à votre demande.",
            texte="Aucune nouvelle passe ne démarre." + (f" {reste}." if nombre else ""),
            suggestion=SuggestionAction(libelle="Reprends le projet", action=Reprendre()),
            sources=[JOURNAL],
            lu_le=instant,
        )
    attente = await attente_du_projet(bd, ctx, projet)
    if attente is None:
        return await _livraison(bd, projet, instant) or await _rien_n_attend(bd, projet, instant)
    donnees, liste = await limites_du_projet(ctx, projet.id, instant)
    par_limite = attente.action is ActionAttente.RELEVER_LIMITE
    atteintes = [
        *(e for e in liste if e.acces is None and e.atteinte),
        *(a.enveloppe for a in arrets(liste)),
    ]
    if par_limite and atteintes:
        lignes = [_ligne_limite(e) for e in atteintes]
        texte: str | None = (
            "Cet accès a atteint sa limite :"
            if len(atteintes) == 1
            else "Ces accès ont atteint leur limite :"
        )
        if any(e.acces is None for e in atteintes):
            texte = "Ces limites sont atteintes :"
    else:
        # La marge ne suffit pas sans que la limite soit atteinte, ou ce n'est pas un accès.
        lignes = [
            LigneReponse(titre=f"Session {s.numero}, {s.nom}", detail=s.raison)
            for s in attente.sessions
        ]
        texte = None if lignes else attente.raison
    reprise = attente.reprise if attente.reprise and attente.reprise > instant else None
    return masquee(
        ctx,
        ReponseAssistant(
            provenance="CALCUL",
            titre=f"{_qui_attend(attente)} {ATTENDU[attente.action]}.",
            texte=texte,
            lignes=lignes,
            reprise=moment_fr(reprise, FUSEAU) if reprise else None,
            suggestion=suggestion_de_relevement(liste, donnees.plafonds) if par_limite else None,
            bouton=None if par_limite else bouton_d_attente(attente),
            sources=[
                *([COUTS] if par_limite else []),
                *(lien_session(s.numero) for s in attente.sessions[:3]),
            ]
            or [PLAN],
            lu_le=instant,
        ),
    )


async def _livraison(bd: AsyncSession, projet: Projet, lu_le: datetime) -> ReponseAssistant | None:
    """Tout est fait et la version attend le porteur (RP-35)."""
    cloture = await bd.scalar(
        select(Cloture)
        .where(
            Cloture.organisation_id == projet.organisation_id,
            Cloture.projet_id == projet.id,
        )
        .order_by(Cloture.numero.desc())
        .limit(1)
    )
    if cloture is None or await _passes_en_cours(bd, projet):
        return None
    if cloture.etat == EtatCloture.EN_ESSAI:
        titre = f"Le projet attend vos essais de la version {cloture.tag}."
        texte = "Suivez le guide de test, puis validez la version ou demandez des corrections."
    elif cloture.etat == EtatCloture.TAG_A_CHOISIR:
        titre = "Le projet attend que vous nommiez la version livrée."
        texte = "Vous pourrez l'essayer ensuite."
    else:
        return None
    return ReponseAssistant(
        provenance="CALCUL",
        titre=titre,
        texte=texte,
        bouton=ECRANS_RESERVES[DecisionReservee.LIVRAISON],
        sources=[JOURNAL],
        lu_le=lu_le,
    )


async def _rien_n_attend(bd: AsyncSession, projet: Projet, lu_le: datetime) -> ReponseAssistant:
    en_cours = await _passes_en_cours(bd, projet)
    if en_cours:
        return ReponseAssistant(
            provenance="CALCUL",
            titre="Rien n'est arrêté : Cadence travaille.",
            lignes=[
                LigneReponse(
                    titre=f"Session {numero}" if numero is not None else "Projet",
                    detail=f"Passe de {type_.lower().replace('_', ' ')} en cours",
                )
                for numero, type_ in en_cours
            ],
            sources=[lien_session(n) for n, _ in en_cours[:3] if n is not None] or [PLAN],
            lu_le=lu_le,
        )
    if projet.etat == "CLOTURE":
        titre, texte = "Le projet est clos.", "Il ne reste rien à faire."
    else:
        titre = "Je ne vois aucune raison d'attente enregistrée."
        texte = (
            "Aucune passe n'est en cours et aucune limite, question ou action n'est notée comme "
            "bloquante. Si cela dure, regardez la fin du Journal."
        )
    return ReponseAssistant(
        provenance="CALCUL", titre=titre, texte=texte, sources=[JOURNAL], lu_le=lu_le
    )


# --- Dépenses ---------------------------------------------------------------------------


async def _depenses(bd: AsyncSession, ctx: Contexte, projet: Projet) -> ReponseAssistant:
    instant = maintenant()
    donnees, liste = await limites_du_projet(ctx, projet.id, instant)
    debut = bornes(Fenetre.MOIS, 1, instant, FUSEAU).debut
    siennes = [d for d in donnees.depenses if not d.autre_projet]
    mois = sum((d.montant_eur for d in siennes if d.instant >= debut), Decimal(0))
    total = sum((d.montant_eur for d in siennes), Decimal(0))
    plafonds = donnees.plafonds
    budget = (
        f", sur un budget de {quantite_fr(plafonds.mensuel_eur, EUR)}"
        if plafonds.mensuel_eur is not None
        else ""
    )
    au_total = (
        f" sur un budget de {quantite_fr(plafonds.total_eur, EUR)}"
        if plafonds.total_eur is not None
        else ""
    )
    par_acces = [e for e in liste if e.acces is not None]
    lues = await lire_lignes(bd, projet.organisation_id, projet.id)
    du_projet = depense(ligne.cout for ligne in lues)
    types = {a.type_acces for a in donnees.plafonds.acces}
    abonnements = TypeAcces.ABONNEMENT in types or du_projet.abonnement
    if total == 0 and types == {TypeAcces.ABONNEMENT}:
        # « 0 € » ferait croire que rien n'a été consommé (RP-8).
        titre = "Aucune dépense en euros : le projet n'utilise que des abonnements."
        texte = (
            f"Consommé depuis le début du projet : {texte_depense(du_projet)}."
            if du_projet.abonnement
            else "Aucune passe n'a encore rien consommé."
        )
    else:
        titre = f"{phrase(quantite_fr(mois, EUR))} ce mois-ci{budget}."
        texte = f"Depuis le début du projet : {quantite_fr(total, EUR)}{au_total}."
    return ReponseAssistant(
        provenance="CALCUL",
        titre=titre,
        texte=texte,
        lignes=[_ligne_limite(e) for e in par_acces],
        suite="Vos abonnements sont comptés à part : ils ne sont pas facturés en plus."
        if abonnements
        else None,
        sources=[COUTS],
        lu_le=instant,
    )


# --- Que dois-je faire ? ----------------------------------------------------------------


async def escalades_ouvertes(bd: AsyncSession, projet: Projet) -> list[Escalade]:
    return list(
        await bd.scalars(
            select(Escalade)
            .where(
                Escalade.organisation_id == projet.organisation_id,
                Escalade.projet_id == projet.id,
                Escalade.etat == "OUVERTE",
            )
            .order_by(Escalade.cree_le, Escalade.id)
        )
    )


async def _a_faire(bd: AsyncSession, ctx: Contexte, projet: Projet) -> ReponseAssistant:
    instant = maintenant()
    ouvertes = await escalades_ouvertes(bd, projet)
    if ouvertes:
        return masquee(
            ctx,
            ReponseAssistant(
                provenance="CALCUL",
                titre=f"{_pluriel(len(ouvertes), 'question attend', 'questions attendent')} "
                "votre réponse.",
                lignes=[LigneReponse(titre=e.question) for e in ouvertes[:5]],
                bouton=lien_escalade(ouvertes[0], "Répondre à la première")
                if len(ouvertes) > 1
                else lien_escalade(ouvertes[0], "Répondre"),
                sources=[ESCALADES],
                lu_le=instant,
            ),
        )
    if arrete(projet):
        return await _arret(bd, ctx, projet)
    attente = await attente_du_projet(bd, ctx, projet)
    if attente is None:
        return await _livraison(bd, projet, instant) or ReponseAssistant(
            provenance="CALCUL",
            titre="Rien ne vous attend.",
            texte="Aucune question n'est ouverte et rien n'est bloqué. Cadence vous préviendra.",
            sources=[ESCALADES],
            lu_le=instant,
        )
    if attente.action is not ActionAttente.RELEVER_LIMITE:
        return await _arret(bd, ctx, projet)
    donnees, liste = await limites_du_projet(ctx, projet.id, instant)
    reprise = attente.reprise if attente.reprise and attente.reprise > instant else None
    return ReponseAssistant(
        provenance="CALCUL",
        titre="Aucune question n'attend votre réponse.",
        texte="Le projet reprendra seul. Pour aller plus vite, relevez la limite d'un accès."
        if reprise
        else "Le projet attend un accès, sans date de reprise connue : relevez une limite ou "
        "ajoutez un accès dans Réglages.",
        reprise=moment_fr(reprise, FUSEAU) if reprise else None,
        suggestion=suggestion_de_relevement(liste, donnees.plafonds),
        sources=[ESCALADES, COUTS],
        lu_le=instant,
    )


# --- Que dois-je répondre à cette question ? ---------------------------------------------

JAMAIS_DE_CLE = "N'écrivez jamais une clé dans cette conversation."


async def choix_de_la_question(
    bd: AsyncSession, ctx: Contexte, escalade: Escalade
) -> ReponseAssistant:
    """Sans modèle : la question, ses choix et la recommandation, tels qu'enregistrés."""
    if escalade.etat != "OUVERTE":
        return ReponseAssistant(
            provenance="CALCUL",
            titre="Cette question a déjà sa réponse.",
            sources=[lien_escalade(escalade)],
            lu_le=datetime.now(UTC),
        )
    numero = (
        await bd.scalar(select(Session.numero).where(Session.id == escalade.session_id))
        if escalade.session_id is not None
        else None
    )
    return masquee(
        ctx,
        ReponseAssistant(
            provenance="CALCUL",
            titre=escalade.question,
            texte=escalade.contexte,
            lignes=[
                LigneReponse(titre=f"{lettre}. {option}")
                for lettre, option in zip(
                    "ABCDEFGHIJ", (str(o) for o in escalade.options), strict=False
                )
            ],
            suite=(
                f"Recommandation enregistrée : {escalade.recommandation}. "
                if escalade.recommandation
                else ""
            )
            + "La décision vous revient : répondez dans l'écran, je ne le fais pas à votre place.",
            avertissement=JAMAIS_DE_CLE if escalade.categorie == "SECRET_OU_ACCES" else None,
            sources=[lien_escalade(escalade), *([lien_session(numero)] if numero else [])],
            lu_le=datetime.now(UTC),
        ),
    )


def masquee(ctx: Contexte, reponse: ReponseAssistant) -> ReponseAssistant:
    return masquer_modele(reponse, ctx.valeurs_secretes)
