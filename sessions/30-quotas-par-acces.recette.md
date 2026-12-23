# Recette — Session 30 — Quotas et consommation par accès et par modèle

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/30-quotas-par-acces.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/30-quotas-par-acces.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Chaque critère d'acceptation vérifié par toi-même sur la pile réelle, preuve à l'appui. | oui |
| 2 | Les cinq exigences du porteur, une par une : satisfaite, ou limite due au fournisseur, prouvée par sa documentation et dite à l'écran. | oui |
| 3 | Arrêt et reprise : passe en cours au moment du seuil, redémarrage du worker pendant l'attente, fuseau et changement d'heure, deux fenêtres atteintes ensemble, reprise annoncée dans le passé. | oui |
| 4 | Migration depuis `0012` avec les quotas du poste ; retour arrière possible. | oui |
| 5 | Aucun chiffre trompeur : estimé, mesuré et non mesuré sont distingués partout. | oui |
| 6 | Test d'un abonnement : aucun secret en base, journal, historique Temporal, erreur ou écran. | oui |
| 7 | Rejeu d'historiques de `main` ; suite et CI vertes ; aucun test affaibli. | oui |
| 8 | Une personne qui découvre Cadence règle un quota sans aide ; charte et accessibilité. | non |

## Fin

Validée : fusionner la PR (squash, `[S-30] Quotas par accès (#X)`) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal.
