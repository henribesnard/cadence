# Recette de la session 29 — Clôture d'un projet

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/29-cloture-projet.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/29-cloture-projet.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Chaque critère d'acceptation vérifié par toi-même sur la pile réelle (API, Temporal, interface), preuve à l'appui. | oui |
| 2 | Projet terminé par le code de `main` d'avant la PR : il entre en clôture sans être recréé. | oui |
| 3 | Tag : nom invalide, nom déjà pris, CI rouge, activité rejouée, `main` avancée entre la proposition et l'accord. Jamais de tag déplacé ni posé sans accord. | oui |
| 4 | Itération complète avec un défaut et une amélioration ; plan rejeté par le porteur → retour à l'attente, sans blocage. | oui |
| 5 | Silence du porteur : aucune validation implicite ; redémarrage du worker pendant l'attente sans perte. | oui |
| 6 | Guide de test : exact, suivi pas à pas sur un projet d'essai. | oui |
| 7 | Rejeu d'historiques d'avant la PR sans écart ; suite et CI vertes ; aucun test affaibli. | oui |
| 8 | Parcours compréhensible par une personne qui découvre Cadence ; charte et accessibilité. | non |

## Fin

Validée : fusionner la PR (squash, `[S-29] Clôture d'un projet (#X)`) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal.
