# ADR 0025 — Pilotage de longue durée et pannes de Temporal

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (correction « pilotage de longue durée et pannes de Temporal », en attente de recette) |
| Date | 2026-12-25 |
| Contexte | `spec/SPECIFICATION.md` § 1.4 et 3.4 ; ADR 0007, 0008, 0014 ; défauts RP-21, RP-22 et RL-8 |

## Contexte

- **RP-21.** `ProjetWorkflow` ajoute 17 à 23 événements à son historique toutes les cinq minutes. À 51 200 événements, Temporal termine de force le workflow : le projet s'arrêtait après 8 à 10 jours, même en pause.
- **RP-22.** Pause, arrêt d'urgence et réglages étaient écrits en base puis signalés. Pendant une panne de Temporal, le signal se perdait, l'API répondait 500 et le pilotage repartait comme si rien n'avait été demandé.

## Ce que dit Temporal

| Fait | Source |
| --- | --- |
| Limite de 51 200 événements ou 50 Mo, avertissement à 10 240 | [Limites](https://docs.temporal.io/workflow-execution/limits), [configuration dynamique](https://docs.temporal.io/references/dynamic-configuration) |
| `continue_as_new` ferme l'exécution et en ouvre une autre, même identifiant, historique vide | [Continue-As-New](https://docs.temporal.io/workflow-execution/continue-as-new) |
| Le serveur suggère le moment (`is_continue_as_new_suggested`) | [SDK Python](https://docs.temporal.io/develop/python/workflows/continue-as-new) |
| Seuil de la suggestion : 4 096 événements ou 4 Mo | [Code du serveur 1.30.0](https://raw.githubusercontent.com/temporalio/temporal/v1.30.0/common/dynamicconfig/constants.go) seulement : aucune page de documentation lue ne le donne |
| Les enfants ne suivent pas leur parent | [Workflows enfants](https://docs.temporal.io/child-workflows) |
| Les gestionnaires de signaux et de mises à jour doivent être finis avant | [Messages](https://docs.temporal.io/develop/python/workflows/message-passing) |
| Interrogation peu fréquente : une activité qui échoue, relancée à intervalle fixe ; les relances n'allongent pas l'historique | [Modèle « polling »](https://docs.temporal.io/design-patterns/polling), [exemple Python](https://github.com/temporalio/samples-python/tree/main/polling/infrequent) |

La documentation de la [politique de fermeture](https://docs.temporal.io/parent-close-policy) ne dit rien de `continue_as_new`. **Mesuré** sur le serveur du projet : la politique s'applique. Un enfant `TERMINATE` est tué, même s'il s'était lui-même renouvelé ; un enfant `REQUEST_CANCEL` reçoit une demande d'annulation ; un enfant `ABANDON` continue. 200 signaux envoyés pendant trois renouvellements sont tous arrivés.

## Décisions : historique borné

1. **Renouveler quand Temporal le suggère**, entre deux tours, soit vers 4 096 événements : douze fois avant la limite. Aucun seuil maison. L'identifiant ne change pas : l'API et les autres workflows retrouvent le projet.
2. **Les enfants continuent.** Avant de se renouveler, le projet les prévient (signal `detacher`). Chacun ignore alors l'unique annulation due à la fermeture du parent, et dit sa fin par le signal `enfant_clos`. Un enfant n'est ni arrêté ni relancé : la passe en cours, la question ouverte et le récapitulatif n'en savent rien.
3. **L'état passe en entrée** de l'exécution suivante (`EtatProjet`) : prévisions, attentes, annonces déjà faites, questions, protection. Il est lu en dernier, sans attente avant `continue_as_new`. Si un signal arrive à cet instant, Temporal refuse la clôture et rejoue la fin : le signal est pris en compte.
4. **Projet déjà en cours avec l'ancien code.** Ses sessions ont été démarrées en `TERMINATE` : un renouvellement les tuerait. Chacune rend d'abord son état (signal `ceder`) dès qu'aucune passe n'y tourne, puis repart sous le même identifiant avec la bonne politique. Le projet se renouvelle quand toutes l'ont fait, donc au plus tard à la fin de la passe la plus longue (3 h).
5. **`SessionWorkflow` se renouvelle aussi** pendant l'attente d'une fusion, seule attente qui l'allonge sans fin.
6. **Un tour coûte moins** quand un jalon retient une session : 17 événements au lieu de 23. Les jalons sont lus avec le budget.

Vérifié sur un vrai serveur aux seuils par défaut : 5 à 9 renouvellements, 4 119 événements et 0,7 Mo au plus par exécution, puis projet terminé sans passe en double.

Croissance mesurée aux intervalles de production (temps simulé ; vrai serveur pour la fusion en attente) :

| Workflow | Événements par jour | Durée avant la limite sans renouvellement | Décision |
| --- | --- | --- | --- |
| `ProjetWorkflow`, jalon attendu | 6 624 sur `main`, 4 896 ici | 8 à 10 jours | renouvelé, environ toutes les 20 heures |
| `ProjetWorkflow`, en pause ou question ouverte | 4 896 | 10 jours | renouvelé |
| `SessionWorkflow`, fusion en attente | 6 336 (22 par relecture) | 8 jours | renouvelé |
| `SessionWorkflow`, autre attente | 0 | sans limite | rien à faire |
| `RecapitulatifWorkflow` | 22 | plus de 6 ans | rien à faire |
| `EscaladeWorkflow` | 0 après la relance de 72 h | sans limite | rien à faire |
| `PasseWorkflow` | environ 11 par observation | bornée par la durée maximale d'une passe (3 h) | rien à faire |
| Planification, livraison, en attente d'un accès | 82 à 86, contre 360 | environ 1 an et 7 mois, contre 5 mois | garde de 6 h au lieu d'une heure, la base étant veillée |
| `ReconciliationWorkflow` | renouvelé chaque jour | sans limite | déjà en place |

## Décisions : la base fait foi

7. **Une demande est consignée, puis signalée.** Le signal ne fait qu'accélérer. À chaque tour, `etat_budget` rend aussi les demandes du porteur (`CommandesPorteur`) : arrêt, parallélisme, heure du récapitulatif, jalons, abandons et reprises sans effet. Aucune activité de plus.
8. **L'arrêt est relu à la porte.** Il l'est avant d'accorder un créneau, puis au choix du modèle (juste avant la passe) et dans l'activité de fusion, juste avant l'appel à GitHub. Une passe déjà lancée va à son terme, comme pour toute pause.
9. **L'arrêt d'urgence ne se lève jamais seul** : seul le porteur change la colonne que le pilotage relit.
10. **Hors des sessions**, la planification et la livraison n'ont pas de tour de garde. Pendant une attente, une activité relit la base toutes les cinq minutes par les relances de Temporal, sans allonger l'historique.
11. **L'API ne répond plus 500.** Demande consignée : 200, avec `moteur_joignable: false`, et l'écran dit ce qui se passera. Demande que seul un workflow peut traiter : 503 avec un message en français, et rien n'est fait. Une telle demande n'est consignée qu'**après** l'accord de Temporal : refusée, elle ne laisse aucune trace qui la donnerait pour faite.
12. **Plan approuvé, projet non démarré.** Si la panne tombe entre l'approbation enregistrée et le démarrage, l'API le dit (`a_demarrer`) et l'écran du plan propose « Démarrer le projet ». C'est la même route : elle ne démarre jamais deux fois.

| Action du porteur | Pendant une panne |
| --- | --- |
| Pause, reprise, arrêt d'urgence, réglages, accès, budgets, jalon, abandon et reprise d'une session | enregistrée, appliquée seule au retour |
| Réponse à une escalade | refusée (503). La réponse est validée puis consignée par le workflow (RG-11) : l'enregistrer hors de lui créerait une seconde vérité. La question reste ouverte |
| Approbation du plan, planification, livraison, nom de version, essai d'un accès, vérification de la protection | refusée (503), à redemander : ce sont des démarrages ou des mises à jour dont le porteur attend le résultat |

## Délais

- Projet : le premier tour part au retour de Temporal si son échéance est passée, sinon à l'échéance, donc **cinq minutes au plus**. Mesuré : décision du projet moins de 3 s après le retour.
- Activité coupée par la panne au moment de rendre son résultat : Temporal ne la relance qu'à la fin de son délai, **une minute**.
- Abandon ou reprise d'une session : une demande de moins de 30 secondes est tenue pour en route ; elle est reprise au tour suivant.

## Limites connues

- Entre la dernière lecture de l'arrêt et le lancement ou la fusion, il reste le temps d'un appel. Une pause demandée à cet instant arrive trop tard, comme sans panne.
- Une planification ou une livraison qui attendait déjà lors de la mise à jour garde l'ancienne attente jusqu'à son prochain réveil.
- Une planification déjà lancée ne tient pas compte de la pause : comportement antérieur, inchangé.

## Écarté

- **Politique `ABANDON` pour les enfants** : un projet arrêté laisserait ses sessions tourner sans pilote.
- **Relancer les enfants à chaque renouvellement** : la passe en cours serait perdue.
- **Allonger le tour de garde** : la limite est repoussée, pas supprimée, et la réaction est plus lente.
- **Table des demandes à rejouer** : une file maison ; la base porte déjà l'état voulu.
- **Relancer le signal depuis l'API** : perdu si l'API redémarre pendant la panne.

## Conséquences

- Ni table, ni migration, ni variable d'environnement.
- Commandes nouvelles derrière `workflow.patched`, avec un identifiant par tour (même raison que dans l'ADR 0024).
- Un workflow enfant ajouté au projet doit être `Detachable` et démarré en `REQUEST_CANCEL`, sinon le renouvellement le tue.
- `tests/aides/historiques_longue_duree.py` rejoue la reprise réelle d'un projet long de l'ancien code.
