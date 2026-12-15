# Spécification d'exemple — Carnet de notes

Spécification fictive, écrite pour les essais du planificateur simulé (session 22). Chaque
exigence suit la convention lue par l'agent simulé : un titre `## En — titre`, une ligne
facultative `Dépend de :` et une ligne `Critère :` par critère d'acceptation.

## E1 — Socle et intégration continue
Critère : `uv run pytest` passe depuis un clone propre
Critère : La CI exécute lint, typage et tests sur chaque PR

## E2 — Saisie des notes
Dépend de : E1
Critère : `POST /notes` renvoie 201 et la note créée
Critère : Une note sans titre est refusée avec le code 422

## E3 — Recherche dans les notes
Dépend de : E2
Critère : `GET /notes?q=mot` renvoie les notes qui contiennent le mot, au plus 50

## E4 — Export des notes
Dépend de : E2
