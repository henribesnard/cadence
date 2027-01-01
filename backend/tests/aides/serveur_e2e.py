"""Backend de test des essais de bout en bout de l'interface (session 11).

L'interface est essayée contre la **vraie** API (routes, base PostgreSQL, journal, flux SSE
par `LISTEN/NOTIFY`) ; seuls ces éléments extérieurs sont remplacés, comme dans les tests
d'intégration de l'API :

- le modèle de langue du dialogue, par `ModeleDeDemonstration` (session 33) ;
- GitHub, par `FausseIdentite` (`/auth/connexion?login=x` authentifie `x`) ;
- le pilotage Temporal, par `PiloteE2E` (`aides.pilote_e2e`) : une réponse à une escalade et
  un abandon ont l'effet qu'ils ont en production (décision consignée, puis transition décidée
  par la machine à états du domaine et écrite par les activités du pilotage).

Commandes (depuis `backend/`, `PYTHONPATH=tests`, infrastructure démarrée) :

```
python -m aides.serveur_e2e preparer                 # base neuve, migrée, démonstration
python -m aides.serveur_e2e servir --port 8000 --tableau http://localhost:4173
python -m aides.serveur_e2e transition 06 EN_DEVELOPPEMENT
python -m aides.serveur_e2e passe 06 DEVELOPPEMENT --agent simule --modele modele-demo-dev
python -m aides.serveur_e2e passe 06 DEVELOPPEMENT --close --consommation 0.79 --motif "RG-08 …"
python -m aides.serveur_e2e escalade 06 "Question posée au porteur ?"
python -m aides.serveur_e2e choix 04 --modele m --adaptateur claude_code --acces a --aucun
python -m aides.serveur_e2e planifier <projet_id> --pause 1.5
python -m aides.serveur_e2e forfait mon-abonnement 85 --minutes 90
python -m aides.serveur_e2e dialogue                 # projet du dialogue ; rend ses identifiants
python -m aides.serveur_e2e dialogue --passe <projet> <session>
python -m aides.serveur_e2e escalade 06 "Question ?" --bloquer --option "Oui" --option "Non" \
    --recommandation "A" --contexte "Ligne 1" --contexte "Ligne 2"
```

`--bloquer` met d'abord la session `BLOQUEE` (transition écrite comme `transition`), comme le
fait le pilotage quand un agent demande une décision.

```
```

`transition`, `passe` et `escalade` passent par les **activités du pilotage**
(`enregistrer_transition`, `ouvrir_passe`, `creer_escalade`) : l'écriture en base et
l'événement du journal sont ceux de la production. `planifier` déroule de même les activités
de la planification (ouverture, critique, contrôle du plan, plan proposé) sur un faux dépôt
où le planificateur simulé a écrit sa critique et son plan, avec une pause entre les étapes
pour que l'interface les reçoive l'une après l'autre par le flux SSE.
Tout est fictif (jeu `cadence-demo`) ; aucune valeur secrète réelle n'est utilisée.
"""

import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import NoReturn

import uvicorn
from sqlalchemy import delete, make_url, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from aides.api import application_de_test, configuration_api
from aides.dialogue import Jeu, creer_jeu, demarrer_passe, ouvrir_escalade
from aides.modele import ModeleDeDemonstration
from aides.passerelle import FaussePasserelle
from aides.pilote_e2e import MOTEUR_COUPE, PiloteE2E
from aides.poste import DECLARES, creer_poste
from cadence.adaptateurs import simule_planification as planificateur
from cadence.adaptateurs.interface import CompteRendu, RelevePublie, ResultatPasse
from cadence.adaptateurs.taux_change import Taux
from cadence.adaptateurs.verification_acces import (
    ResultatVerification,
    VerificateurHttp,
    Verification,
)
from cadence.api.metriques import FUSEAU_BUDGET
from cadence.api.routes.systeme import grille_tarifaire
from cadence.catalogue.fournisseurs import FournisseurCle
from cadence.catalogue.sources import ModeleDecouvert, Prix
from cadence.config import Configuration
from cadence.domaine.budgets import GrilleTarifaire
from cadence.domaine.etats.modele import CategorieEscalade, Etat, EtatCompteRendu, TypePasse
from cadence.domaine.fenetres import Fenetre
from cadence.domaine.selection import (
    AucunCandidat,
    ContexteBudget,
    DemandeChoix,
    ModeleCatalogue,
    choisir_modele,
    role_de,
)
from cadence.github.faux_depot import DepotSimule, FauxDepot
from cadence.notifications.courriel import NotifieurSmtp
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.demo import ORGANISATION_DEMO, PROJET_DEMO, charger_demo
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    Acces,
    Agent,
    Jalon,
    ListeModeles,
    Plan,
    ReglageAssistant,
    Session,
    Utilisateur,
)
from cadence.pilotage.activites import ActivitesPersistance, enregistrer_releves
from cadence.pilotage.activites_budget import ActivitesBudget
from cadence.pilotage.activites_escalade import ActivitesEscalade, ParametresCourriel
from cadence.pilotage.activites_planification import ActivitesPlanification
from cadence.pilotage.activites_selection import resultat
from cadence.pilotage.types import (
    ADAPTATEUR_SIMULE,
    CloturePasse,
    EcritureEscalade,
    EcritureEvenement,
    EcritureTransition,
    EntreeEscalade,
    EtatPlanification,
    LectureBudget,
    LecturePlanBranche,
    OuverturePasse,
    OuverturePlanification,
)

