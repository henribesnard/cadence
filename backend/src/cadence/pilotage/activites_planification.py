"""Activités de la planification (session 22) : plan en base, critique et contrôle du plan.

Elles lisent les fichiers du planificateur sur la branche de la PR `[PLAN]` par l'interface
`Depot` (faux dépôt ou GitHub), les valident avec les règles de la session 05
(`persistance.fichiers_plan`) et du domaine (`domaine.planification`), et consignent le
résultat en base avec son événement. Chacune est idempotente : identifiants fixés par le
workflow, insertions qui ignorent une ligne déjà présente, valeurs absolues.
"""

import dataclasses
from collections.abc import Callable
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.exceptions import ApplicationError

from cadence.domaine.changement_specification import NatureChangement as Nature
from cadence.domaine.changement_specification import calculer_differentiel
from cadence.domaine.etats.modele import ETATS_FINAUX, Etat
from cadence.domaine.perimetre import dans_zone
from cadence.domaine.plan import EtatRoadmap, PlanInvalide
from cadence.domaine.plan import Plan as PlanLu
from cadence.domaine.planification import (
    CHEMIN_CRITIQUE,
    ZONES_PLANIFICATEUR,
    branche_plan,
    resumer,
)
from cadence.github.depot import Depot
from cadence.github.faits import PrRefusee
from cadence.notifications.masquage import masquer
from cadence.persistance.fichiers_plan import (
    lire_critique,
    lire_plan_fichiers,
    verifier_plan_propose,
)
from cadence.persistance.import_plan import importer_plan
from cadence.persistance.modeles import Plan, Projet, Session, Specification
from cadence.pilotage.activites import ActivitesPersistance, DonneeIntrouvable
from cadence.pilotage.regles import en_json
from cadence.pilotage.types import (
    ACTEUR_ORCHESTRATEUR,
    CritiqueLue,
    EcritureEvenement,
    EnregistrementApprobation,
    EtatPlanification,
    LecturePlanBranche,
    ModificationsPlan,
    OuverturePlanification,
    OuverturePrPlan,
    PlanOuvert,
    PlanVerifie,
)

ETATS_PROJET_PLANIFICATION = ("CREATION", "ANALYSE", "PLANIFICATION")
"""États d'un projet sans plan en vigueur : la planification les fait avancer. Un projet en
exécution le reste pendant une planification différentielle (session 23)."""

DOSSIER_PLAN = "sessions"
ETATS_REMPLACABLES = ("EN_PREPARATION", "PROPOSE")
"""Plans non approuvés qu'une nouvelle planification remplace."""


class AucuneSpecification(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            "aucune spécification déclarée pour ce projet : la planification ne démarre pas",
            type="AucuneSpecification",
            non_retryable=True,
        )


