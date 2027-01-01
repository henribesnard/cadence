"""Moteur neutre : OpenHands réel dans le bac à sable, face à un faux fournisseur scripté.

Critères de la session 19 :

- une session de référence simple (R01, session 18) passe de bout en bout : OpenHands lit
  l'ordre, écrit le code et les tests, pousse sur la branche et rend un compte rendu valide,
  que la vérification automatique de R01 accepte ;
- l'annulation d'une passe en cours libère le conteneur (et son réseau, et la configuration
  du proxy) ; au niveau du workflow, la clé virtuelle de la passe est aussi révoquée ;
- un compte rendu absent est redemandé une seule fois, avec le rappel du format.
"""

import asyncio
import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import docker
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.moteur_neutre import BancMoteur
from aides.outils_d_image import essayer_projets
from aides.passerelle import SEL_ESSAI, FaussePasserelle
from aides.pilotage import Banc, SessionJouet, creer_projet, passes
from cadence.adaptateurs.compte_rendu import en_bloc, valider
from cadence.adaptateurs.interface import EtatPasse, OrdreDePasse, PoigneePasse
from cadence.adaptateurs.moteur_neutre import AdaptateurMoteurNeutre
from cadence.bac_a_sable.runner import EtatExecution
from cadence.domaine.budgets import GrilleTarifaire, TarifModele
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse
from cadence.passerelle.regles import alias_cle, cle_de_passe
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces
from cadence.pilotage.activites_passerelle import ActivitesPasserelle
from cadence.pilotage.passe import PasseWorkflow
from cadence.pilotage.regles import branche_de_session
from cadence.pilotage.types import EntreePasse, Reglages
from cadence.prompts.references import charger, evaluer

DELAI_PASSE = 300.0
DEPOT = "/espace/depot"
R01 = next(r for r in charger() if r.code == "R01")
RISQUE = {"security_risk": "LOW"}
"""Champ exigé par les outils d'OpenHands 1.16.0 (constaté : refus de l'appel sans lui)."""


def editer(chemin: str, contenu: str) -> dict[str, Any]:
    return {
        "outil": "file_editor",
        "arguments": {
            "command": "create",
            "path": f"{DEPOT}/{chemin}",
            "file_text": contenu,
            **RISQUE,
        },
    }


def remplacer(chemin: str, avant: str, apres: str) -> dict[str, Any]:
    return {
        "outil": "file_editor",
        "arguments": {
            "command": "str_replace",
            "path": f"{DEPOT}/{chemin}",
            "old_str": avant,
            "new_str": apres,
            **RISQUE,
        },
    }


def terminal(commande: str) -> dict[str, Any]:
    return {"outil": "terminal", "arguments": {"command": commande, **RISQUE}}


def finir(message: str) -> dict[str, Any]:
    return {"outil": "finish", "arguments": {"message": message}}


def ordre(prompt: str = "Réalise la session R01 décrite dans sessions/R01.md.") -> OrdreDePasse:
    return OrdreDePasse(
        passe_id=uuid.uuid4(),
        session_numero="R01",
        type_passe=TypePasse.DEVELOPPEMENT,
        agent="moteur_neutre",
        depot="exemple/r01",
        branche="session/R01-slugifier",
        prompt=prompt,
        duree_max=timedelta(minutes=10),
        modele="modele-essai",
        modele_passerelle="acces-essai/modele-essai",
    )


async def attendre_fin(adaptateur: AdaptateurMoteurNeutre, poignee: PoigneePasse) -> EtatPasse:
    async with asyncio.timeout(DELAI_PASSE):
        while (etat := await adaptateur.etat(poignee)) is EtatPasse.EN_COURS:
            await asyncio.sleep(1)
    return etat


BLOC_R01 = en_bloc(valider(R01.solution.compte_rendu))
POUSSER = (
    f"cd {DEPOT} && python -m unittest -q && git add -A && "
    "git commit -qm 'Ajoute slugifier' && git push -q origin HEAD"
)


