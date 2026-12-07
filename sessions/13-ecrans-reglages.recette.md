# Recette de la session 13 — Écran Réglages : budgets, accès, modèles et notifications

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/13-ecrans-reglages.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/13-ecrans-reglages.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Saisir une clé fictive puis inspecter réponses API, journaux et base : la valeur n'apparaît qu'en chiffré | oui |
| 2 | Modifier un budget et vérifier l'effet sur l'ordonnancement | oui |
| 3 | Chaque critère d'acceptation de `sessions/13-ecrans-reglages.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Seuils incohérents (alerte > plafond) : refus explicite.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/13-ecrans-reglages.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-13] Écran Réglages : budgets, accès, modèles et notifications (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
