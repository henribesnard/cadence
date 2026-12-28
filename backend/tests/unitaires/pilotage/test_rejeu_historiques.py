"""Rejeu d'historiques Temporal produits par le code antérieur à la correction du pilote réel.

Le pilote réel (S-26) reprend **dans le même workflow** de planification, en attente d'une
escalade, après le redémarrage du worker sur le nouveau code. Temporal rejoue alors
l'historique : un changement de commande dans le code d'un workflow casserait la reprise
(non-déterminisme). Ces historiques ont été produits par le code de `main` avant la
correction (planification dont la passe de critique échoue, puis attente de l'escalade
Technique) ; le `Replayer` du SDK les rejoue avec le code actuel et échoue au moindre écart.

Pour régénérer : faire tourner, avec l'ancien code, un scénario de planification avec
`Comportement.ECHEC_TECHNIQUE` sur la première passe, puis `fetch_history().to_json()`
(voir `rapports/correction-pilote-reel.md`).

`passe_4/` : les workflows en attente à la fin de la passe 4 du pilote réel, produits par le
code de `main` avant sa correction (`aides.historiques_passe_4` dit comment) : session 01
rejetée deux fois par RG-10 puis bloquée sans modèle, réparation abandonnée, projet en cours.

`passe_5/` : la passe 5, même méthode (`aides.historiques_passe_5`) : session reprise malgré
« Laisser la session bloquée » (D-P5-1), session menée à la fusion par un niveau inférieur,
session en attente d'une réponse, projet et escalades.

`projet_termine/` : un projet mené à son terme par le code d'avant la session 29, et le même
projet et sa planification pris en cours de route (`aides.historiques_projet_termine`).

`faux_positif/` : code d'avant la correction « Faux positif vérifié » ; session bloquée une
seconde fois par la même alerte de sécurité, après une première réponse (ADR 0013 § 8). Et deux
sessions de `main` (`3088183`) dont l'alerte reste sans réponse alors que la fusion attend la CI :
l'une prise pendant l'attente, l'autre fusionnée après une réponse tardive. `attente_signalee*` :
la même attente au-delà de `delai_alerte_fusion`, signalée puis relue (B4 de la recette n° 3 de
#42), seule, après la réponse du porteur et après un abandon. `reprise_apres_reponse` : session
menée à la fusion après « Faux positif vérifié ».

`quota/` : code d'avant la session 30 (`aides.historiques_quota`) ; un projet et une session qui
attendent, tour de garde après tour de garde, qu'un accès par abonnement se libère : c'est l'état
du projet réel du porteur à la mise à jour.

`acces_arrete/` : code d'avant la correction n° 1 de la session 30
(`aides.historiques_acces_arrete`) ; planifications dont des passes sont parties malgré un accès
arrêté, l'une en attente d'une réponse, l'autre d'une validation, et livraison en attente d'une
réponse parce que la vérification finale n'avait pas d'accès (D1 et D2 de la recette n° 1).

`essai_livraison/` : code de `main` (`87ed176`) d'avant la correction « essai de livraison »
(`aides.historiques_essai_livraison`) : questions du planificateur et session bloquée en attente
d'une réponse, récapitulatif avec son lot en attente ou arrêté, livraison qui attend un essai ou
un tag, itération et sa planification différentielle.

`recette_poste/` : lot 1 de la recette sur le poste (`aides.historiques_recette_poste`). `avant/` :
code de `main` (`11e03b7`) sur le vrai serveur Temporal, quatre projets en attente (plan à
approuver ; session bloquée par son périmètre, passe en cours, session qui attend la
zone ; livraison ; session retenue par un jalon).
`apres/` : les mêmes, menés à leur terme par un worker du code actuel (les deux codes s'y suivent) ;
`projet_jalon_sans_signal` : la même attente, jalon levé en base sans que le signal arrive (B1).

`longue_duree/` : historique qui dépasse déjà le seuil de renouvellement
(`aides.historiques_longue_duree`). `avant/` : code de `main` (`d8b59bc`), une session par attente
(question, passe, jalon, CI de la fusion, zone). `apres/` : la première exécution de chacun, reprise
par le code actuel jusqu'à son renouvellement (RP-21).

`poste_lot2/` : lot 2 de la recette sur le poste (`aides.historiques_poste_lot2`), depuis le code
antérieur à #45 (`anterieur_45/`, celui du poste) et depuis `8dacdde` (`main/`). `avant/` :
livraison à « Vos essais » avec trois retours non envoyés, et projet arrêté par ses limites.
`apres/` : repris par le code actuel, limite relevée depuis l'escalade, livraison
archivée, restaurée, puis itérée.

`poste_lot3/` : lot 3 de la recette sur le poste (`aides.historiques_poste_lot3`), depuis
`aa0d2d9`, la version du poste. `avant/` : projet en pause avec une fusion retenue et une session
bloquée, livraison dont le nom de version est à choisir, plan différentiel dont la question est
ouverte, ou fermée sans décision. `apres/` : repris par le code actuel après une panne de Temporal,
réponses envoyées worker arrêté.

`veille/` : mise à jour du poste à la session 32 (`aides.historiques_veille`). `avant/` : code de
`aa0d2d9`, un projet en itération dont le plan attend, un projet en pause dont une session est
bloquée. `apres/` : repris par le code actuel ; le récapitulatif de l'ancien code reçoit le signal
de la veille et envoie l'annonce, puis les deux projets vont à leur terme.

`fournisseurs/` : mise à jour à la session 34 (`aides.historiques_fournisseurs`). `avant/` : code de
`main` (`1d40d6e`), une passe en cours sur un accès réglé par fichier. `apres/` : Cadence prend
l'accès en charge pendant cette passe, qui finit avec sa clé ; la recette passe par le nouveau nom.

`recapitulatif_arrete_pendant_envoi.json` : code de `main` (`d8b59bc`), deux courriels au lieu d'un
(`aides.historiques_recapitulatif`, RL-7).
"""

