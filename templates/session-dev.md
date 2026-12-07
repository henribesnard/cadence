# Session NN — Titre

| Champ | Valeur |
| --- | --- |
| Phase | A — Socle / B — Interface / C — GitHub et bac à sable / D — Agents / E — Planification / F — Mise en service |
| Dépend de | NN, Hxx |
| Environnement | `CLOUD` (voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun / noms de variables |
| Branche | `session/NN-nom` |
| Recette | `sessions/NN-nom.recette.md` |

## Objectif

Une ou deux phrases : ce qui existe après la session et n'existait pas avant.

## Entrées

Fichiers du dépôt, sections de `spec/SPECIFICATION.md`, sources externes à lire.

## Livrables

Liste des fichiers ou fonctionnalités produits.

## Hors périmètre

Ce que la session ne fait pas (et quelle session le fera).

## Critères d'acceptation

Vérifiables par un tiers, chacun avec une commande ou une observation précise.

- [ ] ...

## Points d'attention

Pièges connus, règles transverses particulièrement exposées.

## Démarrage et fin de session

- **Démarrage** : `git checkout main && git pull origin main`, lire le journal de la session dans `ROADMAP.md`, y ouvrir ta passe sur `main`, puis `git checkout -b session/NN-nom`.
- **Fin** : pousser `rapports/NN-nom.md`, puis sur `main` : ligne à `🟡 En recette` + n° de PR, ligne de journal complétée (`docs/PROCESSUS.md` §3 et §5). Ne jamais fusionner.
