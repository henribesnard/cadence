# Recette de la session 20 — Adaptateurs CLI d'abonnement : Vibe et Claude Code

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/20-adaptateurs-abonnement.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/20-adaptateurs-abonnement.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Rejouer les tests sur CLI simulées | oui |
| 2 | Vérifier que le jeton n'apparaît ni dans le conteneur, ni dans les journaux, ni dans la base en clair | oui |
| 3 | Si H03 : rejouer l'essai réel Vibe | non |
| 4 | Chaque critère d'acceptation de `sessions/20-adaptateurs-abonnement.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Quota épuisé en cours de passe : arrêt propre, escalade ou bascule selon la sélection.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/20-adaptateurs-abonnement.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-20] Adaptateurs CLI d'abonnement : Vibe et Claude Code (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
