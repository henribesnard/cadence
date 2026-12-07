# Rapports de fin de session

Chaque agent, de développement, de correction ou de recette, écrit un rapport en fin de session et le **pousse** : c'est le journal de bord du projet.

| Fichier | Écrit par | Poussé sur |
| --- | --- | --- |
| `NN-nom.md` | Agent de développement ; une session de correction ajoute une section « Correction n° X » au même fichier | Branche de la session (dans la PR) |
| `NN-nom.recette.md` | Agent de recette ; une nouvelle recette ajoute une section « Recette n° X » | Branche de la PR (seul fichier que la recette a le droit de modifier) |

Modèle : [`MODELE.md`](MODELE.md). Règles : [`docs/PROCESSUS.md`](../docs/PROCESSUS.md) §3, §4 et §6.

Le récapitulatif de chaque passe, avec le lien vers son rapport, est dans le « Journal des passes » de [`ROADMAP.md`](../ROADMAP.md), tenu sur `main`.

Comme les rapports voyagent dans la PR, ils arrivent sur `main` à la fusion : l'historique complet d'une session (développement, recettes, corrections) se lit ici.
