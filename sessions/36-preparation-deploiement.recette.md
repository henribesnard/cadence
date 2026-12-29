# Recette de la session 36 — Préparer l'installation sur serveur et la migration du poste

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/36-preparation-deploiement.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/36-preparation-deploiement.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Suivre la documentation à la lettre, sans rien deviner : installation depuis zéro, puis migration d'un poste rempli. | oui |
| 2 | Après migration : projets, escalades, dépenses, historique Temporal et clés chiffrées identiques ; le travail en attente reprend une seule fois. | oui |
| 3 | Relancer l'ancien poste après la migration : il ne pilote rien et dit pourquoi. | oui |
| 4 | Ports : seuls ceux du reverse proxy répondent ; interfaces de Temporal, de la passerelle et de la base inaccessibles. | oui |
| 5 | Une passe ne voit ni les secrets, ni le socket Docker principal, ni les réseaux de production. | oui |
| 6 | Script du serveur : relancé deux fois, interrompu au milieu, sans clé SSH présente ; il n'enferme jamais le porteur dehors. | oui |
| 7 | Sauvegarde chiffrée illisible sans la clé, échec signalé, restauration complète sur une pile vide. | oui |
| 8 | Arrêt brutal et mise à jour pendant une passe ; retour en arrière. | oui |
| 9 | Aucun secret dans les journaux, la liste des processus ou les messages d'erreur ; aucun détail d'un serveur réel dans le dépôt. | oui |
| 10 | Mesures de mémoire refaites ; conclusion sur 12 Go partagés (décision du porteur du 2026-12-29) justifiée. | oui |
| 11 | Poste local inchangé ; suites et CI vertes ; aucun test affaibli. | oui |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal.
