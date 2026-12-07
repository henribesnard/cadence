<!-- Titre : [S-NN] Nom de la session -->

## Session

- Fichier de session : `sessions/NN-nom.md`
- Environnement utilisé : `CLOUD` / `CLOUD-SECRETS` / `POSTE` / `HÔTE`
- Secrets utilisés (noms uniquement) : aucun / `...`
- Dépendances fusionnées : NN, NN

## Résumé

<!-- 3 à 6 lignes : ce que la PR apporte. -->

## Critères d'acceptation

<!-- Recopier les critères du fichier de session et cocher ceux vérifiés par l'agent de dev. -->

- [ ] ...

## Comment vérifier

```bash
# Commandes exactes, depuis un clone propre, pour installer, tester et voir le résultat
```

## Non vérifié / hypothèses

<!-- Tout ce qui n'a pas pu être vérifié à la source, ou les choix faits faute d'information. « Aucun » si vide. -->

## Rapport de fin de session

- [ ] `rapports/NN-nom.md` poussé dans cette PR (modèle `rapports/MODELE.md`)

## Journal ROADMAP (sur `main`, pas dans cette PR)

- [ ] Passe ouverte puis complétée dans le « Journal des passes » de `ROADMAP.md` sur `main` (passe n° X)
- [ ] Ligne de la session à `🟡 En recette` avec le numéro de cette PR
- [ ] Cette PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`

## Suites proposées

<!-- Hors périmètre repéré pendant la session. -->

## Recette

À lancer dans une **nouvelle** session, même environnement :

> Récupère la branche de la PR #X (`git fetch origin && git checkout <branche> && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/NN-nom.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/NN-nom.recette.md`, et fusionne la PR si tu la valides.

L'agent de recette fusionne lui-même après un verdict `VALIDÉE` ou `VALIDÉE AVEC RÉSERVES` (CI verte, sans conflit).
