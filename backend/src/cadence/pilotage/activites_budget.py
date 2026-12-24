"""Activité `etat_budget` : plafonds, consommation, estimations et seuils d'un projet.

Lit en base les plafonds du projet (`projet`, `acces`), ses dépenses (`cout`), le coût des
passes terminées (`passe`) et les seuils déjà signalés (journal `evenement`), puis applique
les règles pures de `cadence.domaine.budgets`. Le résultat est consigné dans l'historique
de Temporal : `ProjetWorkflow` le rejoue sans relire la base.

Les seuils déjà signalés sont relus dans le journal (événements `budget.seuil_franchi` et
`budget.seuil_retabli`) plutôt que gardés en mémoire du seul workflow : un nouveau
`ProjetWorkflow` du même projet ne réescalade pas un seuil déjà signalé.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Protocol
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.exceptions import ApplicationError

from cadence.domaine.budgets import (
    CENT,
    Acces,
    BesoinPasse,
    BudgetInvalide,
    CoutPasse,
    Depense,
    Enveloppe,
    Estimation,
    Etalon,
    Fenetre,
    GrilleTarifaire,
    LimiteQuota,
    ModeQuota,
    PlafondsProjet,
    ReleveForfait,
    SignalementQuota,
    TexteEscaladeBudget,
    TypeAcces,
    arrets,
    enveloppes,
    estimer,
    marges_insuffisantes,
    prochaine_reprise,
    seuils_franchis,
    texte_escalade,
    texte_marge,
    variation_seuils,
    verifier_plafonds,
)
from cadence.domaine.etats.modele import TypePasse
from cadence.notifications.masquage import masquer
from cadence.persistance.modeles import Acces as AccesBd
from cadence.persistance.modeles import Cout, Evenement, Passe, Projet, Session
from cadence.persistance.modeles import ReleveForfait as ReleveBd
from cadence.pilotage.commandes import lire_commandes
from cadence.pilotage.types import (
    AlerteBudget,
    ChoixModele,
    DemandeSelection,
    EtatBudget,
    LectureBudget,
    MouvementAcces,
    Prevision,
)

EVENEMENT_SEUIL_FRANCHI = "budget.seuil_franchi"
EVENEMENT_SEUIL_RETABLI = "budget.seuil_retabli"
EVENEMENT_QUOTA_EPUISE = "acces.quota_epuise"
"""Quota d'un abonnement épuisé, signalé par la CLI d'une passe (session 20)."""
EVENEMENT_ACCES_ARRETE = "acces.arrete"
"""Seuil d'arrêt atteint ou quota épuisé : l'accès ne lance plus rien (session 30)."""
EVENEMENT_ACCES_REPRIS = "acces.repris"
"""L'accès arrêté peut de nouveau lancer des passes (session 30)."""


FENETRE_SIGNALEMENTS = timedelta(days=45)
"""Signalements de quota épuisé relus : une reprise annoncée dépasse rarement un mois
(allocation mensuelle) ; au-delà, ils sont échus."""


def _date(valeur: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(valeur)) if valeur else None
    except ValueError:
        return None


def _instant(valeur: Any) -> datetime | None:
    """Instant d'un événement ; sans fuseau, il n'est pas comparable : ignoré."""
    lu = _date(valeur)
    return lu if lu is not None and lu.tzinfo is not None else None


class BudgetIncoherent(ApplicationError):
    """Réglage de budget refusé par le domaine : relancer n'y changerait rien."""

    def __init__(self, message: str) -> None:
        super().__init__(message, type="BudgetIncoherent", non_retryable=True)


def acces_du_domaine(ligne: AccesBd) -> Acces:
    return Acces(
        nom=ligne.nom,
        type_acces=TypeAcces(ligne.type_acces),
        fournisseur=ligne.fournisseur,
        modeles=frozenset(ligne.modeles),
        plafond_mensuel_eur=ligne.plafond_mensuel_eur,
        quotas=tuple(quota_du_json(q) for q in ligne.quotas),
        # Non posé tant que la ligne n'est pas en base (valeur par défaut du serveur).
        arret_pct=ligne.arret_pct if ligne.arret_pct is not None else CENT,
    )


