# Recette de la correction transverse — « Faux positif vérifié » qui ne tient pas

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-faux-positif.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-faux-positif.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Session menée à la fusion après un seul « Faux positif vérifié », la ligne signalée restant dans la PR. | oui |
| 2 | Chercher à contourner le contrôle : autre secret sur la même ligne, dans le même fichier, clé privée dont seul le milieu change, option de même texte proposée par un agent, plus de 20 alertes. Aucun secret jamais montré au porteur n'est écarté. | oui |
| 3 | Vulnérabilité critique écartée ; une autre, ou une autre version du paquet, alerte encore. | oui |
| 4 | Aucune valeur de secret dans le journal, les escalades ni les historiques Temporal. | oui |
| 5 | Rejeu d'historiques du code de `main` d'avant la PR, alerte en attente comprise, sans écart. | oui |
| 6 | Suite complète, bout en bout et CI verts ; aucun test désactivé, ignoré ni affaibli. | oui |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal.