async def test_session_de_reference_r01_de_bout_en_bout(
    banc_moteur: BancMoteur, tmp_path: Path
) -> None:
    depot = banc_moteur.nouveau_depot({**R01.fichiers, R01.fichier_session: R01.session})
    adaptateur = banc_moteur.adaptateur(depot)
    o = ordre()
    cle = cle_de_passe(SEL_ESSAI, o.passe_id)
    # `create` refuse d'écraser un fichier existant : `str_replace` pour ceux du dépôt.
    etapes = [
        remplacer(c, R01.fichiers[c], t) if c in R01.fichiers else editer(c, t)
        for c, t in R01.solution.fichiers.items()
    ]
    banc_moteur.scripter(
        cle, [*etapes, terminal(POUSSER), finir(f"Session terminée.\n\n{BLOC_R01}")], []
    )

    poignee = await adaptateur.demarrer(o)
    assert await adaptateur.demarrer(o) == poignee  # idempotent : un seul conteneur
    assert await attendre_fin(adaptateur, poignee) is EtatPasse.TERMINEE
    resultat = await adaptateur.resultat(poignee)

    # Compte rendu valide, traduit pour le pilotage.
    assert resultat.compte_rendu is not None
    assert resultat.compte_rendu.etat is EtatCompteRendu.TERMINEE
    assert set(resultat.compte_rendu.criteres_atteints) == {"C1", "C2", "C3", "C4"}
    assert resultat.journaux[0].startswith("moteur_neutre : tentative 1, code conteneur 0")
    assert resultat.cout_eur == Decimal(0)  # le coût est celui de la passerelle (S-17)
    # Le conteneur est supprimé une fois le résultat lu.
    assert await banc_moteur.runner().etat(o.passe_id) is EtatExecution.ABSENTE
    # OpenHands a appelé la passerelle avec la clé de la passe (posée par le proxy) et le
    # nom de modèle de la passerelle ; il a reçu l'ordre de la passe.
    requetes = banc_moteur.requetes(cle)
    assert len(requetes) == len(etapes) + 2
    assert {r["modele"] for r in requetes} == {"acces-essai/modele-essai"}
    assert "finish" in requetes[0]["outils"]
    assert o.prompt in str(requetes[0]["messages"])
    # Le travail est poussé sur la branche : la vérification de R01 l'accepte.
    clone = banc_moteur.cloner(depot, o.branche, tmp_path / "clone")
    evaluation = evaluer(R01, clone, BLOC_R01)
    assert evaluation.reussie, evaluation.echecs


def test_image_du_moteur_neutre_lance_un_projet_python_et_un_projet_web(
    client_docker: docker.DockerClient, image_openhands: str
) -> None:
    """L6-2 : mêmes outils, mêmes versions que l'image de Claude Code."""
    essayer_projets(client_docker, image_openhands)


async def test_relance_unique_avec_le_rappel_du_format(banc_moteur: BancMoteur) -> None:
    depot = banc_moteur.nouveau_depot({"LISEZMOI.md": "Essai\n"})
    adaptateur = banc_moteur.adaptateur(depot)
    o = ordre()
    cle = cle_de_passe(SEL_ESSAI, o.passe_id)
    # Première conversation : fin sans compte rendu ; relance : le bloc demandé.
    banc_moteur.scripter(cle, [finir("C'est fait.")], [finir(BLOC_R01)])

    poignee = await adaptateur.demarrer(o)
    assert await attendre_fin(adaptateur, poignee) is EtatPasse.TERMINEE
    resultat = await adaptateur.resultat(poignee)

    assert resultat.compte_rendu is not None
    assert resultat.journaux[0].startswith("moteur_neutre : tentative 2")
    premiers = [str(r["messages"][1:2]) for r in banc_moteur.requetes(cle)]
    assert sum("Compte rendu à reprendre" in m for m in premiers) == 1
    assert any("compte rendu absent" in m and o.prompt in m for m in premiers)


async def test_echec_technique_apres_une_seule_relance(banc_moteur: BancMoteur) -> None:
    depot = banc_moteur.nouveau_depot({"LISEZMOI.md": "Essai\n"})
    adaptateur = banc_moteur.adaptateur(depot)
    o = ordre()
    cle = cle_de_passe(SEL_ESSAI, o.passe_id)
    banc_moteur.scripter(cle, [finir("C'est fait.")], [finir("Toujours rien.")])

    poignee = await adaptateur.demarrer(o)
    assert await attendre_fin(adaptateur, poignee) is EtatPasse.ECHEC
    resultat = await adaptateur.resultat(poignee)

    assert resultat.compte_rendu is None
    assert resultat.motif_echec is not None and "après relance" in resultat.motif_echec
    assert await banc_moteur.runner().etat(o.passe_id) is EtatExecution.ABSENTE


ATTENTE_LONGUE = [terminal("sleep 600"), finir("jamais atteint")]


