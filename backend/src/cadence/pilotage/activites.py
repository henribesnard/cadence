"""Activités Temporal du pilotage : base de données, dépôt et agents.

Les workflows ne font aucune entrée-sortie : tout passe par ces activités. Chacune est
**idempotente**, car Temporal peut la rejouer après la perte d'un worker :

- les identifiants (événement, passe, escalade, décision) sont fixés par le workflow, de
  façon déterministe, et les insertions ignorent une ligne déjà présente ;
- les mises à jour posent des valeurs absolues (état, compteur), jamais des incréments ;
- les adaptateurs d'agents sont idempotents par `passe_id` (`adaptateurs.interface`).

Les reprises sont celles de Temporal (politique de relance des activités) : aucune boucle
de relance n'est écrite ici.
"""

import asyncio
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.exceptions import ApplicationError

from cadence.adaptateurs.interface import (
    AdaptateurAgent,
    CompteRendu,
    EtatPasse,
    MesureCoutCourant,
    OrdreDePasse,
    PoigneePasse,
    RelevePublie,
    ResultatPasse,
)
from cadence.controles.regles import ARTEFACT_JUNIT_DEFAUT
from cadence.domaine.cloture import titre_court
from cadence.domaine.etats.modele import ETATS_FINAUX, TYPES_PASSE_SESSION, Etat, TypePasse
from cadence.domaine.ordonnancement import est_reparation
from cadence.domaine.plan.roadmap import LigneJournal
from cadence.domaine.planification import PlanNonApprouve, titre_pr_plan, verifier_lancement
from cadence.domaine.registres import domaines_ouverts
from cadence.domaine.selection import type_acces_de
from cadence.github.depot import Depot
from cadence.github.faits import (
    MOTIF_PROJET_ARRETE,
    EtatCI,
    FaitsFusion,
    FaitsPasse,
    FusionRefusee,
    LectureCI,
)
from cadence.github.journal import Verrou, consigner_ligne, message_commit
from cadence.github.non_verifies import texte_publiable
from cadence.notifications.masquage import masquer, masquer_donnees
from cadence.observabilite import metriques
from cadence.observabilite.traces import span_agent
from cadence.persistance.cles import ACTIF
from cadence.persistance.modeles import (
    Acces,
    Agent,
    Cout,
    Dependance,
    Evenement,
    Jalon,
    Passe,
    Plan,
    Projet,
    ReleveForfait,
    Session,
    SessionJalon,
    Verdict,
)
from cadence.pilotage.activites_budget import EVENEMENT_QUOTA_EPUISE
from cadence.pilotage.commandes import projet_arrete
from cadence.pilotage.regles import code_risque, en_json, fichier_de_session
from cadence.pilotage.types import (
    ACTEUR_ORCHESTRATEUR,
    CloturePasse,
    CreationReparation,
    DemandeFusion,
    DemandePrompt,
    EcritureEvenement,
    EcritureJournalDepot,
    EcritureTransition,
    LectureApprobation,
    LectureFaitsFusion,
    LectureFaitsPasse,
    LecturePlan,
    OuverturePasse,
    PublicationNonVerifies,
    RefBranche,
    SessionPlanifiee,
    SessionSuivante,
    SuiviPasse,
)
from cadence.prompts.gabarits import (
    GABARIT_PAR_TYPE,
    ContextePlanification,
    ContexteRecetteFinale,
    ContexteSession,
    DecisionPrompt,
    Gabarit,
    PromptRendu,
    ReponsePrompt,
    RisquePrompt,
    SessionLivreePrompt,
    SessionPrompt,
    SessionSuivantePrompt,
    rendre,
)


