"""Jeu de données de démonstration, entièrement fictif : `uv run cadence-demo`.

Il sert à l'interface et aux tests. Tout y est inventé : projet « Carnet de recettes »,
dépôt `exemple/carnet-de-recettes`, aucune personne ni entreprise réelle, aucun secret
(les références de secrets ne pointent vers aucune valeur).

Le chargement est idempotent : si le projet de démonstration existe déjà (identifiant
fixe), rien n'est écrit. Il ne peut pas être « réinitialisé » par suppression : le journal
`evenement` est en ajout seul et les clés étrangères refusent la suppression du projet.
"""

import asyncio
import dataclasses
import sys
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from cadence.config import ConfigurationInvalide, charger_configuration
from cadence.domaine.planification import ResumePlan, ResumeSession
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.modeles import (
    AbonnementNotif,
    Agent,
    Cout,
    Decision,
    Escalade,
    Jalon,
    Passe,
    Plan,
    Projet,
    SecretRef,
    Session,
    Specification,
    Verdict,
)
from cadence.persistance.repositories import (
    AbonnementNotifRepository,
    AgentRepository,
    CoutRepository,
    EscaladeRepository,
    JournalRepository,
    PasseRepository,
    ProjetRepository,
    SecretRefRepository,
    SessionRepository,
)

# Identifiants fixes (UUID v7 bien formés) : l'interface et les tests peuvent les citer.
ORGANISATION_DEMO = uuid.UUID("01900000-0000-7000-8000-000000000001")
PROJET_DEMO = uuid.UUID("01900000-0000-7000-8000-000000000002")
UTILISATEUR_DEMO = uuid.UUID("01900000-0000-7000-8000-000000000003")
ACTEUR_PORTEUR = "porteur (fictif)"
ACTEUR_ORCHESTRATEUR = "orchestrateur"

_DEBUT = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)

# (numéro, nom, état, complexité, dépendances)
_SESSIONS: tuple[tuple[str, str, str, int, tuple[str, ...]], ...] = (
    ("01", "Socle du dépôt", "FUSIONNEE", 1, ()),
    ("02", "Modèle des recettes", "FUSIONNEE", 2, ("01",)),
    ("03", "Recherche par ingrédient", "EN_RECETTE", 2, ("02",)),
    ("04", "Import depuis un fichier", "A_CORRIGER", 2, ("02",)),
    ("05", "Partage d'une recette", "BLOQUEE", 3, ("03",)),
    ("06", "Liste de courses", "PRETE", 1, ("02",)),
    ("07", "Mise en ligne", "PLANIFIEE", 2, ("03", "04", "05", "06")),
)

# Noms choisis par le planificateur : ni le titre ni la branche ne les donnent (RP-15).
_FICHIERS = {
    "01": "sessions/01-socle.md",
    "02": "sessions/02-recettes.md",
    "03": "sessions/03-recherche.md",
    "04": "sessions/04-import.md",
    "05": "sessions/05-partage.md",
    "06": "sessions/06-courses.md",
    "07": "sessions/07-mise-en-ligne.md",
}


