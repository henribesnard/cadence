# Développer Cadence en local

## Prérequis

- `git`
- [`uv`](https://docs.astral.sh/uv/) **0.13.13 ou plus récent dans la série 0.13** (version exigée par `backend/pyproject.toml`, `tool.uv.required-version`). `uv` installe lui-même Python 3.12 s'il est absent.
- Docker (moteur et Compose v2) et `make`, pour l'infrastructure locale et les tests d'intégration. Dans l'environnement cloud, le démon Docker est à lancer à la main (`dockerd` en arrière-plan) s'il ne répond pas à `docker info`.
- [`gitleaks`](https://github.com/gitleaks/gitleaks) **8.30.1** et [`osv-scanner`](https://github.com/google/osv-scanner) **2.7.1** sur le `PATH` (ou désignés par `CADENCE_CONTROLES_GITLEAKS` et `CADENCE_CONTROLES_OSV_SCANNER`), pour les tests d'intégration et le worker : les contrôles après passe les appellent (session 16, ADR 0013). Binaires officiels des pages de publication, sommes SHA-256 dans `.github/workflows/ci.yml`. osv-scanner interroge `api.osv.dev`.
- `promtool` (Prometheus **3.13.7** LTS) sur le `PATH`, pour les tests des alertes (session 25, ADR 0020) : binaire de l'archive officielle, somme SHA-256 dans `.github/workflows/ci.yml`. Vérification seule : `promtool test rules infra/prometheus/alertes.test.yml`.

## Démarrer (4 commandes)

```bash
git clone https://github.com/henribesnard/cadence.git
cd cadence/backend
uv sync --frozen                                   # installe Python 3.12 et les outils figés dans uv.lock
uv run ruff check && uv run mypy && uv run pytest tests/unitaires --no-cov  # sans infrastructure
```

## Infrastructure locale et tests d'intégration

```bash
cd backend
make infra-up                    # PostgreSQL 16, Temporal (serveur de dev + interface), Mailpit
make migrer                      # migrations Alembic
make demo                        # jeu de démonstration fictif (`uv run cadence-demo`, idempotent)
uv run pytest                    # suite complète (unitaires + intégration), couverture ≥ 90 %
uv run pytest tests/integration  # tests d'intégration seuls
make worker                      # worker Temporal du pilotage (Ctrl+C pour l'arrêter)
make infra-down                  # arrêt (volumes conservés)
uv run cadence-plan valider <racine-du-depot>  # valide un plan (docs/FORMAT-PLAN.md) ; `roadmap` régénère ROADMAP.md
```

Tout est décrit dans `infra/docker-compose.dev.yml` (projet `cadence`, ports liés à `127.0.0.1`) :

| Service | Adresse locale |
| --- | --- |
| PostgreSQL 16 | `127.0.0.1:5432` (base, utilisateur et mot de passe de dev : `cadence`) |
| Temporal (gRPC) | `127.0.0.1:7233` |
| Interface Temporal | <http://127.0.0.1:8233> |
| Mailpit (SMTP / interface) | `127.0.0.1:1025` / <http://127.0.0.1:8025> |

La configuration du service (`CADENCE_*`) est décrite dans `.env.example`. Le Makefile fournit les valeurs de développement ; un fichier `.env` à la racine les remplace. Une variable obligatoire absente arrête le worker et les migrations avec un message qui la nomme.

## Pilotage : workflows et agent simulé

Les workflows `ProjetWorkflow`, `SessionWorkflow` et `PasseWorkflow` (`backend/src/cadence/pilotage/`) pilotent un projet avec l'adaptateur `simule` et un faux dépôt en mémoire ; choix et limites dans [`adr/0007-workflows-de-pilotage.md`](adr/0007-workflows-de-pilotage.md).

```bash
cd backend
uv run pytest tests/integration/pilotage   # projet jouet, scénarios, redémarrage du worker, rejeu
uv run pytest tests/unitaires/pilotage --no-cov   # règles pures, faux dépôt, agent simulé
```

- Les scénarios tournent en **temps simulé** dans l'environnement de test du SDK (`WorkflowEnvironment.start_time_skipping()`) : le délai maximal de 3 h d'une passe prend quelques secondes. Le binaire du serveur de test est téléchargé au premier lancement depuis `temporal.download`.
- Les tests de redémarrage du worker utilisent le serveur Temporal du compose (`make infra-up`).
- Chaque test du pilotage crée sa propre base, migrée puis supprimée.
- `make worker` lance aussi les workflows de pilotage, avec l'agent simulé et un faux dépôt **en mémoire du processus** : ils sont perdus à l'arrêt du worker. Si l'App « Orchestrateur » est configurée (`CADENCE_GITHUB_ORCH_*`, voir [`GITHUB-APPS.md`](GITHUB-APPS.md)), les activités de dépôt, les webhooks et la réconciliation passent par GitHub (session 14, ADR 0012).

### Reprendre un projet en attente

Lire l'état d'abord, agir ensuite. Le nombre de workflows, d'escalades ou de passes en cours ne se déduit pas d'un rapport : le projet a pu avancer depuis. Depuis `backend/`, avant de lancer le nouveau worker :

```bash
T="docker compose -f ../infra/docker-compose.dev.yml exec -T"
# Workflows en cours, et activités en attente d'un worker
$T temporal temporal workflow list --query 'ExecutionStatus="Running"'
$T temporal temporal task-queue describe --task-queue "${CADENCE_TEMPORAL_TASK_QUEUE:-cadence-pilotage}"
# État des sessions, passes en cours, escalades ouvertes
$T postgres psql -U cadence -d cadence \
  -c "SELECT s.numero, s.etat, p.type AS passe, p.numero AS n, p.modele FROM session s LEFT JOIN passe p ON p.session_id = s.id AND p.etat = 'EN_COURS' ORDER BY s.numero" \
  -c "SELECT s.numero, e.categorie, e.question FROM escalade e LEFT JOIN session s ON s.id = e.session_id WHERE e.etat = 'OUVERTE' ORDER BY e.cree_le"
```

| Ce qui est lu | Ce qu'il faut faire |
| --- | --- |
| Une passe `EN_COURS` et son `PasseWorkflow` | La laisser finir, ou relancer le worker : Temporal la reprend. Ne pas la terminer à la main |
| Une escalade `OUVERTE` | Y répondre dans l'interface. La réponse vaut pour cette question, pas pour celle qu'un rapport annonçait. Son écran dit si vous avez été prévenu, et par quel canal |
| Une session `BLOQUEE` sans escalade | Laissée bloquée par le porteur : « Reprendre la session » sur sa fiche |
| Aucun workflow, toutes les sessions `FUSIONNEE` ou `ABANDONNEE` | Projet terminé : écran « Livraison », « Préparer la livraison » (session 29) |
| Un `ClotureWorkflow` | Livraison en cours : elle attend le porteur sans limite de durée |
| Aucun workflow pour un projet en cours | S'arrêter et le signaler. Ne rien recréer |

Puis `make migrer`, reconstruire les images de passe si leur Dockerfile a changé, relancer l'API et le worker, et relire l'état avec les mêmes commandes.

### Mettre à jour et exploiter un poste

**Une seule procédure**, depuis n'importe quelle version à partir du lot 1 de la recette sur le poste (#45). Le projet peut rester en attente, y compris à « Livré, à vous d'essayer » avec des retours non envoyés : Temporal garde son état. Commandes depuis `backend/`, sauf mention contraire.

**Fichier d'environnement hors du dépôt.** Si vos variables ne sont pas dans `.env` à la racine du dépôt, les charger une fois dans chaque terminal, avant toute commande `make` : `set -a; . CHEMIN; set +a`. Sans cela, `make` viserait la base de développement par défaut. Une ligne non vide de `.env` l'emporte sur ce fichier : n'en garder qu'un. Ne jamais afficher son contenu.

1. **Avant.** Répondre aux alertes Sécurité ouvertes et noter l'état lu avec les commandes ci-dessus. Vérifier que l'App Orchestrateur a la permission « Administration : Read and write » sur le dépôt (`docs/GITHUB-APPS.md` § 4).
2. **Arrêter.** Mettre le projet en pause (interrupteur « Lancements actifs »), attendre la fin de la passe en cours, puis arrêter l'interface, l'API et le worker (Ctrl+C). **Laisser PostgreSQL et Temporal démarrés.** Jamais deux workers de versions différentes à la fois. **Vérifier qu'aucun ancien terminal ne garde un worker** : `pgrep -af cadence.pilotage.worker` ne doit rien afficher. Une version antérieure à ce lot ne se protège pas elle-même.
3. **Récupérer la version, puis sauvegarder.** `git checkout main && git pull origin main`, `uv sync --frozen` et, dans `web/`, `pnpm install --frozen-lockfile`. **Toujours avant la copie** : jusqu'au lot 4, `make sauvegarder` copiait la base par défaut du conteneur, pas forcément celle de Cadence. Puis `make sauvegarder`, API et worker arrêtés. Il copie PostgreSQL et Temporal ensemble et refuse de partir tant que Cadence tourne. **Une API lancée sur un autre port (`uv run cadence-api --port …`) est à arrêter soi-même avant toute copie, restauration ou transfert** : seul le port 8000 est surveillé. **Lire la ligne « Base de Cadence »** : elle nomme la base de `CADENCE_DATABASE_URL` et compte ses projets. Si le nom ou le nombre surprend, ne pas continuer : le fichier d'environnement n'est pas chargé. Le dossier créé (`~/cadence-sauvegardes/<date>`, lisible par vous seul) contient `postgres.dump`, `temporal.tar` et, si la passerelle a servi, `litellm.dump` (dépenses, et clés ajoutées depuis l'interface, chiffrées). **Cette copie est sensible** : elle contient toutes les données des projets ; seules les clés des fournisseurs y sont chiffrées. La garder en lieu sûr, jamais dans le dépôt. **Copier aussi le fichier d'environnement à part** : il n'y est pas, et sans sa valeur `CADENCE_COFFRE_CLE` ces clés restent illisibles.
4. **Mettre la base à jour** : **`make migrer`** (révisions 0016 à 0021 : des tables et des colonnes ajoutées ; la 0020 range les réglages de chaque clé à part, sans en perdre (ADR 0033) ; la 0021 lève la limite de longueur des intitulés du plan ; depuis une version antérieure à la session 33, la révision 0015 crée aussi un rôle PostgreSQL, ce que peut faire le compte du compose). Aucune variable nouvelle, mais le **worker** lit désormais `CADENCE_COFFRE_CLE`, la même valeur que l'API (« Veille des modèles » ci-dessous), et l'API lit désormais elle aussi celles de la passerelle (« Dialogue avec Cadence » ci-dessous). Reconstruire `cadence-passe-claude-code` et `cadence-passe-vibe` (`infra/README.md`), et `cadence-passe-openhands`, seulement si leur Dockerfile a changé depuis votre version : c'est le cas si elle est antérieure à la session 39 (uv, Node.js et npm dans chaque image).
5. **Vérifier la clé du coffre avant de relancer.** Le worker doit recevoir `CADENCE_COFFRE_CLE` avec **la même valeur que l'API** ; le même fichier d'environnement pour les deux suffit, sans jamais afficher la valeur. Sinon, « Agents et modèles » affiche « Clé illisible par Cadence » et nomme la variable. Rien d'autre ne s'arrête, et ressaisir la clé du fournisseur n'y changerait rien : corriger la variable, puis relancer le worker.
6. **Relancer** avec le même fichier d'environnement : `make poste` (ci-dessous) met à jour la passerelle si elle sert, puis lance l'API, le worker et l'interface ensemble. Les accès réglés par fichier marchent comme avant, sans rien ressaisir. L'API a besoin de `CADENCE_SMTP_HOST` et `CADENCE_EMAIL_TO` pour dire vrai sur les notifications. Si `CADENCE_DASHBOARD_URL` est définie, son nom d'hôte doit être celui de l'adresse de retour déclarée chez GitHub (`localhost` par défaut, `127.0.0.1` dans les versions antérieures) ; absente, rien à faire.
7. **Contrôler.** Relire l'état, vérifier Réglages → « Protection de main », puis reprendre le projet. Ne rien terminer ni relancer à la main dans Temporal.

Ce qui change au premier démarrage :

- Cadence protège `main` : **plus de poussée directe**, passer par une PR. Un projet dont le pilotage est terminé n'est pas rattrapé seul : cliquer sur « Vérifier de nouveau ».
- Une question de plan ouverte avant la mise à jour garde ses deux options. Répondre « Je modifie la PR moi-même » la rouvre avec l'option de renvoi.
- La première vérification des modèles a lieu dans la nuit, ou au clic sur « Vérifier maintenant ». Elle sert de point de départ : elle n'annonce que ce qui touche vos modèles utilisés.
- Un jalon humain déjà attendu est annoncé et se lève dans « Ce qui vous attend » ou sur le Plan.
- Une escalade Budget déjà ouverte propose tout de suite la nouvelle limite : inutile de passer par Réglages.
- Un historique long est rattrapé seul, une fois les passes finies. Dans l'interface de Temporal, un même `projet-…` montre alors plusieurs exécutions « Continued as New » et une « Running » : c'est normal. « Terminated » ne l'est pas : le signaler, ne rien recréer.

- Chaque projet en cours est réveillé au démarrage du worker : une attente posée par l'ancienne version ne retarde plus la reprise de cinq minutes.

**Copies faites avant le lot 5.** Si votre base ne s'appelle pas `cadence`, elles ne contiennent sans doute pas vos projets, même annoncées « complètes ». `make restaurer` lit le nom de la base dans la copie et refuse celle d'une autre : « Cette copie contient la base « … », pas « … » ». Rien n'est alors modifié. Refaire une copie avec la version actuelle, et ne pas compter sur les anciennes.

**Base hors du conteneur.** `make sauvegarder` et `make restaurer` ne traitent que le PostgreSQL du compose. Si `CADENCE_DATABASE_URL` en désigne un autre, ils refusent sans rien toucher : utiliser les outils de ce serveur.

Retour en arrière : une fois un projet renouvelé ou archivé, l'ancien code ne sait plus le reprendre. Mettre le projet en pause et corriger en avant. En dernier recours, API et worker arrêtés : `make restaurer SAUVEGARDE=~/cadence-sauvegardes/<date>` remet les **deux** bases (jamais une seule), après avoir sauvegardé l'état actuel ; revenir ensuite à la version de Cadence d'alors (`git checkout <commit>`, `uv sync --frozen`) avant de relancer. Ce que Cadence a fait entre-temps sur GitHub, lui, n'est pas annulé : le signaler avant de restaurer.

**Tout ou rien.** La restauration prépare les copies à côté de l'état actuel, puis échange. Si une étape échoue, l'état d'avant est remis et le message finit par « Rien n'a changé ». S'il dit que l'état d'avant n'a pas pu être remis en entier, ne pas démarrer Cadence : corriger la cause affichée, puis relancer la même commande. Si elle est coupée net (PC éteint, terminal tué) pendant l'échange, elle ne peut rien remettre : `make poste` le voit, ne lance pas Cadence et affiche la commande exacte à relancer. Relancée, elle va jusqu'au bout. Prévoir la place de deux copies pendant l'opération.

### Restaurer sur une machine neuve

Essayé sur une pile vide, sans rôle ni base de la passerelle : la commande crée ce qui manque. Ne pas lancer `make migrer` avant.

1. Installer Docker et les outils, cloner le dépôt et revenir au commit de la version sauvegardée (`git checkout <commit>`), puis `uv sync --frozen` et, dans `web/`, `pnpm install --frozen-lockfile`. Si cette version est antérieure à ce lot, restaurer depuis une version récente du dépôt, puis y revenir.
2. Remettre le fichier d'environnement copié à part, et le charger s'il est hors du dépôt. Il donne aussi le nom de la base, le même que dans la copie. Sans lui, tout revient sauf les clés des fournisseurs, à ressaisir dans Réglages. Avec lui, les clés ajoutées depuis l'interface servent dès le démarrage de la passerelle.
3. `make restaurer SAUVEGARDE=<dossier>`, puis `make poste`.

### Passer sur un serveur

`make migrer-vers-serveur SERVEUR=https://…` prépare le transfert, puis ce poste ne pilote plus rien : `make poste` s'arrête et donne l'adresse du serveur. `make revenir-au-poste CODE=…` l'annule tant que le serveur n'a pas été activé. Marche à suivre complète : [EXPLOITATION.md](EXPLOITATION.md), « Migrer le poste ».

### Relancer un poste

Après un redémarrage du PC, une fois Docker ouvert, une seule commande depuis `backend/` :

```bash
make poste
```

Elle démarre PostgreSQL, Temporal, Mailpit et la passerelle (si `CADENCE_PASSERELLE_CLE_MAITRE` est définie), vérifie que la base est à jour, puis lance l'API, le worker et l'interface dans ce terminal. Ctrl+C arrête ces trois programmes ; l'infrastructure continue (`make infra-down` l'arrête, sans perdre les données). Le travail en attente reprend seul.

