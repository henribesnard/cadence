# Recette de la session 14 — Intégration GitHub : Apps, webhooks, réconciliation et fusion

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/14-integration-github.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/14-integration-github.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Rejouer les tests sur faux serveur | oui |
| 2 | Relire `docs/GITHUB-APPS.md` en se mettant à la place du porteur | oui |
| 3 | Si H01 est levé : rejouer l'essai réel | non |
| 4 | Chaque critère d'acceptation de `sessions/14-integration-github.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Commande `/choix` par un auteur hors liste blanche : ignorée et journalisée.
- Jeton d'installation expiré pendant une opération : renouvellement transparent.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/14-integration-github.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-14] Intégration GitHub : Apps, webhooks, réconciliation et fusion (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
