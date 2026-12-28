"""Activités Temporal des escalades : base, fichier de décision et courriels (`spec` § 2.6, 2.8).

Mêmes règles que `pilotage.activites` : identifiants fixés par le workflow, insertions
`ON CONFLICT DO NOTHING`, mises à jour en valeurs absolues. Les relances de Temporal
couvrent les pannes passagères (base, serveur SMTP) ; aucune boucle de relance ici.

Un courriel déjà parti ne peut pas être « annulé » : si l'activité d'envoi est rejouée
après l'envoi, le courriel peut partir deux fois, avec le même `Message-ID` (doublon
reconnaissable). L'événement `notification.envoyee` n'est, lui, écrit qu'une fois.
"""

import logging
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity

from cadence.catalogue.annonces import par_importance, phrase
from cadence.catalogue.usages import usages, utilisateurs
from cadence.config import Configuration
from cadence.domaine.budgets import BudgetInvalide
from cadence.domaine.escalades import (
    RELANCES,
    EtatEscalade,
    ModeEnvoi,
    chemin_decision,
    mode_envoi,
    options_lettrees,
    prochain_recapitulatif,
    regle,
)
from cadence.domaine.etats.modele import CategorieEscalade
from cadence.domaine.limites import Relevement
from cadence.domaine.notifications import (
    COURRIEL,
    ISSUE_GITHUB,
    MOBILE,
    WEBHOOK,
    Abonnement,
    canaux_retenus,
)
from cadence.domaine.selection import niveau_projet_accepte
from cadence.github.depot import Depot
from cadence.github.journal import Verrou
from cadence.notifications.canaux import Canal, Message
from cadence.notifications.courriel import Courriel, Notifieur
from cadence.notifications.gabarits import (
    FicheDecision,
    FicheEscalade,
    formater_instant,
    rendre_attente,
    rendre_court,
    rendre_decision,
    rendre_escalade,
    rendre_groupe,
    rendre_jalon,
    rendre_modeles_menaces,
    rendre_recapitulatif,
    rendre_relance,
)
from cadence.notifications.masquage import masquer
from cadence.observabilite import metriques
from cadence.persistance.identifiants import uuid7_derive
from cadence.persistance.modeles import (
    AbonnementNotif,
    AnnonceModele,
    Decision,
    Escalade,
    Evenement,
    Jalon,
    Projet,
    Session,
    SessionJalon,
)
from cadence.pilotage.activites import DonneeIntrouvable
from cadence.pilotage.activites_veille import annonces_du_recapitulatif, annonces_urgentes
from cadence.pilotage.commandes import projet_archive
from cadence.pilotage.limites import relever
from cadence.pilotage.regles import en_json
from cadence.pilotage.types import (
    ACTEUR_ORCHESTRATEUR,
    AnnonceAttente,
    AnnonceJalons,
    AnnulationEscalade,
    DemandeInstantRecapitulatif,
    DemandeMenaces,
    DemandeRecapitulatif,
    EcritureDecision,
    EcritureEscalade,
    EcritureFichierDecision,
    EntreeEscalade,
    FichierDecision,
    NotificationEscalade,
    ReponseEcartee,
)

SANS_SESSION = "Aucune session en particulier : la question porte sur le projet."


VARIABLES_CANAUX = {
    MOBILE: "CADENCE_NOTIF_MOBILE_URL",
    WEBHOOK: "CADENCE_NOTIF_WEBHOOK_URL",
}
journal = logging.getLogger(__name__)

LigneEscalade = tuple[Escalade, str | None, str | None]
"""Une escalade, avec le numéro et le nom de sa session s'il y en a une."""

CATEGORIE_MODELES = CategorieEscalade.SECRET_OU_ACCES.value
"""Changements de modèles (session 32) : ils concernent les accès, donc leurs canaux."""

OUVERTURE = "ouverture"
LIMITE_RELEVEE = "limite.relevee"
LIMITE_NON_RELEVEE = "limite.non_relevee"


@dataclass(frozen=True)
class Envoi:
    """Une notification prête à partir sur ses canaux (textes déjà masqués)."""

    evenement_id: uuid.UUID
    organisation_id: uuid.UUID
    projet_id: uuid.UUID
    session_id: Any
    horodatage: datetime
    sujet: str
    corps: str
    court: str
    """Texte court des canaux instantanés (Slack, Teams, ntfy) : sujet et lien direct."""
    donnees: dict[str, Any]
    urgent: bool = False
    escalade_id: uuid.UUID | None = None
    """Ouverture d'une escalade : seule notification qui ouvre une issue GitHub."""
    depot: str | None = None


@dataclass(frozen=True)
class ParametresCourriel:
    """Ce que les courriels ont besoin de connaître de la configuration, sans plus."""

    lien_tableau_de_bord: str
    destinataire_defaut: str | None = None
    secrets: tuple[str, ...] = ()

    @classmethod
    def depuis(cls, configuration: Configuration) -> "ParametresCourriel":
        return cls(
            lien_tableau_de_bord=configuration.dashboard_url.rstrip("/"),
            destinataire_defaut=configuration.email_to,
            secrets=configuration.valeurs_secretes(),
        )

    def lien_escalade(self, escalade_id: uuid.UUID) -> str:
        return f"{self.lien_tableau_de_bord}/escalades/{escalade_id}"

    @property
    def lien_plan(self) -> str:
        return f"{self.lien_tableau_de_bord}/plan/approbation"

    @property
    def lien_modeles(self) -> str:
        return f"{self.lien_tableau_de_bord.rstrip('/')}/agents"

    @property
    def lien_escalades(self) -> str:
        return f"{self.lien_tableau_de_bord}/escalades"