- **Configuration.** Elle lit `.env` à la racine du dépôt et l'environnement du terminal. Si vos variables sont dans un autre fichier : `set -a; . CHEMIN; set +a; make poste`. Elle relie elle-même l'interface à l'API : `VITE_API_URL` et `CADENCE_API_RACINE` ne sont plus à régler.
- **Bandeau « Données d'exemple »** : l'interface a été lancée seule (`make interface`, `pnpm dev`), sans l'API. Rien de ce qu'elle montre n'est réel : l'arrêter, puis `make poste`.
- **« La base n'est pas à jour »** : le code a changé depuis la dernière fois. `make sauvegarder`, `make migrer`, puis `make poste`.
- **« Cadence tourne déjà dans un autre terminal »** : rien n'a été démarré. Arrêter l'autre par Ctrl+C, puis `make poste`. Le worker refuse aussi de démarrer seul en double sur la même file de tâches, même après un redémarrage de PostgreSQL.
- **« Une restauration a été coupée avant la fin »** : relancer la commande affichée, puis `make poste`. Rien n'est lancé avant.
- **Cadence ouvert sur `127.0.0.1`** : la connexion GitHub repart d'elle-même de l'adresse réglée (`CADENCE_DASHBOARD_URL`), celle que GitHub connaît.
- **Un programme s'arrête aussitôt** : son message dit pourquoi, les deux autres continuent. Corriger, puis Ctrl+C et `make poste`.
- **« ports are not available » ou « bind: An attempt was made to access a socket… » (Windows, WSL).** Windows réserve parfois au démarrage une plage de ports qui contient celui de PostgreSQL (constaté avec 55432, `CADENCE_DEV_POSTGRES_PORT`). Remède vérifié le 2026-12-27 : fermer Docker, ouvrir PowerShell **en administrateur** et réserver le port une fois pour toutes, puis rouvrir Docker :

  ```powershell
  netsh int ipv4 add excludedportrange protocol=tcp startport=55432 numberofports=1 store=persistent
  ```

  Si la commande répond que le port est déjà utilisé, la plage de Windows le contient encore : redémarrer le PC et recommencer avant d'ouvrir Docker (`non vérifié`).

