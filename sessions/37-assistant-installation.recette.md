# Recette de la session 37 — Assistant d'installation : GitHub connecté sans configuration à la main

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/37-assistant-installation.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/37-assistant-installation.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Suivre la documentation à la lettre, comme une personne qui découvre Cadence : du serveur neuf au premier plan proposé. | oui |
| 2 | Tenter de s'approprier un serveur neuf sans le code d'installation, avec un code faux, déjà utilisé, ou en parallèle du propriétaire. | oui |
| 3 | Rejouer, modifier et intervertir les retours de GitHub (code, état, App) : tous refusés. | oui |
| 4 | Permissions demandées pour chaque App identiques à `docs/GITHUB-APPS.md` ; l'App « Agents » n'a ni « Workflows » ni « Administration ». | oui |
| 5 | Aucune clé dans l'interface, les journaux, les adresses, l'historique Temporal ou les erreurs. | oui |
| 6 | Interruption à chaque étape, refus chez GitHub, GitHub en panne : reprise claire, sans App en double cachée. | oui |
| 7 | Installation existante réglée par variables : inchangée après mise à jour. | oui |
| 8 | Registres de paquets d'un projet : sans effet sur les autres projets. | oui |
| 9 | Clavier, lecteur d'écran, 390 px, thèmes clair et sombre. | oui |
| 10 | Suites et CI vertes ; aucun test affaibli. | oui |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal.