def libelle_session(numero: str | None, nom: str | None) -> str | None:
    if numero is None:
        return None
    return f"{numero} — {nom}" if nom else numero


async def _session_id(
    bd: AsyncSession, organisation_id: Any, projet_id: Any, numero: str | None
) -> Any:
    if numero is None:
        return None
    session_id = await bd.scalar(
        select(Session.id).where(
            Session.organisation_id == organisation_id,
            Session.projet_id == projet_id,
            Session.numero == numero,
        )
    )
    if session_id is None:
        raise DonneeIntrouvable(f"session {numero} introuvable dans le projet {projet_id}")
    return session_id


async def _evenement(
    bd: AsyncSession,
    evenement_id: uuid.UUID,
    organisation_id: uuid.UUID,
    projet_id: uuid.UUID,
    session_id: Any,
    type_evenement: str,
    acteur: str,
    horodatage: datetime,
    donnees: dict[str, Any],
) -> None:
    await bd.execute(
        insert(Evenement)
        .values(
            id=evenement_id,
            organisation_id=organisation_id,
            projet_id=projet_id,
            session_id=session_id,
            type=type_evenement,
            acteur=acteur,
            donnees={**en_json(donnees), "horodatage": horodatage.isoformat()},
        )
        .on_conflict_do_nothing(index_elements=[Evenement.id])
    )