### Navigateur intégré de VS Code

Constaté pendant S-31 : dans le navigateur intégré de VS Code, le suivi en direct s'est figé, puis la page est restée blanche. Chrome n'était pas touché. L'affichage est revenu une fois le relais distant de VS Code désactivé et le port 5173 non transféré. Cause exacte non établie.

- Ouvrir de préférence l'interface dans un navigateur ordinaire, à l'adresse affichée par Vite.
- Sinon, dans la vue « Ports » de VS Code, arrêter le transfert du port 5173 et désactiver le transfert automatique (réglage `remote.autoForwardPorts`, `non vérifié` dans la documentation officielle).
- Si le suivi se tait plus de 40 secondes, Cadence affiche « Suivi en direct interrompu », relit l'écran toutes les 40 secondes et rouvre le flux. Le bandeau disparaît au premier message reçu.

### Ce que vous devez voir

| Étape | Résultat attendu |
| --- | --- |
| Réglages, « Tester la clé » d'une clé d'API | « Valide » |
| Réglages, accès par **abonnement** (Claude Code, Vibe) | « Non testé » tant que vous n'avez pas cliqué sur « Tester l'abonnement » : l'essai est un appel minimal qui consomme un peu de forfait. Un modèle arrêté n'est pas essayé ; refusé si tous le sont, avec l'heure de reprise |
| Vue d'ensemble, quand rien n'attend | La phrase nomme les canaux prêts et l'heure du récapitulatif. « Aucune notification n'est configurée » : compléter l'environnement de l'API et du worker |
| Question qui arrête le travail | Courriel dans la minute ; l'escalade affiche « Vous avez été prévenu par courriel ». En développement, le lire dans Mailpit (<http://127.0.0.1:8025>) |
| Question qui n'arrête rien | Récapitulatif quotidien, à l'heure choisie dans Réglages ; l'escalade affiche sa date |
| Pas de réponse | Relances à 24 h et 72 h après l'ouverture, puis la question reste ouverte |
| Vérification finale | **Refusée** seulement si un critère d'acceptation marqué bloquant échoue ou si un défaut est classé bloquant. Des défauts « majeurs » ou « mineurs » donnent « Validée avec réserves », et rejoignent les retours à envoyer. Ne pas prévoir l'issue d'après les défauts déjà connus |
| Nom de version | Celui qu'annonce le produit ; un écart est signalé avant de poser le tag |
| Jalon humain attendu | Un seul courriel (ou le canal choisi pour « Jalon humain »), sans relance ; carte dans « Ce qui vous attend » jusqu'à ce qu'il soit levé. La session part alors seule. Si Temporal est arrêté à ce moment-là, l'écran le dit : le jalon est levé, et le projet repart au plus tard cinq minutes après le retour de Temporal, sans rien refaire |
| Limite atteinte | L'escalade montre l'actuelle et la nouvelle limite, préremplie : confirmer, le projet reprend seul. La Vue d'ensemble nomme la session retenue, la raison, l'heure de reprise et l'action. Un seul courriel si l'attente dure |
| Bulle « Demander à Cadence » | « Pourquoi c'est arrêté ? » répond même quand tous les accès sont arrêtés. Une question libre demande une clé d'API utilisable ; sinon, l'écran dit pourquoi |
| Limite relevée depuis la bulle | « C'est enregistré », puis « La session … a repris à … » quand une session arrêtée par cette limite est vraiment repartie sur cet accès. Si la limite n'arrêtait rien, aucune reprise n'est évoquée. Au Journal : « Préparé par l'assistant » |
| Projet créé par erreur | Réglages → « Archivage ». Il se retrouve et se restaure depuis « Projets archivés » ; rien n'est supprimé |
| Worker arrêté pendant une réponse ou une approbation de plan | En dix secondes environ : « enregistrée ». Relancer le worker suffit, même si Temporal a redémarré entre-temps : elle s'applique une fois. Ne pas la renvoyer. Si elle ne convient plus, la question reste posée et dit pourquoi |
| Temporal arrêté pendant une action | Pause, reprise, arrêt d'urgence, réglages, jalon, abandon et reprise d'une session : l'écran dit que la demande est enregistrée. Relancer Temporal suffit : elle s'applique dans les cinq minutes, et rien ne part avant qu'un arrêt demandé soit relu. Réponse à une question, plan ou livraison : l'écran dit que rien n'est pris en compte ; recommencer après le retour. Plan approuvé sans que le projet ait démarré : « Démarrer le projet », sur l'écran du plan |
| Réglages, « Protection de main » | « `main` est protégée », avec la date de relecture. Sinon, la cause et l'action à faire |
| Premier plan proposé | « Demander une révision » : motif obligatoire, nouvelle proposition dans la même PR |
| Session bloquée par un fichier hors de son périmètre | « Autoriser ces fichiers pour cette session » : Cadence élargit et relance. Ne rien corriger soi-même sur `main` |

