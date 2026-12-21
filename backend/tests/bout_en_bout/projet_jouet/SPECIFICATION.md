# Spécification — Carnet de notes (projet jouet des essais de bout en bout)

Application fictive en ligne de commande qui tient un carnet de notes personnelles. Ce
document sert uniquement aux scénarios de bout en bout de Cadence (session 24) : il suit la
convention que lit le planificateur simulé (`cadence.adaptateurs.simule_planification`) et
donne, de façon déterministe, un plan de cinq sessions (`plan_attendu.yaml`).

## E1 — Socle du carnet
Critère : la commande `carnet --version` affiche la version du carnet

## E2 — Saisie des notes
Dépend de : E1
Critère : une note saisie avec `carnet ajouter` est relue à l'identique

## E3 — Recherche des notes
Dépend de : E1
Critère : `carnet chercher` rend les notes qui contiennent le mot cherché

## E4 — Export des notes
Dépend de : E2, E3
Critère : `carnet exporter` écrit un fichier Markdown avec toutes les notes

## E5 — Guide utilisateur
Dépend de : E1
Critère : le guide décrit chaque commande avec un exemple