BASE_E2E = "cadence_e2e"
LOGIN_E2E = "porteur-demo"
RACINE_API = "/api"
"""Préfixe sous lequel le tableau de bord sert l'API (proxy de Vite, puis Caddy)."""

URL_PAR_DEFAUT = "postgresql+asyncpg://cadence:cadence@127.0.0.1:5432/cadence"
RACINE_BACKEND = Path(__file__).resolve().parents[2]


def _environnement() -> dict[str, str]:
    """Variables du processus ; la base est remplacée par la base dédiée aux essais."""
    environnement = {"CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:7233", **os.environ}
    url = make_url(environnement.get("CADENCE_DATABASE_URL") or URL_PAR_DEFAUT)
    environnement["CADENCE_DATABASE_URL"] = url.set(database=BASE_E2E).render_as_string(
        hide_password=False
    )
    return environnement


MODELES_DIALOGUE = ("dialogue-cher", "dialogue-simple")
GRILLE_E2E = Path(tempfile.gettempdir()) / "cadence-e2e-grille.yaml"


def _ecrire_grille() -> None:
    """La grille du dépôt, plus un tarif fictif pour les modèles du dialogue."""
    du_depot = (RACINE_BACKEND.parent / "config" / "grille-tarifaire.yaml").read_text("utf-8")
    GRILLE_E2E.write_text(
        du_depot.rstrip("\n")
        + "\n"
        + "".join(
            f'  {m}: {{fournisseur: essai, entree_eur_par_million: "1", '
            'sortie_eur_par_million: "3"}\n'
            for m in MODELES_DIALOGUE
        ),
        "utf-8",
    )


def _configuration(tableau: str = "http://localhost:4173") -> Configuration:
    return configuration_api(
        _environnement(),
        ORGANISATION_DEMO,
        CADENCE_DASHBOARD_URL=tableau,
        CADENCE_SUIVI_TECHNIQUE="/temporal",
        CADENCE_GRILLE_TARIFAIRE=str(GRILLE_E2E),
        CADENCE_PASSERELLE_URL="http://passerelle.exemple.test",
        CADENCE_PASSERELLE_CLE_MAITRE="cle-maitre-factice",
    )


async def dialogue() -> str:
    """Projet du dialogue (session 33) : limite atteinte, et une question ouverte."""
    moteur = creer_moteur(_configuration())
    try:
        fabrique = fabrique_de_sessions(moteur)
        jeu = await creer_jeu(fabrique, ORGANISATION_DEMO, "essai", MODELES_DIALOGUE)
        question = await ouvrir_escalade(fabrique, jeu)
        return json.dumps(
            {
                "projet": str(jeu.projet),
                "session": str(jeu.session),
                "acces": str(jeu.claude),
                "question": str(question),
            }
        )
    finally:
        await moteur.dispose()


async def poste() -> str:
    """Projet du choix des modèles (session 35) : l'état du poste, et un modèle à ajouter."""
    moteur = creer_moteur(_configuration())
    try:
        fabrique = fabrique_de_sessions(moteur)
        async with fabrique() as bd, bd.begin():
            # Un essai précédent a pu régler l'assistant et faire lire la liste de Mistral : ceux du
            # poste les remplacent.
            await bd.execute(
                delete(ReglageAssistant).where(
                    ReglageAssistant.organisation_id == ORGANISATION_DEMO
                )
            )
            await bd.execute(
                delete(ListeModeles).where(
                    ListeModeles.organisation_id == ORGANISATION_DEMO,
                    ListeModeles.fournisseur == "mistral",
                    ListeModeles.type_acces == "cle_api",
                )
            )
        cree = await creer_poste(
            fabrique,
            ORGANISATION_DEMO,
            {**DECLARES, "devstral-e2e": ("devstral-e2e-1",)},
        )
        return json.dumps({"projet": str(cree.projet)})
    finally:
        await moteur.dispose()