## Quotas et consommation par accès (session 30)

```bash
uv run pytest tests/unitaires/domaine/test_quotas.py tests/unitaires/domaine/test_fenetres.py tests/unitaires/adaptateurs/test_forfait.py --no-cov
uv run pytest tests/integration/pilotage/test_quotas_par_acces.py tests/integration/pilotage/test_acces_arrete.py tests/integration/api/test_consommation.py
```

- Règles et sources officielles : [`adr/0011-budgets-et-couts.md`](adr/0011-budgets-et-couts.md) § 10.
- **Mettre à jour un poste** : procédure ci-dessus. La révision 0013 laisse les quotas existants inchangés. Un projet en attente reprend seul ; la première reprise peut avoir jusqu'à 5 min de retard (minuterie déjà posée par l'ancien code), sauf si un réglage est enregistré entre-temps.
- Sans image reconstruite, une passe Claude Code ne publie pas de pourcentage et le test d'un abonnement échoue : il a besoin du mode essai de `cadence-preparer-depot`.
- Vibe affiche son usage avec `/usage` ; Cadence ne le lit pas, car la clé serait envoyée à `console.mistral.ai`.
- Un accès arrêté ne lance rien, planification et vérification finale comprises : l'écran du plan ou de la livraison dit jusqu'à quand.
- Tester un abonnement : Réglages → Accès → Gérer → « Tester l'abonnement ». Le jeton testé est celui du worker ; l'appel consomme un peu de forfait.
- Parcours web : `serveur_e2e forfait <accès> <taux> --minutes 90` publie un relevé fictif.

## GitHub (session 14)

```bash
uv run pytest tests/unitaires/github --no-cov        # client, webhooks, journal, contre le faux serveur GitHub
uv run pytest tests/integration/pilotage/test_github.py   # webhooks idempotents, /choix, réconciliation, verrou
```

Le faux serveur (`tests/aides/faux_github.py`) se branche dans le vrai client githubkit par un transport httpx : aucun accès réseau, aucune App réelle. L'essai réel sur le dépôt bac à sable attend le jalon H01.

## Escalades et courriels

`EscaladeWorkflow` et `RecapitulatifWorkflow` (`backend/src/cadence/pilotage/escalade.py`) créent les escalades, préviennent le porteur, relancent à 24 h et 72 h et attendent sa réponse ; choix et limites dans [`adr/0008-escalades-et-courriels.md`](adr/0008-escalades-et-courriels.md).

```bash
cd backend
uv run pytest tests/integration/pilotage/test_escalades.py          # temps simulé
uv run pytest tests/integration/pilotage/test_courriels_mailpit.py  # vrais courriels, relus dans Mailpit
uv run pytest tests/unitaires/test_notifications.py tests/unitaires/domaine/test_escalades.py --no-cov
```

