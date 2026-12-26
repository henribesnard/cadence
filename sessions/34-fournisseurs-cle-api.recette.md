# Recette de la session 34 — Autres fournisseurs par clé d'API

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/34-fournisseurs-cle-api.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/34-fournisseurs-cle-api.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Pour chaque fournisseur : adresse, modèles, tarifs, conditions et lieu de traitement comparés à la source officielle. | oui |
| 2 | Ajout de bout en bout depuis l'interface, vrai LiteLLM et fournisseur simulé, sans commande ni redémarrage. | oui |
| 3 | Un accès défectueux ou inconnu ne bloque aucun autre accès ; il est signalé, pas supprimé. | oui |
| 4 | Clé remplacée ou retirée pendant une passe ; redémarrage de la passerelle, de l'API et du worker. | oui |
| 5 | Adresse libre : réseau interne, local, métadonnées, redirection et changement de résolution DNS refusés. | oui |
| 6 | Aucune clé dans les journaux, l'API, l'interface, les historiques de Temporal, les fichiers ; isolation entre organisations. | oui |
| 7 | Tarif absent ou dans une autre devise ; coût exact ; limites et plafond de l'assistant respectés. | oui |
| 8 | Mise à jour réelle depuis une installation réglée par fichier ; rejeu des historiques de `main`. | oui |
| 9 | Suite et CI vertes ; aucun test affaibli. | oui |
| 10 | Écrans à 1 280 px et 390 px, thèmes clair et sombre, clavier, axe-core. | oui |
