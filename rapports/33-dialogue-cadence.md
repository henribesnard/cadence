# Rapport de fin de session — [S-33] Dialogue avec Cadence

## Correction n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/33-dialogue-cadence.md`, après la recette n° 1 (`REFUSÉE`) |
| Type | Correction n° 1 |
| Date | 2026-12-25 |
| Agent | Claude Code |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/33-dialogue-cadence-v2` |
| Commit de départ | `e2fd306` |
| Dernier commit | voir la PR |
| PR | #49 |

### État à la fin de la passe

D1 et D2 corrigés, R1 à R6 traitées. Prêt pour la recette n° 2. **Aucun vrai modèle n'a répondu.**

### Ce qui a changé

| Point | Correction | Vérification |
| --- | --- | --- |
| **D1** Fausse reprise | Le pilotage écrit au Journal, avec chaque attente, quelles limites retiennent chaque session. À la confirmation, l'API y lit les sessions arrêtées par cette limite. Elle ne suit qu'elles, et seulement par un accès que cette limite bloquait. Aucune : l'écran ne parle pas de reprise | Projet pas démarré (API et vrai workflow), plafond non atteint, autre accès, reprise réelle (vrai workflow), limite insuffisante (deux formes), deux sessions dont une repart, pause avant et après |
| **D2** Confirmations simultanées | Une confirmation à la fois par organisation (verrou PostgreSQL), et ancienne valeur relue sous le verrou de sa ligne | Quatre cartes « Avant 25 $ » confirmées ensemble, avec et sans escalade : une faite, trois périmées. Sans le verrou, l'essai échoue |
| **R1** « C'est fait » écrit par un modèle | Sous tout texte de modèle : « Cette réponse n'a rien changé dans le projet, quoi qu'elle en dise. », dès l'écriture | Vitest et `9b-dialogue.spec.ts` |
| **R2** Messages | Limite atteinte et reste insuffisant sont distingués ; « $ » au lieu de `usd_cli` | `test_assistant.py` |
| **R3** API tuée en pleine réponse | Le coût maximal est écrit comme dépense avant l'appel, puis ramené au réel. Tuée, la dépense reste comptée au maximum | Fin de réponse empêchée : la dépense reste |
| **R4** Sel | Retiré de l'API : la clé temporaire est tirée au hasard. Le worker refuse de démarrer sans lui si la passerelle est configurée | `test_config.py` |
| **R5** Droit de créer un rôle | La migration s'arrête, dit les commandes à lancer et ne change rien | Vrai compte `BYPASSRLS`, trois cas |
| **R6** Accessibilité | Ordinateur : panneau non modal, Tab en sort. Téléphone : panneau modal. ADR 0027, décision 13 | Clavier et page masquée, aux deux tailles |

Le pilotage gagne une donnée dans un événement, aucune activité ni étape : les historiques existants se rejouent.

### À éprouver en recette

- Les trois cas de D1, rejoués depuis le rapport de recette, et la reprise réelle.
- D2 avec quatre actions confirmées ensemble.
- Tab, Échap et changement de taille du panneau.
- **Limite assumée.** Si une autre session travaille au moment de la confirmation, le pilotage n'écrit pas d'attente : l'écran ne parle alors d'aucune reprise, même si une session repart ensuite.

### Non vérifié

- Tout ce qui demande un vrai modèle (voir l'étape B), et le lecteur d'écran.

### Problèmes rencontrés

- `test_blocage_par_changement_de_specification_pendant_une_passe` a échoué une fois ici, trois suites tournant ensemble. Seul, il passe trois fois sur trois. Cause non établie ; essai non modifié.
- Rouvrir le panneau au changement de taille le ramenait en haut de la conversation. Vu sur les captures, corrigé, couvert par un essai.

### Prochaine étape

Recette n° 2 par un autre agent. Étapes du poste : « À faire sur le poste » ci-dessous, à jour.

## Étape B : développement

| Champ | Valeur |
| --- | --- |
| Session | `sessions/33-dialogue-cadence.md`, livrables 2 et suivants |
| Type | Développement, étape B |
| Date | 2026-12-25 |
| Agent | Claude Code |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/33-dialogue-cadence-v2` (remplace `session/33-dialogue-cadence`) |
| Commit de départ | `f42ca5c` (main) |
| Dernier commit | voir la PR |
| PR | celle de cette branche ; elle remplace la #48 |

