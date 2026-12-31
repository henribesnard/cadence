# Recette de la session 38 — Démarrer un projet sans tout ressaisir

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/38-demarrer-un-projet.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/38-demarrer-un-projet.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Créer deux projets et réutiliser une clé d'API puis un abonnement, dans l'ordre naturel d'une personne qui découvre l'écran. | oui |
| 2 | Remplacer, révoquer et retirer un accès partagé, avec une passe en cours dans chaque projet ; accès d'un projet clos ou archivé. | oui |
| 3 | Deux projets sur le même forfait, passes simultanées : seuil d'arrêt et consommation justes, aucune dépense comptée deux fois ou oubliée. | oui |
| 4 | Tenter d'utiliser l'accès d'un autre projet ou d'une autre organisation par l'API, avec chaque rôle. | oui |
| 5 | Chercher la valeur d'une clé dans les réponses, journaux, erreurs, base et historique Temporal : aucune fuite. | oui |
| 6 | Registres de paquets : npm ouvert pour un projet, refusé pour l'autre ; valeur par défaut du serveur respectée. | oui |
| 7 | Spécification depuis `main` : bon commit, dépôt vide, dossier absent, GitHub en panne ; avertissement si la CI manque. | oui |
| 8 | Mise à jour d'une base remplie par `main`, puis retour en arrière : rien de perdu, projet en cours inchangé. | oui |
| 9 | Clavier, 390 px, thèmes clair et sombre ; textes sans jargon. | oui |
| 10 | Suites et CI vertes ; aucun test affaibli. | oui |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal.
