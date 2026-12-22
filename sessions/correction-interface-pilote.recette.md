# Recette de la correction transverse — défauts d'interface du pilote réel

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-interface-pilote.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-interface-pilote.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Parcours complet dans un navigateur (Playwright), base vide : connexion avec second facteur (QR code affiché), création d'un projet, déclaration de la spécification, lancement de la planification, sans appel d'API à la main. | oui |
| 2 | I10 : adaptateur, modèle et accès d'une passe visibles dans Sessions et Journal ; libellés des adaptateurs réels. | oui |
| 3 | I5 : secret TOTP lisible sans ambiguïté O/0 ; I1 QR code produit par une bibliothèque reconnue. | oui |
| 4 | I3, I4, I6, I2, I8 : comportement conforme au livrable, chacun couvert par un test. | oui |
| 5 | Chaque défaut I1 à I10 corrigé avec test ou reporté avec raison ; liste vérifiée contre `rapports/26-pilote-reel.md` (PR #33). | oui |
| 6 | Accessibilité (axe ou outil déjà en place) sans nouvelle violation ; captures jointes au rapport. | oui |
| 7 | CI verte ; aucun test désactivé, ignoré ni affaibli. | oui |
| 8 | Qualité visuelle : professionnelle, cohérente avec la charte. | non |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal.
