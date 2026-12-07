# Copie de test du plan de Cadence

Jeu de test de la session 05 (`docs/FORMAT-PLAN.md`) : le plan réel de Cadence, au format du plan.

- `sessions/NN-nom.md` : copies des fichiers de session du dépôt (état du 2026-12-07), avec l'**en-tête YAML ajouté**. Numéro, titre, phase, dépendances, jalons, environnement et secrets viennent de `ROADMAP.md` ; les critères viennent de la section « Critères d'acceptation » de chaque fichier.
- `complexite` et `fichiers_declares` sont des **estimations faites pour le jeu de test** (les fichiers de session de Cadence n'en déclaraient pas) : elles ne sont pas une décision du porteur.
- `sessions/00-planification.md` est créé pour le test (la session 00 n'a pas de fichier dans le dépôt).
- `sessions/NN-nom.recette.md` : fichiers réduits ; seule leur présence est vérifiée.
- `sessions/plan.yaml` : phases, jalons et suites repris de `ROADMAP.md`.
- `ROADMAP.md` : copie de `ROADMAP.md` de `main` (journal compris), pour l'aller-retour.

Ces fichiers ne sont pas le plan de référence de Cadence : celui-ci reste `ROADMAP.md` et `sessions/` à la racine du dépôt.