class ActivitesEscalade:
    """Escalades en base, fichiers de décision dans le dépôt, courriels au porteur."""

    def __init__(
        self,
        fabrique: async_sessionmaker[AsyncSession],
        depots: Callable[[str], Depot],
        notifieur: Notifieur,
        parametres: ParametresCourriel,
        verrou: Verrou | None = None,
        canaux: Mapping[str, Canal] | None = None,
    ) -> None:
        self.canaux = dict(canaux or {})
        """Canaux Apprise (Slack ou Teams, ntfy) réglés au déploiement (session 25)."""
        self.fabrique = fabrique
        self.depots = depots
        """Le dépôt d'un projet, d'après son nom `owner/repo`."""
        self.verrou = verrou
        self.notifieur = notifieur
        self.parametres = parametres

    def _masquer(self, texte: str) -> str:
        """Toute donnée venue d'un agent ou du porteur passe ici avant d'être écrite."""
        return masquer(texte, self.parametres.secrets)

    def _masquer_ou_rien(self, texte: str | None) -> str | None:
        return None if texte is None else self._masquer(texte)

    # --- Base --------------------------------------------------------------------------

    @activity.defn(name="creer_escalade")
    async def creer_escalade(self, ecriture: EcritureEscalade) -> None:
        e = ecriture.escalade
        async with self.fabrique() as bd, bd.begin():
            session_id = await _session_id(bd, e.organisation_id, e.projet_id, e.session_numero)
            await bd.execute(
                insert(Escalade)
                .values(
                    id=e.escalade_id,
                    organisation_id=e.organisation_id,
                    projet_id=e.projet_id,
                    session_id=session_id,
                    categorie=e.categorie.value,
                    # Masqués dès l'écriture en base : l'écran, l'export du journal et
                    # le récapitulatif relisent ces colonnes.
                    question=self._masquer(e.question),
                    contexte=self._masquer(e.contexte),
                    bloque=self._masquer(e.bloque),
                    options=[self._masquer(o) for o in e.options],
                    recommandation=self._masquer_ou_rien(e.recommandation),
                    echeance=ecriture.cree_le + e.echeance,
                )
                .on_conflict_do_nothing(index_elements=[Escalade.id])
            )
            await _evenement(
                bd,
                ecriture.evenement_id,
                e.organisation_id,
                e.projet_id,
                session_id,
                "escalade.creee",
                ACTEUR_ORCHESTRATEUR,
                ecriture.cree_le,
                {
                    "escalade": e.escalade_id,
                    "categorie": e.categorie.value,
                    "question": self._masquer(e.question),
                    "envoi": ecriture.envoi,
                },
            )

    @activity.defn(name="consigner_decision")
    async def consigner_decision(self, ecriture: EcritureDecision) -> None:
        """RG-11 : escalade répondue, décision (fichier et commit) et événement, ensemble."""
        e = ecriture.escalade
        async with self.fabrique() as bd, bd.begin():
            session_id = await _session_id(bd, e.organisation_id, e.projet_id, e.session_numero)
            await bd.execute(
                update(Escalade)
                .where(
                    Escalade.id == e.escalade_id,
                    Escalade.organisation_id == e.organisation_id,
                )
                .values(
                    etat=EtatEscalade.REPONDUE.value,
                    reponse=self._masquer(ecriture.reponse),
                    repondu_par=ecriture.auteur,
                    repondu_le=ecriture.horodatage,
                    reponse_en_attente=None,
                )
            )
            await bd.execute(
                insert(Decision)
                .values(
                    id=ecriture.decision_id,
                    organisation_id=e.organisation_id,
                    escalade_id=e.escalade_id,
                    fichier_adr=ecriture.fichier.chemin,
                    commit_sha=ecriture.fichier.commit,
                )
                .on_conflict_do_nothing(index_elements=[Decision.escalade_id])
            )
            await _evenement(
                bd,
                ecriture.evenement_id,
                e.organisation_id,
                e.projet_id,
                session_id,
                "decision.consignee",
                ecriture.auteur,
                ecriture.horodatage,
                {
                    "escalade": e.escalade_id,
                    "decision": self._masquer(ecriture.reponse),
                    "fichier": ecriture.fichier.chemin,
                    "commit": ecriture.fichier.commit,
                },
            )
            if niveau_projet_accepte(ecriture.reponse):
                # Même transaction que la décision (RG-11) : le réglage n'existe que consigné.
                await bd.execute(
                    update(Projet)
                    .where(Projet.id == e.projet_id, Projet.organisation_id == e.organisation_id)
                    .values(
                        niveau_inferieur_accepte_le=ecriture.horodatage,
                        niveau_inferieur_accepte_par=ecriture.auteur,
                    )
                )
                await _evenement(
                    bd,
                    uuid7_derive(ecriture.evenement_id, "niveau-projet"),
                    e.organisation_id,
                    e.projet_id,
                    None,
                    "projet.niveau_inferieur_accepte",
                    ecriture.auteur,
                    ecriture.horodatage,
                    {"escalade": e.escalade_id, "fichier": ecriture.fichier.chemin},
                )
            if ecriture.relevement is not None:
                await self._relever(bd, ecriture, ecriture.relevement)

    async def _relever(
        self, bd: AsyncSession, ecriture: EcritureDecision, relevement: Relevement
    ) -> None:
        """Nouvelle limite confirmée par le porteur (RP-23), avec la décision ou pas du tout. Une
        limite devenue impossible (retirée ou contredite dans Réglages depuis la saisie) n'est pas
        relevée : la décision reste, le journal dit pourquoi et l'API le répète au porteur."""
        e = ecriture.escalade
        donnees = {
            "escalade": e.escalade_id,
            "acces": self._masquer(relevement.acces) if relevement.acces else None,
            "modele": relevement.modele,
            "perimetre": relevement.perimetre.value,
            "reglage": "seuil d'arrêt" if relevement.seuil else "limite",
            "unite": relevement.unite,
            "apres": f"{relevement.apres:f}",
        }
        try:
            async with bd.begin_nested():
                avant = await relever(
                    bd, e.organisation_id, e.projet_id, relevement, ecriture.horodatage
                )
        except BudgetInvalide as refus:
            type_, suite = LIMITE_NON_RELEVEE, {"motif": self._masquer(str(refus))}
        else:
            if avant is None:
                return  # déjà aussi haute : activité rejouée, ou Réglages l'a devancée
            type_, suite = LIMITE_RELEVEE, {"avant": f"{avant:f}"}
        await _evenement(
            bd,
            uuid7_derive(ecriture.evenement_id, "limite"),
            e.organisation_id,
            e.projet_id,
            None,
            type_,
            ecriture.auteur,
            ecriture.horodatage,
            {**donnees, **suite},
        )

    @activity.defn(name="ecarter_reponse")
    async def ecarter_reponse(self, ecartee: ReponseEcartee) -> None:
        """Réponse enregistrée worker arrêté, refusée à son retour (RL-16) : la question reste
        posée et le porteur lit pourquoi, au lieu d'attendre un effet qui ne viendra pas."""
        motif = self._masquer(ecartee.motif)
        async with self.fabrique() as bd, bd.begin():
            escalade = await bd.scalar(
                select(Escalade)
                .where(
                    Escalade.id == ecartee.escalade_id,
                    Escalade.organisation_id == ecartee.organisation_id,
                )
                .with_for_update()
            )
            if escalade is None:
                raise DonneeIntrouvable(f"escalade {ecartee.escalade_id} introuvable")
            escalade.reponse_en_attente = {
                **(escalade.reponse_en_attente or {}),
                "id": ecartee.transmission_id,
                "auteur": ecartee.auteur,
                "ecartee": motif,
            }
            await _evenement(
                bd,
                ecartee.evenement_id,
                ecartee.organisation_id,
                ecartee.projet_id,
                escalade.session_id,
                "escalade.reponse_ecartee",
                ecartee.auteur,
                ecartee.horodatage,
                {"escalade": ecartee.escalade_id, "motif": motif},
            )

    @activity.defn(name="annuler_escalade")
    async def annuler_escalade(self, annulation: AnnulationEscalade) -> None:
        """Escalade devenue sans objet (session terminée ou abandonnée) : `ANNULEE`."""
        async with self.fabrique() as bd, bd.begin():
            session_id = await _session_id(
                bd, annulation.organisation_id, annulation.projet_id, annulation.session_numero
            )
            await bd.execute(
                update(Escalade)
                .where(
                    Escalade.id == annulation.escalade_id,
                    Escalade.organisation_id == annulation.organisation_id,
                    Escalade.etat == EtatEscalade.OUVERTE.value,
                )
                .values(etat=EtatEscalade.ANNULEE.value)
            )
            await _evenement(
                bd,
                annulation.evenement_id,
                annulation.organisation_id,
                annulation.projet_id,
                session_id,
                "escalade.annulee",
                ACTEUR_ORCHESTRATEUR,
                annulation.horodatage,
                {"escalade": annulation.escalade_id, "motif": self._masquer(annulation.motif)},
            )

    # --- Dépôt -------------------------------------------------------------------------

    @activity.defn(name="ecrire_decision")
    async def ecrire_decision(self, ecriture: EcritureFichierDecision) -> FichierDecision:
        """Écrit la décision sur `main`, sous le verrou du projet s'il y en a un (`spec` § 3.6)."""
        if self.verrou is None:
            return await self._ecrire_decision(ecriture)
        async with self.verrou.tenir(ecriture.escalade.projet_id):
            return await self._ecrire_decision(ecriture)

    async def _ecrire_decision(self, ecriture: EcritureFichierDecision) -> FichierDecision:
        async with self.fabrique() as bd:
            nom_depot = await bd.scalar(
                select(Projet.depot).where(Projet.id == ecriture.escalade.projet_id)
            )
        if nom_depot is None:
            raise DonneeIntrouvable(f"projet {ecriture.escalade.projet_id} introuvable")
        depot = self.depots(nom_depot)
        """Écrit `decisions/AAAA-MM-JJ-titre.md` sur `main` (faux dépôt jusqu'à la session 14).

        Idempotent : un fichier qui porte déjà l'identifiant de l'escalade est réutilisé.
        """
        e = ecriture.escalade
        texte = self._masquer(ecriture.decision)
        marque = f"`{e.escalade_id}`"
        existants = await depot.lire_dossier_main("decisions")
        for chemin, contenu in sorted(existants.items()):
            if marque in contenu:
                commit = await depot.ecrire_sur_main(chemin, contenu, f"[DECISION] {chemin}")
                return FichierDecision(chemin, commit, texte)
        async with self.fabrique() as bd:
            projet = await self._nom_projet(bd, e.projet_id)
        fuseau = e.reglages.fuseau
        jour = ecriture.horodatage.astimezone(ZoneInfo(fuseau)).date()
        contenu = rendre_decision(
            FicheDecision(
                jour=jour.strftime("%d/%m/%Y"),
                projet=projet,
                categorie=regle(e.categorie).libelle,
                escalade_id=str(e.escalade_id),
                question=e.question,
                contexte=e.contexte,
                decision=texte,
                auteur=ecriture.auteur,
                session=libelle_session(e.session_numero, e.session_nom),
                options=options_lettrees(e.options),
                recommandation=e.recommandation,
            ),
            self.parametres.secrets,
        )
        # Le nom du fichier est commité : il se calcule sur la question **masquée** (B1).
        chemin = chemin_decision(jour, self._masquer(e.question), existants)
        commit = await depot.ecrire_sur_main(chemin, contenu, f"[DECISION] {chemin}")
        return FichierDecision(chemin, commit, texte)

    # --- Courriels ---------------------------------------------------------------------

    @staticmethod
    async def _nom_projet(bd: AsyncSession, projet_id: uuid.UUID) -> str:
        nom = await bd.scalar(select(Projet.nom).where(Projet.id == projet_id))
        if nom is None:
            raise DonneeIntrouvable(f"projet {projet_id} introuvable")
        return nom

    async def _canaux(
        self, bd: AsyncSession, organisation_id: uuid.UUID, categories: Sequence[str]
    ) -> dict[str, tuple[str, ...]]:
        """Canaux choisis pour ces catégories (`spec` § 2.8), sinon le courriel par défaut."""
        lignes = await bd.execute(
            select(AbonnementNotif.categorie, AbonnementNotif.canal, AbonnementNotif.cible).where(
                AbonnementNotif.organisation_id == organisation_id,
                AbonnementNotif.categorie.in_(list(categories)),
            )
        )
        return canaux_retenus(
            (Abonnement(c, k, cible) for c, k, cible in lignes),
            categories,
            self.parametres.destinataire_defaut,
        )

    def _fiche(
        self,
        projet: str,
        escalade_id: uuid.UUID,
        categorie: CategorieEscalade,
        question: str,
        contexte: str | None,
        bloque: str | None,
        options: Sequence[str],
        recommandation: str | None,
        session: str | None,
        cree_le: datetime,
        echeance: datetime | None,
        fuseau: str,
    ) -> FicheEscalade:
        return FicheEscalade(
            projet=projet,
            categorie=regle(categorie).libelle,
            question=question,
            contexte=contexte or "Non précisé.",
            bloque=bloque or SANS_SESSION,
            cree_le=formater_instant(cree_le, fuseau),
            echeance=formater_instant(echeance, fuseau) if echeance else "aucune",
            lien=self.parametres.lien_escalade(escalade_id),
            session=session,
            options=options_lettrees(options),
            recommandation=recommandation,
            lien_plan=self.parametres.lien_plan
            if categorie is CategorieEscalade.VALIDATION_PLAN
            else None,
        )

    def _fiche_de(self, projet: str, ligne: LigneEscalade, fuseau: str) -> FicheEscalade:
        escalade, numero, nom = ligne
        return self._fiche(
            projet,
            escalade.id,
            CategorieEscalade(escalade.categorie),
            escalade.question,
            escalade.contexte,
            escalade.bloque,
            escalade.options,
            escalade.recommandation,
            libelle_session(numero, nom),
            escalade.cree_le,
            escalade.echeance,
            fuseau,
        )

    @staticmethod
    async def _lignes(
        bd: AsyncSession, organisation_id: uuid.UUID, projet_id: uuid.UUID, *conditions: Any
    ) -> list[LigneEscalade]:
        """Escalades du projet avec le numéro et le nom de leur session, par ancienneté."""
        lignes = await bd.execute(
            select(Escalade, Session.numero, Session.nom)
            .outerjoin(Session, Session.id == Escalade.session_id)
            .where(
                Escalade.organisation_id == organisation_id,
                Escalade.projet_id == projet_id,
                *conditions,
            )
            .order_by(Escalade.id)
        )
        return [(escalade, numero, nom) for escalade, numero, nom in lignes]

    async def _deja_traite(self, evenement_id: uuid.UUID) -> bool:
        async with self.fabrique() as bd:
            return (
                await bd.scalar(select(Evenement.id).where(Evenement.id == evenement_id))
                is not None
            )

    async def _consigner(
        self,
        envoi: Envoi,
        evenement_id: uuid.UUID,
        canal: str,
        type_evenement: str,
        donnees: dict[str, Any],
    ) -> None:
        async with self.fabrique() as bd, bd.begin():
            await _evenement(
                bd,
                evenement_id,
                envoi.organisation_id,
                envoi.projet_id,
                envoi.session_id,
                type_evenement,
                ACTEUR_ORCHESTRATEUR,
                envoi.horodatage,
                {**envoi.donnees, "canal": canal, "sujet": envoi.sujet, **donnees},
            )

    async def _motif_courriel(self, envoi: Envoi, destinataires: tuple[str, ...]) -> str | None:
        if not self.notifieur.actif:
            return "aucun serveur SMTP configuré (CADENCE_SMTP_HOST)"
        if not destinataires:
            return "aucun destinataire (abonnement courriel ou CADENCE_EMAIL_TO)"
        await self.notifieur.envoyer(
            Courriel(
                destinataires, envoi.sujet, envoi.corps, identifiant=f"cadence-{envoi.evenement_id}"
            )
        )
        return None

    async def _motif_autre(self, envoi: Envoi, canal: str) -> tuple[str | None, dict[str, Any]]:
        if canal == ISSUE_GITHUB:
            if envoi.escalade_id is None or envoi.depot is None:
                return "une issue n'est ouverte qu'à la première notification d'une escalade", {}
            numero = await self.depots(envoi.depot).ouvrir_issue_escalade(
                envoi.projet_id, envoi.escalade_id, envoi.sujet, envoi.corps
            )
            # Le numéro relie l'issue à l'escalade : une réponse `/choix X` y est reconnue.
            async with self.fabrique() as bd, bd.begin():
                await bd.execute(
                    update(Escalade)
                    .where(Escalade.id == envoi.escalade_id)
                    .values(issue_numero=numero)
                )
            return None, {"issue": numero}
        service = self.canaux.get(canal)
        if service is None or not service.actif:
            variable = VARIABLES_CANAUX.get(canal, canal)
            return f"canal non configuré au déploiement ({variable})", {}
        await service.envoyer(Message(envoi.sujet, envoi.court, urgent=envoi.urgent))
        return None, {}

    async def _diffuser(self, envoi: Envoi, canaux: dict[str, tuple[str, ...]]) -> bool:
        """Envoie sur chaque canal retenu et consigne un événement par canal.

        Idempotence : chaque canal a son identifiant d'événement (celui de la notification
        pour le courriel, un identifiant dérivé pour les autres), écrit dès l'envoi fait ;
        une activité relancée saute les canaux déjà consignés. Un échec SMTP est relancé
        par Temporal (consigné une fois, exception propagée) ; un échec d'un autre canal est
        consigné (`notification.echouee`) sans relance, pour ne pas bloquer l'escalade sur un
        webhook révoqué (ADR 0020).
        """
        envoyee = False
        async with self.fabrique() as bd:
            archive = await projet_archive(bd, envoi.projet_id)
        for canal, destinataires in canaux.items():
            evenement_id = (
                envoi.evenement_id if canal == COURRIEL else uuid7_derive(envoi.evenement_id, canal)
            )
            if await self._deja_traite(evenement_id):
                envoyee = True
                continue
            extra: dict[str, Any] = {}
            motif: str | None
            if archive:  # RP-2 : le journal le garde, personne n'est dérangé
                motif = "projet archivé"
            elif canal == COURRIEL:
                extra["destinataires"] = len(destinataires)
                try:
                    motif = await self._motif_courriel(envoi, destinataires)
                except Exception as erreur:
                    # Consigné une fois (le porteur le voit à l'écran), puis relancé par Temporal.
                    metriques.notification(canal, "echec")
                    await self._consigner(
                        envoi,
                        uuid7_derive(envoi.evenement_id, "echec-courriel"),
                        canal,
                        "notification.echouee",
                        {"motif": f"échec de l'envoi ({type(erreur).__name__})"},
                    )
                    raise
            else:
                try:
                    motif, extra = await self._motif_autre(envoi, canal)
                except Exception as erreur:  # tout échec du canal est consigné
                    journal.warning(
                        "Notification non remise par le canal %s : %s", canal, type(erreur).__name__
                    )
                    metriques.notification(canal, "echec")
                    await self._consigner(
                        envoi,
                        evenement_id,
                        canal,
                        "notification.echouee",
                        {"motif": f"échec de l'envoi ({type(erreur).__name__})"},
                    )
                    continue
            metriques.notification(canal, "envoyee" if motif is None else "non_envoyee")
            await self._consigner(
                envoi,
                evenement_id,
                canal,
                "notification.envoyee" if motif is None else "notification.non_envoyee",
                {**extra, "motif": motif},
            )
            envoyee = envoyee or motif is None
        return envoyee

    @staticmethod
    async def _ouverte(bd: AsyncSession, e: EntreeEscalade) -> bool:
        """Une question répondue ou annulée pendant une relance d'envoi ne part plus."""
        etat = await bd.scalar(
            select(Escalade.etat).where(
                Escalade.id == e.escalade_id, Escalade.organisation_id == e.organisation_id
            )
        )
        return etat in (None, EtatEscalade.OUVERTE.value)

    @staticmethod
    async def _annonces(
        bd: AsyncSession, organisation_id: uuid.UUID, projet_id: uuid.UUID
    ) -> dict[str, set[str]]:
        """Escalades déjà traitées par chaque canal, d'après le journal. Un échec du courriel
        n'en fait pas partie : Temporal relance l'envoi."""
        lignes = await bd.execute(
            select(Evenement.type, Evenement.donnees).where(
                Evenement.organisation_id == organisation_id,
                Evenement.projet_id == projet_id,
                Evenement.type.in_(
                    ("notification.envoyee", "notification.non_envoyee", "notification.echouee")
                ),
            )
        )
        annonces: dict[str, set[str]] = {}
        for type_evenement, donnees in lignes:
            canal = donnees.get("canal", COURRIEL)
            if type_evenement == "notification.echouee" and canal == COURRIEL:
                continue
            annonces.setdefault(canal, set()).update(donnees.get("escalades", ()))
        return annonces

    async def _urgentes(self, bd: AsyncSession, e: EntreeEscalade) -> list[LigneEscalade]:
        """Escalades ouvertes du projet à annoncer tout de suite (événement `escalade.creee`)."""
        urgentes = await bd.scalars(
            select(Evenement.donnees["escalade"].astext).where(
                Evenement.organisation_id == e.organisation_id,
                Evenement.projet_id == e.projet_id,
                Evenement.type == "escalade.creee",
                Evenement.donnees["envoi"].astext == ModeEnvoi.IMMEDIAT.value,
            )
        )
        ids = {uuid.UUID(u) for u in urgentes} | {e.escalade_id}
        return await self._lignes(
            bd,
            e.organisation_id,
            e.projet_id,
            Escalade.etat == EtatEscalade.OUVERTE.value,
            Escalade.id.in_(ids),
        )

    async def _annoncer(self, notification: NotificationEscalade) -> bool:
        """Annonce une escalade qui arrête le travail, avec les autres questions urgentes que
        ce canal n'a pas encore reçues : une question du planificateur ou dix, un seul message.
        Une issue GitHub reste propre à chaque escalade (on y répond par `/choix X`)."""
        e = notification.escalade
        fuseau, secrets = e.reglages.fuseau, self.parametres.secrets
        async with self.fabrique() as bd, bd.begin():
            lignes = await self._urgentes(bd, e)
            if all(escalade.id != e.escalade_id for escalade, _, _ in lignes):
                return False  # répondue ou annulée entre-temps
            projet = await self._nom_projet(bd, e.projet_id)
            session_id = await _session_id(bd, e.organisation_id, e.projet_id, e.session_numero)
            annonces = await self._annonces(bd, e.organisation_id, e.projet_id)
            canaux = {
                categorie: await self._canaux(bd, e.organisation_id, [categorie])
                for categorie in {escalade.categorie for escalade, _, _ in lignes}
            }
            depot = await bd.scalar(select(Projet.depot).where(Projet.id == e.projet_id))
        envoyee = False
        for canal, destinataires in canaux[e.categorie.value].items():
            deja = annonces.get(canal, set())
            if str(e.escalade_id) in deja:
                envoyee = True
                continue
            lot = [
                ligne
                for ligne in lignes
                if ligne[0].id == e.escalade_id
                or (
                    canal != ISSUE_GITHUB
                    and str(ligne[0].id) not in deja
                    and canaux[ligne[0].categorie].get(canal) == destinataires
                )
            ]
            fiches = [self._fiche_de(projet, ligne, fuseau) for ligne in lot]
            if len(fiches) == 1:
                (sujet, corps), lien = rendre_escalade(fiches[0], secrets), fiches[0].lien
            else:
                lien = self.parametres.lien_escalades
                sujet, corps = rendre_groupe(projet, fiches, lien, secrets)
            envoi = Envoi(
                evenement_id=notification.evenement_id,
                organisation_id=e.organisation_id,
                projet_id=e.projet_id,
                session_id=session_id if len(lot) == 1 else None,
                horodatage=notification.maintenant,
                sujet=sujet,
                corps=corps,
                court=rendre_court(sujet, lien, secrets),
                urgent=True,
                donnees={"objet": OUVERTURE, "escalades": [ligne[0].id for ligne in lot]},
                escalade_id=e.escalade_id,
                depot=depot,
            )
            envoyee = await self._diffuser(envoi, {canal: destinataires}) or envoyee
        return envoyee

    @activity.defn(name="notifier_escalade")
    async def notifier_escalade(self, notification: NotificationEscalade) -> bool:
        """Courriel d'ouverture (rang 0) ou de relance d'une escalade ; rend `True` si envoyé."""
        e: EntreeEscalade = notification.escalade
        fuseau = e.reglages.fuseau
        if notification.rang == 0 and notification.regrouper:
            if self.verrou is None:
                return await self._annoncer(notification)
            # Clé propre aux notifications : l'envoi ne retient pas le verrou du dépôt.
            async with self.verrou.tenir(uuid.uuid5(e.projet_id, "notifications")):
                return await self._annoncer(notification)
        async with self.fabrique() as bd, bd.begin():
            if not await self._ouverte(bd, e):
                return False
            projet = await self._nom_projet(bd, e.projet_id)
            session_id = await _session_id(bd, e.organisation_id, e.projet_id, e.session_numero)
            fiche = self._fiche(
                projet,
                e.escalade_id,
                e.categorie,
                e.question,
                e.contexte,
                e.bloque,
                e.options,
                e.recommandation,
                libelle_session(e.session_numero, e.session_nom),
                notification.cree_le,
                notification.cree_le + e.echeance,
                fuseau,
            )
            secrets = self.parametres.secrets
            if notification.rang == 0:
                sujet, corps = rendre_escalade(fiche, secrets)
                objet = OUVERTURE
            else:
                prochaine = notification.prochaine_relance
                sujet, corps = rendre_relance(
                    fiche,
                    notification.rang,
                    len(RELANCES),
                    notification.maintenant - notification.cree_le,
                    f"le {formater_instant(prochaine, fuseau)}" if prochaine else None,
                    secrets,
                )
                objet = f"relance {notification.rang}"
            canaux = await self._canaux(bd, e.organisation_id, [e.categorie.value])
            depot = await bd.scalar(select(Projet.depot).where(Projet.id == e.projet_id))
        envoi = Envoi(
            evenement_id=notification.evenement_id,
            organisation_id=e.organisation_id,
            projet_id=e.projet_id,
            session_id=session_id,
            horodatage=notification.maintenant,
            sujet=sujet,
            corps=corps,
            court=rendre_court(sujet, fiche.lien, secrets),
            urgent=mode_envoi(e.categorie, e.suspend) is ModeEnvoi.IMMEDIAT,
            donnees={"objet": objet, "escalades": [e.escalade_id]},
            escalade_id=e.escalade_id if notification.rang == 0 else None,
            depot=depot,
        )
        return await self._diffuser(envoi, canaux)

    @activity.defn(name="annoncer_jalons")
    async def annoncer_jalons(self, annonce: AnnonceJalons) -> int:
        """Prévient le porteur des jalons qui retiennent ces sessions (RP-19), une seule fois
        par jalon ; un jalon levé entre-temps n'est plus annoncé. Rend le nombre d'envois."""
        org, projet_id = annonce.organisation_id, annonce.projet_id
        async with self.fabrique() as bd, bd.begin():
            projet = await self._nom_projet(bd, projet_id)
            canaux = await self._canaux(bd, org, [CategorieEscalade.JALON_HUMAIN.value])
            retenues: dict[uuid.UUID, tuple[Jalon, list[tuple[str, str]]]] = {}
            for jalon, numero, nom in await bd.execute(
                select(Jalon, Session.numero, Session.nom)
                .join(SessionJalon, SessionJalon.jalon_id == Jalon.id)
                .join(Session, Session.id == SessionJalon.session_id)
                .where(
                    Jalon.organisation_id == org,
                    Jalon.projet_id == projet_id,
                    Jalon.etat != "LEVE",
                    Session.numero.in_(annonce.sessions),
                )
                .order_by(Jalon.code, Session.numero)
            ):
                retenues.setdefault(jalon.id, (jalon, []))[1].append((numero, nom))
            for jalon, sessions in retenues.values():
                await _evenement(
                    bd,
                    uuid7_derive(jalon.id, "attendu"),
                    org,
                    projet_id,
                    None,
                    "jalon.attendu",
                    ACTEUR_ORCHESTRATEUR,
                    annonce.maintenant,
                    {
                        "jalon": jalon.code,
                        "libelle": self._masquer(jalon.libelle),
                        "sessions": [numero for numero, _ in sessions],
                    },
                )
        lien = self.parametres.lien_tableau_de_bord
        envois = 0
        for jalon, sessions in retenues.values():
            sujet, corps = rendre_jalon(
                projet,
                jalon.code,
                jalon.libelle,
                [libelle_session(numero, nom) or numero for numero, nom in sessions],
                formater_instant(annonce.maintenant, annonce.fuseau),
                lien,
                self.parametres.secrets,
            )
            envoi = Envoi(
                evenement_id=uuid7_derive(jalon.id, "annonce"),
                organisation_id=org,
                projet_id=projet_id,
                session_id=None,
                horodatage=annonce.maintenant,
                sujet=sujet,
                corps=corps,
                court=rendre_court(sujet, lien, self.parametres.secrets),
                donnees={"objet": "jalon", "jalon": jalon.code},
            )
            envois += await self._diffuser(envoi, canaux)
        return envois

    @activity.defn(name="annoncer_attente")
    async def annoncer_attente(self, annonce: AnnonceAttente) -> bool:
        """Prévient le porteur, une fois, que rien n'avance depuis un moment (RP-24)."""
        async with self.fabrique() as bd:
            projet = await self._nom_projet(bd, annonce.projet_id)
            canaux = await self._canaux(
                bd, annonce.organisation_id, [CategorieEscalade.BUDGET.value]
            )
        lien = self.parametres.lien_tableau_de_bord
        sujet, corps = rendre_attente(
            projet,
            annonce.raisons,
            formater_instant(annonce.depuis, annonce.fuseau),
            formater_instant(annonce.reprise, annonce.fuseau) if annonce.reprise else None,
            lien,
            self.parametres.secrets,
        )
        return await self._diffuser(
            Envoi(
                evenement_id=uuid7_derive(annonce.attente_id, "annonce"),
                organisation_id=annonce.organisation_id,
                projet_id=annonce.projet_id,
                session_id=None,
                horodatage=annonce.maintenant,
                sujet=sujet,
                corps=corps,
                court=rendre_court(sujet, lien, self.parametres.secrets),
                donnees={"objet": "attente"},
            ),
            canaux,
        )

    @activity.defn(name="instant_recapitulatif")
    async def instant_recapitulatif(self, demande: DemandeInstantRecapitulatif) -> datetime:
        """Prochain récapitulatif, à l'heure locale du porteur (changements d'heure compris)."""
        heure = demande.heure
        if demande.projet_id is not None:
            async with self.fabrique() as bd:
                heure = (
                    await bd.scalar(
                        select(Projet.heure_recapitulatif).where(Projet.id == demande.projet_id)
                    )
                    or heure
                )
        return prochain_recapitulatif(demande.maintenant, heure, ZoneInfo(demande.fuseau))

    @activity.defn(name="envoyer_recapitulatif")
    async def envoyer_recapitulatif(self, demande: DemandeRecapitulatif) -> int:
        """Récapitulatif quotidien : les nouvelles escalades encore ouvertes, plus un rappel
        des autres questions ouvertes du projet. Rend le nombre de nouvelles escalades
        annoncées (0 : aucun courriel)."""
        fuseau = demande.fuseau
        async with self.fabrique() as bd, bd.begin():
            nouvelles_ids = set(demande.nouvelles)
            # Une question devenue sans objet avant d'avoir été annoncée est dite quand même.
            lignes = await self._lignes(
                bd,
                demande.organisation_id,
                demande.projet_id,
                or_(
                    Escalade.etat == EtatEscalade.OUVERTE.value,
                    and_(
                        Escalade.id.in_(nouvelles_ids),
                        Escalade.etat == EtatEscalade.ANNULEE.value,
                    ),
                ),
            )
            modeles = [
                self._ligne_de_modele(a)
                for a in par_importance(
                    await annonces_du_recapitulatif(
                        bd,
                        demande.organisation_id,
                        demande.projet_id,
                        demande.evenement_id,
                        demande.maintenant,
                    )
                )
            ]
            if not modeles and not any(e.id in nouvelles_ids for e, _, _ in lignes):
                return 0
            projet = await self._nom_projet(bd, demande.projet_id)
            nouvelles: list[FicheEscalade] = []
            en_attente: list[FicheEscalade] = []
            closes: list[str] = []
            categories: set[str] = {CATEGORIE_MODELES} if modeles else set()
            for escalade, numero, nom in lignes:
                if escalade.etat == EtatEscalade.ANNULEE.value:
                    closes.append(escalade.question)
                    categories.add(escalade.categorie)
                    continue
                fiche = self._fiche_de(projet, (escalade, numero, nom), fuseau)
                if escalade.id in nouvelles_ids:
                    nouvelles.append(fiche)
                    categories.add(escalade.categorie)
                else:
                    en_attente.append(fiche)
            jour = demande.maintenant.astimezone(ZoneInfo(fuseau)).strftime("%d/%m/%Y")
            sujet, corps = rendre_recapitulatif(
                projet,
                jour,
                nouvelles,
                en_attente,
                self.parametres.lien_escalades,
                self.parametres.secrets,
                closes=closes,
                modeles=modeles,
                lien_modeles=self.parametres.lien_modeles,
            )
            canaux = await self._canaux(bd, demande.organisation_id, sorted(categories))
        envoi = Envoi(
            evenement_id=demande.evenement_id,
            organisation_id=demande.organisation_id,
            projet_id=demande.projet_id,
            session_id=None,
            horodatage=demande.maintenant,
            sujet=sujet,
            corps=corps,
            court=rendre_court(sujet, self.parametres.lien_escalades, self.parametres.secrets),
            donnees={
                "objet": "recapitulatif",
                "escalades": [e.id for e, _, _ in lignes if e.id in nouvelles_ids],
                **({"modeles": len(modeles)} if modeles else {}),
            },
        )
        await self._diffuser(envoi, canaux)
        return len(nouvelles) + len(closes)

    def _ligne_de_modele(self, a: AnnonceModele) -> str:
        return self._masquer(phrase(a.nature, a.modele, a.fournisseur, a.type_acces, a.donnees))

    @activity.defn(name="prevenir_modeles_menaces")
    async def prevenir_modeles_menaces(self, demande: DemandeMenaces) -> bool:
        """Courriel immédiat : un modèle utilisé va disparaître (session 32). Un seul message
        pour tous les projets concernés ; le journal de chacun le garde déjà."""
        org = demande.organisation_id
        async with self.fabrique() as bd, bd.begin():
            annonces = await annonces_urgentes(bd, org, demande.evenement_id)
            lignes: list[tuple[str, str]] = []
            projets: dict[uuid.UUID, str] = {}
            for a in annonces:
                acces = await usages(bd, org, a.fournisseur, a.type_acces)
                concernes = utilisateurs(acces, [a.modele, *a.donnees.get("alias", ())])
                projets.update({u.projet_id: u.projet for u in concernes})
                noms = ", ".join(dict.fromkeys(f"« {u.projet} »" for u in concernes))
                if noms:
                    lignes.append((self._ligne_de_modele(a), self._masquer(noms)))
            if not lignes:
                return False  # retiré des accès entre-temps
            projet_id, projet = next(iter(projets.items()))
            canaux = await self._canaux(bd, org, [CATEGORIE_MODELES])
        lien = self.parametres.lien_modeles
        sujet, corps = rendre_modeles_menaces(projet, lignes, lien, self.parametres.secrets)
        return await self._diffuser(
            Envoi(
                evenement_id=demande.evenement_id,
                organisation_id=org,
                projet_id=projet_id,
                session_id=None,
                horodatage=demande.maintenant,
                sujet=sujet,
                corps=corps,
                court=rendre_court(sujet, lien, self.parametres.secrets),
                donnees={"objet": "modeles", "modeles": len(lignes)},
            ),
            canaux,
        )

    def toutes(self) -> list[Any]:
        return [
            self.prevenir_modeles_menaces,
            self.creer_escalade,
            self.consigner_decision,
            self.annuler_escalade,
            self.ecarter_reponse,
            self.ecrire_decision,
            self.notifier_escalade,
            self.annoncer_attente,
            self.annoncer_jalons,
            self.instant_recapitulatif,
            self.envoyer_recapitulatif,
        ]