async def passe_du_dialogue(projet: uuid.UUID, session: uuid.UUID) -> None:
    """Une passe démarre sur l'accès relevé : la reprise devient constatable."""
    moteur = creer_moteur(_configuration())
    try:
        jeu = Jeu(ORGANISATION_DEMO, projet, session, projet, projet, projet, datetime.now(UTC))
        await demarrer_passe(fabrique_de_sessions(moteur), jeu, "grand")
    finally:
        await moteur.dispose()


async def _recreer_base() -> None:
    url = make_url(_environnement()["CADENCE_DATABASE_URL"]).set(database="postgres")
    moteur = create_async_engine(url, isolation_level="AUTOCOMMIT")
    try:
        async with moteur.connect() as connexion:
            await connexion.execute(text(f'DROP DATABASE IF EXISTS "{BASE_E2E}" WITH (FORCE)'))
            await connexion.execute(text(f'CREATE DATABASE "{BASE_E2E}"'))
    finally:
        await moteur.dispose()


async def _charger(configuration: Configuration) -> None:
    moteur = creer_moteur(configuration)
    try:
        async with fabrique_de_sessions(moteur)() as bd, bd.begin():
            await charger_demo(bd)
            bd.add(Utilisateur(organisation_id=ORGANISATION_DEMO, login=LOGIN_E2E, role="ADMIN"))
    finally:
        await moteur.dispose()


def preparer() -> None:
    """Base `cadence_e2e` neuve : migrations Alembic, jeu de démonstration, compte autorisé."""
    asyncio.run(_recreer_base())
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=RACINE_BACKEND,
        env=_environnement(),
        check=True,
    )
    asyncio.run(_charger(_configuration()))


class VerificateurE2E:
    """Test de validité des clés sans fournisseur réel (session 13), selon le préfixe de la
    clé fictive saisie : `sk-valide…` acceptée, `sk-refusee…` refusée, sinon injoignable ;
    un abonnement n'a pas de test (comme `VerificateurHttp`)."""

    async def modeles(
        self, fournisseur: FournisseurCle, valeur: str
    ) -> tuple[ModeleDecouvert, ...]:
        """Deux modèles par fournisseur ; ceux d'OpenRouter ont un prix, comme en vrai."""
        if fournisseur.identifiant == "openrouter":
            prix = Prix(Decimal(1), Decimal(2))
            return tuple(
                ModeleDecouvert("openrouter", f"editeur-e2e/modele-{n}", 200_000, True, prix=prix)
                for n in range(2)
            )
        return tuple(
            ModeleDecouvert(fournisseur.identifiant, f"modele-e2e-{x}", 128_000, True) for x in "ab"
        )

    async def verifier(
        self, fournisseur: str | FournisseurCle, type_acces: str, valeur: str
    ) -> Verification:
        if type_acces != "cle_api":
            return await VerificateurHttp().verifier(fournisseur, type_acces, valeur)
        if valeur.startswith("sk-valide"):
            return Verification(ResultatVerification.VALIDE, "Clé acceptée par le fournisseur.")
        if valeur.startswith("sk-refusee"):
            return Verification(
                ResultatVerification.INVALIDE,
                "Clé refusée par le fournisseur (code 401) : remplacez-la.",
            )
        return Verification(
            ResultatVerification.INJOIGNABLE,
            "Le fournisseur ne répond pas : réessayez plus tard.",
        )


async def _taux() -> tuple[Taux, ...]:
    """Taux de change fixe : aucun essai n'appelle la Banque centrale européenne."""
    return (Taux("USD", Decimal("1.25"), date(2026, 12, 24)),)


def servir(port: int, tableau: str) -> None:
    _ecrire_grille()
    configuration = _configuration(tableau)
    moteur = creer_moteur(configuration)
    fabrique = fabrique_de_sessions(moteur)
    passerelle = FaussePasserelle(grille_tarifaire(GRILLE_E2E))
    pilote = PiloteE2E(fabrique=fabrique, organisation_id=ORGANISATION_DEMO, passerelle=passerelle)
    application = application_de_test(
        configuration,
        fabrique,
        pilote,
        VerificateurE2E(),
        passerelle=passerelle,
        inference=ModeleDeDemonstration(),
    )
    contexte = application.state.contexte
    contexte.taux = _taux
    pilote.coffre = contexte.coffre_secrets
    serveur = uvicorn.Server(
        uvicorn.Config(
            application, host="127.0.0.1", port=port, root_path=RACINE_API, log_level="warning"
        )
    )
    asyncio.run(serveur.serve())