def quota_du_json(q: Mapping[str, Any]) -> LimiteQuota:
    """Une limite de `acces.quotas`. Les champs de la session 30 sont facultatifs : une limite
    enregistrée avant garde exactement son effet."""
    limite, etalon = q.get("limite"), q.get("etalon")
    return LimiteQuota(
        unite=str(q.get("unite") or ""),
        limite=Decimal(str(limite)) if limite is not None else None,
        fenetre=Fenetre(q.get("fenetre", Fenetre.MOIS.value)),
        nb=int(q.get("nb", 1)),
        mode=ModeQuota(q.get("mode") or ModeQuota.QUANTITE.value),
        arret=Decimal(str(q["arret"])) if q.get("arret") is not None else CENT,
        ancre=_date(q.get("ancre")),
        modele=q.get("modele") or None,
        etalon=Etalon(Decimal(str(etalon["taux"])), datetime.fromisoformat(etalon["instant"]))
        if etalon
        else None,
    )


async def lire_plafonds(bd: AsyncSession, organisation_id: Any, projet_id: Any) -> PlafondsProjet:
    projet = await bd.scalar(
        select(Projet).where(Projet.id == projet_id, Projet.organisation_id == organisation_id)
    )
    if projet is None:
        raise BudgetIncoherent(f"projet {projet_id} introuvable")
    lignes = await bd.scalars(
        select(AccesBd)
        .where(AccesBd.organisation_id == organisation_id, AccesBd.projet_id == projet_id)
        .order_by(AccesBd.nom)
    )
    plafonds = PlafondsProjet(
        total_eur=projet.budget_total_eur,
        mensuel_eur=projet.budget_mensuel_eur,
        passe_eur=projet.plafond_passe_eur,
        seuils=tuple(Decimal(s) for s in projet.seuils_alerte),
        acces=tuple(acces_du_domaine(a) for a in lignes),
    )
    try:
        verifier_plafonds(plafonds)
    except BudgetInvalide as erreur:
        raise BudgetIncoherent(str(erreur)) from None
    return plafonds


@dataclass(frozen=True)
class DonneesBudget:
    """Ce que le budget d'un projet lit en base (noms d'accès masqués)."""

    plafonds: PlafondsProjet
    depenses: list[Depense]
    historique: list[CoutPasse]
    signalements: list[SignalementQuota]
    signales: frozenset[str]
    releves: list[ReleveForfait] = field(default_factory=list)
    arretes: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    """Accès dont l'arrêt est au journal, sans reprise depuis : clé → données."""


class Selection(Protocol):
    """Sélection du modèle prévu d'une session (`ActivitesSelection`, session 21)."""

    async def prevoir(
        self, demande: DemandeSelection, donnees: DonneesBudget, liste: Sequence[Enveloppe]
    ) -> ChoixModele: ...


