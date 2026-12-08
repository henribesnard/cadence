"""Activités Temporal des escalades : base, fichier de décision et courriels (`spec` § 2.6, 2.8).

Mêmes règles que `pilotage.activites` : identifiants fixés par le workflow, insertions
`ON CONFLICT DO NOTHING`, mises à jour en valeurs absolues. Les relances de Temporal
couvrent les pannes passagères (base, serveur SMTP) ; aucune boucle de relance ici.

Un courriel déjà parti ne peut pas être « annulé » : si l'activité d'envoi est rejouée
après l'envoi, le courriel peut partir deux fois, avec le même `Message-ID` (doublon
reconnaissable). L'événement `notification.envoyee` n'est, lui, écrit qu'une fois.
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity

from cadence.config import Configuration
from cadence.domaine.escalades import (
    RELANCES,
    EtatEscalade,
    chemin_decision,
    options_lettrees,
    prochain_recapitulatif,
    regle,
)
from cadence.domaine.etats.modele import CategorieEscalade
from cadence.github.depot import Depot
from cadence.github.journal import Verrou
from cadence.notifications.courriel import Courriel, Notifieur
from cadence.notifications.gabarits import (
    FicheDecision,
    FicheEscalade,
    formater_instant,
    rendre_decision,
    rendre_escalade,
    rendre_recapitulatif,
    rendre_relance,
)
from cadence.notifications.masquage import masquer
from cadence.persistance.modeles import (
    AbonnementNotif,
    Decision,
    Escalade,
    Evenement,
    Projet,
    Session,
)
from cadence.pilotage.activites import DonneeIntrouvable
from cadence.pilotage.regles import en_json
from cadence.pilotage.types import (
    ACTEUR_ORCHESTRATEUR,
    AnnulationEscalade,
    DemandeInstantRecapitulatif,
    DemandeRecapitulatif,
    EcritureDecision,
    EcritureEscalade,
    EcritureFichierDecision,
    EntreeEscalade,
    FichierDecision,
    NotificationEscalade,
)

CANAL_COURRIEL = "COURRIEL"
SANS_SESSION = "Aucune session en particulier : la question porte sur le projet."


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
    ) -> None:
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

    async def _destinataires(
        self, bd: AsyncSession, organisation_id: uuid.UUID, categories: Sequence[str]
    ) -> tuple[str, ...]:
        """Abonnements courriel des catégories (`spec` § 2.8), sinon le porteur par défaut."""
        cibles = set(
            await bd.scalars(
                select(AbonnementNotif.cible).where(
                    AbonnementNotif.organisation_id == organisation_id,
                    AbonnementNotif.canal == CANAL_COURRIEL,
                    AbonnementNotif.categorie.in_(list(categories)),
                )
            )
        )
        if not cibles and self.parametres.destinataire_defaut:
            cibles.add(self.parametres.destinataire_defaut)
        return tuple(sorted(cibles))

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
        )

    async def _envoyer(
        self,
        bd: AsyncSession,
        evenement_id: uuid.UUID,
        organisation_id: uuid.UUID,
        projet_id: uuid.UUID,
        session_id: Any,
        horodatage: datetime,
        destinataires: tuple[str, ...],
        sujet: str,
        corps: str,
        donnees: dict[str, Any],
    ) -> bool:
        """Envoie (si possible) puis journalise l'envoi ou la raison du non-envoi."""
        motif = None
        if not self.notifieur.actif:
            motif = "aucun serveur SMTP configuré (CADENCE_SMTP_HOST)"
        elif not destinataires:
            motif = "aucun destinataire (abonnement courriel ou CADENCE_EMAIL_TO)"
        else:
            await self.notifieur.envoyer(
                Courriel(destinataires, sujet, corps, identifiant=f"cadence-{evenement_id}")
            )
        await _evenement(
            bd,
            evenement_id,
            organisation_id,
            projet_id,
            session_id,
            "notification.envoyee" if motif is None else "notification.non_envoyee",
            ACTEUR_ORCHESTRATEUR,
            horodatage,
            {
                **donnees,
                "canal": CANAL_COURRIEL,
                "sujet": sujet,
                "destinataires": len(destinataires),
                "motif": motif,
            },
        )
        return motif is None

    @activity.defn(name="notifier_escalade")
    async def notifier_escalade(self, notification: NotificationEscalade) -> bool:
        """Courriel d'ouverture (rang 0) ou de relance d'une escalade ; rend `True` si envoyé."""
        e: EntreeEscalade = notification.escalade
        fuseau = e.reglages.fuseau
        async with self.fabrique() as bd, bd.begin():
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
                objet = "ouverture"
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
            destinataires = await self._destinataires(bd, e.organisation_id, [e.categorie.value])
            return await self._envoyer(
                bd,
                notification.evenement_id,
                e.organisation_id,
                e.projet_id,
                session_id,
                notification.maintenant,
                destinataires,
                sujet,
                corps,
                {"objet": objet, "escalades": [e.escalade_id]},
            )

    @activity.defn(name="instant_recapitulatif")
    async def instant_recapitulatif(self, demande: DemandeInstantRecapitulatif) -> datetime:
        """Prochain récapitulatif, à l'heure locale du porteur (changements d'heure compris)."""
        return prochain_recapitulatif(demande.maintenant, demande.heure, ZoneInfo(demande.fuseau))

    @activity.defn(name="envoyer_recapitulatif")
    async def envoyer_recapitulatif(self, demande: DemandeRecapitulatif) -> int:
        """Récapitulatif quotidien : les nouvelles escalades encore ouvertes, plus un rappel
        des autres questions ouvertes du projet. Rend le nombre de nouvelles escalades
        annoncées (0 : aucun courriel)."""
        fuseau = demande.fuseau
        async with self.fabrique() as bd, bd.begin():
            lignes = (
                await bd.execute(
                    select(Escalade, Session.numero, Session.nom)
                    .outerjoin(Session, Session.id == Escalade.session_id)
                    .where(
                        Escalade.organisation_id == demande.organisation_id,
                        Escalade.projet_id == demande.projet_id,
                        Escalade.etat == EtatEscalade.OUVERTE.value,
                    )
                    .order_by(Escalade.id)
                )
            ).all()
            nouvelles_ids = set(demande.nouvelles)
            if not any(escalade.id in nouvelles_ids for escalade, _, _ in lignes):
                return 0
            projet = await self._nom_projet(bd, demande.projet_id)
            nouvelles, en_attente, categories = [], [], set()
            for escalade, numero, nom in lignes:
                fiche = self._fiche(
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
            )
            destinataires = await self._destinataires(
                bd, demande.organisation_id, sorted(categories)
            )
            await self._envoyer(
                bd,
                demande.evenement_id,
                demande.organisation_id,
                demande.projet_id,
                None,
                demande.maintenant,
                destinataires,
                sujet,
                corps,
                {
                    "objet": "recapitulatif",
                    "escalades": [e.id for e, _, _ in lignes if e.id in nouvelles_ids],
                },
            )
            return len(nouvelles)

    def toutes(self) -> list[Any]:
        return [
            self.creer_escalade,
            self.consigner_decision,
            self.annuler_escalade,
            self.ecrire_decision,
            self.notifier_escalade,
            self.instant_recapitulatif,
            self.envoyer_recapitulatif,
        ]
