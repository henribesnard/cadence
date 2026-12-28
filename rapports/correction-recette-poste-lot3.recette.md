# Rapport de recette — Correction « recette sur le poste », lot 3

## Recette n° 1 (provisoire, en cours)

PR #51, commit `310db87`. Défauts déjà prouvés, détaillés dans la version finale :

- **D1** : approbation du plan envoyée worker arrêté, PR du plan non fusionnable au retour : la planification échoue, l'approbation est perdue sans que l'écran le dise.
- **D2** : `make restaurer` échoue dans un environnement neuf (rôle PostgreSQL, puis base `litellm` absents) et laisse PostgreSQL et Temporal désaccordés.
- **D3** : le début d'un secret reste lisible dans le titre d'un défaut tiré d'un critère non atteint.
- **D4** : « Attend un accès aux modèles » réapparaît après le relèvement de la limite.
