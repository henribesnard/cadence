# Rapport de fin de session — [S-33] Dialogue avec Cadence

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
| PR | #PRNUM |

### État à la fin de l'étape

Maquette terminée, **en attente de la validation du porteur**. L'étape B attend aussi la fusion du lot 2.

### Ce qui a été fait

- Bulle, panneau et onze états, avec les composants existants et des données fictives : `web/src/maquettes/dialogue/`.
- État choisi par l'adresse (`/?dialogue=action`) ; liste des états dans le catalogue des composants.
- Jeu de données fictif « Accès arrêtés » : session 11 en attente, `claude-abonnement` à 26,04 $ sur 25 $, reprise le 31 décembre.
- 24 captures et deux planches : `rapports/33-dialogue-cadence/`. Questions au porteur : [`decisions.md`](33-dialogue-cadence/decisions.md).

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