- Avec `make worker`, les courriels partent vers Mailpit : les lire sur <http://127.0.0.1:8025>.
- Répondre à une escalade : `cadence.pilotage.escalade.repondre_escalade` (mise à jour Temporal `repondre`), appelée par l'API (`POST /escalades/{id}/reponse`, session 09) depuis l'écran de réponse (session 12). Une réponse refusée lève `ReponseRefusee` avec un message en français.
- Les fichiers de décision `decisions/AAAA-MM-JJ-titre.md` sont écrits dans le faux dépôt en mémoire jusqu'à la session 14.

## Bac à sable : runner de passes et proxy de sortie

Chaque passe tourne dans un conteneur éphémère (`backend/src/cadence/bac_a_sable/runner.py`, SDK Docker) dont la sortie réseau passe par mitmproxy et l'addon de Cadence (`bac_a_sable/proxy/`) ; choix et limites dans [`adr/0009-bac-a-sable-et-proxy-de-sortie.md`](adr/0009-bac-a-sable-et-proxy-de-sortie.md).

```bash
cd backend
uv run pytest tests/integration/bac_a_sable --no-cov   # scénarios de sécurité, Docker requis
uv run pytest tests/unitaires/bac_a_sable --no-cov     # règles du proxy, addon, runner
```

- Docker doit répondre (`docker info`) ; dans l'environnement cloud, le démon se lance à la main (`dockerd &`).
- Les tests construisent `cadence-passe-python:test`, `cadence-passe-node:test` et `cadence-passe-openhands:test` (moteur neutre, session 19 ; environ 1 Go) depuis `infra/images/` s'ils sont absents. Les tests des CLI d'abonnement (session 20, `tests/integration/cli_abonnement`) construisent `cadence-passe-vibe:test` et `cadence-passe-claude-code:test` (contexte `infra/images`), puis des variantes `-simulee` où la CLI officielle est remplacée par un simulateur ; le faux serveur répond sous les alias `api.mistral.ai` et `api.anthropic.com` du réseau de test. Pour reconstruire après une modification d'un Dockerfile : `docker rmi cadence-passe-python:test cadence-passe-node:test`.
- **Environnement cloud** : `docker build` des Dockerfiles échoue (le proxy de l'environnement refuse l'`apt` en HTTP clair). Construire les images de test depuis une copie temporaire hors dépôt, sans modifier les Dockerfiles : ajouter après la ligne `FROM` une copie de l'autorité de l'environnement (fichier `ca.crt`) dans `/tmp/ca.crt`, `USER root`, un fichier `/etc/apt/apt.conf.d/99ca` contenant `Acquire::https::CAInfo "/tmp/ca.crt";`, le passage de `/etc/apt/sources.list.d/debian.sources` en `https://` et `ENV PIP_CERT=/tmp/ca.crt`, puis `docker build --network host --build-arg https_proxy=$HTTPS_PROXY -t cadence-passe-python:test .` (idem `passe-node` et `passe-openhands`). En CI et sur l'hôte, les Dockerfiles se construisent tels quels.
- Ils lancent un serveur d'écho HTTPS (et HTTP en clair sur le port 80) (autorité de test) et un proxy dont les noms sont préfixés par `test-<hasard>`, tout supprimés en fin de session de test.

## API, authentification et flux temps réel (session 09)

L'API FastAPI (`backend/src/cadence/api/`) expose les routes de la spécification (§ 3.10), protège tout par une connexion GitHub suivie d'un second facteur TOTP et pousse le journal de chaque projet en SSE ; choix et limites dans [`adr/0014-api-authentification-et-flux.md`](adr/0014-api-authentification-et-flux.md).

```bash
cd backend
uv run pytest tests/unitaires/api --no-cov          # toutes les routes refusent l'appel anonyme, 2FA, CSV, OpenAPI
uv run pytest tests/integration/api                 # contrats des routes, connexion, droits, audit, flux SSE (uvicorn réel)
uv run pytest tests/integration/pilotage/test_api_pilotage.py   # l'API pilote de vrais workflows (temps simulé)
uv run cadence-openapi                              # réécrit web/src/api/openapi.json après une modification de l'API
cd ../web && pnpm api:generer                       # régénère le client TypeScript (src/api/schema.d.ts)
```

Lancer l'API en local (après `make infra-up` et `make migrer`) :

1. Créer une application OAuth GitHub (*Settings > Developer settings > OAuth Apps*), URL de rappel `http://127.0.0.1:8000/auth/rappel`, et renseigner `CADENCE_GITHUB_OAUTH_CLIENT_ID` et `CADENCE_GITHUB_OAUTH_CLIENT_SECRET` dans `.env`.
2. Renseigner `CADENCE_ORGANISATION_ID` (un UUID), `CADENCE_API_CLE_SESSION` (32 caractères au moins), `CADENCE_API_CLE_CHIFFREMENT` (clé Fernet, commande dans `.env.example`) et, sans TLS en local, `CADENCE_API_COOKIE_SECURISE=false`.
3. Autoriser son compte : `uv run cadence-utilisateur ajouter <login-github> --role ADMIN`.
4. `make api` (port 8000), puis ouvrir <http://127.0.0.1:8000/auth/connexion> ; à la première connexion, `POST /auth/second-facteur/inscription` donne le secret à enregistrer dans une application TOTP. Documentation interactive : <http://127.0.0.1:8000/docs>. Pour passer par l'interface de développement (`VITE_API_URL=/api pnpm dev`, relais de Vite sous `/api`), lancer l'API avec la racine du relais (`make poste` fait les deux) : `CADENCE_API_RACINE=/api make api` (ou `uv run cadence-api --racine /api`) ; l'adresse de rappel OAuth à déclarer est alors `http://localhost:5173/api/auth/rappel`.

## Interface branchée sur l'API (sessions 11 et 12)

La vue d'ensemble, le plan, la connexion, les sessions, les escalades et le journal lisent l'API réelle quand l'interface est construite avec `VITE_API_URL=/api` (voir `web/README.md`). Les essais de bout en bout tournent contre un backend de test (`backend/tests/aides/serveur_e2e.py`) : vraie API et vraie base, identité GitHub remplacée comme dans les tests d'intégration de l'API, base `cadence_e2e` recréée et jeu `cadence-demo` chargé à chaque lancement. Le pilotage Temporal est remplacé par `PiloteE2E` (`backend/tests/aides/pilote_e2e.py`) : une réponse à une escalade et un abandon y ont l'effet qu'ils ont en production (décision consignée, puis transition décidée par la machine à états du domaine et écrite par les activités du pilotage).

