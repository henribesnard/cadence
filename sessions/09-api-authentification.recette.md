# Recette de la session 09 — API REST, authentification et flux temps réel

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/09-api-authentification.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/09-api-authentification.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Parcourir l'OpenAPI et appeler chaque route avec et sans authentification | oui |
| 2 | Couper puis rétablir la connexion SSE : reprise sans perte | oui |
| 3 | Tenter de lire une valeur de secret par l'API | oui |
| 4 | Chaque critère d'acceptation de `sessions/09-api-authentification.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Jeton expiré, compte hors liste blanche : refus.
- Action d'arrêt d'urgence par un compte non administrateur : refus.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/09-api-authentification.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-09] API REST, authentification et flux temps réel (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
