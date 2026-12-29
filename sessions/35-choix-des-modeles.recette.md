# Recette de la session 35 — Choix des modèles : clair et sans doublon

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/35-choix-des-modeles.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/35-choix-des-modeles.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Parcours du porteur rejoué : ajouter un modèle pour l'assistant seulement, le choisir, poser une question ; aucun agent ne peut le prendre. | oui |
| 2 | État du poste reproduit (deux noms du même modèle déjà ajoutés, l'un exclu, prix différents) : rien de perdu, dépenses et exclusions justes. | oui |
| 3 | Deux modèles aux noms proches mais non déclarés équivalents ne sont jamais regroupés. | oui |
| 4 | Niveau et prix affichés comparés à la base et à la grille ; inconnu dit « inconnu ». | oui |
| 5 | États des accès : clé valide, refusée, passerelle arrêtée, abonnement valide, non testé, épuisé. | oui |
| 6 | Tarif en dollars et en euros : équivalent juste, dépense comptée juste. | oui |
| 7 | Écrans à 390 px et 1 280 px, clair et sombre, clavier, axe-core. | oui |
| 8 | Mise à jour depuis `main` avec données ; suites et CI vertes ; aucun test affaibli. | oui |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Le rapport dit comment mettre le poste à jour. Refusée : `🔴 À corriger` et journal.