```bash
cd backend && make infra-up             # PostgreSQL suffit
cd ../web && pnpm test:e2e:api          # lance le backend de test et l'interface, puis Playwright
# déclencher à la main une transition vue en direct par l'interface :
cd ../backend && PYTHONPATH=tests uv run python -m aides.serveur_e2e transition 06 EN_DEVELOPPEMENT
# bloquer une session sur une escalade, à laquelle répondre depuis l'écran :
cd ../backend && PYTHONPATH=tests uv run python -m aides.serveur_e2e escalade 03 "Question ?" \
  --bloquer --option "Oui" --option "Non" --recommandation "A"
```

## Scénarios de bout en bout simulés (session 24)

Le projet jouet « Carnet de notes » (`backend/tests/bout_en_bout/projet_jouet/` : spécification de cinq exigences et plan attendu) est mené de bout en bout sur la pile réelle : PostgreSQL et Temporal de développement, worker de pilotage composé comme en production (`activites_du_pilotage`, contrôles après passe avec gitleaks et osv-scanner), API HTTP réelle branchée par `PiloteTemporal`, courriels vers Mailpit. Seuls les agents (agent `simule`, choisi explicitement par `PiloteBoutEnBout` : l'API, elle, transmet toujours le catalogue de l'organisation) et GitHub (faux dépôt `FauxDepot`, celui du worker en simulation) sont remplacés ; les durées du pilotage sont raccourcies pour le temps réel (`REGLAGES_BOUT_EN_BOUT`). Les actions du porteur passent par l'API : création du projet, spécification, planification, approbation du plan, réponse aux escalades, réglages.

Scénarios (`backend/tests/bout_en_bout/`) : succès (chaque passe passe aussi par le vrai runner et le vrai proxy de sortie), recette refusée puis corrigée, blocage et réponse du porteur, conflit avec `main`, budget épuisé puis relevé, CI rouge sur `main`, redémarrage du worker pendant une passe, jalon levé pendant que Temporal est réellement arrêté (`test_panne_temporal.py`, et `test_demandes_pendant_panne.py` sur son propre serveur, pour l'arrêt d'urgence, les réglages, l'abandon et la reprise ; pour le premier, le conteneur `cadence-temporal-1` est arrêté puis relancé, ne rien faire tourner d'autre dessus), livraison (`test_cloture.py` : tag, retours, itération, nouveau tag, clôture), parcours complet sans rien faire hors de Cadence (`test_essai_livraison.py` : plan sans PR, session élargie, courriels relus dans Mailpit). Chacun vérifie l'état final publié par l'API, le faux dépôt et le journal. Le parcours Playwright (`web/e2e-bout-en-bout/`) suit le pilotage en direct sur la vue d'ensemble et répond à l'escalade par l'interface, puis mène la livraison jusqu'à la clôture.

```bash
cd backend && make infra-up
docker build -t cadence-passe-python:test ../infra/images/passe-python   # sinon construite au premier lancement
uv run pytest tests/bout_en_bout --no-cov             # tous les scénarios (≈ 5 min)
cd ../web && pnpm test:e2e:bout-en-bout               # la pile (`bout_en_bout.serveur`) et l'interface, puis Playwright
```

## Contrôles après passe

Après chaque passe de développement, de correction ou de mise à jour, l'activité `controler_passe` relit la PR et rend un résultat par contrôle (réussi ou échec, motif) : zones déclarées, plan et journal (RG-09), nombre de tests de l'artefact JUnit `junit` de la CI (RG-08), secrets (gitleaks), nouvelles dépendances (osv-scanner), taille du diff, rapport conforme à `rapports/MODELE.md`. Le bilan est enregistré dans le journal (`passe.controles`) ; un secret ou une vulnérabilité critique bloque la session et ouvre une escalade Sécurité. Choix et limites : [`adr/0013-controles-apres-passe.md`](adr/0013-controles-apres-passe.md).

```bash
cd backend
uv run pytest tests/unitaires/controles --no-cov          # règles, JUnit, diff, outils factices
uv run pytest tests/integration/controles --no-cov        # gitleaks et osv-scanner réels
uv run pytest tests/integration/pilotage/test_controles.py --no-cov  # bout en bout
```

## Essayer un serveur (session 36)

```bash
cd backend && uv run pytest tests/serveur --no-cov -v -x
```

Un conteneur Ubuntu avec systemd joue le serveur, vierge ou déjà occupé (`test_partage.py`) ; un second garde les sauvegardes ; un compose à part joue le poste. Les essais se suivent et s'arrêtent au premier échec. Prévoir 25 Go de disque, 10 Go de mémoire et une demi-heure la première fois. Tout est effacé à la fin, sauf avec `CADENCE_ESSAI_GARDER=oui` : la machine `cadence-essai-serveur` reste alors ouverte à `docker exec`.

## Commandes utiles (depuis `backend/`)

| Commande | Rôle |
| --- | --- |
| `uv run ruff check` | Lint |
| `uv run ruff format` | Mise en forme (`--check` en CI) |
| `uv run mypy` | Typage strict de `src/` et `tests/` |
| `uv run pytest` | Tests et couverture (seuil 90 %) ; infrastructure locale requise |
| `uv run pytest tests/unitaires --no-cov` | Tests unitaires seuls, sans infrastructure |
| `uv run lint-imports` | Contrat d'architecture : `cadence.domaine` n'importe aucun autre sous-paquet |
| `uv run cadence-demo` | Charge le jeu de démonstration fictif (variables `CADENCE_*` requises ; `make demo` les fournit) |
| `uv run alembic check` | Vérifie que les migrations correspondent aux modèles (`cadence.persistance.modeles`) |
| `uv run cadence-openapi` | Écrit le schéma OpenAPI publié (`web/src/api/openapi.json`) ; `--verifier` échoue s'il n'est pas à jour |
| `uv run cadence-utilisateur` | Liste blanche des comptes de l'API (`ajouter`, `retirer`, `lister`) |
| `uv lock` | Met à jour `uv.lock` après une modification des dépendances |

## Ce que vérifie la CI

`.github/workflows/ci.yml`, sur chaque PR et chaque poussée sur `main` :

