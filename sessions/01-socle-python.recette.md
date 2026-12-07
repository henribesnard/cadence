# Recette de la session 01 — Socle du dépôt et intégration continue

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/01-socle-python.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/01-socle-python.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Rejouer les commandes du premier critère depuis un clone propre | oui |
| 2 | CI verte sur le dernier commit, jobs ruff, mypy, pytest et gitleaks présents | oui |
| 3 | Ajouter localement `from cadence.api import x` dans `domaine` : le test d'architecture échoue | oui |
| 4 | Versions de l'ADR conformes aux sources officielles à la date de la recette | non |
| 5 | Chaque critère d'acceptation de `sessions/01-socle-python.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Introduire une erreur de typage : mypy doit échouer.
- Ajouter un fichier contenant un motif de clé factice : gitleaks doit échouer.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/01-socle-python.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-01] Socle du dépôt et intégration continue (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