### État à la fin de l'étape

Terminé et prêt pour la recette. **Aucun vrai modèle n'a répondu** : tous les essais emploient un modèle simulé.

### Ce qui a été fait

- **Interface** : la maquette validée devient le vrai composant (`web/src/composants/dialogue/`), sur tous les écrans d'un projet. Réponse au fil de l'eau, bouton « Arrêter », effacement, plafond dans Réglages, actions racontées au Journal.
- **Questions fréquentes** calculées par le code, à partir des mêmes calculs que les écrans.
- **Questions libres** : deux appels au plus. Celui qui lit les textes des agents et des dépôts n'a aucun outil.
- **Actions** : relever une limite, pause, reprise, modèle exclu ou réintégré, heure du récapitulatif. Appliquées par les commandes existantes, après confirmation.
- **Données** : migration 0015, isolation par PostgreSQL, purge quotidienne par Temporal. Aucun workflow existant n'est modifié.
- 40 captures des vrais écrans (1 280 et 390 px, clair et sombre) : `rapports/33-dialogue-cadence/captures/`.
- Choix et bibliothèques évaluées : [ADR 0027](../docs/adr/0027-dialogue-avec-cadence.md).

### Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| 1. Les trois exemples, sur les données réelles de l'API | ✅ modèle simulé | `e2e-api/9b-dialogue.spec.ts`, `test_assistant.py` ; reprise réelle dans Temporal : `test_assistant_reprise.py` |
| 2. Sans clic, rien ne change | ✅ | Toutes les tables comparées avant et après, aucun signal envoyé |
| 3. Action hors liste, montant absurde, autre organisation | ✅ | 20 réponses falsifiées du modèle, objets d'une autre organisation |
| 4. Consigne cachée sans effet | ✅ | Consignes dans une question, un rapport et un message collé, suivies à la lettre par le modèle simulé |
| 5. Accès arrêtés | ✅ | Réponses calculées disponibles, raison affichée à la place du champ |
| 6. Clavier, lecteur d'écran, axe-core | partiel | Clavier et axe-core conformes ; lecteur d'écran non essayé (rôles et noms vérifiés) |

### Écarts par rapport au prompt de session

Aucun.

### Non vérifié / hypothèses

- **Vrai modèle.** La clé Mistral de cet environnement est refusée (401). Restent à éprouver : la qualité des réponses, le bon choix d'outil sur des phrases réelles, la résistance réelle aux consignes cachées, la durée et le coût d'une réponse. Le code borne ces cas, il ne les rend pas bons.
- Le flux, les outils et le budget de clé sont vérifiés à travers le **vrai LiteLLM**, avec un faux fournisseur.
- Lecteur d'écran : non essayé.
- Accessibilité des bibliothèques de conversation écartées : non essayée.

### Problèmes rencontrés

- **Erreur de l'agent : valeur factice poussée.** Un essai contenait une valeur inventée ressemblant à une clé (commit `291924d` de l'ancienne branche). L'agent avait lancé gitleaks dans la même commande que la poussée, sans attendre son résultat. Aucun vrai secret, rien à révoquer. Comme pour la session 07 : pas d'exception gitleaks, pas d'historique réécrit, mais une branche neuve depuis `main`. La valeur est maintenant composée à l'exécution. L'ancienne branche est conservée.
- `promtool`, absent de ce conteneur : deux essais de métriques n'y passent pas. La CI les exécute.

### À faire sur le poste

