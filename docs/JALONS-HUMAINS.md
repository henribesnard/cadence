# Jalons humains

Ces tâches reviennent au porteur de projet. **Aucun agent ne les exécute** ni ne les simule. L'état de chaque jalon est tenu dans [`ROADMAP.md`](../ROADMAP.md#jalons-humains).

| ID | Jalon | Quand | Livrable attendu du porteur | Sessions concernées |
| --- | --- | --- | --- | --- |
| H01 | **GitHub Apps et dépôt bac à sable** : créer un dépôt de test public vide (ex. `cadence-bac-a-sable`), deux GitHub Apps de test (« Orchestrateur » et « Agents ») installées sur ce seul dépôt, avec les permissions décrites dans [`GITHUB-APPS.md`](GITHUB-APPS.md) (procédure pas à pas) | Avant 26 (14 se développe avec un faux GitHub) | Variables `CADENCE_TEST_GH_*` et `CADENCE_TEST_DEPOT` dans `CLOUD-SECRETS` | 14 (essai réel), 26 |
| H02 | **Hébergement de Cadence** : ✅ levé le 2026-12-29. Serveur Ubuntu 24.04 (12 Go de mémoire pour une passe à la fois, 24 Go pour deux ; 60 Go de disque libres) ; accès SSH par clé seulement ; sous-domaine pour l'interface | Avant 27 | Serveur loué, SSH par clé et sous-domaine en place ; la suite se fait dans S-27 avec `docs/EXPLOITATION.md` | 27 (et 28 par sa dépendance à 27) |
| H03 | **Identifiants de test des fournisseurs** : clé Mistral Studio, clé Mistral Vibe (Vibe > Code > Extensions), clé OpenRouter avec plafond, et facultativement un jeton `claude setup-token` | Avant 26 (19 à 21 se développent avec des simulacres) | Variables `CADENCE_TEST_*` correspondantes dans `CLOUD-SECRETS` | 19, 20, 21 (essais réels), 26 |
| H04 | **Usage automatisé de Vibe** : réponse écrite du support Mistral sur l'usage de Vibe CLI par un orchestrateur personnel | Avant d'activer Vibe en production (**non bloquant**) | Réponse consignée dans `docs/decisions/` | Aucune session bloquée : seule l'activation de l'adaptateur Vibe en production en dépend ; d'ici là, Vibe reste exclu des modèles de production (27, 28) |
| H05 | **Validation des maquettes** de l'interface (session 10) | Après 10 | Commentaire « maquettes validées » sur la PR de la session 10, ou liste de corrections | 11, 12, 13 |

## Décision du 2026-12-21 : H04 non bloquant

Le porteur a remplacé la reprise de Preuve NIS2 par un nouveau premier projet, `ma-petite-ecole`, planifié par Cadence depuis sa seule spécification (session 28). H04 ne bloque plus la session 28 : il conditionne seulement l'activation de l'adaptateur Vibe en production.

## Décision du 2027-01-01 : Vibe utilisé avant la réponse de Mistral

Le porteur utilise Cadence pour ses besoins personnels et garde Vibe actif sur son serveur, en connaissance du risque : les conditions relues n'interdisent pas l'usage automatisé, mais réservent le forfait à un usage individuel et « raisonnable », sans chiffre. H04 reste ouvert ; la réponse écrite de Mistral est toujours souhaitable, et nécessaire avant d'ouvrir Cadence à d'autres personnes.

## Décisions H05

Le 2026-12-07, le porteur de projet a validé les maquettes de la session 10 (PR #5, captures en commentaire et sur la branche `captures/10-design-maquettes`) **sans correction**. Les 11 choix listés dans `rapports/10-design-maquettes.recette.md` (recette n° 1) sont donc adoptés tels que proposés par les maquettes :

1. « À fusionner » en cyan distinct (jeton `etat-info-cyan`) : `docs/DESIGN.md` est à mettre à jour en conséquence (session 11).
2. Libellés abrégés (« En dév. ») acceptés dans les légendes et le graphe ; libellé complet dans les en-têtes et infobulles.
3. Graphe du plan : comportement des maquettes conservé (mini-carte comprise) ; l'amélioration du cadrage pour les grands plans (réserve D1) reste à traiter aux sessions 11 à 13.
4. Escalade : l'option recommandée est présélectionnée.
5. Bandeau « N décisions vous attendent » conservé tel quel.
6. Vue d'ensemble : ordre des blocs et bouton « Répondre à la plus urgente » conservés.
7. Seuils de budget 50 / 80 / 90 / 100 %, 80 et 100 cochés par défaut, 100 toujours actif.
8. Grille de notifications catégories × canaux, « immédiat » pour sécurité et budget.
9. Modèles : interrupteurs « Autorisé » et « Imposé ».
10. Barre supérieure : « Lancements actifs », pastille de projet, recherche ; libellés masqués sur mobile.
11. Identité : accent indigo, police Inter, thème selon le système par défaut.

La branche `captures/10-design-maquettes` peut être supprimée une fois S-10 fusionnée.
