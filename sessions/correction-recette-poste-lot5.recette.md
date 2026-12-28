# Recette de la correction transverse — recette sur le poste, lot 5

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-recette-poste-lot5.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-recette-poste-lot5.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Base de Cadence au nom différent de `POSTGRES_DB` : sauvegarder, modifier, restaurer ; projets, sessions, Temporal et passerelle retrouvés. | oui |
| 2 | Cadence en marche sur cette base : sauvegarde et restauration refusées. | oui |
| 3 | Restauration coupée net sur cette base : signalée par `make poste`, puis menée au bout. | oui |
| 4 | `make poste` avec un environnement minimal : vrais projets affichés, connexion comprise. | oui |
| 5 | RL-40 rejoué avec le détail transmis en privé ; conversation, assistant et passes toujours possibles. | oui |
| 6 | RL-28 à RL-35, RL-38, RL-39 et RL-41, un par un. | non |
| 7 | Suite et CI vertes ; aucun test affaibli. | oui |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Le rapport dit comment mettre le poste à jour. Refusée : `🔴 À corriger` et journal.
