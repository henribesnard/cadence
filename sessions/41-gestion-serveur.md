# Session 41 — Gérer le serveur depuis le navigateur

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 40 |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/41-gestion-serveur` |
| Recette | `sessions/41-gestion-serveur.recette.md` |

## Objectif

Le porteur surveille et entretient son serveur depuis un écran « Serveur » de Cadence. SSH ne sert plus au quotidien.

## Livrables

1. **Écran « Serveur »**, administrateurs seulement :
   - **voir** : services, version installée et version disponible, dernière sauvegarde et dernier essai de restauration, place disque, mémoire, mesures, dernières alertes ;
   - **agir** : mettre à jour, sauvegarder, essayer une restauration, envoyer un courriel d'essai, revenir à la version d'avant ;
   - **lire** les journaux d'un service, secrets masqués ;
   - **comptes** : lister, ajouter, désactiver, choisir administrateur ou relecteur (routes existantes), sans pouvoir se retirer soi-même.
2. **Exécution séparée** : le processus web ne reçoit ni `sudo`, ni socket Docker, ni clé SSH. Il dépose une demande ; une unité systemd du serveur lit la demande, vérifie qu'elle est dans une **liste fermée, sans argument libre**, l'exécute par la commande `cadence` existante et rend compte. Mécanisme à justifier dans un ADR ; systemd est réutilisé, pas de démon ni de file écrits à la main.
3. **Mise à jour qui survit à tout** (point 1 du lot 7 dans `ROADMAP.md`) : lancée du navigateur **ou en SSH**, elle ne dépend plus de la connexion. L'avancement se voit ; une mise à jour coupée à n'importe quelle étape est signalée par `cadence etat` et par l'écran, et se reprend ou s'annule en une commande ; `cadence revenir` reste possible.
4. **Pendant l'arrêt court**, l'écran ouvert dit ce qui se passe, puis se rétablit seul et donne le résultat, sans rester bloqué.
5. Journal et audit : qui a demandé quoi, quand, avec quel résultat.
6. `docs/MODE-EMPLOI.md` (§ 17), `docs/EXPLOITATION.md` et l'ADR.

## Contraintes

- Action à effet (mise à jour, retour, compte ajouté ou promu) : confirmation qui dit l'effet, et code à 6 chiffres redemandé. « Revenir » annonce ce qui sera oublié.
- Une seule action à la fois, avec le verrou existant ; une seconde demande est refusée avec sa raison.
- Une API compromise ne doit pouvoir demander que ces actions, à un rythme borné, jamais une commande, un chemin, une version ou une adresse de son choix. La version installée vient toujours de `main` du dépôt officiel configuré sur le serveur.
- Journaux : pas de valeur de secret, taille bornée.
- **Hors du navigateur, volontairement** : installation, restauration d'une copie ancienne, serveur perdu, clé des sauvegardes, réglages du serveur contenant des secrets (`regler`). L'écran le dit et donne la commande.
- Serveur déjà en service : tout s'installe par `cadence mettre-a-jour`, sans geste de plus. Serveur partagé : aucune autre application touchée. Sur un poste (`make poste`), l'écran dit qu'il n'y a pas de serveur à gérer.
- `docs/DESIGN.md` ; composants existants ; textes sans jargon. Aucun test affaibli.

## Critères d'acceptation

1. Chaque élément à voir, à faire et à lire fonctionne sur une pile de production réelle, sans SSH.
2. Mise à jour du navigateur : réussie, échouée avec retour automatique, et navigateur fermé en route.
3. Connexion SSH réellement coupée à chaque étape longue de `cadence mettre-a-jour` : la mise à jour se termine, ou l'état est clair et se rattrape en une commande.
4. Toute demande hors liste, malformée, rejouée, trop fréquente ou déposée par un autre conteneur est refusée et consignée.
5. Relecteur, session expirée, code absent ou faux : rien ne s'exécute.
6. Redémarrage du serveur pendant une action : état exact au retour, jamais « en cours » pour toujours.
7. Essais automatisés en CI (`backend/tests/serveur`), captures claire, sombre et 390 px, rapport `rapports/41-gestion-serveur.md`.
