# Recette de la session 08 — Budgets, coûts et seuils d'alerte

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/08-budgets-couts.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/08-budgets-couts.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Scénario : budget mensuel atteint en cours de projet ; vérifier blocage et escalade | oui |
| 2 | Changer le seuil d'alerte et vérifier la nouvelle escalade | oui |
| 3 | Chaque critère d'acceptation de `sessions/08-budgets-couts.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Plafond à 0 : aucune passe ne démarre, message clair.
- Grille tarifaire absente pour un modèle : estimation par défaut signalée, pas de plantage.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/08-budgets-couts.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-08] Budgets, coûts et seuils d'alerte (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
