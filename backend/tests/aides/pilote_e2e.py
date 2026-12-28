"""Pilote du backend de test de l'interface (session 12).

`FauxPilote` (tests de contrat de l'API) accepte les signaux sans effet. Les parcours de
l'interface doivent, eux, **voir** l'effet d'une action humaine : une session bloquée qui
reprend après la réponse du porteur, une session abandonnée. Ce pilote rejoue donc, sans
Temporal, ce que font les workflows à réception de ces actions, avec le code de production :

- réponse à une escalade (`EscaladeWorkflow.repondre`) : réponse contrôlée par
  `valider_reponse` du domaine, décision écrite (`ecrire_decision`, faux dépôt en mémoire)
  puis consignée (`consigner_decision`) **avant** toute reprise (RG-11) ; puis signal
  `reponse_humaine` à la session, traduit en `ReponseHumaine` ;
- signal `abandon` (`SessionWorkflow.abandon`) : `Abandon` ;
- la transition est **décidée par la machine à états du domaine** (`appliquer`), puis écrite
  par l'activité `enregistrer_transition` ; l'arrêt de la passe en cours (`ArreterPasse`) est
  clos par `clore_passe` et les escalades ouvertes d'une session abandonnée sont annulées
  par `annuler_escalade`, comme le font les workflows.

L'état mémorisé par `SessionWorkflow` (`etat_avant_blocage`) est relu dans le journal : la
dernière transition de la session vers `BLOQUEE`. Ce n'est pas un mécanisme de production :
seulement l'outillage des essais de bout en bout, tout le reste de la pile étant réel.

Le test d'un abonnement (session 30) rend, après un instant, un résultat fixe, rangé par
l'activité de production `clore_essai_acces` : ni conteneur, ni CLI, ni jeton.

La vérification des modèles (session 32) passe par les activités de production, avec un faux
OpenRouter : un modèle de plus, et sans tarif, à chaque vérification.

Une clé d'API ajoutée (session 34) est mise en service après un instant par l'activité de
production, dans une passerelle en mémoire.
"""

import asyncio
import tempfile
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.api import FauxPilote
from aides.passerelle import FaussePasserelle
from aides.pilotage import NotifieurMemoire
from cadence.adaptateurs.interface import IssueEssai, RelevePublie, ResultatEssai
from cadence.api.pilote import EtatEssai
from cadence.domaine.escalades import (
    EtatEscalade,
    Reponse,
    ReponseInvalide,
    laisser_bloquee,
    texte_decision,
    valider_reponse,
)
from cadence.domaine.etats.actions import ArreterPasse
from cadence.domaine.etats.evenements import Abandon, ReponseHumaine
from cadence.domaine.etats.modele import (
    CategorieEscalade,
    Etat,
    TransitionInterdite,
    TypePasse,
)
from cadence.domaine.etats.modele import (
    Session as SessionDomaine,
)
from cadence.domaine.etats.table import appliquer
from cadence.domaine.fenetres import Fenetre
from cadence.github.faux_depot import DepotSimule, FauxDepot
from cadence.persistance.coffre import Coffre
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Escalade, Evenement, Passe, Session
from cadence.pilotage.activites import ActivitesPersistance
from cadence.pilotage.activites_escalade import ActivitesEscalade, ParametresCourriel
from cadence.pilotage.activites_essai import ActivitesEssai
from cadence.pilotage.activites_synchro import ActivitesSynchro
from cadence.pilotage.activites_veille import ActivitesVeille
from cadence.pilotage.escalade import ReponseRefusee
from cadence.pilotage.types import (
    ADAPTATEUR_SIMULE,
    AnnulationEscalade,
    ClotureEssai,
    CloturePasse,
    DecisionConsignee,
    EcritureDecision,
    EcritureEvenement,
    EcritureFichierDecision,
    EcritureTransition,
    EntreeEscalade,
    EntreeEssaiAcces,
    EntreeVeille,
    OrdreVeille,
    ReponseEscalade,
)