class ActivitesBudget:
    def __init__(
        self,
        fabrique: async_sessionmaker[AsyncSession],
        grille: GrilleTarifaire,
        secrets: Sequence[str] = (),
    ) -> None:
        self.fabrique = fabrique
        self.grille = grille
        self.secrets = tuple(secrets)
        self.selection: Selection | None = None
        """Posée par `ActivitesSelection` ; sans elle, aucune passe n'a de modèle prévu."""

    def _masquer(self, texte: str) -> str:
        return masquer(texte, self.secrets)

    async def lire(
        self, organisation_id: Any, projet_id: Any, maintenant: datetime
    ) -> DonneesBudget:
        """Plafonds, dépenses, coûts des passes, signalements de quota et seuils signalés.

        Partagé par `etat_budget` et la sélection des modèles (`choisir_modele`, session 21).
        """
        org = organisation_id
        async with self.fabrique() as bd:
            plafonds = await lire_plafonds(bd, org, projet_id)
            # Noms d'accès masqués dès l'entrée (défense en profondeur, comme les escalades) :
            # clés des seuils, textes et journal en dérivent, le dédoublonnage reste cohérent.
            plafonds = replace(
                plafonds, acces=tuple(replace(a, nom=self._masquer(a.nom)) for a in plafonds.acces)
            )
            depenses = [
                Depense(
                    instant,
                    montant,
                    self._masquer(nom_acces) if nom_acces is not None else None,
                    quantite,
                    unite,
                    modele,
                    source == "MESURE",
                )
                for (
                    instant,
                    montant,
                    nom_acces,
                    quantite,
                    unite,
                    modele,
                    source,
                ) in await bd.execute(
                    select(
                        Cout.cree_le,
                        Cout.montant_eur,
                        AccesBd.nom,
                        Cout.quantite,
                        Cout.unite,
                        Cout.modele,
                        Cout.source,
                    )
                    .outerjoin(AccesBd, AccesBd.id == Cout.acces_id)
                    .where(Cout.organisation_id == org, Cout.projet_id == projet_id)
                )
            ]
            historique = [
                CoutPasse(TypePasse(type_), str((cr or {}).get("agent")), cout)
                for type_, cr, cout in await bd.execute(
                    select(Passe.type, Passe.compte_rendu, Passe.cout_eur)
                    .join(Session, Session.id == Passe.session_id)
                    .where(
                        Passe.organisation_id == org,
                        Session.projet_id == projet_id,
                        Passe.cout_eur.is_not(None),
                        Passe.etat != "EN_COURS",
                    )
                )
            ]
            signalements = [
                SignalementQuota(
                    acces=self._masquer(str(donnees["acces"])),
                    instant=_instant(donnees.get("horodatage")) or cree_le,
                    reprise=_instant(donnees.get("reprise")),
                    message=str(donnees.get("message") or ""),
                    modele=donnees.get("modele"),
                    famille=donnees.get("famille"),
                    fenetre=Fenetre(donnees["fenetre"]) if donnees.get("fenetre") else None,
                    nb=int(donnees.get("nb") or 1),
                    forfait=bool(donnees.get("forfait")),
                )
                for cree_le, donnees in await bd.execute(
                    select(Evenement.cree_le, Evenement.donnees)
                    .where(
                        Evenement.organisation_id == org,
                        Evenement.projet_id == projet_id,
                        Evenement.type == EVENEMENT_QUOTA_EPUISE,
                        Evenement.cree_le > maintenant - FENETRE_SIGNALEMENTS,
                    )
                    .order_by(Evenement.id)
                )
                if donnees.get("acces")
            ]
            signales: set[str] = set()
            for type_, donnees in await bd.execute(
                select(Evenement.type, Evenement.donnees)
                .where(
                    Evenement.organisation_id == org,
                    Evenement.projet_id == projet_id,
                    Evenement.type.in_((EVENEMENT_SEUIL_FRANCHI, EVENEMENT_SEUIL_RETABLI)),
                )
                .order_by(Evenement.id)
            ):
                cle = str(donnees.get("cle"))
                if type_ == EVENEMENT_SEUIL_FRANCHI:
                    signales.add(cle)
                else:
                    signales.discard(cle)

            releves = [
                ReleveForfait(
                    acces=self._masquer(nom),
                    fenetre=Fenetre(r.fenetre),
                    nb=r.nb,
                    taux=r.taux,
                    instant=r.releve_le,
                    reinitialisation=r.reinitialisation,
                    famille=r.famille,
                )
                for r, nom in await bd.execute(
                    select(ReleveBd, AccesBd.nom)
                    .join(AccesBd, AccesBd.id == ReleveBd.acces_id)
                    .where(
                        ReleveBd.organisation_id == org,
                        ReleveBd.projet_id == projet_id,
                        ReleveBd.releve_le > maintenant - FENETRE_SIGNALEMENTS,
                    )
                )
            ]
            arretes: dict[str, Mapping[str, Any]] = {}
            for type_, donnees in await bd.execute(
                select(Evenement.type, Evenement.donnees)
                .where(
                    Evenement.organisation_id == org,
                    Evenement.projet_id == projet_id,
                    Evenement.type.in_((EVENEMENT_ACCES_ARRETE, EVENEMENT_ACCES_REPRIS)),
                )
                .order_by(Evenement.id)
            ):
                cle = str(donnees.get("cle"))
                if type_ == EVENEMENT_ACCES_ARRETE:
                    arretes[cle] = donnees
                else:
                    arretes.pop(cle, None)

        return DonneesBudget(
            plafonds, depenses, historique, signalements, frozenset(signales), releves, arretes
        )

    @activity.defn(name="etat_budget")
    async def etat_budget(self, lecture: LectureBudget) -> EtatBudget:
        donnees = await self.lire(lecture.organisation_id, lecture.projet_id, lecture.maintenant)
        async with self.fabrique() as bd:
            commandes = await lire_commandes(
                bd, lecture.organisation_id, lecture.projet_id, lecture.maintenant
            )
        plafonds, depenses, historique = donnees.plafonds, donnees.depenses, donnees.historique
        signalements, signales = donnees.signalements, set(donnees.signales)
        fuseau = ZoneInfo(lecture.fuseau)
        liste = enveloppes(
            plafonds, depenses, lecture.maintenant, fuseau, signalements, donnees.releves
        )
        estimations: dict[str, Estimation] = {}
        acces_des_sessions: dict[str, str] = {}
        modeles_prevus: dict[str, str | None] = {}
        for prevision in lecture.previsions:
            choix = await self._modele_prevu(lecture, prevision, donnees, liste)
            modele = choix.modele if choix is not None else None
            modeles_prevus[prevision.numero] = modele
            estimations[prevision.numero] = estimer(
                prevision.type_passe,
                modele,
                historique,
                self.grille.defaut_du_modele(modele),
                self.grille.cout_defaut_passe_eur,
            )
            # L'accès est celui du couple (accès, modèle) retenu par la sélection : un même
            # modèle peut être servi par deux accès de types différents (session 21).
            if choix is not None and choix.acces is not None:
                acces_des_sessions[prevision.numero] = choix.acces
        franchis = seuils_franchis(liste, plafonds.seuils)
        marges = marges_insuffisantes(
            liste,
            (
                BesoinPasse(n, acces_des_sessions.get(n), e.montant_eur, modeles_prevus.get(n))
                for n, e in sorted(estimations.items())
            ),
        )
        # Seuils et marges partagent le journal : une seule escalade par clé, jamais deux.
        nouveaux = {f.cle for f in variation_seuils(franchis, signales).nouveaux}
        courants = {f.cle for f in franchis} | {m.cle for m in marges}
        quand, ou = lecture.maintenant, fuseau
        alertes = tuple(
            self._alerte(
                f.cle,
                texte_escalade(f, liste, plafonds.acces, quand, ou),
                f.enveloppe,
                f"{f.seuil.normalize():f}",
            )
            for f in franchis
            if f.cle in nouveaux
        ) + tuple(
            self._alerte(
                m.cle,
                texte_marge(m, liste, plafonds.acces, quand, ou),
                m.enveloppe,
                "marge",
                {"sessions": ", ".join(m.numeros)},
            )
            for m in marges
            if m.cle not in signales
        )
        return EtatBudget(
            enveloppes=liste,
            acces=plafonds.acces,
            plafond_passe_eur=plafonds.passe_eur,
            estimations=estimations,
            acces_des_sessions=acces_des_sessions,
            modeles_prevus=modeles_prevus,
            alertes=alertes,
            retablis=tuple(sorted(signales - courants)),
            mouvements=self._mouvements(donnees.arretes, liste),
            reprise=prochaine_reprise(liste, lecture.maintenant),
            refus_sans_repetition=True,
            commandes=commandes,
        )

    def _mouvements(
        self, arretes: Mapping[str, Mapping[str, Any]], liste: Sequence[Enveloppe]
    ) -> tuple[MouvementAcces, ...]:
        """Arrêts et reprises d'accès pas encore au journal (relu, comme pour les seuils : un
        worker redémarré ou un nouveau `ProjetWorkflow` ne les répète pas). Un arrêt dont la
        cause ou l'heure de reprise change est journalisé de nouveau."""
        mouvements: list[MouvementAcces] = []
        courants = {a.cle: a for a in arrets(liste)}
        for cle, donnees in sorted(arretes.items()):
            if cle not in courants:
                mouvements.append(
                    MouvementAcces(
                        EVENEMENT_ACCES_REPRIS,
                        {
                            "cle": cle,
                            "acces": str(donnees.get("acces") or ""),
                            "modele": donnees.get("modele"),
                        },
                    )
                )
        for cle, arret in sorted(courants.items()):
            e = arret.enveloppe
            reprise = arret.reprise.isoformat() if arret.reprise is not None else None
            connu = arretes.get(cle)
            if (
                connu is not None
                and connu.get("enveloppe") == e.cle
                and connu.get("reprise") == reprise
            ):
                continue
            mouvements.append(
                MouvementAcces(
                    EVENEMENT_ACCES_ARRETE,
                    {
                        "cle": cle,
                        "acces": arret.acces,
                        "modele": arret.cible,
                        "enveloppe": e.cle,
                        "motif": self._masquer(e.libelle),
                        "consomme": f"{e.consomme:f}",
                        "limite": f"{e.limite:f}",
                        "arret": f"{e.arret.normalize():f}",
                        "unite": e.unite,
                        "source": e.source.value,
                        "reprise": reprise,
                    },
                )
            )
        return tuple(mouvements)

    async def _modele_prevu(
        self,
        lecture: LectureBudget,
        prevision: Prevision,
        donnees: DonneesBudget,
        liste: Sequence[Enveloppe],
    ) -> ChoixModele | None:
        """Choix que la sélection ferait pour la prochaine passe (même règle qu'au
        lancement) : il fixe l'accès consommé et l'estimation (§ 3.9)."""
        if self.selection is None:
            return None
        choix = await self.selection.prevoir(
            DemandeSelection(
                projet_id=lecture.projet_id,
                organisation_id=lecture.organisation_id,
                session_numero=prevision.numero,
                type_passe=prevision.type_passe,
                instant=lecture.maintenant,
                fuseau=lecture.fuseau,
                adaptateur_projet=lecture.adaptateur_projet,
                contexte=prevision.contexte,
            ),
            donnees,
            liste,
        )
        return choix

    def _alerte(
        self,
        cle: str,
        texte: TexteEscaladeBudget,
        enveloppe: Enveloppe,
        seuil: str,
        autres: dict[str, str] | None = None,
    ) -> AlerteBudget:
        """Alerte à journaliser et escalader ; données du journal masquées (R3)."""
        donnees = {
            "cle": cle,
            "perimetre": enveloppe.perimetre.value,
            "acces": enveloppe.acces or "",
            "periode": enveloppe.periode,
            "seuil": seuil,
            "consomme": f"{enveloppe.consomme:f}",
            "limite": f"{enveloppe.limite:f}",
            "unite": enveloppe.unite,
            **(autres or {}),
        }
        return AlerteBudget(
            cle=cle,
            texte=texte,
            donnees={k: self._masquer(v) for k, v in donnees.items()},
        )

    def toutes(self) -> list[Any]:
        return [self.etat_budget]