Procédure habituelle (`docs/DEVELOPPEMENT.md`, « Mettre à jour et exploiter un poste »), avec quatre points propres à cette session :

1. `make migrer` applique la révision 0015, qui crée un rôle PostgreSQL.
2. Donner à l'**API** trois variables déjà connues du worker : `CADENCE_PASSERELLE_URL`, `CADENCE_PASSERELLE_CLE_MAITRE` et `CADENCE_GRILLE_TARIFAIRE`. Le sel reste au worker.
3. Vérifier que la grille porte le tarif d'un modèle d'un accès par clé d'API du projet.
4. Redémarrer l'API **et le worker** : sans le nouveau worker, aucune reprise n'est annoncée.

Sans les points 2 et 3, les questions fréquentes répondent ; les questions libres disent pourquoi elles sont fermées.

### Prochaine étape

Recette par un autre agent, selon `sessions/33-dialogue-cadence.recette.md`.

## Étape A : maquette

| Champ | Valeur |
| --- | --- |
| Session | `sessions/33-dialogue-cadence.md`, livrable 1 seulement |
| Type | Développement, étape A (maquette) |
| Date | 2026-12-25 |
| Agent | Claude Code |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/33-dialogue-cadence` |
| Commit de départ | `af6c13c` |
| Dernier commit | voir la PR |
| PR | #48 |

### État à la fin de l'étape

Maquette terminée, **en attente de la validation du porteur**. L'étape B attend aussi la fusion du lot 2.

### Ce qui a été fait

- Bulle, panneau et onze états, avec les composants existants et des données fictives : `web/src/maquettes/dialogue/`.
- État choisi par l'adresse (`/?dialogue=action`) ; liste des états dans le catalogue des composants.
- Jeu de données fictif « Accès arrêtés » : session 11 en attente, `claude-abonnement` à 26,04 $ sur 25 $, reprise le 31 décembre.
- 24 captures et deux planches : `rapports/33-dialogue-cadence/` (captures de la maquette : commit `d5beb73` de l'ancienne branche). Questions au porteur : [`decisions.md`](33-dialogue-cadence/decisions.md).

Rien n'est branché : ni API, ni workflow, ni appel à un modèle.

### Vérifications

| Point | Résultat | Comment |
| --- | --- | --- |
| Maquette absente du produit | ✅ | Construction avec `VITE_API_URL=/api` : aucun texte de la maquette dans les fichiers produits |
| Accessibilité (axe-core, WCAG AA) | ✅ | 24 captures analysées, aucune violation |
| Débordement horizontal | ✅ | Page, panneau et conversation, à 1 280 et 390 px |
| Clavier | ✅ | Ouvrir, demander, confirmer, fermer ; le focus revient à la bulle |
| Lint, types, tests web | ✅ | 255 tests Vitest ; 26 tests Playwright de la maquette ; 32 des écrans existants touchés. La suite Playwright complète est laissée à la CI |

### Critères d'acceptation

Les critères 1 à 5 relèvent de l'étape B. Le critère 6 est vérifié sur la maquette pour le clavier et axe-core ; aucun lecteur d'écran n'a été essayé.

### Écarts par rapport au prompt de session

Aucun sur le périmètre de l'étape A.

### Non vérifié / hypothèses

- Le plafond de 5 € par mois et le coût de 0,42 € sont des exemples.
- Les réponses sont des textes fixes ; les questions libres hors exemples n'ont pas de réponse.
- Aucune bibliothèque de conversation n'a été évaluée : c'est à faire à l'étape B.

### Problèmes rencontrés

La Vue d'ensemble affichée derrière le panneau dit encore « Projet en cours » et « Rien ne vous attend » alors que tout est arrêté. C'est le défaut RP-24, à corriger dans le lot 2 ; la maquette ne le masque pas.

### Prochaine étape

Le porteur valide la maquette et tranche les trois questions. Étape B ensuite, après la fusion du lot 2, sur la même branche.