class DonneeIntrouvable(ApplicationError):
    """Ligne attendue absente : erreur non relançable (relancer ne la ferait pas apparaître)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, type="DonneeIntrouvable", non_retryable=True)


async def enregistrer_releves(
    bd: AsyncSession,
    acces: Acces,
    releves: Sequence[RelevePublie],
    origine: uuid.UUID,
    instant: datetime,
    source: str,
) -> None:
    """Pourcentages publiés par la CLI (session 30). Identifiants tirés de `origine` (ligne de
    coût de la passe ou de l'essai) : une activité rejouée n'écrit rien de plus."""
    for r in releves:
        portee = f"{r.fenetre.value}/{r.nb}/{r.famille or ''}"
        await bd.execute(
            insert(ReleveForfait)
            .values(
                id=uuid.uuid5(origine, portee),
                organisation_id=acces.organisation_id,
                projet_id=acces.projet_id,
                acces_id=acces.id,
                fenetre=r.fenetre.value,
                nb=r.nb,
                famille=r.famille,
                taux=r.taux,
                reinitialisation=r.reinitialisation,
                releve_le=instant,
                source=source,
            )
            .on_conflict_do_nothing(index_elements=[ReleveForfait.id])
        )


def defauts_du_verdict(
    compte_rendu: CompteRendu, secrets: tuple[str, ...] = ()
) -> list[dict[str, str | None]]:
    """Ce que la recette reproche à la session : ses défauts, puis les réserves qu'ils ne disent
    pas (critères facultatifs non atteints). Un agent d'un ancien worker n'a transmis que le
    nombre de critères bloquants manqués : mieux vaut le dire que le taire."""
    titres = {d.titre for d in compte_rendu.defauts}
    return (
        [
            {
                "titre": titre_court(d, secrets),
                "gravite": d.gravite,
                "etapes": d.etapes,
                "attendu": d.attendu,
                "obtenu": d.obtenu,
                "critere": d.critere,
            }
            for d in compte_rendu.defauts
        ]
        or [
            {"critere": f"bloquant {i + 1}"}
            for i in range(compte_rendu.criteres_bloquants_en_echec)
        ]
    ) + [
        {"titre": reserve, "gravite": "mineur"}
        for reserve in compte_rendu.reserves
        if reserve not in titres
    ]


class ActivitesPersistance:
    """Écritures et lectures en base pour le compte des workflows."""

    def __init__(
        self, fabrique: async_sessionmaker[AsyncSession], secrets: tuple[str, ...] = ()
    ) -> None:
        self.fabrique = fabrique
        self.secrets = secrets
        """Valeurs à masquer dans ce qu'un agent écrit (compte rendu, défauts d'une recette)."""

    @staticmethod
    async def _session_id(
        bd: AsyncSession, organisation_id: Any, projet_id: Any, numero: str, verrou: bool = False
    ) -> Any:
        requete = select(Session.id).where(
            Session.organisation_id == organisation_id,
            Session.projet_id == projet_id,
            Session.numero == numero,
        )
        if verrou:
            requete = requete.with_for_update()
        session_id = await bd.scalar(requete)
        if session_id is None:
            raise DonneeIntrouvable(f"session {numero} introuvable dans le projet {projet_id}")
        return session_id

    @staticmethod
    async def _inserer_evenement(
        bd: AsyncSession, ecriture: EcritureEvenement, session_id: Any
    ) -> None:
        donnees = {**en_json(ecriture.donnees), "horodatage": ecriture.horodatage.isoformat()}
        await bd.execute(
            insert(Evenement)
            .values(
                id=ecriture.id,
                organisation_id=ecriture.organisation_id,
                projet_id=ecriture.projet_id,
                session_id=session_id,
                passe_id=ecriture.passe_id,
                type=ecriture.type,
                acteur=ecriture.acteur,
                donnees=donnees,
            )
            .on_conflict_do_nothing(index_elements=[Evenement.id])
        )

    @activity.defn(name="charger_plan")
    async def charger_plan(self, lecture: LecturePlan) -> list[SessionPlanifiee]:
        """Lit les sessions du projet, leurs dépendances (par numéro) et leurs jalons."""
        org, projet_id = lecture.organisation_id, lecture.projet_id
        async with self.fabrique() as bd:
            if await bd.scalar(select(Projet.id).where(Projet.id == projet_id)) is None:
                raise DonneeIntrouvable(f"projet {projet_id} introuvable")
            sessions = list(
                await bd.scalars(
                    select(Session)
                    .where(Session.organisation_id == org, Session.projet_id == projet_id)
                    .order_by(Session.numero)
                )
            )
            numeros = {s.id: s.numero for s in sessions}
            dependances: dict[Any, list[str]] = {s.id: [] for s in sessions}
            for lien in await bd.scalars(
                select(Dependance).where(
                    Dependance.organisation_id == org, Dependance.session_id.in_(numeros)
                )
            ):
                dependances[lien.session_id].append(numeros[lien.depend_de_session_id])
            jalons_ouverts = set(
                await bd.scalars(
                    select(SessionJalon.session_id)
                    .join(Jalon, Jalon.id == SessionJalon.jalon_id)
                    .where(SessionJalon.organisation_id == org, Jalon.etat != "LEVE")
                )
            )
        return [
            SessionPlanifiee(
                numero=s.numero,
                nom=s.nom,
                etat=Etat(s.etat),
                dependances=tuple(sorted(dependances[s.id])),
                fichiers=tuple(s.fichiers_declares),
                jalons_leves=s.id not in jalons_ouverts,
            )
            for s in sessions
        ]

    @activity.defn(name="plan_approuve")
    async def plan_approuve(self, lecture: LectureApprobation) -> None:
        """Garde de lancement (`spec` § 2.3, phase 4) : aucune session ne démarre avant
        l'approbation du plan. Lève une erreur non relançable s'il n'y a pas de plan approuvé."""
        async with self.fabrique() as bd:
            etats = list(
                await bd.scalars(
                    select(Plan.etat).where(
                        Plan.organisation_id == lecture.organisation_id,
                        Plan.projet_id == lecture.projet_id,
                    )
                )
            )
        try:
            verifier_lancement(etats)
        except PlanNonApprouve as refus:
            raise ApplicationError(str(refus), type="PlanNonApprouve", non_retryable=True) from None

    @activity.defn(name="journaliser")
    async def journaliser(self, ecriture: EcritureEvenement) -> None:
        """Ajoute un événement au journal (sans effet s'il y est déjà)."""
        async with self.fabrique() as bd, bd.begin():
            session_id = None
            if ecriture.session_numero is not None:
                session_id = await self._session_id(
                    bd, ecriture.organisation_id, ecriture.projet_id, ecriture.session_numero
                )
            await self._inserer_evenement(bd, ecriture, session_id)

    @activity.defn(name="enregistrer_transition")
    async def enregistrer_transition(self, ecriture: EcritureTransition) -> None:
        """Écrit l'état de la session et l'événement de la transition, dans une transaction."""
        evenement = ecriture.evenement
        if evenement.session_numero is None:
            raise DonneeIntrouvable("transition sans numéro de session")
        async with self.fabrique() as bd, bd.begin():
            session_id = await self._session_id(
                bd,
                evenement.organisation_id,
                evenement.projet_id,
                evenement.session_numero,
                verrou=True,
            )
            valeurs: dict[str, Any] = {
                "etat": ecriture.etat.value,
                "nb_recettes_refusees": ecriture.nb_recettes_refusees,
            }
            if ecriture.branche is not None:
                valeurs["branche"] = ecriture.branche
            if ecriture.pr_numero is not None:
                valeurs["pr_numero"] = ecriture.pr_numero
            await bd.execute(update(Session).where(Session.id == session_id).values(**valeurs))
            await self._inserer_evenement(bd, evenement, session_id)

    @activity.defn(name="creer_session_reparation")
    async def creer_session_reparation(self, creation: CreationReparation) -> None:
        """Crée la session de réparation de `main` (RG-12, `spec` § 2.4 étape 5), `PLANIFIEE`
        et sans dépendance, avec l'événement qui la consigne, dans une transaction.

        Idempotente : une session déjà présente sous ce numéro est gardée telle quelle.
        """
        async with self.fabrique() as bd, bd.begin():
            await bd.execute(
                insert(Session)
                .values(
                    id=creation.session_id,
                    organisation_id=creation.organisation_id,
                    projet_id=creation.projet_id,
                    numero=creation.numero,
                    nom=creation.nom,
                    etat=Etat.PLANIFIEE.value,
                )
                .on_conflict_do_nothing(index_elements=[Session.projet_id, Session.numero])
            )
            session_id = await self._session_id(
                bd, creation.organisation_id, creation.projet_id, creation.numero
            )
            await self._inserer_evenement(bd, creation.evenement, session_id)

    @activity.defn(name="ouvrir_passe")
    async def ouvrir_passe(self, ouverture: OuverturePasse) -> None:
        """Consigne la passe : rattachée à sa session, ou à son plan pour une passe de
        planification (session 22)."""
        async with self.fabrique() as bd, bd.begin():
            session_id = None
            if ouverture.plan_id is None:
                session_id = await self._session_id(
                    bd, ouverture.organisation_id, ouverture.projet_id, ouverture.session_numero
                )
            agent_id = await self._agent_du_catalogue(bd, ouverture)
            await bd.execute(
                insert(Passe)
                .values(
                    id=ouverture.passe_id,
                    agent_id=agent_id,
                    organisation_id=ouverture.organisation_id,
                    session_id=session_id,
                    plan_id=ouverture.plan_id,
                    numero=ouverture.numero,
                    type=ouverture.type_passe.value,
                    etat="EN_COURS",
                    debut=ouverture.debut,
                    commit_debut=ouverture.commit_debut,
                    compte_rendu={"agent": ouverture.agent},
                    gabarit=ouverture.gabarit,
                    gabarit_version=ouverture.gabarit_version,
                    prompt=ouverture.prompt,
                    modele=ouverture.modele,
                )
                .on_conflict_do_nothing(index_elements=[Passe.id])
            )
            await self._inserer_evenement(
                bd,
                EcritureEvenement(
                    id=ouverture.evenement_id,
                    projet_id=ouverture.projet_id,
                    organisation_id=ouverture.organisation_id,
                    type="passe.lancee",
                    acteur=ACTEUR_ORCHESTRATEUR,
                    horodatage=ouverture.debut,
                    donnees={
                        "numero": ouverture.numero,
                        "type_passe": ouverture.type_passe.value,
                        "agent": ouverture.agent,
                        "modele": ouverture.modele,
                        "adaptateur": ouverture.adaptateur,
                        "gabarit": ouverture.gabarit,
                        "gabarit_version": ouverture.gabarit_version,
                    },
                    passe_id=ouverture.passe_id,
                ),
                session_id,
            )

    @staticmethod
    async def _agent_du_catalogue(bd: AsyncSession, ouverture: OuverturePasse) -> Any:
        """Entrée du catalogue de la passe (D-P3-1) : même organisation, même modèle et, s'il
        est connu, même adaptateur. `None` si aucune entrée ne correspond, ou si plusieurs
        restent possibles (le lien par le seul nom du modèle serait alors un choix arbitraire).
        """
        if ouverture.modele is None:
            return None
        requete = select(Agent.id).where(
            Agent.organisation_id == ouverture.organisation_id,
            Agent.modele == ouverture.modele,
        )
        if ouverture.adaptateur is not None:
            requete = requete.where(Agent.adaptateur == ouverture.adaptateur)
        ids = list(await bd.scalars(requete.limit(2)))
        return ids[0] if len(ids) == 1 else None

    @activity.defn(name="clore_passe")
    async def clore_passe(self, cloture: CloturePasse) -> None:
        resultat = cloture.resultat
        compte_rendu = resultat.compte_rendu if resultat else None
        async with self.fabrique() as bd, bd.begin():
            passe = await bd.scalar(
                select(Passe).where(
                    Passe.id == cloture.passe_id, Passe.organisation_id == cloture.organisation_id
                )
            )
            if passe is None:
                raise DonneeIntrouvable(f"passe {cloture.passe_id} introuvable")
            passe.etat = cloture.etat
            passe.fin = cloture.fin
            motif_echec = (
                None if cloture.motif_echec is None else masquer(cloture.motif_echec, self.secrets)
            )
            passe.motif_echec = motif_echec
            motifs_rejet = masquer_donnees(list(cloture.motifs_rejet), self.secrets)
            cout = cloture.cout_eur
            if resultat is not None:
                passe.cout_eur = resultat.cout_eur
                cout = resultat.cout_eur if cout is None else cout
            if cloture.mesure is not None:
                passe.jetons_entree = cloture.mesure.jetons_entree
                passe.jetons_sortie = cloture.mesure.jetons_sortie
            if cout is not None:
                passe.cout_eur = cout
                await self._enregistrer_cout(bd, cloture, passe, cout)
                if compte_rendu is not None:
                    passe.compte_rendu = {
                        **(passe.compte_rendu or {}),
                        **masquer_donnees(en_json(compte_rendu), self.secrets),
                    }
                    if cloture.motifs_rejet:
                        passe.compte_rendu["motifs_rejet"] = motifs_rejet
                    if compte_rendu.commits:
                        passe.commit_fin = compte_rendu.commits[-1]
            if compte_rendu is not None and compte_rendu.verdict is not None:
                await bd.execute(
                    insert(Verdict)
                    .values(
                        organisation_id=cloture.organisation_id,
                        passe_id=cloture.passe_id,
                        valeur=compte_rendu.verdict.value,
                        defauts=masquer_donnees(
                            defauts_du_verdict(compte_rendu, self.secrets), self.secrets
                        ),
                        commit_recette=compte_rendu.commits[-1] if compte_rendu.commits else None,
                    )
                    .on_conflict_do_nothing(index_elements=[Verdict.passe_id])
                )
            await self._inserer_evenement(
                bd,
                EcritureEvenement(
                    id=cloture.evenement_id,
                    projet_id=cloture.projet_id,
                    organisation_id=cloture.organisation_id,
                    type="passe.terminee",
                    acteur=str((passe.compte_rendu or {}).get("agent", ACTEUR_ORCHESTRATEUR)),
                    horodatage=cloture.fin,
                    donnees={
                        "etat": cloture.etat,
                        "motif_echec": motif_echec,
                        "motifs_rejet": motifs_rejet,
                        "cout_eur": str(passe.cout_eur) if passe.cout_eur is not None else None,
                        # Abonnement : consommation dans l'unité du quota (D-P3-6), même en échec.
                        **(
                            {"consommation": str(resultat.quantite), "unite": resultat.unite}
                            if resultat is not None and resultat.quantite is not None
                            else {}
                        ),
                        **(
                            {
                                "jetons_entree": cloture.mesure.jetons_entree,
                                "jetons_sortie": cloture.mesure.jetons_sortie,
                                "mesure_complete": cloture.mesure.complete,
                            }
                            if cloture.mesure is not None
                            else {}
                        ),
                        "verdict": compte_rendu.verdict.value
                        if compte_rendu and compte_rendu.verdict
                        else None,
                    },
                    passe_id=cloture.passe_id,
                ),
                passe.session_id,
            )
            quota = resultat.quota_epuise if resultat is not None else None
            if quota is not None and cloture.quota_evenement_id is not None:
                acces = await self._acces_de_l_agent(bd, cloture, passe)
                await self._inserer_evenement(
                    bd,
                    EcritureEvenement(
                        id=cloture.quota_evenement_id,
                        projet_id=cloture.projet_id,
                        organisation_id=cloture.organisation_id,
                        type=EVENEMENT_QUOTA_EPUISE,
                        acteur=cloture.adaptateur,
                        horodatage=cloture.fin,
                        donnees={
                            "acces": acces.nom if acces is not None else None,
                            "acces_id": str(acces.id) if acces is not None else None,
                            "adaptateur": cloture.adaptateur,
                            "message": quota.message,
                            "reprise": quota.reprise.isoformat() if quota.reprise else None,
                            "modele": (passe.compte_rendu or {}).get("agent"),
                            "famille": quota.famille,
                            "fenetre": quota.fenetre.value if quota.fenetre else None,
                            "nb": quota.nb,
                            "forfait": quota.forfait,
                        },
                        passe_id=cloture.passe_id,
                    ),
                    passe.session_id,
                )

    @staticmethod
    async def _acces_de_l_agent(bd: AsyncSession, cloture: CloturePasse, passe: Passe) -> Any:
        """Accès consommé par la passe : le couple (modèle, type d'accès de son adaptateur).

        Un même modèle peut être servi par une clé d'API (moteur neutre) et par un abonnement
        (CLI officielle) : le type d'accès consommé par l'adaptateur de la passe désigne le
        bon (session 21). Un adaptateur sans accès connu (simulé) garde le premier par nom.
        """
        agent = str((passe.compte_rendu or {}).get("agent", ""))
        requete = select(Acces).where(
            Acces.organisation_id == cloture.organisation_id,
            Acces.projet_id == cloture.projet_id,
            Acces.modeles.any_() == agent,
        )
        type_acces = type_acces_de(cloture.adaptateur)
        if type_acces is not None:
            requete = requete.where(Acces.type_acces == type_acces.value)
        # Retiré du projet pendant la passe : sa dépense lui revient quand même.
        servi = ACTIF if passe.debut is None else ACTIF | (Acces.retire_le >= passe.debut)
        requete = requete.where(servi)
        return await bd.scalar(
            requete.order_by(Acces.retire_le.desc().nulls_last(), Acces.nom).limit(1)
        )

    @staticmethod
    async def _enregistrer_cout(
        bd: AsyncSession, cloture: CloturePasse, passe: Passe, cout: Any
    ) -> None:
        """Ligne `cout` de la passe (`spec` § 3.9), rattachée à l'accès de son modèle."""
        if cloture.cout_id is None:
            return
        resultat = cloture.resultat
        acces = await ActivitesPersistance._acces_de_l_agent(bd, cloture, passe)
        await bd.execute(
            insert(Cout)
            .values(
                id=cloture.cout_id,
                organisation_id=cloture.organisation_id,
                projet_id=cloture.projet_id,
                passe_id=cloture.passe_id,
                acces_id=acces.id if acces is not None else None,
                fournisseur=acces.fournisseur if acces is not None else cloture.adaptateur,
                montant_eur=cout,
                quantite=resultat.quantite if resultat is not None else None,
                unite=resultat.unite if resultat is not None else None,
                source=(
                    "MESURE"
                    if cloture.mesure is not None or (resultat is not None and resultat.cout_mesure)
                    else "ESTIME"
                ),
                modele=(passe.compte_rendu or {}).get("agent"),
            )
            .on_conflict_do_nothing(index_elements=[Cout.id])
        )
        if acces is not None and resultat is not None:
            await enregistrer_releves(
                bd, acces, resultat.releves, cloture.cout_id, cloture.fin, cloture.adaptateur
            )

    def toutes(self) -> list[Any]:
        return [
            self.charger_plan,
            self.plan_approuve,
            self.journaliser,
            self.enregistrer_transition,
            self.creer_session_reparation,
            self.ouvrir_passe,
            self.clore_passe,
        ]