async def charger_demo(bd: AsyncSession) -> bool:
    """Écrit le jeu de démonstration dans la transaction de `bd`.

    Renvoie `False` sans rien écrire si le projet de démonstration existe déjà.
    """
    org = ORGANISATION_DEMO
    projets = ProjetRepository(bd, org)
    if await projets.obtenir(PROJET_DEMO) is not None:
        return False

    projet = await projets.ajouter(
        Projet(
            id=PROJET_DEMO,
            nom="Carnet de recettes",
            depot="exemple/carnet-de-recettes",
            etat="EXECUTION",
            budget_total_eur=Decimal("300.00"),
            budget_mensuel_eur=Decimal("100.00"),
        )
    )
    p = projet.id
    journal = JournalRepository(bd, org)
    await journal.ajouter(p, "projet_cree", ACTEUR_PORTEUR, {"nom": projet.nom})

    await projets.ajouter_specification(
        Specification(projet_id=p, version=1, commit_sha="0" * 40, chemin="spec/")
    )
    await projets.ajouter_plan(
        Plan(
            projet_id=p,
            version=1,
            pr_numero=1,
            etat="APPROUVE",
            approuve_par=ACTEUR_PORTEUR,
            approuve_le=_DEBUT,
            sha_fusion="3" * 40,
            resume=dataclasses.asdict(
                ResumePlan(
                    projet=projet.nom,
                    sessions=tuple(
                        ResumeSession(
                            numero=numero,
                            titre=nom,
                            phase="A",
                            depend_de=dependances,
                            jalons=("H1",) if numero == "07" else (),
                            environnement="CLOUD",
                            complexite=complexite,
                            nb_criteres=3,
                            chemin=_FICHIERS[numero],
                        )
                        for numero, nom, _, complexite, dependances in _SESSIONS
                    ),
                    jalons=("H1 : Choisir l'hébergement de démonstration",),
                    premieres=("01",),
                )
            ),
        )
    )
    jalon_hebergement = await projets.ajouter_jalon(
        Jalon(projet_id=p, code="H1", libelle="Choisir l'hébergement de démonstration")
    )
    await projets.ajouter_jalon(
        Jalon(
            projet_id=p,
            code="H2",
            libelle="Valider les maquettes",
            etat="LEVE",
            leve_par=ACTEUR_PORTEUR,
            leve_le=_DEBUT + timedelta(days=1),
        )
    )

    secret = await SecretRefRepository(bd, org).ajouter(
        SecretRef(
            projet_id=p,
            nom="CLE_API_DEMO",
            domaine="api.exemple.invalid",
            en_tete="Authorization",
            coffre_chemin="demo/cle-api",
        )
    )
    agents = AgentRepository(bd, org)
    agent_dev = await agents.ajouter(
        Agent(
            adaptateur="simule",
            fournisseur="fictif-a",
            modele="modele-demo-dev",
            type_acces="cle_api",
            cle_api_ref=secret.id,
            contexte_max=128_000,
            appel_outils=True,
            tarifs={"entree_eur_par_million": "1.00", "sortie_eur_par_million": "3.00"},
            niveau_par_role={"developpement": 2, "recette": 2, "planification": 1},
            taux_validation=Decimal("0.75"),
            budget_restant_eur=Decimal("40.00"),
        )
    )
    agent_recette = await agents.ajouter(
        Agent(
            adaptateur="simule",
            fournisseur="fictif-b",
            modele="modele-demo-recette",
            type_acces="abonnement",
            contexte_max=200_000,
            appel_outils=True,
            niveau_par_role={"developpement": 3, "recette": 3, "planification": 3},
            quota_restant={"requetes": 120, "periode": "mois"},
        )
    )

    sessions = SessionRepository(bd, org)
    par_numero: dict[str, Session] = {}
    for numero, nom, etat, complexite, dependances in _SESSIONS:
        session = await sessions.ajouter(
            Session(
                projet_id=p,
                numero=numero,
                nom=nom,
                etat=etat,
                complexite=complexite,
                priorite=len(_SESSIONS) - int(numero),
                branche=f"session/{numero}-demo",
                fichiers_declares=[f"src/module_{numero}/"],
            )
        )
        par_numero[numero] = session
        for dependance in dependances:
            await sessions.ajouter_dependance(session.id, par_numero[dependance].id)
    await sessions.lier_jalon(par_numero["07"].id, jalon_hebergement.id)

    passes = PasseRepository(bd, org)
    couts = CoutRepository(bd, org)
    horloge = _DEBUT
    for numero in ("01", "02", "03", "04"):
        session = par_numero[numero]
        horloge += timedelta(hours=3)
        dev = await passes.ajouter(
            Passe(
                session_id=session.id,
                numero=1,
                type="DEVELOPPEMENT",
                agent_id=agent_dev.id,
                etat="TERMINEE",
                debut=horloge,
                fin=horloge + timedelta(minutes=50),
                commit_debut="1" * 40,
                commit_fin="2" * 40,
                compte_rendu={"type_passe": "developpement", "etat": "terminée"},
                cout_eur=Decimal("1.2500"),
                jetons_entree=400_000,
                jetons_sortie=60_000,
            )
        )
        await couts.ajouter(
            Cout(
                projet_id=p,
                passe_id=dev.id,
                fournisseur="fictif-a",
                montant_eur=Decimal("1.25"),
                quantite=Decimal("460000"),
                unite="jetons",
                source="MESURE",
            )
        )
        await journal.ajouter(
            p, "passe_terminee", ACTEUR_ORCHESTRATEUR, {"numero": 1}, session.id, dev.id
        )
        if session.etat == "EN_RECETTE":
            continue
        recette = await passes.ajouter(
            Passe(
                session_id=session.id,
                numero=1,
                type="RECETTE",
                agent_id=agent_recette.id,
                etat="TERMINEE",
                debut=horloge + timedelta(hours=1),
                fin=horloge + timedelta(hours=1, minutes=30),
            )
        )
        await couts.ajouter(
            Cout(
                projet_id=p,
                passe_id=recette.id,
                fournisseur="fictif-b",
                montant_eur=Decimal("0.40"),
                quantite=Decimal("1"),
                unite="requete",
                source="ESTIME",
            )
        )
        refusee = session.etat == "A_CORRIGER"
        await passes.enregistrer_verdict(
            Verdict(
                passe_id=recette.id,
                valeur="REFUSEE" if refusee else "VALIDEE",
                defauts=(
                    [
                        {
                            "etapes": "Importer un fichier vide",
                            "attendu": "Message d'erreur clair",
                            "obtenu": "Erreur interne",
                            "gravite": "bloquant",
                        }
                    ]
                    if refusee
                    else []
                ),
                commit_recette="3" * 40,
            )
        )
        await journal.ajouter(
            p,
            "verdict",
            ACTEUR_ORCHESTRATEUR,
            {"valeur": "REFUSEE" if refusee else "VALIDEE"},
            session.id,
            recette.id,
        )
    par_numero["04"].nb_recettes_refusees = 1

    escalades = EscaladeRepository(bd, org)
    await escalades.ajouter(
        Escalade(
            projet_id=p,
            session_id=par_numero["05"].id,
            categorie="DECISION_PRODUIT",
            question="Une recette partagée doit-elle rester modifiable par son auteur ?",
            options=[
                {"code": "A", "libelle": "Oui", "consequence": "Les copies divergent."},
                {"code": "B", "libelle": "Non", "consequence": "Version figée au partage."},
            ],
            recommandation="B",
            echeance=_DEBUT + timedelta(days=3),
        )
    )
    repondue = await escalades.ajouter(
        Escalade(
            projet_id=p,
            categorie="CHOIX_TECHNIQUE",
            question="Quel format pour l'import : CSV ou JSON ?",
            options=[{"code": "A", "libelle": "CSV"}, {"code": "B", "libelle": "JSON"}],
            recommandation="A",
            etat="REPONDUE",
            reponse="A",
            repondu_par=ACTEUR_PORTEUR,
            repondu_le=_DEBUT + timedelta(days=2),
        )
    )
    await escalades.enregistrer_decision(
        Decision(escalade_id=repondue.id, fichier_adr="decisions/2026-01-07-format-import.md")
    )
    await journal.ajouter(p, "escalade_repondue", ACTEUR_PORTEUR, {"escalade_id": str(repondue.id)})

    await AbonnementNotifRepository(bd, org).ajouter(
        AbonnementNotif(
            utilisateur_id=UTILISATEUR_DEMO,
            categorie="DECISION_PRODUIT",
            canal="COURRIEL",
            cible="porteur@exemple.invalid",
        )
    )
    await bd.flush()
    return True


async def _principal() -> int:
    try:
        configuration = charger_configuration()
    except ConfigurationInvalide as erreur:
        print(erreur, file=sys.stderr)
        return 2
    moteur = creer_moteur(configuration)
    try:
        async with fabrique_de_sessions(moteur)() as bd, bd.begin():
            ecrit = await charger_demo(bd)
    finally:
        await moteur.dispose()
    if ecrit:
        print(f"Jeu de démonstration chargé (projet {PROJET_DEMO}).")
    else:
        print(f"Jeu de démonstration déjà présent (projet {PROJET_DEMO}) : rien n'a été écrit.")
    return 0


def main() -> None:
    """Point d'entrée de `uv run cadence-demo`."""
    raise SystemExit(asyncio.run(_principal()))
