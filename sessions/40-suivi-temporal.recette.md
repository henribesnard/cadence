# Recette de la session 40 — Suivre Temporal depuis le navigateur

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/40-suivi-temporal.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/40-suivi-temporal.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4). Une faille trouvée n'est décrite que de façon neutre dans le dépôt ; son détail est transmis à la session pilote.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Pile de production réelle (Docker), Temporal réel : liste, historique, workflow en cours, page profonde rechargée, sur les deux façades. | oui |
| 2 | Accès refusé à chaque chemin (page, ressource, API de Temporal) : sans session, avant le second facteur, session expirée, révoquée, relecteur, API de Cadence arrêtée. Essayer aussi chemins encodés, `..`, doubles barres, casse, méthodes HTTP inhabituelles, en-têtes de réécriture d'adresse. | oui |
| 3 | Écriture refusée par appel direct avec une session d'administrateur : arrêt, annulation, réinitialisation, signal, mise à jour, démarrage, suppression, actions groupées, planifications, contournement par la route des « queries ». Le workflow visé est inchangé. | oui |
| 4 | Aucun port ajouté ; aucun conteneur exposé n'atteint l'interface qui permet d'écrire ; Caddy n'atteint pas les bases. | oui |
| 5 | Laisser la page ouverte : la session de Cadence expire bien. | oui |
| 6 | Aucune valeur de secret dans l'historique affiché d'une planification et d'une session complètes. | oui |
| 7 | Mise à jour d'un serveur en service avec un projet en cours, puis retour arrière ; mémoire relevée. | oui |
| 8 | Liens depuis un projet et une session ; clavier, 390 px, clair et sombre. | oui |
| 9 | Suites et CI vertes ; aucun test affaibli ; documentation exacte. | oui |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Si la fusion t'est refusée par les permissions de ta session, ne contourne rien : dis-le à la session pilote. Refusée : `🔴 À corriger` et journal.