async def _session(activites: ActivitesPersistance, numero: str) -> Session:
    async with activites.fabrique() as bd:
        session = await bd.scalar(
            select(Session).where(
                Session.organisation_id == ORGANISATION_DEMO,
                Session.projet_id == PROJET_DEMO,
                Session.numero == numero,
            )
        )
    if session is None:
        raise SystemExit(f"Session {numero} absente du jeu de démonstration.")
    return session


async def transition(numero: str, vers: Etat) -> None:
    """Applique une transition comme le pilotage : état de la session + `session.transition`."""
    moteur = creer_moteur(_configuration())
    try:
        activites = ActivitesPersistance(fabrique_de_sessions(moteur))
        session = await _session(activites, numero)
        await activites.enregistrer_transition(
            EcritureTransition(
                evenement=EcritureEvenement(
                    id=uuid7(),
                    projet_id=PROJET_DEMO,
                    organisation_id=ORGANISATION_DEMO,
                    type="session.transition",
                    acteur="orchestrateur",
                    horodatage=datetime.now(UTC),
                    donnees={"de": session.etat, "vers": vers.value, "transition": "essai"},
                    session_numero=numero,
                ),
                etat=vers,
                nb_recettes_refusees=session.nb_recettes_refusees,
            )
        )
    finally:
        await moteur.dispose()


async def passe(
    numero: str, type_passe: TypePasse, agent: str, modele: str, adaptateur: str = "simule"
) -> uuid.UUID:
    """Ouvre une passe en cours (`passe.lancee`), comme l'activité du pilotage."""
    moteur = creer_moteur(_configuration())
    try:
        activites = ActivitesPersistance(fabrique_de_sessions(moteur))
        await _session(activites, numero)
        passe_id = uuid7()
        await activites.ouvrir_passe(
            OuverturePasse(
                passe_id=passe_id,
                projet_id=PROJET_DEMO,
                organisation_id=ORGANISATION_DEMO,
                session_numero=numero,
                numero=1,
                type_passe=type_passe,
                agent=agent,
                debut=datetime.now(UTC),
                evenement_id=uuid7(),
                modele=modele,
                adaptateur=adaptateur,
            )
        )
        return passe_id
    finally:
        await moteur.dispose()


async def passe_close(
    numero: str,
    type_passe: TypePasse,
    modele: str,
    consommation: Decimal | None,
    motifs: tuple[str, ...],
    adaptateur: str = "claude_code",
) -> None:
    """Ouvre puis clôt une passe terminée, avec sa consommation
    d'abonnement et, si `motifs`, son rejet par les vérifications de fin de passe."""
    moteur = creer_moteur(_configuration())
    try:
        async with fabrique_de_sessions(moteur)() as bd, bd.begin():
            # Comme en production, le modèle d'une passe est au catalogue.
            await bd.execute(
                insert(Agent)
                .values(
                    organisation_id=ORGANISATION_DEMO,
                    adaptateur=adaptateur,
                    fournisseur="e2e",
                    modele=modele,
                    type_acces="abonnement",
                )
                .on_conflict_do_nothing()
            )
        passe_id = await passe(numero, type_passe, adaptateur, modele, adaptateur)
        await ActivitesPersistance(fabrique_de_sessions(moteur)).clore_passe(
            CloturePasse(
                passe_id=passe_id,
                projet_id=PROJET_DEMO,
                organisation_id=ORGANISATION_DEMO,
                session_numero=numero,
                evenement_id=uuid7(),
                etat="TERMINEE",
                fin=datetime.now(UTC),
                resultat=ResultatPasse(
                    compte_rendu=CompteRendu(type_passe, EtatCompteRendu.TERMINEE),
                    cout_eur=Decimal(0),
                    quantite=consommation,
                    unite="usd_cli" if consommation is not None else None,
                ),
                cout_id=uuid7(),
                adaptateur=adaptateur,
                motifs_rejet=motifs,
            )
        )
    finally:
        await moteur.dispose()


