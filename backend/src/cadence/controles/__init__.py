"""Contrôles après passe : faits par l'Orchestrateur, jamais par l'agent (`spec` § 3.5, 3.7).

Après chaque passe de développement, de correction ou de mise à jour, Cadence relit la PR
sur le dépôt et vérifie lui-même qu'elle respecte le périmètre et les règles :

- `modele` : données lues sur le dépôt et résultats structurés (un par contrôle) ;
- `regles` : les contrôles eux-mêmes, en fonctions pures et déterministes (`spec` § 1.4,
  principe 3) ;
- `junit`, `diff` : lecture de l'artefact JUnit de la CI et des lignes ajoutées d'un diff ;
- `outils` : appel des outils officiels `gitleaks` (secrets) et `osv-scanner`
  (dépendances) dans des processus séparés ;
- `presentation` : enregistrement (JSON) et affichage (Markdown) des résultats.

L'activité Temporal qui enchaîne lecture, outils et règles est dans
`cadence.pilotage.activites_controles`. Choix et limites : ADR 0013.
"""