| Job | Contenu |
| --- | --- |
| `ruff` | `ruff check` et `ruff format --check` |
| `mypy` | `mypy` en mode strict |
| `pytest` | `lint-imports`, puis tests unitaires et test d'architecture (sans services) |
| `integration, part pilotage-a-f`, `part pilotage`, `part poste` et `part reste` | `make infra-up`, `make migrer`, puis chacun sa part de la suite complète, en parallèle. Un nouveau fichier d'essais tombe d'office dans une part |
| `integration` | Verdict des quatre parts : échoue si l'une échoue, est annulée ou est sautée, ou si un essai manque ou compte double. Couverture de l'ensemble (seuil 90 % ; 95 % pour la machine à états, 90 % pour le pilotage), hors scénarios de bout en bout |
| `bout-en-bout` | Scénarios de bout en bout sur la pile complète (pytest), puis parcours de l'interface pendant un scénario (Playwright) ; durée mesurée dans le résumé du job (objectif : moins de 15 minutes) |
| `serveur` | `shellcheck` des scripts, puis la vie d'un serveur vierge : première installation ; préparation, transfert d'un poste, ports, isolation des passes, sauvegarde chiffrée, mise à jour et arrêt brutal pendant une passe, serveur perdu |
| `gitleaks` | Recherche de secrets dans tout l'historique du commit analysé (les autres branches ne sont pas analysées) |
| `web` | Interface : `pnpm lint`, `pnpm typecheck`, `pnpm test`, `pnpm build`, puis Playwright (axe-core sur chaque écran, captures clair et sombre en 1440 et 390 px jointes à l'exécution sous le nom `captures-web`) |

Les versions des outils sont justifiées dans [`adr/0001-outillage-python.md`](adr/0001-outillage-python.md), [`adr/0002-temporal-et-mode-de-test.md`](adr/0002-temporal-et-mode-de-test.md), [`adr/0003-sqlalchemy-et-alembic.md`](adr/0003-sqlalchemy-et-alembic.md) et [`adr/0005-outillage-web.md`](adr/0005-outillage-web.md). Les choix du modèle de données (UUID v7, contraintes, journal en ajout seul) sont dans [`adr/0004-modele-de-donnees.md`](adr/0004-modele-de-donnees.md).

## Interface web

Voir [`web/README.md`](../web/README.md) : `cd web && corepack enable && pnpm install --frozen-lockfile && pnpm dev`.

## Organisation

Voir [`ARCHITECTURE.md`](ARCHITECTURE.md). Les tests vivent dans `backend/tests/unitaires/`, `integration/` et `bout_en_bout/`.

## Rechercher des secrets avant de pousser (facultatif)

Avec [gitleaks](https://github.com/gitleaks/gitleaks) installé localement, depuis la racine du dépôt :

```bash
gitleaks git --redact --log-opts="HEAD" .
```

## Passerelle LLM (session 17)

Choix et limites : [`adr/0015-passerelle-llm.md`](adr/0015-passerelle-llm.md) et [`adr/0030-fournisseurs-par-cle-d-api.md`](adr/0030-fournisseurs-par-cle-d-api.md).

**Ajouter une clé se fait dans l'interface** : Réglages → « Ajouter un accès ». Aucune commande, aucun redémarrage. Il faut seulement une passerelle démarrée, et `CADENCE_COFFRE_CLE` identique pour l'API et le worker. La configuration par fichier ci-dessous sert aux accès déjà réglés ainsi.

### Mettre à jour la passerelle

Une fois, à l'installation de la session 34, pour que la passerelle accepte les accès ajoutés depuis l'interface. **Sur un poste, `make poste` le fait** : suivre « Mettre à jour et exploiter un poste », rien de plus. Sans `make poste` :

1. attendre la fin de la passe en cours ;
2. depuis `backend/`, relancer `make passerelle-up` **avec les mêmes variables que d'habitude** (`CADENCE_PASSERELLE_CLE_MAITRE`, et `CADENCE_PASSERELLE_CONFIG` et `CADENCE_PASSERELLE_FICHIER_CLES` si elles servaient). Le conteneur est recréé, sa base est gardée ;
3. contrôler : les accès existants marchent comme avant.

Sans cela, les accès réglés par fichier marchent comme avant. Ceux ajoutés depuis l'interface restent en attente, ou s'arrêtent s'ils servaient déjà par une adresse, et leur ligne renvoie ici.

`make passerelle-up` recrée le conteneur quand un des fichiers de Cadence montés dans la passerelle a changé, et ne touche à rien sinon. **Ne pas lancer la passerelle par `docker compose` directement** : cette comparaison n'aurait pas lieu.

**Changer `CADENCE_PASSERELLE_CLE_MAITRE`** : entre deux passes, la changer pour la passerelle, l'API et le worker, puis relancer les trois. Cadence pose de nouveau les clés ajoutées depuis l'interface, en cinq minutes au plus. Rien à ressaisir.

**Faire passer un accès du fichier à l'interface** (facultatif) : dans Réglages, l'ouvrir, confirmer les tarifs manquants, puis enregistrer de nouveau sa clé. Le réglage du fichier sert jusqu'à ce que le nouveau soit prêt. Ensuite, sa variable et son entrée du fichier peuvent être retirées.

### Accès réglés par fichier


```bash
cd backend
uv run cadence-passerelle configurer --sortie ../infra/passerelle/genere.yaml  # depuis les accès cle_api et la grille
CADENCE_PASSERELLE_CLE_MAITRE=sk-… CADENCE_PASSERELLE_CONFIG=./passerelle/genere.yaml \
  CADENCE_PASSERELLE_FICHIER_CLES=/chemin/hors-depot/cles.env make passerelle-up   # http://127.0.0.1:4000
make passerelle-down
uv run pytest tests/unitaires/passerelle --no-cov                 # règles, client, faux fournisseur
uv run pytest tests/integration/pilotage/test_passerelle.py       # clés et coûts dans les workflows (passerelle en mémoire)
uv run pytest tests/integration/pilotage/test_passerelle_litellm.py  # LiteLLM réel + faux fournisseur (Docker)
uv run pytest --no-cov tests/integration/pilotage/test_fournisseurs_litellm.py  # LiteLLM réel, cinq fournisseurs simulés sous leurs noms officiels
```

- `configurer` laisse de côté un modèle sans tarif, le nomme avec son accès et configure tous les autres. S'il ne reste aucun modèle, il n'écrit rien et sort en erreur.
- Avant de choisir un modèle par clé d'API, l'API et le worker demandent à la passerelle ce qu'elle sert (`GET /v1/models`). Un modèle absent de sa réponse n'est pas choisi. Si elle ne répond pas, sa dernière réponse vaut encore ; sans réponse depuis le démarrage, rien n'est écarté, et la passe vérifie de nouveau avant tout appel.
- `CADENCE_PASSERELLE_CONFIG` se lit relativement à `infra/` (dossier du compose).
- Les tests contre LiteLLM lancent leurs propres conteneurs (PostgreSQL jetable, faux fournisseur, LiteLLM) sur un réseau Docker dédié ; l'image (plus de 3 Go) est téléchargée au premier lancement.
- Le worker n'ouvre de clé que si `CADENCE_PASSERELLE_URL`, `_CLE_MAITRE` et `_SEL_CLES` sont toutes renseignées. Il refuse de démarrer si seul le sel manque.

## Dialogue avec Cadence (session 33)

Choix et limites : [`adr/0027-dialogue-avec-cadence.md`](adr/0027-dialogue-avec-cadence.md).

**Questions fréquentes** : rien à configurer. **Questions libres**, il faut :

- la passerelle démarrée et `CADENCE_PASSERELLE_URL` et `_CLE_MAITRE` dans l'environnement de l'**API**, avec les mêmes valeurs que le worker (le sel, `_SEL_CLES`, reste au worker) ;
- le tarif, confirmé dans l'interface ou présent dans la grille de `CADENCE_GRILLE_TARIFAIRE`, d'un modèle d'un accès par clé d'API du projet. Le moins cher qui sait appeler des outils est choisi, sauf s'il est exclu. Pour réserver un modèle à l'assistant : l'exclure, puis le choisir dans Réglages → Assistant. La grille du fichier est lue au démarrage de l'API ;
- cet accès en service dans la passerelle et sous sa limite.

Le plafond se règle dans Réglages → « Assistant ». La purge des échanges de plus de 30 jours est une planification Temporal (`cadence-purge-dialogue`), créée au démarrage du worker.

```bash
cd backend
uv run pytest --no-cov tests/integration/api/test_assistant.py           # garanties du code, modèle simulé
uv run pytest --no-cov tests/integration/pilotage/test_assistant_reprise.py  # vraie reprise dans Temporal
uv run pytest --no-cov tests/integration/pilotage/test_passerelle_litellm.py # vrai LiteLLM, modèle simulé (Docker)
cd ../web
pnpm exec playwright test e2e/dialogue.spec.ts                           # tous les états, données fictives
pnpm exec playwright test -c playwright.api.config.ts 9b-dialogue        # vraie API, modèle simulé
```

États fictifs à parcourir : `/catalogue`, « Dialogue avec Cadence ».

## Catalogue et sélection des modèles (session 21)

Le modèle de chaque passe est choisi par la règle pure `domaine.selection.choisir_modele` (activité `choisir_modele`), d'après le catalogue de l'organisation (table `agent`), la complexité de la session, le modèle imposé, les exclusions et l'état du budget ; la justification est journalisée (`modele.choisi`) et exposée par `GET /sessions/{id}` (`choix_modele`). Aucun candidat : session `BLOQUEE` et escalade avec options. Choix et limites : [`adr/0018-selection-des-modeles.md`](adr/0018-selection-des-modeles.md).

```bash
cd backend
uv run cadence-catalogue construire                       # depuis les accès déclarés et les listes Mistral / OpenRouter
uv run cadence-catalogue construire --liste mistral=liste.json   # réponse enregistrée (sans clé ni réseau)
uv run cadence-catalogue evaluer --organisation <uuid> --modele <modèle>   # sessions de référence (agent simulé)
uv run cadence-catalogue niveaux --organisation <uuid>    # niveaux recalculés d'après les résultats réels
uv run pytest tests/unitaires/domaine/test_selection.py tests/unitaires/catalogue --no-cov
uv run pytest tests/integration/pilotage/test_selection.py --no-cov
```

- `construire` lit la clé d'un accès dans la variable de la passerelle (`CADENCE_PASSERELLE_CLE_<ACCÈS>`) : à lancer là où ces variables existent ; la clé n'est jamais affichée.
- Les tests d'intégration du pilotage exigent `gitleaks` et `osv-scanner` sur le `PATH` (contrôles après passe) : sans eux, le contrôle « secrets » échoue et les passes simulées sont comptées en échec.

## Veille des modèles (session 32)

Chaque jour à 04:20 UTC, le worker lit la liste des modèles de chaque accès déclaré (`VeilleModelesWorkflow`, planification `cadence-veille-modeles`). « Agents et modèles » → « Vérifier maintenant » fait la même chose tout de suite. Aucun appel n'est facturé. Choix : [`adr/0028-veille-des-modeles.md`](adr/0028-veille-des-modeles.md).

- **Clés d'API** : le worker les lit dans le coffre avec `CADENCE_COFFRE_CLE`, sinon dans `CADENCE_PASSERELLE_CLE_<ACCÈS>`. OpenRouter publie sa liste sans clé.
- **Abonnements** : la CLI officielle est lancée dans son image de passe, sans message au modèle. Docker et le jeton du worker sont donc nécessaires, comme pour une passe.
- **Clé enregistrée mais illisible** : le worker n'a pas la même `CADENCE_COFFRE_CLE` que l'API. L'écran le dit et nomme la variable.
- **Modèle à l'essai** : tout juste ajouté, il ne reçoit que des sessions simples. La planification et la vérification finale restent aux autres modèles ; s'il est seul, Cadence demande au porteur. L'essai prend fin à la première session validée **dès sa première recette**, ou à la première évaluation. Une session refusée, corrigée puis validée ne suffit pas : le modèle reste à l'essai. Les modèles déjà en service gardent tous leurs rôles.

**Après l'ajout d'un modèle à une clé réglée depuis l'interface** : confirmer son tarif à l'écran, rien d'autre.

**Après l'ajout d'un modèle à une clé réglée par fichier**, dans cet ordre :

1. ajouter son prix à la grille de `CADENCE_GRILLE_TARIFAIRE`, **d'abord** : sans lui, l'étape suivante laisse le modèle de côté et Cadence ne le choisit pas ;
2. lancer `cadence-passerelle configurer` et lire les modèles éventuellement laissés de côté ;
3. redémarrer la passerelle (« Passerelle LLM » ci-dessus), de préférence entre deux passes ;
4. relancer l'API et le worker si la grille a changé : ils la lisent au démarrage.

D'ici là, le modèle est affiché « En attente de la passerelle » et les autres continuent de travailler : l'ajout est possible pendant qu'un projet tourne.

```bash
cd backend
uv run pytest --no-cov tests/unitaires/catalogue tests/unitaires/adaptateurs/test_annonces.py
uv run pytest --no-cov tests/integration/pilotage/test_veille_modeles.py tests/integration/api/test_veille.py
uv run pytest --no-cov tests/integration/cli_abonnement -k vraie_cli   # vraies CLI, faux fournisseurs (Docker)
PYTHONPATH=tests:src uv run python -m aides.historiques_veille <ancien>/backend <dossier>   # mise à jour d'un poste
```

## Observabilité (session 25)

Journaux JSON masqués et corrélés (`projet_id`, `session`, `passe_id`, `workflow_id`, `trace_id`), traces OpenTelemetry (export OTLP si `OTEL_EXPORTER_OTLP_ENDPOINT`), métriques Prometheus (`GET /metrics` de l'API avec `CADENCE_METRIQUES_JETON`, worker sur `CADENCE_METRIQUES_PORT`) et alertes `infra/prometheus/alertes.yml`. Canaux de notification Slack ou Teams, ntfy et issue GitHub : `CADENCE_NOTIF_*` dans `.env.example`. Choix et limites : [`adr/0020-observabilite.md`](adr/0020-observabilite.md).

```bash
uv run pytest tests/integration/api/test_metriques.py tests/integration/pilotage/test_traces.py \
  tests/integration/pilotage/test_notifications_canaux.py --no-cov
```

