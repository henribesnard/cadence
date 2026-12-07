# Recette de la session 10 — Système de design et maquettes interactives

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/10-design-maquettes.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/10-design-maquettes.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Rejouer le premier critère depuis un clone propre | oui |
| 2 | Parcourir chaque écran en clair et sombre, en 1440 et 390 px : cohérence, lisibilité, absence de jargon | oui |
| 3 | Navigation complète au clavier ; focus visible | oui |
| 4 | Comparer aux principes de `docs/DESIGN.md` point par point | oui |
| 5 | Chaque critère d'acceptation de `sessions/10-design-maquettes.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Données extrêmes (titres très longs, 200 sessions, budget dépassé, aucune donnée) : pas de débordement ni d'écran cassé.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/10-design-maquettes.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-10] Système de design et maquettes interactives (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
