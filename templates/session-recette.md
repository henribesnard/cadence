# Recette de la session NN — Titre

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/NN-nom.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/NN-nom.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

Commandes pour partir d'un clone propre de la branche de la PR.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | ... | oui |

## Essais négatifs

Ce qu'il faut essayer de casser (isolation, entrées invalides, droits).

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis `git fetch origin && git checkout <branche-de-la-PR> && git pull`.
- **Fin** : pousser `rapports/NN-nom.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
