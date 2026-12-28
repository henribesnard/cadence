# ADR 0027 — Dialogue avec Cadence

| Champ | Valeur |
| --- | --- |
| Statut | Accepté (session 33) ; points 2, 7 et 9 précisés au lot 3 de la recette sur le poste |
| Date | 2026-12-25 |
| Contexte | `sessions/33-dialogue-cadence.md` ; `spec/SPECIFICATION.md` § 1.4, 3.5, 3.9, 4.4 ; ADR 0014, 0015, 0025, 0026 |

## Contexte

Le porteur veut demander « Pourquoi c'est arrêté ? » ou « Double la limite de Claude » depuis n'importe quel écran. Un modèle de langue comprend mieux une phrase qu'un analyseur, mais il se trompe, coûte, et peut lire un texte piégé écrit par un agent ou un dépôt.

## Décisions : qui fait quoi

1. **Le modèle comprend et rédige, le code vérifie, le porteur confirme.** Les quatre questions fréquentes sont calculées par le code, sans modèle et sans coût. Elles restent disponibles quand tout est arrêté.
2. **Deux appels au plus, jamais de boucle.**
   - *Comprendre* : le modèle reçoit la question du porteur et des faits écrits par Cadence, avec quelques outils. Il ne voit aucun texte d'agent ni de dépôt.
   - Dans les deux appels, les échanges précédents sont un **contexte** délimité, jamais des tours de conversation : un modèle bon marché répondait sinon à une question précédente (RP-33, reproduit avec un modèle local). La question du moment est seule, et en dernier.
   - *Répondre* : il reçoit les données du projet, délimitées, et **aucun outil**. Une consigne cachée dans un commentaire ou un rapport n'a donc rien à déclencher.
3. **Un message long ou de plusieurs lignes ne prépare aucune action.** C'est la forme d'un texte collé : l'outil d'action est retiré.
4. **Liste fermée d'actions** : relever une limite, pause, reprise, exclure ou réintégrer un modèle, heure du récapitulatif. Le modèle rend un type et des valeurs ; le code les valide, calcule « avant », « après » et l'effet, et enregistre une proposition. Approuver, accepter, fusionner, lever un jalon ou toucher à une clé : renvoi à l'écran.
5. **Confirmer passe par les fonctions existantes** (ADR 0026) : une limite se relève comme dans Réglages ou depuis l'escalade ouverte. La proposition est revérifiée au clic, refusée si le réglage a changé entre-temps, et ne sert qu'une fois. Les confirmations d'une organisation passent l'une après l'autre (verrou PostgreSQL) et l'ancienne valeur est relue sous le verrou de sa ligne : de deux cartes « Avant 25 $ », une seule passe. Le Journal porte `prepare_par: "assistant"`.
6. **« La session a repris » est une constatation.** Le pilotage écrit au Journal, avec chaque attente, quelles limites retiennent chaque session. À la confirmation, l'API y lit les sessions arrêtées par **cette** limite et ne suit qu'elles.
   - « A repris » : première passe de la session démarrée ensuite, sur un accès que cette limite bloquait.
   - Repartie par un autre accès : l'écran le dit, sans parler de reprise.
   - Aucune session arrêtée par elle, projet en pause, ou autre limite encore atteinte : aucune reprise n'est évoquée. En cas de doute aussi : attente écrite avant cette version, ou une autre session au travail (le pilotage n'écrit alors pas d'attente).

## Décisions : coût et accès

7. **Clé d'API seulement**, par la passerelle LiteLLM : le modèle le moins cher de la grille parmi les accès non arrêtés du projet. Un abonnement ne sert jamais ici. **Un modèle exclu n'est pas utilisé par défaut** : il ne sert à l'assistant que si le porteur le choisit pour lui dans Réglages (`reglage_assistant.modele`). La carte d'exclusion dit l'effet sur l'assistant, et l'assistant dit ce qui manque quand aucun modèle ne reste. Sont aussi écartés les modèles retirés et ceux que la passerelle ne sert pas encore (S-32). Choix de pilotage fait à la recette du lot 3 ; avant, l'exclusion ne valait que pour les agents.
8. **Plafond mensuel de l'assistant** : 2 € au départ, commun aux projets de l'organisation, 0 pour désactiver. Le coût maximal d'une question est retenu, sous verrou, avant tout appel : il est écrit comme dépense, puis ramené au coût réel. Si l'API est tuée en pleine réponse, la dépense reste comptée au maximum. Elle compte aussi dans la limite de la clé et le budget du projet.
9. **Une clé virtuelle par réponse**, au hasard, dont le budget est ce coût maximal, supprimée ensuite. Une erreur du code ne peut pas dépenser plus.
   - **Cinq réponses en même temps** par processus ; la suivante est refusée tout de suite, avec une phrase claire (RL-26). Aucune connexion à la base n'est tenue pendant qu'un modèle répond.

