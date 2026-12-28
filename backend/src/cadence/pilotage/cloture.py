"""`ClotureWorkflow` : la livraison d'un projet (`spec` § 2.3, étapes 6 et 7 ; ADR 0022).

Démarré par `ProjetWorkflow` à sa fin, ou par l'API pour un projet terminé avant la session 29
(identifiant `cloture-<projet>`, une seule à la fois). Il fixe le commit livré, fait mener la
recette finale, établit le rapport et le guide de test, puis attend le porteur : nom du tag,
essais, retours ou validation. Chaque attente est une escalade « Livraison » (`EscaladeWorkflow`,
rappels du § 2.6) ; elle n'a pas de limite et rien n'est jamais décidé par défaut.

Des retours passent par la planification différentielle existante (`PlanificationWorkflow`),
approuvée par le porteur. Plan approuvé : cette clôture se termine (`ITEREE`) et la fin du
nouveau `ProjetWorkflow` en ouvre une autre. Plan rejeté : retour à la question.

Signaux : `escalade_resolue`, `planification_terminee`, `projet_termine`, `interrupteur_arret`,
`reglages_modifies`. Mise à jour `verifier_tag` : dit avant toute réponse si un nom convient.
"""

import asyncio
import contextlib
import dataclasses
from collections.abc import Sequence
from dataclasses import replace
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.exceptions import ApplicationError, FailureError, WorkflowAlreadyStartedError
from temporalio.workflow import ParentClosePolicy

with workflow.unsafe.imports_passed_through():
    from cadence.adaptateurs.interface import OrdreDePasse
    from cadence.domaine.cloture import (
        MOTIF_AUCUN_RETOUR,
        OPTION_RELANCER_RECETTE,
        OPTIONS_RECETTE_EN_ECHEC,
        OPTIONS_VALIDATION_LIVRAISON,
        Choix,
        EtatCloture,
        choix_retenu,
        commentaire_de,
        options_tag,
        phrase_verification,
        validation_commentee,
    )
    from cadence.domaine.escalades import normaliser_options
    from cadence.domaine.etats.modele import (
        CategorieEscalade,
        EtatCompteRendu,
        TypePasse,
        Verdict,
    )
    from cadence.domaine.masquage import couper
    from cadence.pilotage.attente_acces import (
        PATCH_ATTENTE,
        PATCH_QUOTA_EN_COURS,
        PATCH_VEILLE,
        Annonce,
        attendre,
        delai,
    )
    from cadence.pilotage.escalade import EscaladeWorkflow, RecapitulatifWorkflow
    from cadence.pilotage.journal import nouvel_id
    from cadence.pilotage.passe import COURTE, RELANCES, PasseWorkflow
    from cadence.pilotage.planification import PlanificationWorkflow
    from cadence.pilotage.regles import (
        id_escalade,
        id_passe_finale,
        id_planification,
        id_recapitulatif_cloture,
    )
    from cadence.pilotage.types import (
        AttenteAcces,
        BilanRecetteFinale,
        ChangementCloture,
        ChoixModele,
        ClotureOuverte,
        CommentaireLivraison,
        ContexteChoix,
        DecisionConsignee,
        DemandeSelection,
        DemandeTag,
        EntreeCloture,
        EntreeEscalade,
        EntreePasse,
        EntreePlanification,
        EntreeRecapitulatif,
        EnvoiRetours,
        EtablissementRapport,
        Issue,
        IssuePasse,
        IssuePlanification,
        RapportEtabli,
        RefCloture,
        RefProjet,
        ReglagesModifies,
        RetoursEnvoyes,
        VeilleReglages,
    )

TENTATIVES_RECETTE_FINALE = 2
"""Une recette finale qui n'aboutit pas est refaite une fois avant de demander au porteur."""

ATTENTE_REESSAI = timedelta(seconds=5)

MOTIF_PLAN_NON_RETENU = (
    "Le plan d'itération n'a pas été retenu. Vos retours sont conservés : modifiez-les, "
    "renvoyez-les, ou poursuivez la livraison."
)