class ActivitesDepot:
    """Lectures et écritures sur le dépôt : faux dépôt (simulation) ou GitHub (`Depot`)."""

    def __init__(
        self,
        depots: Callable[[str], Depot],
        verrou: Verrou | None = None,
        secrets: Sequence[str] = (),
        fabrique: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self.fabrique = fabrique
        """Base où relire la pause et l'arrêt d'urgence avant une fusion (RP-22)."""
        self.depots = depots
        """Le dépôt d'un projet, d'après son nom `owner/repo`."""
        self.secrets = tuple(secrets)
        """Valeurs de secret connues, masquées dans ce qui est publié dans la PR."""
        self.verrou = verrou

    @activity.defn(name="preparer_branche")
    async def preparer_branche(self, ref: RefBranche) -> str:
        """Crée la branche de session depuis `main` ; renvoie le commit de départ."""
        return await self.depots(ref.depot).preparer_branche(ref.branche)

    @activity.defn(name="tete_branche")
    async def tete_branche(self, ref: RefBranche) -> str | None:
        """Tête de la branche au début d'une passe (fichiers de la passe = diff depuis elle)."""
        return await self.depots(ref.depot).tete(ref.branche)

    @activity.defn(name="faits_passe")
    async def faits_passe(self, lecture: LectureFaitsPasse) -> FaitsPasse:
        return await self.depots(lecture.depot).faits_passe(
            lecture.branche, lecture.numero, lecture.passe_id, lecture.tete_avant
        )

    @activity.defn(name="faits_fusion")
    async def faits_fusion(self, lecture: LectureFaitsFusion) -> FaitsFusion:
        return await self.depots(lecture.depot).faits_fusion(lecture.branche, lecture.numero)

    @activity.defn(name="passer_pr_prete")
    async def passer_pr_prete(self, ref: RefBranche) -> None:
        await self.depots(ref.depot).passer_pr_prete(ref.branche)

    @activity.defn(name="fusionner")
    async def fusionner(self, demande: DemandeFusion) -> str:
        """Fusion par squash avec la tête vérifiée (`spec` § 3.6).

        Un refus de GitHub (tête modifiée, PR non fusionnable) n'est pas relancé : rien n'a
        été fusionné et la session revérifie ses faits (`FusionRefusee`, non relançable).
        De même si le projet est arrêté : l'état est relu en base juste avant la fusion.
        """
        try:
            if self.fabrique is not None and demande.projet_id is not None:
                async with self.fabrique() as bd:
                    if await projet_arrete(bd, demande.projet_id):
                        raise FusionRefusee(MOTIF_PROJET_ARRETE)
            return await self.depots(demande.depot).fusionner(
                demande.branche, demande.sha, demande.titre
            )
        except FusionRefusee as refus:
            raise ApplicationError(
                str(refus), refus.motif, type="FusionRefusee", non_retryable=True
            ) from None

    @activity.defn(name="ci_branche")
    async def ci_branche(self, ref: RefBranche) -> LectureCI:
        """État de la CI de la tête d'une branche (verte, rouge, en cours, absente)."""
        return await self.depots(ref.depot).ci_branche(ref.branche)

    @activity.defn(name="publier_non_verifies")
    async def publier_non_verifies(self, publication: PublicationNonVerifies) -> list[str]:
        """Publie dans la PR la liste « non vérifié » d'une passe ; rend ce qui y est listé.

        RG-10 : la liste de l'agent est publiée telle quelle (valeurs de secret masquées),
        puis relue. Un élément absent de la relecture n'est pas rendu : la règle reste en
        échec pour lui.
        """
        textes = {e: texte_publiable(masquer(e, self.secrets)) for e in publication.elements}
        lus = set(
            await self.depots(publication.depot).publier_non_verifies(
                publication.branche,
                publication.passe_id,
                tuple(dict.fromkeys(t for t in textes.values() if t)),
            )
        )
        return [e for e, texte in textes.items() if texte in lus]

    @activity.defn(name="ci_main_verte")
    async def ci_main_verte(self, depot: str) -> bool:
        """Faux seulement si la CI de `main` est **rouge** (RG-12) : une CI en cours, pas
        encore démarrée ou absente n'est pas une panne à réparer (défaut D-P4-1).

        Le nom et le type de l'activité restent ceux des workflows en cours."""
        verte = (await self.depots(depot).ci_main()).etat is not EtatCI.ROUGE
        metriques.ci_main(depot, verte)
        return verte

    @activity.defn(name="consigner_journal_depot")
    async def consigner_journal_depot(self, ecriture: EcritureJournalDepot) -> str | None:
        """Commit `[ROADMAP]` d'une ligne du journal des passes, sous le verrou du projet.

        Idempotent : une ligne déjà présente à l'identique ne crée pas de commit (`None`).
        """
        ligne = LigneJournal(ecriture.session_numero, tuple(ecriture.cellules))

        def transformer(texte: str | None) -> str:
            return consigner_ligne(texte, ligne, ecriture.titre_session)

        message = message_commit(ecriture.session_numero, ecriture.cellules)
        if self.verrou is None:
            raise DonneeIntrouvable("verrou de projet absent : écriture du journal refusée")
        async with self.verrou.tenir(ecriture.projet_id):
            resultat = await self.depots(ecriture.depot).modifier_sur_main(
                ecriture.chemin, transformer, message
            )
            return resultat

    def toutes(self) -> list[Any]:
        return [
            self.preparer_branche,
            self.tete_branche,
            self.faits_passe,
            self.faits_fusion,
            self.passer_pr_prete,
            self.fusionner,
            self.ci_branche,
            self.publier_non_verifies,
            self.ci_main_verte,
            self.consigner_journal_depot,
        ]


def rendre_ordre(
    demande: DemandePrompt,
    artefact_junit: str = ARTEFACT_JUNIT_DEFAUT,
    fichier_session: str | None = None,
    suivantes: Sequence[SessionSuivante] = (),
) -> PromptRendu:
    """Prompt d'une passe, rendu depuis le gabarit de son type."""
    if demande.type_passe is TypePasse.PLANIFICATION:
        return rendre_planification(demande, artefact_junit)
    if demande.type_passe is TypePasse.RECETTE_FINALE:
        return rendre_recette_finale(demande)
    contexte = ContexteSession(
        projet_nom=demande.depot.rsplit("/", 1)[-1],
        depot=demande.depot,
        session=SessionPrompt.depuis_branche(
            demande.session_numero,
            demande.session_nom or demande.session_numero,
            demande.branche,
            reparation=est_reparation(demande.session_numero),
            fichier=fichier_session,
        ),
        branche=demande.branche,
        numero_passe=demande.numero_passe,
        commit_depart=demande.commit_depart,
        secrets=demande.secrets,
        domaines_reseau=demande.domaines_reseau,
        fichiers_prioritaires=demande.fichiers_prioritaires,
        decisions=tuple(
            DecisionPrompt(fichier=d.fichier, texte=d.texte) for d in demande.decisions
        ),
        motifs_precedents=demande.motifs_precedents,
        # Texte d'un autre agent : masqué, sur une ligne.
        risques=tuple(
            RisquePrompt(code=code_risque(i), texte=texte_publiable(masquer(r)))
            for i, r in enumerate(demande.risques)
        ),
        zones=demande.zones,
        fichiers_autorises=demande.fichiers_autorises,
        sessions_suivantes=tuple(
            SessionSuivantePrompt(numero=s.numero, nom=s.nom, fichier=s.fichier, zones=s.zones)
            for s in suivantes
        ),
        duree_max_minutes=max(1, int(demande.duree_max.total_seconds() // 60)),
    )
    return rendre(GABARIT_PAR_TYPE[demande.type_passe], contexte)


def rendre_planification(
    demande: DemandePrompt, artefact_junit: str = ARTEFACT_JUNIT_DEFAUT
) -> PromptRendu:
    """Prompt d'une passe de planification (critique ou plan), session 22."""
    consigne = demande.planification
    if consigne is None:
        raise DonneeIntrouvable("passe de planification sans consigne")
    contexte = ContextePlanification(
        projet_nom=consigne.projet_nom,
        depot=demande.depot,
        branche=demande.branche,
        etape=consigne.etape.value,
        titre_pr=titre_pr_plan(consigne.projet_nom, consigne.version),
        dossier_specification=consigne.dossier_specification,
        version_specification=consigne.version_specification,
        reponses=tuple(
            ReponsePrompt(code=r.code, question=r.question, reponse=r.reponse)
            for r in consigne.reponses
        ),
        hypotheses=consigne.hypotheses,
        erreurs=consigne.erreurs,
        differentiel=consigne.differentiel,
        sessions_finales=consigne.sessions_finales,
        sessions_en_cours=consigne.sessions_en_cours,
        renvois=tuple(DecisionPrompt(fichier=d.fichier, texte=d.texte) for d in consigne.renvois),
        fichiers_du_porteur=consigne.fichiers_du_porteur,
        decisions=tuple(
            DecisionPrompt(fichier=d.fichier, texte=d.texte) for d in demande.decisions
        ),
        secrets=demande.secrets,
        domaines_reseau=demande.domaines_reseau,
        duree_max_minutes=max(1, int(demande.duree_max.total_seconds() // 60)),
        artefact_junit=artefact_junit,
    )
    return rendre(Gabarit.PLANIFICATION, contexte)


def rendre_recette_finale(demande: DemandePrompt) -> PromptRendu:
    """Prompt de la recette finale (session 29) : le produit entier, sur le commit livré."""
    consigne = demande.recette_finale
    if consigne is None:
        raise DonneeIntrouvable("recette finale sans consigne")
    contexte = ContexteRecetteFinale(
        projet_nom=consigne.projet_nom,
        depot=demande.depot,
        commit=consigne.commit,
        dossier_specification=consigne.dossier_specification,
        sessions=tuple(
            SessionLivreePrompt(numero=s.numero, nom=s.nom, fichier=s.fichier, criteres=s.criteres)
            for s in consigne.sessions
        ),
        retours=consigne.retours,
        secrets=demande.secrets,
        domaines_reseau=demande.domaines_reseau,
        duree_max_minutes=max(1, int(demande.duree_max.total_seconds() // 60)),
    )
    return rendre(Gabarit.RECETTE_FINALE, contexte)


class ActivitesAgent:
    """Pilotage des adaptateurs d'agents (`spec` § 3.5)."""

    def __init__(
        self,
        adaptateurs: Mapping[str, AdaptateurAgent],
        artefact_junit: str = ARTEFACT_JUNIT_DEFAUT,
        depots: Callable[[str], Depot] | None = None,
        domaines_paquets: tuple[str, ...] = (),
        fabrique: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self.fabrique = fabrique
        """Lecture des sessions du plan encore à faire (RP-20) ; `None` : non dites."""
        self.adaptateurs = dict(adaptateurs)
        self.domaines_paquets = domaines_paquets
        """Registres de paquets joignables par les passes de session (`spec` § 3.2, ADR 0009) :
        sans eux, l'agent n'installe aucune dépendance et ne lance aucun test. Une passe de
        planification n'en a pas besoin et ne les reçoit pas."""
        self.depots = depots
        """Lecture du plan sur `main` (nom réel du fichier de session) ; `None` : nom déduit
        de la branche."""
        self.artefact_junit = artefact_junit
        """Nom de l'artefact JUnit des contrôles (`CADENCE_CONTROLES_ARTEFACT_JUNIT`), dit aux
        agents par le prompt de planification."""

    def _adaptateur(self, nom: str) -> AdaptateurAgent:
        try:
            return self.adaptateurs[nom]
        except KeyError:
            raise DonneeIntrouvable(f"adaptateur d'agent inconnu : {nom}") from None

    @activity.defn(name="rendre_prompt")
    async def rendre_prompt(self, demande: DemandePrompt) -> PromptRendu:
        """Rend l'ordre de la passe depuis son gabarit versionné (`spec` § 3.8).

        Lecture de fichiers : hors du workflow, dans une activité ; le résultat (texte,
        gabarit, version) est gardé dans l'historique, un rejeu ne relit pas le gabarit.
        """
        fichier = None
        suivantes: tuple[SessionSuivante, ...] = ()
        if (
            self.depots is not None
            and demande.type_passe in TYPES_PASSE_SESSION
            and not est_reparation(demande.session_numero)
        ):
            chemins = await self.depots(demande.depot).lister_dossier_main("sessions")
            fichier = fichier_de_session(chemins, demande.session_numero)
            suivantes = tuple(
                replace(s, fichier=fichier_de_session(chemins, s.numero))
                for s in await self._sessions_suivantes(demande)
            )
        registres = await self._registres(projet_id=demande.projet_id)
        domaines = self._domaines(demande.type_passe, demande.domaines_reseau, registres)
        demande = replace(demande, domaines_reseau=domaines)
        return rendre_ordre(demande, self.artefact_junit, fichier, suivantes)

    async def _sessions_suivantes(self, demande: DemandePrompt) -> tuple[SessionSuivante, ...]:
        """Autres sessions du plan ni fusionnées ni abandonnées, dans l'ordre du plan."""
        if self.fabrique is None or demande.projet_id is None:
            return ()
        async with self.fabrique() as bd:
            lues = await bd.scalars(
                select(Session)
                .where(
                    Session.projet_id == demande.projet_id,
                    Session.numero != demande.session_numero,
                    Session.etat.not_in([e.value for e in ETATS_FINAUX]),
                )
                .order_by(Session.numero)
            )
            return tuple(
                SessionSuivante(s.numero, s.nom, tuple(s.fichiers_declares))
                for s in lues
                if not est_reparation(s.numero)
            )

    def _domaines(
        self, type_passe: TypePasse, domaines: tuple[str, ...], registres: list[str] | None
    ) -> tuple[str, ...]:
        if type_passe is TypePasse.PLANIFICATION:
            return domaines
        return tuple(
            dict.fromkeys((*domaines, *domaines_ouverts(registres, self.domaines_paquets)))
        )

    async def _registres(
        self, projet_id: uuid.UUID | None = None, passe_id: uuid.UUID | None = None
    ) -> list[str] | None:
        """Registres choisis pour le projet, relus à chaque passe ; `None` : réglage du serveur."""
        if self.fabrique is None:
            return None
        requete = select(Projet.registres_paquets)
        if projet_id is not None:
            requete = requete.where(Projet.id == projet_id)
        elif passe_id is not None:
            # Une passe de planification n'a pas de session, et n'atteint aucun registre.
            requete = (
                requete.join(Session, Session.projet_id == Projet.id)
                .join(Passe, Passe.session_id == Session.id)
                .where(Passe.id == passe_id)
            )
        else:
            return None
        async with self.fabrique() as bd:
            choisis: list[str] | None = await bd.scalar(requete)
        return choisis

    @activity.defn(name="demarrer_passe")
    async def demarrer_passe(self, adaptateur: str, ordre: OrdreDePasse) -> PoigneePasse:
        """Lance la passe ; un rappel (reprise) rend la même poignée (idempotence)."""
        registres = await self._registres(passe_id=ordre.passe_id)
        ordre = replace(
            ordre,
            domaines_reseau=self._domaines(ordre.type_passe, ordre.domaines_reseau, registres),
        )
        with span_agent("demarrer", adaptateur):
            poignee = await self._adaptateur(adaptateur).demarrer(ordre)
        metriques.battement(poignee, ordre.passe_id)
        return poignee

    @activity.defn(name="suivre_passe")
    async def suivre_passe(self, suivi: SuiviPasse) -> EtatPasse:
        """Observe la passe pendant au plus `fenetre`, avec battements de cœur.

        Rend dès que la passe est finie, ou `EN_COURS` à la fin de la fenêtre : le
        workflow reprend alors l'observation après une minuterie durable.
        """
        adaptateur = self._adaptateur(suivi.poignee.adaptateur)
        boucle = asyncio.get_running_loop()
        fin = boucle.time() + suivi.fenetre.total_seconds()
        while True:
            with span_agent("etat", suivi.poignee.adaptateur):
                etat = await adaptateur.etat(suivi.poignee)
            activity.heartbeat(etat.value)
            metriques.battement(suivi.poignee, suivi.passe_id)
            if etat is not EtatPasse.EN_COURS:
                metriques.fin_de_suivi(suivi.poignee)
                return etat
            if boucle.time() >= fin:
                return etat
            await asyncio.sleep(suivi.pas.total_seconds())

    @activity.defn(name="resultat_passe")
    async def resultat_passe(self, poignee: PoigneePasse) -> ResultatPasse:
        metriques.fin_de_suivi(poignee)
        with span_agent("resultat", poignee.adaptateur):
            return await self._adaptateur(poignee.adaptateur).resultat(poignee)

    @activity.defn(name="annuler_passe")
    async def annuler_passe(self, poignee: PoigneePasse) -> None:
        metriques.fin_de_suivi(poignee)
        with span_agent("annuler", poignee.adaptateur):
            await self._adaptateur(poignee.adaptateur).annuler(poignee)

    @activity.defn(name="cout_courant_passe")
    async def cout_courant_passe(self, poignee: PoigneePasse) -> Decimal | None:
        """Coût déjà dépensé par une passe en cours ; `None` si l'adaptateur ne le mesure pas."""
        adaptateur = self._adaptateur(poignee.adaptateur)
        if isinstance(adaptateur, MesureCoutCourant):
            return await adaptateur.cout_courant(poignee)
        return None

    def toutes(self) -> list[Any]:
        return [
            self.rendre_prompt,
            self.demarrer_passe,
            self.suivre_passe,
            self.resultat_passe,
            self.annuler_passe,
            self.cout_courant_passe,
        ]
