# Session 40 — Suivre Temporal depuis le navigateur

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 36, 38, 39 |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/40-suivi-temporal` |
| Recette | `sessions/40-suivi-temporal.recette.md` |

## Objectif

Le porteur ouvre l'interface officielle de Temporal à une adresse de Cadence, avec sa connexion habituelle, **sans SSH ni tunnel**, et sans pouvoir rien y casser.

## Livrables

1. **Interface officielle** : image `temporalio/ui` épinglée par version et empreinte, dans `infra/docker-compose.prod.yml`. Aucun écran réécrit.
2. **Lecture seule imposée par le serveur** : `TEMPORAL_DISABLE_WRITE_ACTIONS`, et non un simple masquage de boutons. Consulter la documentation officielle, et le correctif `temporalio/ui#4290` sur la route des « queries » : choisir une version qui le contient, ou fermer le passage dans Caddy.
3. **Connexion de Cadence exigée** : Caddy interroge l'API avant chaque requête (`forward_auth`). Session valide, second facteur fait, rôle administrateur. Sinon : page de connexion puis retour à l'adresse demandée, ou refus clair pour un relecteur. Aucune page, aucun fichier ni aucune route d'API de Temporal ne répond sans cela, même si l'API de Cadence est arrêtée.
4. **Une seule adresse, sans DNS ni réglage du porteur** : un chemin de l'adresse actuelle (par exemple `/temporal`). `TEMPORAL_UI_PUBLIC_PATH` a été signalé cassé dans une version (`temporalio/ui#1924`) : l'essayer réellement, liens, rechargement d'une page profonde et ressources compris. Les deux façades (Caddy de la pile, Caddy de l'hôte) sont servies par les mêmes routes.
5. **Accès dans Cadence** : entrée « Suivi technique » réservée aux administrateurs, et, sur un projet et sur une session, un lien direct vers son workflow. Nouvel onglet.
6. L'interface intégrée à `start-dev`, qui permet d'écrire, n'est plus démarrée en production (option officielle à vérifier), ou reste injoignable de tout autre conteneur : le justifier dans l'ADR.
7. `docs/MODE-EMPLOI.md` (§ 16 et 20), `docs/EXPLOITATION.md` et un ADR court.

## Contraintes

- La pile de production ne publie aucun port de plus. Caddy ne rejoint pas le réseau des bases.
- L'interface qui se rafraîchit seule en arrière-plan ne doit pas prolonger la session du porteur sans fin.
- Les en-têtes de sécurité actuels restent ; une exception nécessaire ne vaut que pour ce chemin.
- L'historique de Temporal peut contenir des textes de projet : vérifier qu'il ne contient **aucune valeur de secret** (essai automatique sur les champs sensibles connus). Un écart trouvé n'est décrit ni dans la PR ni dans le rapport (dépôt public) : le transmettre à la session pilote.
- Mémoire : limite fixée et mesurée, dans le plafond actuel de 4 Go.
- Aucune migration de base. Temporal arrêté ou en démarrage : message clair, pas de page blanche.
- Le poste (`make poste`) garde son fonctionnement actuel.
- Aucun test désactivé, ignoré, supprimé ni affaibli.

## Critères d'acceptation

1. Un administrateur connecté voit la liste des workflows, un historique et un workflow en cours, depuis le menu de Cadence.
2. Sans session, sans second facteur, avec une session expirée ou révoquée, ou en relecteur : rien de Temporal ne s'affiche, ni page ni donnée, quel que soit le chemin.
3. Terminer, annuler, réinitialiser, signaler, mettre à jour, démarrer ou supprimer : refusé par le serveur, y compris par un appel direct avec une session valide.
4. Les liens d'un projet et d'une session mènent au bon workflow, même après un renouvellement d'historique (`continue_as_new`).
5. Mise à jour d'un serveur en service essayée avec `cadence mettre-a-jour`, sans geste manuel et sans projet perdu ; retour arrière essayé.
6. Essais automatisés en CI ; captures claire, sombre et 390 px de ce que Cadence ajoute ; rapport `rapports/40-suivi-temporal.md`.

## Hors périmètre

Gestion du serveur depuis le navigateur (session 41) ; remplacement de `start-dev`.