## Décisions : données

10. **Isolation par PostgreSQL.** Les trois tables de l'assistant ont une politique de sécurité par ligne. Un super-utilisateur y échappe : la transaction prend alors le rôle sans privilège `cadence_assistant`, créé par la migration 0015. Rôle absent : la lecture échoue, elle ne se fait jamais sans isolation.
11. **30 jours, effaçable.** `PurgeDialogueWorkflow`, planifié chaque jour par Temporal, supprime le reste. Aucun workflow existant n'est modifié : les historiques en cours se rejouent tels quels.
12. **Aucun secret dans le contexte.** Les valeurs connues sont masquées à l'aller et au retour. Une question qui ressemble à une clé est écartée avant tout appel.

## Décision : accessibilité

13. **Panneau à côté de l'écran sur ordinateur, par-dessus sur téléphone.** Sur ordinateur, il n'est pas modal : souris, clavier et lecteur d'écran atteignent la page, et Tab sort du panneau. Échap le ferme. Sur téléphone, il couvre tout : il est modal, Tab y reste et la page est masquée aux lecteurs d'écran. Radix garde Tab dans le panneau même non modal ; la touche est donc arrêtée avant lui, faute d'option pour cela.

## Bibliothèques

- **`httpx-sse` 0.4.3** (MIT) lit le flux du modèle, plutôt qu'un analyseur maison.
- **Interface : composants existants** (shadcn/ui). Évalué le 2026-12-25 dans le registre npm :

| Bibliothèque | Version, date | Licence | Pourquoi non |
| --- | --- | --- | --- |
| `@assistant-ui/react` | 0.16.0, 24/12/2026 | MIT | Entretenue, avant 1.0. Gère un fil et ses outils côté client : ici, le fil et les actions vivent sur le serveur |
| `@copilotkit/react-ui` | 1.93.1, 20/12/2026 | MIT | Cadre d'agents, exclu par la fiche |
| `@llamaindex/chat-ui` | 0.6.1, 28/08/2025 | MIT | 34 dépendances, sans nouvelle version depuis plus d'un an |
| `@chatscope/chat-ui-kit-react` | 2.1.1, 15/05/2025 | MIT | Styles propres, sans nouvelle version depuis plus d'un an |
| `ai-elements` | 1.9.1, 14/10/2026 | Apache-2.0 | Copie des composants shadcn proches des nôtres |

  Le panneau n'a besoin que d'une liste, d'un champ et d'une carte de confirmation. Ce dernier élément, le plus sensible, n'existe dans aucune. L'accessibilité de ces bibliothèques n'a pas été essayée.

## Écarté

- **Un seul appel avec données et outils** : une consigne cachée pourrait préparer une action.
- **Filtrer les consignes par mots-clés** : contournable. L'absence d'outil ne l'est pas.
- **Réutiliser la clé d'une passe** : les coûts seraient mêlés.

## Conséquences

- L'API, et non plus seulement le worker, a besoin de la passerelle : `CADENCE_PASSERELLE_URL`, `_CLE_MAITRE` et `CADENCE_GRILLE_TARIFAIRE`. Le sel des clés reste au worker, qui refuse de démarrer sans lui si la passerelle est configurée. Sans ces variables, seules les questions fréquentes répondent, et l'écran le dit.
- Un compte PostgreSQL qui échappe à l'isolation (super-utilisateur ou `BYPASSRLS`) doit pouvoir créer ou prendre le rôle `cadence_assistant`. Sinon, la migration s'arrête, dit quelles commandes lancer et ne change rien.
- Un modèle peut mal expliquer, ou prétendre avoir agi. Sous chaque texte de modèle, l'écran écrit : « Cette réponse n'a rien changé dans le projet, quoi qu'elle en dise. »
