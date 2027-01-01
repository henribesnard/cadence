# Relevé de la recette serveur — session 42

Heures de Paris.

| N° | Heure | Gravité | Écran | Action | Attendu | Constaté | Preuve | État |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| RS-1 | 2027-01-01 19:50 | mineur | Vue d'ensemble de Sentinelle des mairies | Consultation en lecture seule de l'activité récente et de l'état du projet. | Comprendre si l'échec demande une intervention ou sera repris après la pause. | « Rien ne vous attend » et aucune décision en attente, alors que l'activité récente signale une passe en échec. Le projet est en pause ; aucune passe n'est en cours. L'éventuelle reprise à la levée de la pause n'est pas vérifiée. | Événement affiché à 19:35:06 : « Passe en échec (session 01) : compte rendu absent ou invalide après relance : aucune sortie à lire. » | Ouvert ; comportement après reprise non vérifié. |
| RS-2 | 2027-01-01 20:01 | bloquant | Critique et approbation du plan ; Escalades | Déclaration de la spécification au commit `bf1fc57`, puis lancement de la planification du projet d'essai. | La critique aboutit ou pose ses questions pour permettre la proposition d'un plan. | Première passe en échec ; aucun plan proposé. L'escalade indique que la planification est arrêtée jusqu'à une décision et propose de relancer. La cause de la disparition du conteneur n'est pas établie. | Passe de planification 1, moteur neutre, modèle `mistral-large-4`, durée 46 s, coût inférieur à 0,01 € : « conteneur de la passe introuvable (supprimé ou perdu) ». Escalade : « La passe critique du planificateur a échoué. » | Ouvert ; aucune relance effectuée, en attente du porteur et de la session pilote. |
| RS-3 | 2027-01-01 20:01 | mineur | Vue d'ensemble, activité récente ; Journal | Lecture de l'activité autour d'une passe. | Des phrases en français compréhensibles. | Des identifiants internes d'événements sont affichés. | « Événement « passerelle.cle_ouverte ». » et « Événement « passerelle.cle_revoquee ». » | Ouvert. |
| RS-4 | 2027-01-01 20:07 | mineur | Journal de Sentinelle des mairies | Lecture seule de la passe de recette en échec. | Un titre annonçant l'échec. | L'entrée est titrée « Passe terminée · Session 01 » alors que son texte dit « Passe en échec ». | Entrée de la passe de 19:35. | Ouvert. |
| RS-5 | 2027-01-01 20:08 | mineur | Escalades, page de réponse | Ouverture, par son lien, d'une escalade du projet d'essai alors qu'un autre projet était sélectionné. | La page dit de quel projet vient la question. | La page ne nomme pas le projet ; l'interrupteur « Lancements actifs » en haut montre l'état de l'autre projet. Le menu doit être ouvert pour voir le projet sélectionné. | Escalade « La passe critique du planificateur a échoué. », affichée avec Sentinelle des mairies sélectionnée (interrupteur éteint). | Ouvert. |

## Constats complémentaires (lecture seule, avant toute relance)

Source Temporal : historique des workflows, via « Suivi technique ». Heures de Paris. L'historique ne garde, pour une activité, que le début de sa dernière tentative, son numéro (Attempt) et l'échec précédent (Last Failure).

### RS-2 — passe de critique du projet d'essai

Workflow de passe : de 19:58:37.414 à 19:59:24.470, statut « Completed ». Le workflow de planification reste « Running », en attente de la décision.

| Activité | Début | Fin | Attempt | Last Failure |
| --- | --- | --- | --- | --- |
| `demarrer_passe` | 19:58:39.439 | 19:58:41.273 | 1 | aucun |
| `suivre_passe` | planifiée à 19:58:41.385 ; dernière tentative à 19:59:02.306 | 19:59:02.645 | **2** | `KeyError` : `<TypePasse.PLANIFICATION: 'PLANIFICATION'>` |
| `resultat_passe` | 19:59:03.012 | 19:59:03.099 | 1 | aucun |

- Aucun échec « heartbeat » ni « timeout ». Délais de `suivre_passe` : 90 s au plus, battement 30 s.
- L'écran n'affiche que « conteneur de la passe introuvable » ; le `KeyError` n'apparaît que dans Temporal.
- Hypothèse non vérifiée : la première tentative de `suivre_passe` échoue sur ce `KeyError` après la fin de l'agent, et la seconde ne retrouve plus le conteneur.

### RS-2 — relance par l'option A (une seule) : nouvel échec

Réponse envoyée depuis l'écran vers 20:08 ; décision consignée dans le dépôt d'essai. Passe 2 : moteur neutre (OpenHands), accès « mistral-studio », `mistral-large-4`, durée 51 s, coût inférieur à 0,01 €, « conteneur de la passe introuvable (supprimé ou perdu) ». Une nouvelle escalade est ouverte à 20:09, laissée sans réponse. Aucun plan.

Workflow de passe : de 20:08:41.600 à 20:09:33.246, statut « Completed ».

| Activité | Début | Fin | Attempt | Last Failure |
| --- | --- | --- | --- | --- |
| `demarrer_passe` | 20:08:44.013 | 20:08:45.941 | 1 | aucun |
| `suivre_passe` | planifiée à 20:08:46.035 ; dernière tentative à 20:09:11.424 | 20:09:11.548 | **2** | `KeyError` : `<TypePasse.PLANIFICATION: 'PLANIFICATION'>` |
| `resultat_passe` | 20:09:11.658 | 20:09:11.724 | 1 | aucun |

Échec reproduit 2 fois sur 2, avec la même signature. Aucun « heartbeat » ni « timeout ».

### RS-1 — passe de recette de la session 01 de Sentinelle

Fiche de session : « Recette · passe 2 », moteur neutre (OpenHands), accès « mistral-studio » (clé d'API), modèle `mistral-large-4`, « Échec », durée 2 min, coût 0,02 €, « compte rendu absent ou invalide après relance : aucune sortie à lire ».

Journal : modèle choisi, passe de recette lancée, clé de passe ouverte, projet mis en pause par le porteur pendant la passe, clé révoquée, puis « Passe en échec (session 01) : compte rendu absent ou invalide après relance : aucune sortie à lire » (`mistral-large-4`, 0,02 €). La fiche n'offre pas d'autre journal propre à la passe.

Workflow de passe : de 19:32:47.220 à 19:35:06.506, statut « Completed ». Le workflow de session reste « Running ».

| Activité | Début | Fin | Attempt | Last Failure |
| --- | --- | --- | --- | --- |
| `demarrer_passe` | 19:32:49.841 | 19:32:51.546 | 1 | aucun |
| `suivre_passe` (1er appel) | 19:32:51.669 | 19:33:22.606 | 1 | aucun |
| `suivre_passe` (2e appel, après 1 min d'attente) | 19:34:23.488 | 19:34:44.353 | 1 | aucun |
| `resultat_passe` | 19:34:44.422 | 19:34:44.457 | 1 | aucun |

Aucun échec « heartbeat », « timeout » ni `KeyError` dans cet historique : la cause visible diffère de celle de RS-2.