ACTEUR_ORCHESTRATEUR = "orchestrateur"
MOTEUR_COUPE = Path(tempfile.gettempdir()) / "cadence-e2e-moteur-coupe"
"""Fichier présent : Temporal ne répond plus (`serveur_e2e moteur coupe`), l'API tourne.
Il peut nommer la seule demande coupée (`moteur coupe --demande demarrage`) : la panne tombe alors
entre l'approbation du plan et le démarrage du projet."""
MOTIF_ABANDON = "sans objet : la session ou le projet est terminé"


@dataclass
class PiloteE2E(FauxPilote):
    """`FauxPilote` dont les actions humaines ont l'effet qu'elles ont en production."""

    fabrique: async_sessionmaker[AsyncSession] | None = None
    organisation_id: uuid.UUID | None = None
    depot: FauxDepot = field(default_factory=FauxDepot)
    passerelle: FaussePasserelle | None = None
    coffre: Coffre | None = None
    _essai: asyncio.Task[None] | None = None
    _veille: asyncio.Task[None] | None = None
    _verifications: int = 0
    _synchros: set[asyncio.Task[None]] = field(default_factory=set)

    def _appeler(self, *appel: Any) -> None:
        coupee = MOTEUR_COUPE.read_text() if MOTEUR_COUPE.exists() else None
        self.injoignable = coupee is not None and coupee in ("", appel[0])
        super()._appeler(*appel)

    def _fabrique(self) -> async_sessionmaker[AsyncSession]:
        if self.fabrique is None or self.organisation_id is None:  # pragma: no cover
            raise RuntimeError("PiloteE2E sans base ni organisation")
        return self.fabrique

    def _activites_escalade(self) -> ActivitesEscalade:
        return ActivitesEscalade(
            self._fabrique(),
            lambda _nom: DepotSimule(self.depot),
            NotifieurMemoire(),
            ParametresCourriel(lien_tableau_de_bord="http://localhost"),
        )

    # --- Réponse à une escalade ---------------------------------------------------------

    async def repondre_escalade(
        self, projet_id: uuid.UUID, escalade_id: uuid.UUID, reponse: ReponseEscalade
    ) -> DecisionConsignee:
        self._appeler("reponse", projet_id, escalade_id, reponse)
        async with self._fabrique()() as bd:
            escalade = await bd.scalar(
                select(Escalade).where(
                    Escalade.organisation_id == self.organisation_id, Escalade.id == escalade_id
                )
            )
            if escalade is None:
                raise ReponseRefusee(
                    "Cette escalade n'attend plus de réponse : déjà répondue, annulée ou inconnue."
                )
            session = await bd.get(Session, escalade.session_id) if escalade.session_id else None
        options = tuple(str(o) for o in escalade.options)
        try:
            normalisee = valider_reponse(
                EtatEscalade(escalade.etat), options, Reponse(reponse.choix, reponse.commentaire)
            )
        except ReponseInvalide as erreur:
            raise ReponseRefusee(str(erreur)) from None
        entree = EntreeEscalade(
            escalade_id=escalade.id,
            projet_id=projet_id,
            organisation_id=escalade.organisation_id,
            categorie=CategorieEscalade(escalade.categorie),
            question=escalade.question,
            contexte=escalade.contexte or "",
            bloque=escalade.bloque or "",
            options=options,
            recommandation=escalade.recommandation,
            session_numero=session.numero if session else None,
            session_nom=session.nom if session else None,
        )
        maintenant = datetime.now(UTC)
        activites = self._activites_escalade()
        fichier = await activites.ecrire_decision(
            EcritureFichierDecision(
                entree, texte_decision(options, normalisee), reponse.auteur, maintenant
            )
        )
        await activites.consigner_decision(
            EcritureDecision(
                decision_id=uuid7(),
                evenement_id=uuid7(),
                escalade=entree,
                reponse=fichier.texte,
                auteur=reponse.auteur,
                horodatage=maintenant,
                fichier=fichier,
            )
        )
        decision = DecisionConsignee(
            escalade.id, fichier.chemin, fichier.commit, fichier.texte, reponse.auteur
        )
        # RG-11 : décision consignée ; la session qui attendait peut reprendre.
        if session is not None and session.etat == Etat.BLOQUEE.value:
            await self._appliquer(
                projet_id,
                session.numero,
                ReponseHumaine(
                    decision_consignee=True, laisser_bloquee=laisser_bloquee(fichier.texte)
                ),
                reponse.auteur,
                {"escalade": str(escalade.id), "decision": fichier.chemin},
            )
        return decision

    # --- Test d'un abonnement (session 30) ----------------------------------------------

    async def demarrer_essai_acces(self, entree: EntreeEssaiAcces) -> bool:
        if not await super().demarrer_essai_acces(entree):
            return False
        self._essai = asyncio.create_task(self._conclure_essai(entree))
        return True

    async def _conclure_essai(self, entree: EntreeEssaiAcces) -> None:
        await asyncio.sleep(1.5)
        maintenant = datetime.now(UTC)
        await ActivitesEssai(self._fabrique(), {}).clore_essai_acces(
            ClotureEssai(
                entree=entree,
                resultat=ResultatEssai(
                    IssueEssai.VALIDE,
                    "La CLI officielle a répondu avec ce jeton.",
                    Decimal("0.0245"),
                    "usd_cli",
                    releves=(
                        RelevePublie(
                            Fenetre.HEURE, 5, Decimal(42), maintenant + timedelta(hours=2)
                        ),
                    ),
                ),
                instant=maintenant,
                cout_id=uuid7(),
                evenement_id=uuid7(),
                quota_evenement_id=uuid7(),
            )
        )
        self.essai = EtatEssai.TERMINE

    # --- Veille des modèles (session 32) --------------------------------------------------

    async def demarrer_veille(self, organisation_id: uuid.UUID) -> bool:
        if not await super().demarrer_veille(organisation_id):
            return False
        self._veille = asyncio.create_task(self._verifier_modeles(organisation_id))
        return True

    async def _verifier_modeles(self, organisation_id: uuid.UUID) -> None:
        self._verifications += 1
        nombre = self._verifications

        def openrouter(_: httpx.Request) -> httpx.Response:
            modeles = [
                {
                    "id": f"editeur-e2e/modele-{n}",
                    "name": f"Modèle E2E {n}",
                    "context_length": 200_000,
                    "supported_parameters": ["tools"],
                    "pricing": {"prompt": "0.000001", "completion": "0.000002"},
                }
                for n in range(nombre + 1)
            ]
            return httpx.Response(200, json={"data": modeles, "total_count": len(modeles)})

        activites = ActivitesVeille(
            self._fabrique(), {}, environ={}, transport=httpx.MockTransport(openrouter)
        )
        for source in await activites.sources_a_verifier(EntreeVeille(organisation_id)):
            if source.fournisseur == "openrouter":
                await activites.verifier_modeles(OrdreVeille(source, uuid7(), datetime.now(UTC)))
        self.veille = EtatEssai.TERMINE

    # --- Clés d'API portées dans la passerelle (session 34) ---------------------------------

    async def synchroniser_passerelle(self) -> bool:
        await super().synchroniser_passerelle()
        tache = asyncio.create_task(self._synchroniser())
        self._synchros.add(tache)
        tache.add_done_callback(self._synchros.discard)
        return True

    async def _synchroniser(self) -> None:
        await asyncio.sleep(1)
        if self.passerelle is not None:
            await ActivitesSynchro(
                self._fabrique(), self.passerelle.grille, self.passerelle, self.coffre
            ).synchroniser_passerelle()

    # --- Signaux de session ---------------------------------------------------------------

    async def signaler_session(
        self, projet_id: uuid.UUID, numero: str, signal: str, *arguments: Any
    ) -> bool:
        await super().signaler_session(projet_id, numero, signal, *arguments)
        if signal == "abandon":
            auteur = str(arguments[0]) if arguments else ACTEUR_ORCHESTRATEUR
            await self._appliquer(projet_id, numero, Abandon(), auteur, {})
        if signal == "reprise":
            await self._appliquer(
                projet_id, numero, ReponseHumaine(True), str(arguments[0]), {"reprise": True}
            )
        return True

    # --- Machine à états --------------------------------------------------------------------

    async def _etat_domaine(
        self, bd: AsyncSession, session: Session
    ) -> tuple[SessionDomaine, Passe | None]:
        passes = list(
            await bd.scalars(
                select(Passe)
                .where(
                    Passe.organisation_id == self.organisation_id, Passe.session_id == session.id
                )
                .order_by(Passe.numero, Passe.debut)
            )
        )
        en_cours = next((p for p in reversed(passes) if p.etat == "EN_COURS"), None)
        avant_blocage: Etat | None = None
        if session.etat == Etat.BLOQUEE.value:
            transitions = await bd.scalars(
                select(Evenement)
                .where(
                    Evenement.organisation_id == self.organisation_id,
                    Evenement.session_id == session.id,
                    Evenement.type == "session.transition",
                )
                .order_by(Evenement.cree_le.desc())
            )
            for evenement in transitions:
                if (
                    evenement.donnees.get("vers") == Etat.BLOQUEE.value
                    and evenement.donnees.get("de") != Etat.BLOQUEE.value
                ):
                    avant_blocage = Etat(evenement.donnees["de"])
                    break
        etat = SessionDomaine(
            numero=session.numero,
            etat=Etat(session.etat),
            nb_recettes_refusees=session.nb_recettes_refusees,
            passe_en_cours=TypePasse(en_cours.type) if en_cours else None,
            derniere_passe=TypePasse(passes[-1].type) if passes else None,
            etat_avant_blocage=avant_blocage,
        )
        return etat, en_cours

    async def _appliquer(
        self,
        projet_id: uuid.UUID,
        numero: str,
        evenement: ReponseHumaine | Abandon,
        acteur: str,
        donnees: dict[str, Any],
    ) -> None:
        fabrique = self._fabrique()
        async with fabrique() as bd:
            session = await bd.scalar(
                select(Session).where(
                    Session.organisation_id == self.organisation_id,
                    Session.projet_id == projet_id,
                    Session.numero == numero,
                )
            )
            if session is None:
                return
            avant, passe = await self._etat_domaine(bd, session)
            ouvertes = list(
                await bd.scalars(
                    select(Escalade.id).where(
                        Escalade.session_id == session.id,
                        Escalade.etat == EtatEscalade.OUVERTE.value,
                    )
                )
            )
        try:
            resultat = appliquer(avant, evenement)
        except TransitionInterdite:
            return  # le pilotage la journalise et escalade ; sans objet pour les essais
        maintenant = datetime.now(UTC)
        org = session.organisation_id
        persistance = ActivitesPersistance(fabrique)
        if passe is not None and any(isinstance(a, ArreterPasse) for a in resultat.actions):
            await persistance.clore_passe(
                CloturePasse(
                    passe_id=passe.id,
                    projet_id=projet_id,
                    organisation_id=org,
                    session_numero=numero,
                    evenement_id=uuid7(),
                    etat="ECHEC",
                    fin=maintenant,
                    motif_echec="passe arrêtée : session abandonnée",
                    # Données de démonstration : passes menées par l'agent simulé.
                    adaptateur=ADAPTATEUR_SIMULE,
                )
            )
        await persistance.enregistrer_transition(
            EcritureTransition(
                evenement=EcritureEvenement(
                    id=uuid7(),
                    projet_id=projet_id,
                    organisation_id=org,
                    type="session.transition",
                    acteur=acteur,
                    horodatage=maintenant,
                    donnees={
                        "de": avant.etat.value,
                        "vers": resultat.session.etat.value,
                        "transition": resultat.transition,
                        "evenement": type(evenement).__name__,
                        **donnees,
                    },
                    session_numero=numero,
                ),
                etat=resultat.session.etat,
                nb_recettes_refusees=resultat.session.nb_recettes_refusees,
            )
        )
        if resultat.session.est_finale:
            # Session terminée : ses escalades sont annulées (`EscaladeWorkflow` annulé).
            activites = self._activites_escalade()
            for escalade_id in ouvertes:
                await activites.annuler_escalade(
                    AnnulationEscalade(
                        escalade_id=escalade_id,
                        projet_id=projet_id,
                        organisation_id=org,
                        evenement_id=uuid7(),
                        motif=MOTIF_ABANDON,
                        horodatage=maintenant,
                        session_numero=numero,
                    )
                )