async def choix(numero: str, modele: str, adaptateur: str, acces: str, aucun: bool = False) -> None:
    """Journalise un choix de modèle (`modele.choisi`), comme `SessionWorkflow` avant une passe.

    `aucun` : la règle de sélection du domaine (code de production) est appliquée à un catalogue
    où ce modèle est exclu ; son résultat `AucunCandidat` est journalisé comme le fait
    `SessionWorkflow` (`modele.aucun_candidat`, session bloquée).
    """
    if aucun:
        catalogue = [
            ModeleCatalogue(nom=modele, adaptateur=adaptateur, fournisseur="e2e", exclu=True)
        ]
        issue = choisir_modele(
            DemandeChoix(
                role=role_de(TypePasse.DEVELOPPEMENT),
                complexite=2,
                type_passe=TypePasse.DEVELOPPEMENT,
            ),
            catalogue,
            ContexteBudget(),
        )
        if not isinstance(issue, AucunCandidat):
            raise SystemExit("la règle de sélection a trouvé un candidat")
        await _journaliser(numero, "modele.aucun_candidat", resultat(issue, numero).journal())
        return
    await _journaliser(
        numero,
        "modele.choisi",
        {
            "numero_passe": 1,
            "type_passe": TypePasse.DEVELOPPEMENT.value,
            "modele": modele,
            "adaptateur": adaptateur,
            "acces": acces,
            "complexite": 2,
            "justification": "Meilleur taux de validation mesuré à complexité égale.",
            "candidats": [modele],
            "ecartes": [],
            "en_attente_budget": False,
        },
    )


async def _journaliser(numero: str, type_evenement: str, donnees: dict[str, object]) -> None:
    """Journalise un événement de la session par l'activité du pilotage (`journaliser`)."""
    moteur = creer_moteur(_configuration())
    try:
        activites = ActivitesPersistance(fabrique_de_sessions(moteur))
        await _session(activites, numero)
        await activites.journaliser(
            EcritureEvenement(
                id=uuid7(),
                projet_id=PROJET_DEMO,
                organisation_id=ORGANISATION_DEMO,
                type=type_evenement,
                acteur="orchestrateur",
                horodatage=datetime.now(UTC),
                donnees=donnees,
                session_numero=numero,
            )
        )
    finally:
        await moteur.dispose()


async def forfait(nom: str, taux: Decimal, minutes: int) -> None:
    """Pourcentage publié par la CLI (5 h) pour un accès, puis arrêts et reprises journalisés
    comme au tour d'ordonnancement suivant : `enregistrer_releves` et `etat_budget`."""
    moteur = creer_moteur(_configuration())
    fabrique = fabrique_de_sessions(moteur)
    maintenant = datetime.now(UTC)
    try:
        async with fabrique() as bd, bd.begin():
            acces = await bd.scalar(
                select(Acces).where(Acces.projet_id == PROJET_DEMO, Acces.nom == nom)
            )
            if acces is None:
                raise SystemExit(f"Accès {nom} absent du projet de démonstration.")
            releve = RelevePublie(Fenetre.HEURE, 5, taux, maintenant + timedelta(minutes=minutes))
            await enregistrer_releves(bd, acces, [releve], uuid7(), maintenant, "e2e")
        activites = ActivitesBudget(fabrique, GrilleTarifaire(date.today(), Decimal(0)))
        etat = await activites.etat_budget(
            LectureBudget(
                PROJET_DEMO,
                ORGANISATION_DEMO,
                maintenant,
                FUSEAU_BUDGET,
                adaptateur_projet=ADAPTATEUR_SIMULE,
            )
        )
        for mouvement in etat.mouvements:
            await ActivitesPersistance(fabrique).journaliser(
                EcritureEvenement(
                    id=uuid7(),
                    projet_id=PROJET_DEMO,
                    organisation_id=ORGANISATION_DEMO,
                    type=mouvement.type_evenement,
                    acteur="orchestrateur",
                    horodatage=maintenant,
                    donnees=mouvement.donnees,
                )
            )
    finally:
        await moteur.dispose()


SPECIFICATION_E2E = {
    "spec/produit.md": (
        "## E1 — Saisir une recette\n"
        "Critère : une recette saisie est relue à l'identique\n\n"
        "## E2 — Chercher par ingrédient\n"
        "Dépend de : E1\n"
        "Critère : la recherche rend les recettes qui contiennent l'ingrédient\n"
    )
}
"""Spécification d'exemple, à la convention du planificateur simulé (`simule_planification`)."""


PASSES_PLANIFICATEUR = (
    # (modèle, adaptateur, fournisseur, type d'accès, accès, coût en euros, consommation)
    ("e2e-critique", "claude_code", "anthropic", "abonnement", "Abonnement e2e", "0", "0.42"),
    ("e2e-plan", "moteur_neutre", "mistral", "cle_api", "Clé e2e", "0.12", None),
)
"""Passes du planificateur de `planifier` : une par abonnement (consommation), une par clé."""


