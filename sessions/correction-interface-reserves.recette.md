# Recette de la correction transverse — réserves de l'interface du pilote réel

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-interface-reserves.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-interface-reserves.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | R1 : sur la pile réelle (API, Temporal, worker), base vide, après « Lancer la planification » depuis l'interface, l'écran du plan passe seul de « Aucun plan » à « En préparation », affiche la critique, puis le plan proposé, sans rechargement. | oui |
| 2 | R1 : le test Playwright sur l'API réelle échoue sur le code d'avant la correction (`6daf167`) et passe sur la branche. | oui |
| 3 | R3 : aucune étape de la planification ne reste « Événement « … » » dans le Journal. | oui |
| 4 | R2, R4, R5, R8 : comportement conforme au livrable, chacun couvert par un test ; R8 reproduit avec un vrai `modele.aucun_candidat`. | oui |
| 5 | R6 et R7 : corrigés sans migration ni changement de workflow, ou reportés avec raison et proposition ; tout changement d'API signalé dans la PR. | oui |
| 6 | Accessibilité (axe-core) sans nouvelle violation ; captures jointes. | oui |
| 7 | CI verte ; aucun test désactivé, ignoré ni affaibli ; gitleaks sans fuite. | oui |
| 8 | Qualité visuelle : professionnelle, cohérente avec la charte. | non |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal.
