# Session 37 — Assistant d'installation : GitHub connecté sans configuration à la main

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 27, 36 |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun (GitHub simulé) ; essai réel avec le porteur |
| Branche | `session/37-assistant-installation` |
| Recette | `sessions/37-assistant-installation.recette.md` |

> Inscrite le 2026-12-31 à la demande du porteur. **À lancer seulement sur son accord**, après le premier vrai projet mené sur le serveur : ses constats complètent ce fichier.

## Objectif

Une personne qui ne connaît pas Cadence l'installe sur son serveur et mène un premier projet sans créer d'App GitHub, copier de clé ni modifier un fichier de réglages : elle clique, confirme chez GitHub, donne un dépôt et une spécification.

## Principe retenu

Cadence garde deux identités GitHub séparées (« Orchestrateur » et « Agents ») : un agent ne doit pas pouvoir fusionner son propre travail. L'assistant les crée à la place de la personne, par le parcours officiel « GitHub App manifest » : la personne ouvre un lien, confirme le nom, et Cadence échange le code reçu, valable une heure, contre l'identifiant, la clé privée et les secrets de l'App. Elle reste propriétaire de ses Apps. Un jeton personnel est écarté : trop de droits, et aucune séparation.

## Livrables

1. **Écran « Connecter GitHub »**, au premier démarrage puis dans Réglages : création des deux Apps avec exactement les permissions de `docs/GITHUB-APPS.md`, installation sur les dépôts choisis, identifiants d'installation et comptes bot relevés sans saisie, état de chaque étape, reprise après une interruption.
2. **Connexion à Cadence** par l'App « Orchestrateur », si la documentation de GitHub le permet, à la place d'une application OAuth séparée. Un serveur déjà réglé garde la sienne.
3. **Premier accès sûr** : avant toute connexion, l'écran n'est ouvert qu'à la personne qui a installé Cadence (code à usage unique affiché par la commande d'installation). Un visiteur ne peut jamais s'approprier un serveur neuf.
4. **Clés reçues** chiffrées dans le coffre, jamais affichées ni journalisées, prises en compte sans modifier de fichier. Les réglages actuels par variables restent valables et prioritaires.
5. **Création d'un projet** : dépôt choisi dans la liste de ceux que les deux Apps voient ; s'il en manque une, lien direct vers la page GitHub à ouvrir. Spécification déclarée depuis `main` sans copier d'empreinte de commit.
6. **Projet prêt à travailler** : registres de paquets réglés par projet, et non plus pour tout le serveur, avec l'explication du risque du registre npm ; modèle de CI proposé, à poser par le porteur ; outils de l'image de chaque agent vérifiés d'après les technologies du projet.
7. **Accès partagés entre projets** : un accès déjà déclaré se réutilise dans un nouveau projet, au choix, sans ressaisir la clé. Aujourd'hui, chaque projet demande de tout redéclarer (constat du porteur, 2026-12-31). Limites et consommation restent lisibles par projet et pour l'ensemble ; révoquer une clé dit quels projets s'arrêtent.
8. **Documentation d'installation** pour une personne extérieure, essayée depuis un serveur vierge, avec les limites connues.
9. Rapport `rapports/37-assistant-installation.md`.

## Décision du porteur requise avant le lancement

- **Licence** : le dépôt est public sans licence, donc personne n'a formellement le droit de réutiliser Cadence. L'agent présente les choix et leurs conséquences ; il n'en choisit aucune.

## Contraintes

- Parcours, champs et permissions vérifiés dans la documentation officielle de GitHub ; ce qui ne peut pas l'être est marqué `non vérifié`.
- L'App « Agents » ne reçoit ni « Workflows » ni « Administration ».
- Une installation existante continue de fonctionner sans rien changer.
- Maquettes de l'assistant validées par le porteur avant le code.
- Aucun test désactivé, ignoré, supprimé ni affaibli.

## Critères d'acceptation

1. Sur un serveur neuf et avec un GitHub simulé, un premier projet est planifié sans modifier un fichier ni copier une clé.
2. Un code déjà utilisé, expiré ou venu d'un autre navigateur est refusé, et l'assistant propose de recommencer.
3. Interrompu à chaque étape puis repris, l'assistant ne crée pas d'App en double sans le dire.
4. Sans le code d'installation, aucune étape n'est accessible.
5. Aucune clé n'apparaît dans l'interface, les journaux, les adresses ou les messages d'erreur.
6. Une installation réglée par variables démarre et travaille comme avant.
7. Un second projet réutilise les accès du premier sans ressaisir de clé ; un projet qui ne les a pas choisis ne peut pas s'en servir.
8. Essai réel mené avec le porteur sur un compte GitHub, consigné sans détail sensible.

## Hors périmètre

Service hébergé pour plusieurs clients, autres forges que GitHub, facturation, création du dépôt par Cadence.