async def _catalogue_du_planificateur(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> None:
    """Entrées du catalogue et accès des passes du planificateur, s'ils manquent."""
    async with fabrique() as bd, bd.begin():
        for modele, adaptateur, fournisseur, type_acces, nom, _, _ in PASSES_PLANIFICATEUR:
            existe = await bd.scalar(
                select(Agent.id).where(
                    Agent.organisation_id == ORGANISATION_DEMO, Agent.modele == modele
                )
            )
            if existe is None:
                bd.add(
                    Agent(
                        organisation_id=ORGANISATION_DEMO,
                        adaptateur=adaptateur,
                        fournisseur=fournisseur,
                        modele=modele,
                        type_acces=type_acces,
                        niveau_par_role={"planification": 3},
                    )
                )
            if (
                await bd.scalar(
                    select(Acces.id).where(Acces.projet_id == projet_id, Acces.nom == nom)
                )
                is None
            ):
                bd.add(
                    Acces(
                        organisation_id=ORGANISATION_DEMO,
                        projet_id=projet_id,
                        nom=nom,
                        fournisseur=fournisseur,
                        type_acces=type_acces,
                        modeles=[modele],
                    )
                )


async def _passe_du_planificateur(
    persistance: ActivitesPersistance,
    projet_id: uuid.UUID,
    plan_id: uuid.UUID,
    numero: int,
    pause: float,
) -> None:
    """Une passe du planificateur ouverte puis close par les activités du pilotage."""
    modele, adaptateur, _, _, _, cout, consommation = PASSES_PLANIFICATEUR[numero - 1]
    passe_id = uuid7()
    await persistance.ouvrir_passe(
        OuverturePasse(
            passe_id=passe_id,
            projet_id=projet_id,
            organisation_id=ORGANISATION_DEMO,
            session_numero="",
            numero=numero,
            type_passe=TypePasse.PLANIFICATION,
            agent=modele,
            debut=datetime.now(UTC),
            evenement_id=uuid7(),
            modele=modele,
            plan_id=plan_id,
            adaptateur=adaptateur,
        )
    )
    await asyncio.sleep(pause)
    await persistance.clore_passe(
        CloturePasse(
            passe_id=passe_id,
            projet_id=projet_id,
            organisation_id=ORGANISATION_DEMO,
            session_numero="",
            evenement_id=uuid7(),
            etat="TERMINEE",
            fin=datetime.now(UTC),
            resultat=ResultatPasse(
                compte_rendu=None,
                cout_eur=Decimal(cout),
                quantite=Decimal(consommation) if consommation else None,
                unite="usd_cli" if consommation else None,
            ),
            cout_id=uuid7(),
            adaptateur=adaptateur,
        )
    )


async def planifier(projet_id: uuid.UUID, pause: float, sans_planificateur: bool = False) -> None:
    """Planification d'un projet par les activités de production, étape par étape.

    Comme `PlanificationWorkflow` : `planification.demarree` (plan `EN_PREPARATION`, projet
    `ANALYSE`), `planification.critique`, `planification.plan_demande`, `plan.controle`, puis
    `plan.propose` (plan `PROPOSE`, projet `PLANIFICATION`). Seuls l'agent et GitHub sont
    simulés : la critique et le plan viennent du planificateur simulé, sur un faux dépôt.
    Les deux passes du planificateur (critique, plan) sont ouvertes et closes par les
    activités du pilotage, avec leur entrée du catalogue et leur accès (R9).

    `sans_planificateur` : plan sans branche, importé tel quel ; l'API l'approuve elle-même.
    """
    moteur = creer_moteur(_configuration())
    try:
        faux = FauxDepot("exemple/e2e")
        fabrique = fabrique_de_sessions(moteur)
        activites = ActivitesPlanification(fabrique, lambda _: DepotSimule(faux))
        persistance = ActivitesPersistance(fabrique)
        await _catalogue_du_planificateur(fabrique, projet_id)
        plan_id = uuid7()
        ouvert = await activites.ouvrir_planification(
            OuverturePlanification(
                plan_id, projet_id, ORGANISATION_DEMO, uuid7(), datetime.now(UTC)
            )
        )

        def lecture() -> LecturePlanBranche:
            return LecturePlanBranche(
                plan_id,
                projet_id,
                ORGANISATION_DEMO,
                faux.nom,
                ouvert.branche,
                uuid7(),
                datetime.now(UTC),
            )

        def etat(
            plan: str, projet: str, type_evenement: str, pr: int | None = None, **donnees: object
        ) -> EtatPlanification:
            return EtatPlanification(
                plan_id,
                projet_id,
                ORGANISATION_DEMO,
                plan,
                projet,
                uuid7(),
                type_evenement,
                datetime.now(UTC),
                {**donnees, **({"pr_numero": pr} if pr is not None else {})},
                pr_numero=pr,
            )

        await _passe_du_planificateur(persistance, projet_id, plan_id, 1, pause)
        exigences = planificateur.lire_exigences(SPECIFICATION_E2E)
        critique = {"sessions/critique.yaml": planificateur.critique(exigences, False)}
        faux.pousser(ouvert.branche, "planificateur", tuple(critique), contenus=critique)
        pr_numero = faux.ouvrir_pr(ouvert.branche)
        await asyncio.sleep(pause)
        await activites.lire_critique(lecture())
        await asyncio.sleep(pause)
        await activites.changer_etat_planification(
            etat("EN_PREPARATION", "PLANIFICATION", "planification.plan_demande")
        )
        await _passe_du_planificateur(persistance, projet_id, plan_id, 2, pause / 2)
        contenus = planificateur.plan("e2e", exigences, {})
        faux.pousser(ouvert.branche, "planificateur", tuple(sorted(contenus)), contenus=contenus)
        verifie = await activites.verifier_plan(lecture())
        if not verifie.valide:
            raise SystemExit(f"plan simulé refusé : {verifie.erreurs}")
        await asyncio.sleep(pause)
        await activites.changer_etat_planification(
            etat(
                "PROPOSE",
                "PLANIFICATION",
                "plan.propose",
                pr=pr_numero,
                titre="[PLAN] e2e — version 1",
                sessions=len(verifie.resume.sessions) if verifie.resume else 0,
            )
        )
        if sans_planificateur:
            async with fabrique() as bd, bd.begin():
                (await bd.get_one(Plan, plan_id)).branche = None
    finally:
        await moteur.dispose()


def _sans_depot(depot: str) -> NoReturn:
    raise RuntimeError(f"aucun dépôt dans le backend de test ({depot})")


async def escalade(
    numero: str,
    question: str,
    options: tuple[str, ...] = ("Oui", "Non"),
    recommandation: str | None = None,
    contexte: tuple[str, ...] = ("Escalade ouverte par les essais de bout en bout.",),
    bloquer: bool = False,
) -> uuid.UUID:
    """Ouvre une escalade Décision produit (`escalade.creee`), comme l'activité du pilotage.

    `bloquer` : la session passe d'abord `BLOQUEE`, comme quand un agent demande une décision.
    """
    if bloquer:
        await transition(numero, Etat.BLOQUEE)
    configuration = _configuration()
    moteur = creer_moteur(configuration)
    try:
        activites = ActivitesEscalade(
            fabrique_de_sessions(moteur),
            _sans_depot,
            NotifieurSmtp(configuration),
            ParametresCourriel(lien_tableau_de_bord=configuration.dashboard_url),
        )
        escalade_id = uuid7()
        await activites.creer_escalade(
            EcritureEscalade(
                escalade=EntreeEscalade(
                    escalade_id=escalade_id,
                    projet_id=PROJET_DEMO,
                    organisation_id=ORGANISATION_DEMO,
                    categorie=CategorieEscalade.DECISION_PRODUIT,
                    question=question,
                    contexte="\n".join(contexte),
                    bloque=f"la session {numero}",
                    options=options,
                    recommandation=recommandation,
                    session_numero=numero,
                    echeance=timedelta(days=1),
                ),
                evenement_id=uuid7(),
                cree_le=datetime.now(UTC),
                envoi="aucun",
            )
        )
        return escalade_id
    finally:
        await moteur.dispose()


async def jalon_a_faire(code: str) -> None:
    """Remet un jalon en attente (un essai précédent l'a levé)."""
    moteur = creer_moteur(_configuration())
    try:
        async with fabrique_de_sessions(moteur)() as bd, bd.begin():
            await bd.execute(
                update(Jalon)
                .where(Jalon.projet_id == PROJET_DEMO, Jalon.code == code)
                .values(etat="A_FAIRE", leve_par=None, leve_le=None)
            )
    finally:
        await moteur.dispose()


def main(argv: list[str] | None = None) -> None:
    analyseur = argparse.ArgumentParser(prog="serveur_e2e", description=__doc__)
    sous = analyseur.add_subparsers(dest="commande", required=True)
    sous.add_parser("preparer")
    commande_servir = sous.add_parser("servir")
    commande_servir.add_argument("--port", type=int, default=8000)
    commande_servir.add_argument("--tableau", default="http://localhost:4173")
    commande_transition = sous.add_parser("transition")
    commande_transition.add_argument("numero")
    commande_transition.add_argument("vers", choices=[e.value for e in Etat])
    commande_passe = sous.add_parser("passe")
    commande_passe.add_argument("numero")
    commande_passe.add_argument("type", choices=[t.value for t in TypePasse])
    commande_passe.add_argument("--agent", default=None)
    commande_passe.add_argument("--modele", default="modele-demo-dev")
    commande_passe.add_argument("--close", action="store_true")
    commande_passe.add_argument("--consommation", type=Decimal)
    commande_passe.add_argument("--motif", action="append", default=[], dest="motifs")
    commande_choix = sous.add_parser("choix")
    commande_choix.add_argument("numero")
    commande_choix.add_argument("--modele", required=True)
    commande_choix.add_argument("--adaptateur", required=True)
    commande_choix.add_argument("--acces", required=True)
    commande_choix.add_argument("--aucun", action="store_true")
    commande_planifier = sous.add_parser("planifier")
    commande_planifier.add_argument("projet_id", type=uuid.UUID)
    commande_planifier.add_argument("--pause", type=float, default=1.0)
    commande_planifier.add_argument("--sans-planificateur", action="store_true")
    commande_forfait = sous.add_parser("forfait")
    commande_forfait.add_argument("acces")
    commande_forfait.add_argument("taux", type=Decimal)
    commande_forfait.add_argument("--minutes", type=int, default=90)
    commande_moteur = sous.add_parser("moteur")
    commande_moteur.add_argument("etat", choices=["coupe", "retabli"])
    commande_moteur.add_argument("--demande", default="", help="seule demande coupée")
    commande_jalon = sous.add_parser("jalon")
    commande_jalon.add_argument("code")
    sous.add_parser("poste")
    commande_dialogue = sous.add_parser("dialogue")
    commande_dialogue.add_argument("--passe", nargs=2, type=uuid.UUID)
    commande_escalade = sous.add_parser("escalade")
    commande_escalade.add_argument("numero")
    commande_escalade.add_argument("question")
    commande_escalade.add_argument("--option", action="append", dest="options")
    commande_escalade.add_argument("--recommandation")
    commande_escalade.add_argument("--contexte", action="append")
    commande_escalade.add_argument("--bloquer", action="store_true")
    arguments = analyseur.parse_args(argv)
    if arguments.commande == "preparer":
        MOTEUR_COUPE.unlink(missing_ok=True)
        preparer()
    elif arguments.commande == "moteur":
        if arguments.etat == "coupe":
            MOTEUR_COUPE.write_text(arguments.demande)
        else:
            MOTEUR_COUPE.unlink(missing_ok=True)
    elif arguments.commande == "jalon":
        asyncio.run(jalon_a_faire(arguments.code))
    elif arguments.commande == "dialogue":
        if arguments.passe:
            asyncio.run(passe_du_dialogue(*arguments.passe))
        else:
            print(asyncio.run(dialogue()))
    elif arguments.commande == "poste":
        print(asyncio.run(poste()))
    elif arguments.commande == "servir":
        servir(arguments.port, arguments.tableau)
    elif arguments.commande == "transition":
        asyncio.run(transition(arguments.numero, Etat(arguments.vers)))
    elif arguments.commande == "choix":
        asyncio.run(
            choix(
                arguments.numero,
                arguments.modele,
                arguments.adaptateur,
                arguments.acces,
                arguments.aucun,
            )
        )
    elif arguments.commande == "planifier":
        asyncio.run(planifier(arguments.projet_id, arguments.pause, arguments.sans_planificateur))
    elif arguments.commande == "forfait":
        asyncio.run(forfait(arguments.acces, arguments.taux, arguments.minutes))
    elif arguments.commande == "escalade":
        print(
            asyncio.run(
                escalade(
                    arguments.numero,
                    arguments.question,
                    tuple(arguments.options or ("Oui", "Non")),
                    arguments.recommandation,
                    tuple(
                        arguments.contexte or ("Escalade ouverte par les essais de bout en bout.",)
                    ),
                    arguments.bloquer,
                )
            )
        )
    else:
        type_passe = TypePasse(arguments.type)
        if arguments.close:
            asyncio.run(
                passe_close(
                    arguments.numero,
                    type_passe,
                    arguments.modele,
                    arguments.consommation,
                    tuple(arguments.motifs),
                    arguments.agent or "claude_code",
                )
            )
            return
        print(
            asyncio.run(
                passe(arguments.numero, type_passe, arguments.agent or "simule", arguments.modele)
            )
        )


if __name__ == "__main__":
    main()
