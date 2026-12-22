# Recette de la correction transverse — défauts de la passe 4 du pilote réel

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-pilote-passe-4.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-pilote-passe-4.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | D-P4-2 : une passe correcte dont les « non vérifié » sont formulés autrement dans la PR est acceptée, et **tous** les éléments du compte rendu sont listés dans la PR. Contre-épreuve : échec sur l'ancien code. | oui |
| 2 | RG-10 n'est pas affaiblie : un élément qui ne peut pas être publié dans la PR n'est pas accepté en silence. | oui |
| 3 | Rejeu : historiques produits par le recetteur avec le code de `main` d'avant la PR (session 01 rejetée deux fois puis bloquée sans modèle, réparation abandonnée) rejoués sans écart ; la session reprend ensuite jusqu'à sa fusion après la réponse du porteur. | oui |
| 4 | D-P4-4 : catalogue jamais évalué et deux échecs → pas d'impasse ; « accepter un niveau inférieur » appliqué ; ADR 0018 à jour et conforme à la spécification. | oui |
| 5 | D-P4-3 : motif du rejet visible dans la fiche et le Journal, et transmis à la passe suivante. | oui |
| 6 | D-P4-1 : CI de `main` en cours → pas de réparation ; CI rouge → réparation toujours créée. | oui |
| 7 | Essai de bout en bout avec un agent au comportement réaliste : développement, recette refusée, correction, recette validée, fusion. Le recetteur ajoute au moins une variation de son choix. | oui |
| 8 | Liste des gardes « agent parfait » du rapport : exacte et complète (relecture indépendante du code). | oui |
| 9 | Chaque défaut de la session corrigé avec test ou reporté avec raison, confronté à `rapports/26-pilote-reel.md` (PR #33). | oui |
| 10 | Suite complète, bout en bout et CI verts ; aucun test désactivé, ignoré ni affaibli. | oui |
| 11 | Procédure de reprise de la passe 5 unique, complète et exacte. | oui |
| 12 | Interface : I11 et V4 lisibles, cohérents avec la charte. | non |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal.