import base64
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from temporalio.client import WorkflowHistory
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.worker import Replayer

from cadence.pilotage.worker import WORKFLOWS

DOSSIER = Path(__file__).resolve().parents[2] / "donnees" / "historiques"


@pytest.mark.parametrize(
    ("fichier", "identifiant"),
    [
        ("planification_en_attente_d_escalade.json", "planification"),
        ("passe_de_planification_en_echec.json", "passe-plan"),
        ("passe_4/projet.json", "projet"),
        ("passe_4/session_01_bloquee.json", "session-01"),
        ("passe_4/session_02_planifiee.json", "session-02"),
        ("passe_4/reparation_abandonnee.json", "session-R1"),
        ("passe_4/passe_01_1.json", "passe-01-1"),
        ("passe_4/passe_01_2.json", "passe-01-2"),
        ("passe_4/escalade_01.json", "escalade-01"),
        ("passe_5/projet.json", "projet"),
        ("passe_5/session_01_reprise_malgre_la_reponse.json", "session-01"),
        ("passe_5/session_02_fusionnee.json", "session-02"),
        ("passe_5/session_03_bloquee.json", "session-03"),
        ("passe_5/session_04_planifiee.json", "session-04"),
        ("passe_5/passe_02_2_recette.json", "passe-02-2"),
        ("passe_5/escalade_01_repondue.json", "escalade-01"),
        ("passe_5/escalade_03_ouverte.json", "escalade-03"),
        ("faux_positif/session_01_alerte_bloquee.json", "session-01"),
        ("faux_positif/passe_01_1.json", "passe-01-1"),
        ("faux_positif/session_01_fusion_en_attente.json", "session-01"),
        ("faux_positif/session_01_reponse_tardive.json", "session-01"),
        ("faux_positif/session_01_attente_signalee.json", "session-01"),
        ("faux_positif/session_01_attente_signalee_repondue.json", "session-01"),
        ("faux_positif/session_01_attente_signalee_abandon.json", "session-01"),
        ("faux_positif/session_01_reprise_apres_reponse.json", "session-01"),
        ("projet_termine/projet.json", "projet"),
        ("projet_termine/projet_en_cours.json", "projet"),
        ("projet_termine/planification.json", "planification"),
        ("projet_termine/planification_proposee.json", "planification"),
        ("projet_termine/session_01.json", "session-01"),
        ("projet_termine/passe_01_1.json", "passe-01-1"),
        ("projet_termine/escalade_validation.json", "escalade-validation"),
        ("quota/projet.json", "projet"),
        ("quota/session_en_attente.json", "session"),
        ("acces_arrete/planification_question.json", "planification"),
        ("acces_arrete/planification_proposee.json", "planification"),
        ("acces_arrete/cloture_question.json", "cloture"),
        ("essai_livraison/cloture_essai.json", "cloture-essai"),
        ("essai_livraison/cloture_iteration.json", "cloture-iteration"),
        ("essai_livraison/cloture_tag.json", "cloture-tag"),
        ("essai_livraison/cloture_validee.json", "cloture-validee"),
        (
            "essai_livraison/escalade_planification_agent_bloque.json",
            "escalade-planification-agent-bloque",
        ),
        ("essai_livraison/escalade_planification_question.json", "escalade-planification-question"),
        ("essai_livraison/escalade_session.json", "escalade-session"),
        ("essai_livraison/escalade_tag.json", "escalade-tag"),
        ("essai_livraison/planification_agent_bloque.json", "planification-agent-bloque"),
        ("essai_livraison/planification_differentielle.json", "planification-differentielle"),
        ("essai_livraison/planification_question.json", "planification-question"),
        ("essai_livraison/projet_session_bloquee.json", "projet-session-bloquee"),
        ("essai_livraison/projet_termine.json", "projet-termine"),
        ("essai_livraison/recapitulatif_arrete.json", "recapitulatif-arrete"),
        ("essai_livraison/recapitulatif_cloture.json", "recapitulatif-cloture"),
        ("essai_livraison/recapitulatif_cloture_arrete.json", "recapitulatif-cloture-arrete"),
        ("essai_livraison/recapitulatif_en_attente.json", "recapitulatif-en-attente"),
        ("essai_livraison/session_bloquee.json", "session-bloquee"),
        ("essai_livraison/session_reprise.json", "session-reprise"),
        *(
            (f"recette_poste/{moment}/{nom}.json", nom)
            for moment in ("avant", "apres")
            for nom in (
                "planification_proposee",
                "projet_attente_jalon",
                "projet_en_cours",
                "projet_livraison",
                "session_bloquee_perimetre",
                "session_passe_en_cours",
                "session_attente_zone",
                "cloture_en_attente",
            )
        ),
        ("recette_poste/apres/projet_jalon_sans_signal.json", "projet_attente_jalon"),
        ("recapitulatif_arrete_pendant_envoi.json", "recapitulatif-arrete-pendant-envoi"),
        *(
            (f"longue_duree/{moment}/{nom}.json", nom)
            for moment in ("avant", "apres")
            for nom in (
                "projet",
                "recapitulatif",
                *(f"session_{numero}" for numero in ("01", "02", "03", "04", "05")),
            )
        ),
        *(
            (f"poste_lot2/{code}/{moment}/{nom}.json", nom)
            for code in ("anterieur_45", "main")
            for moment in ("avant", "apres")
            for nom in (
                "projet_livraison",
                "cloture_en_essai",
                "projet_limite",
                "session_limite",
                "recapitulatif_limite",
            )
        ),
        *(
            (f"poste_lot3/{moment}/{nom}.json", nom)
            for moment in ("avant", "apres")
            for nom in (
                "projet_pause",
                "session_fusion_retenue",
                "session_neuve",
                "session_bloquee",
                "cloture_tag",
                "projet_livraison",
                "planification_question",
                "planification_question_fermee",
            )
        ),
        *(
            (f"veille/{moment}/{nom}.json", nom)
            for moment in ("avant", "apres")
            for nom in (
                "projet_iteration",
                "cloture_iteration",
                "recapitulatif_iteration",
                "projet_en_pause",
                "session_en_pause",
                "recapitulatif_en_pause",
            )
        ),
        *(
            (f"fournisseurs/{moment}/{nom}.json", nom)
            for moment in ("avant", "apres")
            for nom in ("projet", "session", "passe_developpement")
        ),
        ("fournisseurs/apres/passe_recette.json", "passe_recette"),
    ],
)
async def test_historique_anterieur_rejoue_sans_ecart(fichier: str, identifiant: str) -> None:
    historique = WorkflowHistory.from_json(identifiant, (DOSSIER / fichier).read_text())
    replayer = Replayer(workflows=list(WORKFLOWS), data_converter=pydantic_data_converter)
    resultat = await replayer.replay_workflow(historique, raise_on_replay_failure=False)
    assert resultat.replay_failure is None, resultat.replay_failure


def test_aucune_cle_dans_les_historiques() -> None:
    """Session 34 : ni la clé d'un fournisseur ni celle d'une passe n'entre dans Temporal."""
    for fichier in (DOSSIER / "fournisseurs").rglob("*.json"):
        texte = b"".join(_charges(json.loads(fichier.read_text()))).decode(errors="replace")
        assert "mistral-poste" in texte or fichier.stem == "projet"
        assert "sk-cadence-" not in texte and "valeur-d-essai" not in texte, fichier


def _charges(noeud: Any) -> Iterator[bytes]:
    """Contenu décodé de toutes les charges utiles d'un historique."""
    if isinstance(noeud, dict):
        if isinstance(noeud.get("data"), str):
            yield base64.b64decode(noeud["data"])
        for valeur in noeud.values():
            yield from _charges(valeur)
    elif isinstance(noeud, list):
        for valeur in noeud:
            yield from _charges(valeur)