async def test_annulation_libere_conteneur_reseau_et_proxy(banc_moteur: BancMoteur) -> None:
    depot = banc_moteur.nouveau_depot({"LISEZMOI.md": "Essai\n"})
    adaptateur = banc_moteur.adaptateur(depot)
    runner = adaptateur.runner
    o = ordre()
    cle = cle_de_passe(SEL_ESSAI, o.passe_id)
    banc_moteur.scripter(cle, ATTENTE_LONGUE, [])

    poignee = await adaptateur.demarrer(o)
    async with asyncio.timeout(DELAI_PASSE):  # l'agent a lancé sa commande longue
        while not banc_moteur.requetes(cle):
            await asyncio.sleep(0.5)
    assert await adaptateur.etat(poignee) is EtatPasse.EN_COURS
    configuration_proxy = runner.configuration.dossier_etat / "passes" / f"{o.passe_id}.json"
    assert configuration_proxy.exists()

    await adaptateur.annuler(poignee)
    await adaptateur.annuler(poignee)  # idempotent

    assert await runner.etat(o.passe_id) is EtatExecution.ABSENTE
    assert not banc_moteur.client.networks.list(names=[runner.nom_reseau(o.passe_id)])
    assert not configuration_proxy.exists()  # la clé n'est plus injectée pour cette passe
    assert await adaptateur.etat(poignee) is EtatPasse.ECHEC
    resultat = await adaptateur.resultat(poignee)
    assert resultat.motif_echec == "passe annulée par l'Orchestrateur"


async def test_annulation_du_workflow_de_passe_libere_conteneur_et_cle_virtuelle(
    banc_moteur: BancMoteur,
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """Chaîne du pilotage : `PasseWorkflow` ouvre la clé de la passe et la donne au moteur
    neutre, qui lance OpenHands ; à l'annulation, conteneur supprimé et clé révoquée."""
    projet_id, organisation = await creer_projet(
        fabrique, [SessionJouet("01", "Socle", fichiers=("src/**",))]
    )
    modeles = ["simule-dev-a", "simule-dev-b", "simule-recette-a", "simule-recette-b"]
    async with fabrique() as bd, bd.begin():
        bd.add(
            Acces(
                id=uuid7(),
                organisation_id=organisation,
                projet_id=projet_id,
                nom="acces-essai",
                fournisseur="mistral",
                type_acces="cle_api",
                modeles=modeles,
            )
        )
    tarif = TarifModele("mistral", Decimal(1), Decimal(1))
    grille = GrilleTarifaire(date(2026, 12, 13), Decimal("0.10"), {m: tarif for m in modeles})
    passerelle = FaussePasserelle(grille)
    # La branche existe déjà dans le dépôt git ; aucun commit de départ n'est donné.
    depot = banc_moteur.nouveau_depot(
        {"LISEZMOI.md": "Essai\n"}, (branche_de_session("01", "Socle"),)
    )
    adaptateur = banc_moteur.adaptateur(depot)
    banc = Banc(
        env.client,
        fabrique,
        grille=grille,
        passerelle=ActivitesPasserelle(fabrique, grille, passerelle, SEL_ESSAI),
        adaptateurs={adaptateur.nom: adaptateur},
    )
    passe_id = uuid7()
    branche = branche_de_session("01", "Socle")
    entree = EntreePasse(
        projet_id=projet_id,
        organisation_id=organisation,
        numero_passe=1,
        ordre=OrdreDePasse(
            passe_id=passe_id,
            session_numero="01",
            type_passe=TypePasse.DEVELOPPEMENT,
            agent="simule-dev-a",
            depot=banc.depot.nom,
            branche=branche,
            duree_max=timedelta(hours=2),
            modele="simule-dev-a",
        ),
        adaptateur=adaptateur.nom,
        reglages=Reglages(
            fenetre_suivi=timedelta(seconds=1),
            intervalle_suivi=timedelta(seconds=1),
            duree_max_passe=timedelta(hours=2),
        ),
        session_nom="Socle",
    )
    cle = cle_de_passe(SEL_ESSAI, passe_id)
    banc_moteur.scripter(cle, ATTENTE_LONGUE, [])

    async with banc.worker():
        handle = await env.client.start_workflow(
            PasseWorkflow.run, entree, id=f"essai-passe-{passe_id}", task_queue=banc.file
        )
        async with asyncio.timeout(DELAI_PASSE):  # OpenHands a lancé sa commande longue
            while not banc_moteur.requetes(cle):
                await asyncio.sleep(0.5)
        assert await adaptateur.runner.etat(passe_id) is EtatExecution.EN_COURS
        assert passerelle.alias_actifs() == [alias_cle(passe_id)]
        # `annuler` attend un instant sans activité en cours : le serveur d'essai perd parfois une
        # annulation arrivée pendant qu'une activité se termine (RL-21, famille RL-9).
        await banc.annuler(handle)

    (passe,) = [p for _, p in await passes(fabrique, projet_id)]
    assert passe.etat == "ANNULEE"
    assert await adaptateur.runner.etat(passe_id) is EtatExecution.ABSENTE
    assert passerelle.alias_actifs() == []
    assert passerelle.revocations == [alias_cle(passe_id)]
    # Tous les appels de modèle portaient la clé de la passe (posée par le proxy) et le
    # nom de modèle de la passerelle.
    assert {r["modele"] for r in banc_moteur.requetes(cle)} == {"acces-essai/simule-dev-a"}
