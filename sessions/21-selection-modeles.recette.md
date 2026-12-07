# Recette de la session 21 — Catalogue des modèles et sélection automatique

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/21-selection-modeles.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/21-selection-modeles.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Rejouer les tests de la règle de choix | oui |
| 2 | Lire trois justifications de choix : compréhensibles par le porteur | oui |
| 3 | Chaque critère d'acceptation de `sessions/21-selection-modeles.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Un seul fournisseur disponible et une recette à lancer : escalade, pas de recette par le même modèle.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/21-selection-modeles.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-21] Catalogue des modèles et sélection automatique (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
