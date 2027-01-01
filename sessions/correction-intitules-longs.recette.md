# Recette — intitulés longs du plan

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses `rapports/correction-intitules-longs.recette.md` sur la branche et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Sur `main`, l'import d'un plan dont un jalon dépasse 300 caractères échoue ; sur la PR, il aboutit, texte entier. Même chose pour un titre de session. | oui |
| 2 | Avec Temporal réel : plan approuvé sur `main` et bloqué dans `enregistrer_approbation` ; worker arrêté, migration 0021, worker de la PR relancé : les sessions apparaissent et le pilotage démarre **seuls**, une seule fois. | oui |
| 3 | Migration : montée et descente sur une base remplie ; aucune autre donnée changée. | oui |
| 4 | Aucun autre texte du plan (numéro, code, environnement, branche, fichiers, journal) ne peut encore bloquer l'import après une approbation ; sinon, le signaler avec l'exemple. | non |
| 5 | Intitulé de 1 000 caractères : écrans « Plan » et fiche de session, courriel et notification d'un jalon restent lisibles. | non |
| 6 | Suites et CI vertes ; aucun test affaibli. | oui |