class ActivitesPlanification:
    def __init__(
        self, fabrique: async_sessionmaker[AsyncSession], depots: Callable[[str], Depot]
    ) -> None:
        self.fabrique = fabrique
        self.depots = depots

    @staticmethod
    async def _evenement(
        bd: AsyncSession,
        lecture: LecturePlanBranche | OuverturePlanification | EnregistrementApprobation,
        type_evenement: str,
        donnees: dict[str, Any],
        acteur: str = ACTEUR_ORCHESTRATEUR,
    ) -> None:
        await ActivitesPersistance._inserer_evenement(
            bd,
            EcritureEvenement(
                id=lecture.evenement_id,
                projet_id=lecture.projet_id,
                organisation_id=lecture.organisation_id,
                type=type_evenement,
                acteur=acteur,
                horodatage=lecture.horodatage,
                donnees=donnees,
            ),
            None,
        )

    @staticmethod
    async def _plan(bd: AsyncSession, organisation_id: Any, plan_id: Any) -> Plan:
        plan = await bd.scalar(
            select(Plan)
            .where(Plan.organisation_id == organisation_id, Plan.id == plan_id)
            .with_for_update()
        )
        if plan is None:
            raise DonneeIntrouvable(f"plan {plan_id} introuvable")
        return plan

    @activity.defn(name="ouvrir_planification")
    async def ouvrir_planification(self, ouverture: OuverturePlanification) -> PlanOuvert:
        """Crée le plan `EN_PREPARATION` (version suivante) et passe le projet en `ANALYSE`.

        Idempotente par `plan_id`. Les plans non approuvés plus anciens sont remplacés ; le
        plan approuvé reste en vigueur jusqu'à l'approbation du nouveau.
        """
        org = ouverture.organisation_id
        async with self.fabrique() as bd, bd.begin():
            projet = await bd.scalar(
                select(Projet)
                .where(Projet.organisation_id == org, Projet.id == ouverture.projet_id)
                .with_for_update()
            )
            if projet is None:
                raise DonneeIntrouvable(f"projet {ouverture.projet_id} introuvable")
            existant = await bd.scalar(
                select(Plan).where(Plan.organisation_id == org, Plan.id == ouverture.plan_id)
            )
            if existant is None:
                specification = await bd.scalar(
                    select(Specification)
                    .where(
                        Specification.organisation_id == org,
                        Specification.projet_id == projet.id,
                    )
                    .order_by(Specification.version.desc())
                    .limit(1)
                )
                if specification is None:
                    raise AucuneSpecification
                derniere = await bd.scalar(
                    select(func.max(Plan.version)).where(
                        Plan.organisation_id == org, Plan.projet_id == projet.id
                    )
                )
                await bd.execute(
                    update(Plan)
                    .where(
                        Plan.organisation_id == org,
                        Plan.projet_id == projet.id,
                        Plan.etat.in_(ETATS_REMPLACABLES),
                    )
                    .values(etat="REMPLACE")
                )
                version = (derniere or 0) + 1
                existant = Plan(
                    id=ouverture.plan_id,
                    organisation_id=org,
                    projet_id=projet.id,
                    version=version,
                    etat="EN_PREPARATION",
                    specification_id=specification.id,
                    branche=branche_plan(version),
                )
                bd.add(existant)
                await bd.flush()
                if projet.etat in ("CREATION", "ANALYSE", "PLANIFICATION"):
                    projet.etat = "ANALYSE"
                await self._evenement(
                    bd,
                    ouverture,
                    "planification.demarree",
                    {
                        "plan_version": version,
                        "specification_version": specification.version,
                        "branche": existant.branche,
                    },
                )
            specification = await bd.get(Specification, existant.specification_id)
            etats = await self._etats_sessions(bd, org, projet.id)
            differentiel = (
                await bd.scalar(
                    select(Plan.id).where(
                        Plan.organisation_id == org,
                        Plan.projet_id == projet.id,
                        Plan.etat == "APPROUVE",
                    )
                )
            ) is not None
            return PlanOuvert(
                plan_id=existant.id,
                version=existant.version,
                branche=existant.branche or branche_plan(existant.version),
                dossier_specification=specification.chemin if specification else "spec/",
                version_specification=(
                    f"{specification.version} ({specification.commit_sha[:7]})"
                    if specification
                    else None
                ),
                specification_numero=specification.version if specification else 0,
                differentiel=differentiel,
                sessions_finales=tuple(n for n, e in etats.items() if e in ETATS_FINAUX),
                sessions_en_cours=tuple(n for n, e in etats.items() if e not in ETATS_FINAUX),
            )

    @staticmethod
    async def _etats_sessions(
        bd: AsyncSession, organisation_id: Any, projet_id: Any
    ) -> dict[str, Etat]:
        lignes = await bd.execute(
            select(Session.numero, Session.etat)
            .where(Session.organisation_id == organisation_id, Session.projet_id == projet_id)
            .order_by(Session.numero)
        )
        return {numero: Etat(etat) for numero, etat in lignes.all()}

    async def _plan_en_vigueur(
        self, depot: Depot, organisation_id: Any, projet_id: Any
    ) -> tuple[PlanLu | None, dict[str, str], dict[str, Etat]] | None:
        """Plan approuvé (fichiers relus au commit de sa fusion, à défaut sur `main`) et
        états des sessions ; `None` s'il n'y a aucun plan approuvé (première planification)."""
        async with self.fabrique() as bd:
            approuve = await bd.scalar(
                select(Plan).where(
                    Plan.organisation_id == organisation_id,
                    Plan.projet_id == projet_id,
                    Plan.etat == "APPROUVE",
                )
            )
            if approuve is None:
                return None
            etats = await self._etats_sessions(bd, organisation_id, projet_id)
        if approuve.sha_fusion:
            fichiers = await depot.lire_dossier(approuve.sha_fusion, DOSSIER_PLAN)
        else:
            fichiers = await depot.lire_dossier_main(DOSSIER_PLAN)
        try:
            plan = lire_plan_fichiers(fichiers)
        except PlanInvalide:
            # Plan en vigueur illisible (importé à la main, déplacé) : chaque session non
            # finale est comptée modifiée ; les sessions finales restent protégées à l'import.
            plan = None
        return plan, fichiers, etats

    @activity.defn(name="lire_critique")
    async def lire_critique(self, lecture: LecturePlanBranche) -> CritiqueLue:
        """Lit et valide `sessions/critique.yaml` sur la branche, et le consigne sur le plan."""
        fichiers = await self.depots(lecture.depot).lire_dossier(lecture.branche, DOSSIER_PLAN)
        try:
            critique = lire_critique(fichiers.get(CHEMIN_CRITIQUE))
        except PlanInvalide as refus:
            lue = CritiqueLue(None, tuple(str(e) for e in refus.erreurs))
        else:
            lue = CritiqueLue(critique)
        async with self.fabrique() as bd, bd.begin():
            plan = await self._plan(bd, lecture.organisation_id, lecture.plan_id)
            if lue.critique is not None:
                plan.critique = en_json(dataclasses.asdict(lue.critique))
            await self._evenement(
                bd,
                lecture,
                "planification.critique" if lue.critique else "planification.critique_invalide",
                {
                    "plan_version": plan.version,
                    **(
                        {
                            "manques": len(lue.critique.manques),
                            "contradictions": len(lue.critique.contradictions),
                            "hypotheses": len(lue.critique.hypotheses),
                            "questions_bloquantes": [q.code for q in lue.critique.bloquantes],
                            "questions_a_defaut": [q.code for q in lue.critique.a_defaut],
                        }
                        if lue.critique
                        else {"erreurs": list(lue.erreurs)}
                    ),
                },
            )
        return lue

    @activity.defn(name="verifier_plan")
    async def verifier_plan(self, lecture: LecturePlanBranche) -> PlanVerifie:
        """Contrôle le plan écrit sur la branche (format, acyclicité, testabilité).

        Le résultat est consigné sur le plan (`resume` ou `erreurs`) avec un événement
        `plan.controle`. Un plan refusé n'est jamais proposé au porteur.
        """
        depot = self.depots(lecture.depot)
        fichiers = await depot.lire_dossier(lecture.branche, DOSSIER_PLAN)
        sha = await depot.tete(lecture.branche)
        try:
            plan_lu = verifier_plan_propose(fichiers)
        except PlanInvalide as refus:
            verifie = PlanVerifie(False, tuple(str(e) for e in refus.erreurs), sha_tete=sha)
        else:
            verifie = PlanVerifie(True, resume=resumer(plan_lu), sha_tete=sha)
            en_vigueur = await self._plan_en_vigueur(
                depot, lecture.organisation_id, lecture.projet_id
            )
            if en_vigueur is not None:
                # Planification différentielle (session 23) : écart avec le plan en vigueur ;
                # une session finale modifiée ou retirée refuse le plan.
                actuel, fichiers_actuels, etats = en_vigueur
                differentiel = calculer_differentiel(
                    actuel, fichiers_actuels, plan_lu, fichiers, etats
                )
                verifie = PlanVerifie(
                    not differentiel.erreurs,
                    tuple(str(e) for e in differentiel.erreurs),
                    resume=resumer(plan_lu, {n for n, e in etats.items() if e in ETATS_FINAUX}),
                    sha_tete=sha,
                    differentiel=differentiel,
                )
        async with self.fabrique() as bd, bd.begin():
            plan = await self._plan(bd, lecture.organisation_id, lecture.plan_id)
            plan.erreurs = list(verifie.erreurs) if not verifie.valide else None
            if verifie.resume is not None:
                plan.resume = en_json(dataclasses.asdict(verifie.resume))
            if verifie.differentiel is not None:
                plan.differentiel = en_json(dataclasses.asdict(verifie.differentiel))
            await self._evenement(
                bd,
                lecture,
                "plan.controle",
                {
                    "plan_version": plan.version,
                    "valide": verifie.valide,
                    "erreurs": list(verifie.erreurs),
                    "sessions": len(verifie.resume.sessions) if verifie.resume else 0,
                    **(
                        {
                            "ajoutees": list(verifie.differentiel.numeros(Nature.AJOUTEE)),
                            "modifiees": list(verifie.differentiel.numeros(Nature.MODIFIEE)),
                            "abandonnees": list(verifie.differentiel.numeros(Nature.ABANDONNEE)),
                            "en_attente": list(verifie.differentiel.a_mettre_en_attente),
                        }
                        if verifie.differentiel is not None
                        else {}
                    ),
                },
            )
        return verifie

    @activity.defn(name="fichiers_modifies_du_plan")
    async def fichiers_modifies_du_plan(self, demande: ModificationsPlan) -> list[str]:
        """Fichiers changés sur la branche depuis ce commit : ceux du porteur, quand aucun
        agent n'a travaillé depuis (RP-4)."""
        fichiers = await self.depots(demande.depot).fichiers_modifies(
            demande.branche, demande.depuis
        )
        # Le planificateur n'écrit qu'ici : un fichier de `main` ramené par une fusion de la
        # branche n'est pas une retouche du plan.
        return [f for f in fichiers if any(dans_zone(f, z) for z in ZONES_PLANIFICATEUR)]

    @activity.defn(name="ouvrir_pr_plan")
    async def ouvrir_pr_plan(self, demande: OuverturePrPlan) -> int:
        """Ouvre la PR d'un plan complet que l'agent a poussé sans elle (DP-6) ; idempotent."""
        lecture = demande.lecture
        try:
            numero = await self.depots(lecture.depot).ouvrir_pr(
                lecture.branche, demande.titre, masquer(demande.corps)
            )
        except PrRefusee as erreur:
            raise ApplicationError(str(erreur), type="PrRefusee", non_retryable=True) from None
        async with self.fabrique() as bd, bd.begin():
            await self._evenement(
                bd,
                lecture,
                "plan.pr_ouverte",
                {"pr_numero": numero, "branche": lecture.branche},
            )
        return numero

    @activity.defn(name="changer_etat_planification")
    async def changer_etat_planification(self, etat: EtatPlanification) -> None:
        """Pose l'état du plan et du projet (valeurs absolues) et écrit l'événement."""
        async with self.fabrique() as bd, bd.begin():
            plan = await self._plan(bd, etat.organisation_id, etat.plan_id)
            if plan.etat not in ("APPROUVE", "REMPLACE"):
                plan.etat = etat.etat_plan
            if etat.pr_numero is not None:
                plan.pr_numero = etat.pr_numero
            if etat.reponses and plan.critique is not None:
                # Réponse retenue par le porteur, affichée avec sa question (écran du plan).
                plan.critique = {
                    **plan.critique,
                    "questions": [
                        {**q, "reponse": etat.reponses[q["code"]]}
                        if q.get("code") in etat.reponses
                        else q
                        for q in plan.critique.get("questions", [])
                    ],
                }
            await bd.execute(
                update(Projet)
                .where(
                    Projet.organisation_id == etat.organisation_id,
                    Projet.id == etat.projet_id,
                    Projet.etat.in_(ETATS_PROJET_PLANIFICATION),
                )
                .values(etat=etat.etat_projet)
            )
            await ActivitesPersistance._inserer_evenement(
                bd,
                EcritureEvenement(
                    id=etat.evenement_id,
                    projet_id=etat.projet_id,
                    organisation_id=etat.organisation_id,
                    type=etat.type_evenement,
                    acteur=etat.acteur,
                    horodatage=etat.horodatage,
                    donnees={"plan_version": plan.version, **etat.donnees},
                ),
                None,
            )

    @activity.defn(name="enregistrer_approbation")
    async def enregistrer_approbation(self, demande: EnregistrementApprobation) -> int:
        """Importe le plan approuvé en base (sessions `PLANIFIEE`), plan `APPROUVE`, projet
        `EXECUTION`. Idempotente : un plan déjà approuvé n'est pas réimporté. Rend le nombre
        de sessions du plan.

        Le plan est lu au commit de la fusion (`sha_fusion`), c'est-à-dire exactement le
        contenu vérifié puis fusionné : ni une poussée arrivée depuis sur la branche, ni la
        suppression de la branche après fusion n'ont d'effet."""
        fichiers = await self.depots(demande.depot).lire_dossier(demande.sha_fusion, DOSSIER_PLAN)
        try:
            lu = lire_plan_fichiers(fichiers)
        except PlanInvalide as refus:  # pragma: no cover (contrôlé juste avant la fusion)
            raise ApplicationError(str(refus), type="PlanInvalide", non_retryable=True) from None
        org = demande.organisation_id
        async with self.fabrique() as bd, bd.begin():
            plan = await self._plan(bd, org, demande.plan_id)
            if plan.etat == "APPROUVE":
                return len(lu.sessions)
            await bd.execute(
                update(Plan)
                .where(
                    Plan.organisation_id == org,
                    Plan.projet_id == demande.projet_id,
                    Plan.etat == "APPROUVE",
                )
                .values(etat="REMPLACE")
            )
            await bd.flush()
            rapport = await importer_plan(bd, org, demande.projet_id, lu, EtatRoadmap())
            plan.etat = "APPROUVE"
            plan.sha_fusion = demande.sha_fusion
            plan.approuve_par = demande.auteur
            plan.approuve_le = demande.horodatage
            await bd.execute(
                update(Projet)
                .where(Projet.organisation_id == org, Projet.id == demande.projet_id)
                .values(etat="EXECUTION")
            )
            await self._evenement(
                bd,
                demande,
                "plan.approuve",
                {
                    "plan_version": plan.version,
                    "pr_numero": plan.pr_numero,
                    "source": demande.source,
                    "sha_fusion": demande.sha_fusion,
                    "sessions_creees": rapport.sessions_creees,
                    "sessions_modifiees": rapport.sessions_modifiees,
                    "sessions_absentes_du_plan": rapport.sessions_absentes_du_plan,
                    "premieres": [
                        s.numero for s in lu.sessions if not s.depend_de and not s.jalons
                    ],
                },
                acteur=demande.auteur,
            )
        return len(lu.sessions)

    def toutes(self) -> list[Any]:
        return [
            self.ouvrir_planification,
            self.lire_critique,
            self.verifier_plan,
            self.fichiers_modifies_du_plan,
            self.ouvrir_pr_plan,
            self.changer_etat_planification,
            self.enregistrer_approbation,
        ]


__all__ = ["ActivitesPlanification", "AucuneSpecification"]
