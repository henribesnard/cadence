# Recette de la session 23 — Changement de spécification en cours de projet

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/23-changement-specification.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/23-changement-specification.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Scénario : projet à mi-parcours, modification de la spécification, validation du nouveau plan | oui |
| 2 | Chaque critère d'acceptation de `sessions/23-changement-specification.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Spécification modifiée deux fois avant validation : une seule proposition à jour.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/23-changement-specification.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-23] Changement de spécification en cours de projet (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