PATCH_RECAPITULATIF_EN_DERNIER = "cloture-recapitulatif-en-dernier"
"""Version (`workflow.patched`) : une livraison déjà close se rejoue telle quelle."""
PATCH_COMMENTAIRE_ACTUALISER = "cloture-commentaire-actualiser"
"""Le commentaire joint à « Repartir du code actuel » est noté (R4 de la recette S-29)."""


def _reprend_avant(a: AttenteAcces, b: AttenteAcces) -> bool:
    if a.porteur or b.porteur:
        return b.porteur and not a.porteur
    return a.reprise is not None and (b.reprise is None or a.reprise < b.reprise)


@workflow.defn(name="ClotureWorkflow")
class ClotureWorkflow:
    @workflow.init
    def __init__(self, entree: EntreeCloture) -> None:
        self._entree = entree
        self._sequence = 0
        self._cloture_id = self._nouvel_id()
        self._ouverte: ClotureOuverte | None = None
        self._decisions: dict[Any, DecisionConsignee] = {}
        self._escalades: list[Any] = []
        self._recapitulatif: Any = None
        self._heure = entree.reglages.heure_recapitulatif
        self._arret: bool | None = None
        """Dernier signal de pause ou d'arrêt ; `None` : l'état lu en base à l'ouverture."""
        self._tag_propose = ""
        self._verdict: str | None = None
        self._defauts: tuple[str, ...] = ()
        self._ecart_version: str | None = None
        self._tag: str | None = None
        self._refus: str | None = None
        """Pourquoi la dernière réponse n'a pas eu d'effet, montré avec la question rouverte."""
        self._rendre_retours = False
        self._approuvee = False
        self._rejetee = False
        self._projet_termine = False
        self._occupe = False
        """Écriture en cours (tag, retours) : une itération approuvée attend qu'elle finisse."""
        self._reglages_changes = 0
        """Signaux `reglages_modifies` reçus : une limite a pu être relevée."""
        self._reglages_lus = 0
        """Valeur de ce compteur au dernier choix de modèle."""
        self._attend_un_acces = False
        """Attente dite à l'écran Livraison, avec `_message`."""
        self._message: str | None = None
        self._veilles = 0
        self._empreinte = ""
        """Réglages au dernier choix de modèle (`ChoixModele.empreinte_reglages`)."""
        self._modeles_epuises: set[str] = set()
        """Modèles dont le quota s'est épuisé en cours de passe depuis la dernière attente."""
        self._essai_accepte = False
        """Le porteur confie la vérification à un modèle pas encore éprouvé (session 32)."""

    # --- Signaux et mise à jour ----------------------------------------------------------

    @workflow.signal(name="escalade_resolue")
    def escalade_resolue(self, decision: DecisionConsignee) -> None:
        self._decisions[decision.escalade_id] = decision

    @workflow.signal(name="planification_terminee")
    def planification_terminee(self, issue: IssuePlanification) -> None:
        if issue.approuvee:
            self._approuvee = True
        else:
            self._rejetee = True

    @workflow.signal(name="projet_termine")
    def projet_termine(self) -> None:
        """Un `ProjetWorkflow` a fini alors que cette clôture tournait encore."""
        self._projet_termine = True

    @workflow.signal(name="interrupteur_arret")
    def interrupteur_arret(self, actif: bool) -> None:
        self._arret = actif

    @workflow.signal(name="reglages_modifies")
    async def reglages_modifies(self, reglages: ReglagesModifies) -> None:
        self._reglages_changes += 1
        if reglages.heure_recapitulatif == self._heure:
            return
        self._heure = reglages.heure_recapitulatif
        if self._recapitulatif is not None and not self._recapitulatif.done():
            with contextlib.suppress(FailureError):  # terminé entre-temps
                await self._recapitulatif.signal("heure_recapitulatif", self._heure)

    @workflow.update(name="verifier_tag")
    async def verifier_tag(self, nom: str) -> str | None:
        """Pourquoi ce nom de tag serait refusé maintenant ; `None` s'il convient."""
        if self._ouverte is None:
            raise ApplicationError(
                "La livraison est en cours d'ouverture.", type="TagRefuse", non_retryable=True
            )
        refus: str | None = await self._activite(
            "verifier_tag",
            DemandeTag(self._ref(), nom),
            str | None,  # type: ignore[arg-type]
        )
        return refus

    # --- Déroulé --------------------------------------------------------------------------

    @workflow.run
    async def run(self, entree: EntreeCloture) -> EtatCloture:
        self._recapitulatif = await workflow.start_child_workflow(
            RecapitulatifWorkflow.run,
            EntreeRecapitulatif(
                entree.projet_id,
                entree.organisation_id,
                dataclasses.replace(entree.reglages, heure_recapitulatif=self._heure),
            ),
            id=id_recapitulatif_cloture(entree.projet_id),
            parent_close_policy=ParentClosePolicy.REQUEST_CANCEL,
        )
        corps = asyncio.create_task(self._derouler())
        iteree = False
        while not corps.done() and not iteree:
            await workflow.wait_condition(lambda: corps.done() or self._a_examiner())
            if corps.done():
                break
            iteree = self._approuvee or await self._autre_plan_execute()
        if iteree:
            corps.cancel()
            with contextlib.suppress(asyncio.CancelledError, FailureError):
                await corps
            etat = EtatCloture.ITEREE
            await self._changer(etat, "cloture.iteree")
        await self._fermer_enfants()
        if not iteree:
            etat = corps.result()
        await workflow.wait_condition(workflow.all_handlers_finished)
        if etat is EtatCloture.REMPLACEE or await self._autre_plan_execute():
            workflow.continue_as_new(
                dataclasses.replace(
                    entree,
                    reglages=dataclasses.replace(entree.reglages, heure_recapitulatif=self._heure),
                )
            )
        return etat

    def _a_examiner(self) -> bool:
        return (
            (self._approuvee or self._projet_termine)
            and not self._occupe
            and self._ouverte is not None
        )

    async def _autre_plan_execute(self) -> bool:
        """`projet_termine` ne compte que si un autre plan que celui de cette livraison est en
        vigueur : l'API a pu ouvrir la clôture juste avant la fin de `ProjetWorkflow`."""
        while self._projet_termine:
            self._projet_termine = False
            plan_id: str | None = await self._activite(
                "plan_en_vigueur",
                self._entree,
                str | None,  # type: ignore[arg-type]
            )
            if self._ouverte is None or plan_id != str(self._ouverte.plan_id):
                return True
        return False

    async def _derouler(self) -> EtatCloture:
        ouverte: ClotureOuverte = await self._activite(
            "ouvrir_cloture",
            replace(self._ref(), demande=self._entree.demande),
            ClotureOuverte,
        )
        self._ouverte = ouverte
        if self._arret is None:
            self._arret = ouverte.pause
        bilan = await self._recette_finale(ouverte)
        etabli: RapportEtabli = await self._activite(
            "etablir_rapport", EtablissementRapport(self._ref(), bilan), RapportEtabli
        )
        self._tag_propose = etabli.tag_propose
        self._verdict = bilan.verdict
        self._defauts = etabli.defauts
        self._ecart_version = etabli.ecart_version
        # Même refusé par la vérification finale, le produit attend le choix du porteur : rien
        # n'est écrit sur `main` ni planifié avant sa réponse.
        while True:
            etat = await (self._choisir_tag() if self._tag is None else self._valider())
            if etat is not None:
                return etat

    # --- Recette finale -------------------------------------------------------------------

    async def _recette_finale(self, ouverte: ClotureOuverte) -> BilanRecetteFinale:
        """Recette du produit entier jusqu'à un verdict, ou jusqu'à ce que le porteur décide de
        s'en passer ; le rapport dit alors pourquoi."""
        passe = 0
        while True:
            motif, attente = "", None
            remedes: tuple[str, ...] = ()
            tentatives = 0
            while tentatives < TENTATIVES_RECETTE_FINALE:
                choix, independante = await self._modele_disponible(ouverte)
                if choix.modele is None or choix.en_attente_budget:
                    attente = choix.attente
                    remedes = choix.remedes
                    motif = choix.justification or "aucun modèle disponible"
                    if attente is not None:
                        motif = attente.texte
                    break
                passe += 1
                issue = await self._passe(ouverte, choix, passe)
                if issue.arretee:
                    self._arret = True  # projet archivé : la suivante attend la restauration
                    continue
                bilan = self._interpreter(issue, choix.modele, independante)
                if bilan.motif_absence is None:
                    return bilan
                motif = bilan.motif_absence
                if (
                    issue.resultat is not None
                    and issue.resultat.quota_epuise is not None
                    and choix.modele not in self._modeles_epuises
                    and workflow.patched(f"{PATCH_QUOTA_EN_COURS}-{passe}")
                ):
                    # Accès arrêté en cours de passe : ce n'est pas un échec de la recette.
                    self._modeles_epuises.add(choix.modele)
                    continue
                tentatives += 1
            while True:
                decision = await self._demander_ou_reprendre(
                    ouverte,
                    attente,
                    EtatCloture.RECETTE_FINALE,
                    CategorieEscalade.TECHNIQUE,
                    "La vérification finale du produit n'a pas abouti : que faire ?",
                    motif,
                    "La livraison attend votre décision.",
                    (*OPTIONS_RECETTE_EN_ECHEC, *remedes),
                    next(iter(remedes), OPTION_RELANCER_RECETTE),
                )
                if decision is None:
                    break  # une limite a été relevée : la question est sans objet
                retenu = choix_retenu(decision.texte)
                if retenu is Choix.SANS_RECETTE:
                    return BilanRecetteFinale(motif_absence=motif)
                if retenu is Choix.ESSAI:
                    self._essai_accepte = True
                if retenu in (Choix.RELANCER_RECETTE, Choix.ESSAI):
                    break
                self._refus = self._sans_option(decision)
            await self._changer(EtatCloture.RECETTE_FINALE, "cloture.recette_relancee")

    async def _modele_disponible(self, ouverte: ClotureOuverte) -> tuple[ChoixModele, bool]:
        """Modèle de la vérification finale. Tous sur un accès arrêté : attend la reprise,
        dite à l'écran Livraison, sans passe ni question (RG-07). Rend la main sans modèle
        utilisable si rien ne se libère seul : le porteur décide."""
        entree = self._entree
        annonce: Annonce | None = None
        while True:
            await self._attendre_la_reprise()
            choix, independante = await self._choisir_modele(ouverte)
            if choix.projet_arrete:
                # Arrêt relu en base : son signal s'est perdu pendant une panne de Temporal.
                self._arret = True
                continue
            attente = choix.attente
            if attente is None or attente.porteur or not workflow.patched(PATCH_ATTENTE):
                if self._attend_un_acces:
                    self._attend_un_acces, self._message = False, None
                    if attente is None:
                        await self._changer(EtatCloture.RECETTE_FINALE, "cloture.acces_disponible")
                return choix, independante
            self._modeles_epuises.clear()
            if attente.texte != self._message:
                self._attend_un_acces, self._message = True, attente.texte
                await self._changer(
                    EtatCloture.RECETTE_FINALE,
                    "cloture.en_attente_acces",
                    message=f"La vérification finale attend. {attente.texte}",
                    reprise=attente.reprise,
                )
            if annonce is None:
                annonce = Annonce(
                    entree.projet_id,
                    entree.organisation_id,
                    entree.reglages.fuseau,
                    "Vérification finale du produit",
                )
            veille = self._veille_reglages()
            await attendre(
                lambda: self._reglages_changes != self._reglages_lus or bool(self._arret),
                veille,
                delai(attente, workflow.now(), veille is not None),
                annonce.pendant(attente, self._veilles, self._nouvel_id),
            )

    async def _attendre_la_reprise(self) -> None:
        """Projet en pause ou en arrêt d'urgence : la base dit la reprise si son signal se perd."""
        if not self._arret:
            return
        ref = RefProjet(self._entree.projet_id, self._entree.organisation_id)
        veille = ("attendre_reprise", ref) if self._veille_possible() else None
        if await attendre(lambda: not self._arret, veille):
            self._arret = False

    def _veille_reglages(self) -> tuple[str, VeilleReglages] | None:
        """Guette en base un changement depuis le dernier choix de modèle."""
        if not self._empreinte or not self._veille_possible():
            return None
        return "attendre_reglages", VeilleReglages(self._entree.projet_id, self._empreinte)

    def _veille_possible(self) -> bool:
        # Rang de l'attente : une réponse lue pendant un rejeu vaut pour toute la vie du workflow.
        self._veilles += 1
        return workflow.patched(f"{PATCH_VEILLE}-{self._veilles}")

    async def _choisir_modele(self, ouverte: ClotureOuverte) -> tuple[ChoixModele, bool]:
        """Un modèle qui n'a rien développé dans le projet ; à défaut, un modèle du catalogue
        (RG-02 vaut par session, et chacune a eu sa recette indépendante). Tous arrêtés :
        celui dont l'accès reprend le plus tôt."""
        self._reglages_lus = self._reglages_changes
        choix = await self._selection(ouverte.developpeurs)
        self._empreinte = choix.empreinte_reglages
        if ouverte.developpeurs and (choix.modele is None or choix.en_attente_budget):
            repli = await self._selection(())
            if repli.modele is not None and not repli.en_attente_budget:
                return repli, False
            if repli.attente is not None and (
                choix.attente is None or _reprend_avant(repli.attente, choix.attente)
            ):
                return repli, False
        return choix, True

    async def _selection(self, developpeurs: tuple[str, ...]) -> ChoixModele:
        entree = self._entree
        choix: ChoixModele = await self._activite(
            "choisir_modele",
            DemandeSelection(
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                session_numero="",
                type_passe=TypePasse.RECETTE_FINALE,
                instant=workflow.now(),
                fuseau=entree.reglages.fuseau,
                adaptateur_projet=entree.adaptateur,
                contexte=ContexteChoix(
                    developpeurs=developpeurs, essai_accepte=self._essai_accepte
                ),
            ),
            ChoixModele,
        )
        return choix

    async def _passe(self, ouverte: ClotureOuverte, choix: ChoixModele, numero: int) -> IssuePasse:
        entree = self._entree
        assert choix.modele is not None  # noqa: S101 (vérifié par l'appelant)
        ordre = OrdreDePasse(
            passe_id=self._nouvel_id(),
            session_numero="",
            type_passe=TypePasse.RECETTE_FINALE,
            agent=choix.modele,
            depot=entree.depot,
            # Branche locale à la passe, créée sur le commit livré et jamais poussée.
            branche=f"recette-finale/{ouverte.numero}",
            commit_depart=ouverte.commit,
            duree_max=entree.reglages.duree_max_passe,
            modele=choix.modele,
        )
        issue: IssuePasse = await workflow.execute_child_workflow(
            PasseWorkflow.run,
            EntreePasse(
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                numero_passe=numero,
                ordre=ordre,
                adaptateur=choix.adaptateur or entree.adaptateur,
                reglages=entree.reglages,
                plafond_passe_eur=ouverte.plafond_passe_eur,
                session_nom=f"Recette finale de la livraison {ouverte.numero}",
                plan_id=ouverte.plan_id,
                recette_finale=ouverte.consigne,
            ),
            id=id_passe_finale(entree.projet_id, ouverte.numero, numero),
            parent_close_policy=ParentClosePolicy.REQUEST_CANCEL,
        )
        return issue

    @staticmethod
    def _interpreter(issue: IssuePasse, modele: str, independante: bool) -> BilanRecetteFinale:
        rendu = issue.resultat.compte_rendu if issue.resultat is not None else None
        if issue.issue is not Issue.TERMINEE or rendu is None:
            return BilanRecetteFinale(motif_absence=issue.motif or "la passe a échoué")
        if rendu.etat is not EtatCompteRendu.TERMINEE or rendu.verdict is None:
            besoins = " ; ".join(b.question for b in rendu.besoins_humains)
            return BilanRecetteFinale(
                motif_absence=f"l'agent s'est déclaré bloqué : {besoins or 'sans explication'}"
            )
        if rendu.verdict is not Verdict.REFUSEE and not rendu.essais:
            return BilanRecetteFinale(
                motif_absence="verdict favorable sans aucun essai hors checklist"
            )
        return BilanRecetteFinale(
            verdict=rendu.verdict.value,
            modele=modele,
            independante=independante,
            reserves=rendu.reserves,
            non_verifies=rendu.non_verifie,
            defauts=rendu.defauts,
            guide=rendu.guide,
        )

    # --- Tag, essais et validation ----------------------------------------------------------

    async def _choisir_tag(self) -> EtatCloture | None:
        ouverte = self._ouverte
        assert ouverte is not None  # noqa: S101 (ouverte au début de `_derouler`)
        refusee = self._verdict == Verdict.REFUSEE.value
        options = options_tag(self._tag_propose, ouverte.commit, refusee)
        decision = await self._demander(
            EtatCloture.TAG_A_CHOISIR,
            CategorieEscalade.LIVRAISON,
            "La vérification finale a refusé le produit : l'essayer ou le corriger d'abord ?"
            if refusee
            else f"Quel nom donner à la livraison {ouverte.numero} du projet ?",
            f"Le plan est entièrement exécuté. {phrase_verification(self._verdict)} "
            + (f"Défauts relevés : {' ; '.join(self._defauts)}. " if refusee else "")
            + f"Le tag marquera le commit {ouverte.commit[:7]} ; "
            "vous essayerez le produit ensuite."
            + (f"\n{self._ecart_version}" if self._ecart_version else ""),
            "Aucun tag n'est posé et aucune correction n'est lancée sans votre accord.",
            options,
            options[0],
        )
        retenu = choix_retenu(decision.texte)
        if retenu is Choix.ACTUALISER:
            if commentaire_de(decision.texte, options) and workflow.patched(
                PATCH_COMMENTAIRE_ACTUALISER
            ):
                await self._noter(decision, options)
            await self._changer(EtatCloture.REMPLACEE, "cloture.remplacee")
            return EtatCloture.REMPLACEE
        if retenu is Choix.RETOURS:
            await self._noter(decision, options)
            await self._iterer(decision.auteur)
        elif retenu in (Choix.TAG, Choix.AUTRE_TAG):
            nom = (
                self._tag_propose
                if retenu is Choix.TAG
                else commentaire_de(decision.texte, options)
            )
            self._occupe = True
            if retenu is Choix.TAG:
                await self._noter(decision, options)
            self._refus = await self._activite(
                "poser_tag",
                DemandeTag(self._ref(), nom, decision.auteur),
                str | None,  # type: ignore[arg-type]
            )
            if self._refus is None:
                self._tag = nom
                await self._activite("publier_livraison", self._ref())
            self._occupe = False
        else:
            self._refus = self._sans_option(decision)
        return None

    async def _valider(self) -> EtatCloture | None:
        decision = await self._demander(
            EtatCloture.EN_ESSAI,
            CategorieEscalade.LIVRAISON,
            f"Validez-vous la livraison {self._tag} ?",
            "Essayez le produit en suivant le guide de test de l'écran « Livraison », puis "
            "validez, ou envoyez vos défauts et vos améliorations.",
            "Le projet reste ouvert jusqu'à votre réponse, sans limite de durée.",
            OPTIONS_VALIDATION_LIVRAISON,
            None,
        )
        retenu = choix_retenu(decision.texte)
        if retenu is Choix.VALIDER:
            await self._noter(decision, OPTIONS_VALIDATION_LIVRAISON)
            self._refus = await self._activite(
                "refus_validation",
                self._ref(),
                str | None,  # type: ignore[arg-type]
            )
            if self._refus is None:
                await self._changer(
                    EtatCloture.CLOTUREE,
                    "projet.cloture",
                    valide_par=decision.auteur,
                    acteur=decision.auteur,
                )
                return EtatCloture.CLOTUREE
            commentaire = commentaire_de(decision.texte, OPTIONS_VALIDATION_LIVRAISON)
            if commentaire:
                self._refus = validation_commentee(commentaire)
        elif retenu is Choix.RETOURS:
            await self._noter(decision, OPTIONS_VALIDATION_LIVRAISON)
            await self._iterer(decision.auteur)
        else:
            self._refus = self._sans_option(decision)
        return None

    @staticmethod
    def _sans_option(decision: DecisionConsignee) -> str:
        return (
            f"Votre réponse « {couper(decision.texte, 200)} » ne choisit aucune option : rien "
            "n'a été fait. Choisissez une option."
        )

    # --- Itération ----------------------------------------------------------------------------

    async def _noter(self, decision: DecisionConsignee, options: Sequence[str]) -> None:
        """Le commentaire joint à une réponse devient toujours un retour du porteur."""
        commentaire = commentaire_de(decision.texte, options)
        if commentaire:
            await self._activite(
                "noter_commentaire", CommentaireLivraison(self._ref(), decision.auteur, commentaire)
            )

    async def _iterer(self, auteur: str) -> None:
        """Retours écrits dans la spécification puis planification différentielle. Ne rend la
        main que si rien n'est envoyé ou si le plan n'est pas retenu : un plan approuvé met fin
        à la clôture (`run`)."""
        self._occupe = True
        envoi: RetoursEnvoyes = await self._activite(
            "envoyer_retours", EnvoiRetours(self._ref(), auteur), RetoursEnvoyes
        )
        if envoi.nombre == 0:
            self._occupe = False
            self._refus = MOTIF_AUCUN_RETOUR
            return
        await self._activite("publier_livraison", self._ref())
        self._rejetee = False
        await self._changer(EtatCloture.EN_ITERATION, "cloture.iteration", acteur=auteur)
        handle = await self._planifier(envoi.version)
        self._occupe = False
        await workflow.wait_condition(
            lambda: self._rejetee or (handle is not None and handle.done())
        )
        motif = MOTIF_PLAN_NON_RETENU
        if not self._rejetee and handle is not None:
            try:
                if await handle is not None:
                    self._approuvee = True
                    await workflow.wait_condition(lambda: False)  # `run` annule cette attente
            except FailureError as erreur:
                motif = f"La planification a échoué : {erreur.cause or erreur}. {motif}"
        self._refus = motif
        self._rendre_retours = True

    async def _planifier(self, version: int) -> Any:
        """Démarre la planification, ou signale la nouvelle version à celle qui tourne déjà
        (lancée par le webhook de ce même commit, ou par le porteur)."""
        entree, ouverte = self._entree, self._ouverte
        assert ouverte is not None  # noqa: S101 (ouverte au début de `_derouler`)
        while True:
            try:
                return await workflow.start_child_workflow(
                    PlanificationWorkflow.run,
                    EntreePlanification(
                        projet_id=entree.projet_id,
                        organisation_id=entree.organisation_id,
                        depot=entree.depot,
                        projet_nom=ouverte.consigne.projet_nom,
                        adaptateur=entree.adaptateur,
                        reglages=dataclasses.replace(
                            entree.reglages, heure_recapitulatif=self._heure
                        ),
                        parallelisme_max=ouverte.parallelisme_max,
                        recettes_max=ouverte.recettes_max,
                        plafond_passe_eur=ouverte.plafond_passe_eur,
                    ),
                    id=id_planification(entree.projet_id),
                    parent_close_policy=ParentClosePolicy.ABANDON,
                )
            except WorkflowAlreadyStartedError:
                en_cours = workflow.get_external_workflow_handle(id_planification(entree.projet_id))
                try:
                    await en_cours.signal("specification_modifiee", version)
                except FailureError:  # elle vient de finir : on en démarre une autre
                    await workflow.sleep(ATTENTE_REESSAI)
                else:
                    return None

    # --- Outils -------------------------------------------------------------------------------

    async def _demander(self, *question: Any) -> DecisionConsignee:
        """Pose une question au porteur (`_poser`) et attend sa réponse, sans limite de durée."""
        escalade_id = await self._poser(*question)
        await workflow.wait_condition(lambda: escalade_id in self._decisions)
        return self._decisions.pop(escalade_id)

    async def _demander_ou_reprendre(
        self, ouverte: ClotureOuverte, attente: AttenteAcces | None, *question: Any
    ) -> DecisionConsignee | None:
        """Comme `_demander` ; si la question vient d'un accès arrêté, un changement dans
        Réglages qui rend un modèle disponible l'annule (`None`)."""
        if attente is None:
            return await self._demander(*question)
        escalade_id = await self._poser(*question)
        while True:
            await attendre(
                lambda: (
                    escalade_id in self._decisions or self._reglages_changes != self._reglages_lus
                ),
                self._veille_reglages(),
            )
            if escalade_id in self._decisions:
                return self._decisions.pop(escalade_id)
            choix, _ = await self._choisir_modele(ouverte)
            if choix.attente is None or not choix.attente.porteur:
                handle = self._escalades[-1]
                if not handle.done():
                    with contextlib.suppress(FailureError):  # close entre-temps
                        await handle.signal(
                            "annuler", "sans objet : un accès est de nouveau disponible"
                        )
                return None

    async def _poser(
        self,
        etat: EtatCloture,
        categorie: CategorieEscalade,
        question: str,
        contexte: str,
        bloque: str,
        options: Sequence[str],
        recommandation: str | None,
    ) -> Any:
        """Ouvre une question (`EscaladeWorkflow`) et la montre à l'écran Livraison."""
        entree = self._entree
        refus, self._refus = self._refus, None
        rendre, self._rendre_retours = self._rendre_retours, False
        escalade_id = self._nouvel_id()
        handle = await workflow.start_child_workflow(
            EscaladeWorkflow.run,
            EntreeEscalade(
                escalade_id=escalade_id,
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                categorie=categorie,
                question=question,
                contexte=f"{refus}\n{contexte}" if refus else contexte,
                bloque=bloque,
                options=normaliser_options(options),
                recommandation=recommandation,
                workflow_a_prevenir=workflow.info().workflow_id,
                signal_reponse="escalade_resolue",
                recapitulatif_workflow_id=id_recapitulatif_cloture(entree.projet_id),
                reglages=entree.reglages,
                suspend=True,
            ),
            id=id_escalade(entree.projet_id, escalade_id),
            parent_close_policy=ParentClosePolicy.REQUEST_CANCEL,
        )
        self._escalades.append(handle)
        await self._changer(
            etat,
            "cloture.en_attente",
            escalade_id=escalade_id,
            message=refus or (contexte if categorie is CategorieEscalade.TECHNIQUE else None),
            rendre_retours=rendre,
        )
        return escalade_id

    async def _changer(self, etat: EtatCloture, type_evenement: str, **options: Any) -> None:
        await self._activite(
            "changer_etat_cloture",
            ChangementCloture(self._ref(), etat, type_evenement, **options),
        )

    async def _fermer_enfants(self) -> None:
        """Récapitulatif et questions encore ouvertes : sans objet, annulés."""
        if self._escalades and workflow.patched(PATCH_RECAPITULATIF_EN_DERNIER):
            # Les questions d'abord : le dernier récapitulatif les compte (DP-7).
            for escalade in self._escalades:
                if not escalade.done():
                    escalade.cancel()
            await asyncio.gather(*self._escalades, return_exceptions=True)
        enfants = [self._recapitulatif, *self._escalades]
        for handle in enfants:
            if not handle.done():
                handle.cancel()
        await asyncio.gather(*enfants, return_exceptions=True)

    def _ref(self) -> RefCloture:
        entree = self._entree
        return RefCloture(
            self._cloture_id,
            entree.projet_id,
            entree.organisation_id,
            entree.depot,
            self._nouvel_id(),
            workflow.now(),
        )

    def _nouvel_id(self) -> Any:
        self._sequence += 1
        return nouvel_id(self._sequence)

    async def _activite(self, nom: str, argument: Any, result_type: type | None = None) -> Any:
        return await workflow.execute_activity(
            nom,
            argument,
            result_type=result_type,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )


__all__ = ["ClotureWorkflow"]
