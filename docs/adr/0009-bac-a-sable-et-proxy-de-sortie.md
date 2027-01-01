# ADR 0009 — Runner de passes (SDK Docker) et proxy de sortie (mitmproxy)

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 15 ; complété par la correction n° 1 : R1, R3, R4 de la recette n° 1) |
| Date | 2026-12-07 |
| Date de vérification | 2026-12-07 (versions lues sur PyPI et Docker Hub, code source de mitmproxy 12.3.1 lu dans l'image et dans le paquet installé) |
| Contexte | `spec/SPECIFICATION.md` § 3.1, 3.2, 3.7, 4.3 (test Vibe du 06/12/2026) ; `docs/ARCHITECTURE.md` (règles transverses) |

## Contexte

Chaque passe d'agent tourne dans un conteneur éphémère. Sa sortie réseau passe par un proxy qui filtre les domaines **par passe** et pose les secrets en en-tête vers leur seul domaine, pour que le conteneur ne voie jamais une vraie clé (test Vibe du 06/12/2026 : fausse clé dans `MISTRAL_API_KEY`, vraie clé ajoutée par le proxy). Deux clés différentes peuvent viser le même hôte (clé Studio et clé Vibe sur `api.mistral.ai`, `docs/ENVIRONNEMENTS.md`) : l'association secret ↔ domaine est propre à chaque passe.

La règle « Ne pas réinventer » (`CLAUDE.md`) impose le SDK Docker officiel et un proxy existant et éprouvé plutôt qu'un proxy écrit à la main.

## Décisions

### 1. Proxy : mitmproxy 12.3.1, image officielle, avec un addon de Cadence

Poser un en-tête sur une requête HTTPS exige de déchiffrer le flux (interception TLS avec une autorité de confiance installée dans le conteneur). Comparaison :

| Candidat | Filtrage par domaine | Injection d'en-têtes HTTPS | Configuration par passe (jeton → domaines, secrets) | Retenu |
| --- | --- | --- | --- | --- |
| **mitmproxy** (`mitmdump`) | oui (addon) | oui : interception TLS native, autorité générée au démarrage | oui : addon Python, points d'accroche `http_connect` et `requestheaders` | **oui** |
| Squid avec `ssl_bump` | oui (ACL) | possible (`request_header_add`) mais configuration statique, rechargée par signal | non sans helper externe écrit à la main | non |
| Envoy | oui | oui (filtres) | configuration dynamique par xDS : un serveur de contrôle à écrire | non |
| Smokescreen (Stripe) | oui (par rôle) | non : ne déchiffre pas TLS (proxy CONNECT seulement, `non vérifié` dans sa documentation à cette date, d'après sa conception connue) | partiel | non |
| Proxy maison (asyncio) | — | — | — | interdit (CLAUDE.md) |

mitmproxy est un projet libre (licence MIT), maintenu, et publie une image officielle (`mitmproxy/mitmproxy`). Son modèle d'extension (addons Python) est l'interface prévue pour ce besoin : l'addon de Cadence (`backend/src/cadence/bac_a_sable/proxy/addon.py`, une centaine de lignes) ne fait qu'appliquer des décisions prises par du code pur et testé (`proxy/regles.py`, bibliothèque standard seulement). L'authentification reprend le schéma de l'addon officiel `proxyauth` (mêmes fonctions `parse_http_basic_auth` et `make_auth_required_response`, connexion authentifiée retenue après le `CONNECT`) ; elle n'utilise pas `proxyauth` lui-même, car celui-ci ne connaît qu'un utilisateur unique, un fichier htpasswd chargé au démarrage ou LDAP, alors qu'il faut un jeton propre à chaque passe, ajouté et retiré à chaud.

Version : **12.3.1** (dernière version sur PyPI et Docker Hub le 2026-12-07), image épinglée par empreinte `sha256:2711066c…a2db829d4` (`ConfigurationBacASable.image_proxy`). Le même `mitmproxy==12.3.1` est une dépendance **de développement** de `backend/` : il sert aux tests unitaires de l'addon avec les outils officiels `mitmproxy.test.taddons` et `tflow`, et au typage. Le service ne l'importe jamais (seul le conteneur du proxy l'exécute).

### 2. Fonctionnement du proxy

- **Jeton de passe** : le runner tire un jeton aléatoire (`secrets.token_urlsafe(32)`) et le donne au conteneur dans `HTTPS_PROXY=http://<passe_id>:<jeton>@proxy-sortie:8080`. Le proxy ne connaît que son empreinte SHA-256 (comparaison en temps constant).
- **Configuration par passe** : un fichier JSON par passe (`passes/<passe_id>.json`, 0600, écriture atomique), relu à chaque connexion et à chaque requête. Retirer le fichier coupe la passe, même sur un tunnel déjà ouvert. L'identifiant de passe n'est accepté que sous forme UUID canonique (aucun chemin ne peut s'y glisser).
- **Filtrage** (`regles.decider`) : nom d'hôte exact ou joker de sous-domaine `*.domaine` ; adresses IP refusées sous toutes leurs formes (y compris `127.1`, `0x7f.0.0.1`, `2130706433`) ; ports 80 et 443 seulement ; dans un tunnel, l'en-tête `Host` doit désigner la destination réelle.
- **Injection** : en-têtes posés (en remplacement) sur les requêtes vers le domaine exact prévu ; plusieurs en-têtes par domaine, et des secrets différents pour un même domaine selon la passe.
- **Jamais de secret en clair** (correction n° 1, R1) : une injection n'a lieu que sur une requête chiffrée (client en TLS avec le proxy et schéma `https`). Une requête en clair vers un domaine porteur d'un secret pour la passe (HTTP sur le port 80, ou HTTP sans TLS dans un tunnel) est refusée (403) et journalisée ; un domaine autorisé sans secret reste joignable en clair (registres de paquets en HTTP, par exemple).
- **Journal des refus** : une ligne JSON par refus (`journal/<passe_id>.jsonl`, ou `sans-passe.jsonl` si l'authentification échoue), rendue au runner dans `ResultatExecution.requetes_refusees`, plus le journal de mitmproxy.
- **Autorité** : générée par mitmproxy au premier démarrage dans `mitmproxy/` (clé privée, jamais montée ailleurs). Seul le certificat public est copié dans `ca-publique/ca.pem` et monté en lecture seule dans les conteneurs de passe ; `SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE`, `CURL_CA_BUNDLE`, `NODE_EXTRA_CA_CERTS`, `GIT_SSL_CAINFO` et `PIP_CERT` y pointent.
- Le proxy tourne sous l'`uid:gid` du propriétaire du dossier d'état (le compte du runner), sans droits root, et lit donc les configurations 0600. Le point d'entrée officiel de l'image (`docker-entrypoint.sh`, qui fait `usermod` puis `gosu` vers le propriétaire du dossier de l'autorité) n'est pas utilisé : constaté en CI, `usermod -g <gid>` échoue quand le groupe de l'hôte n'existe pas dans l'image. `mitmdump` est lancé directement avec `confdir` explicite.

### 3. Runner : SDK Docker officiel (`docker` 7.2.0)

Dernière version sur PyPI le 2026-12-07 ; `types-docker==7.2.0.20261204` pour le typage strict. Le runner (`cadence.bac_a_sable.runner`) n'utilise que l'API Docker ; ses appels bloquants sont faits dans un fil (`asyncio.to_thread`).

Conteneur de passe :

| Mesure | Réglage Docker |
| --- | --- |
| Réseau | réseau `internal=True` propre à la passe, où seul le proxy est branché (alias `proxy-sortie`) : pas de route ni de DNS vers l'extérieur |
| Utilisateur | `1000:1000`, `cap_drop=["ALL"]`, `no-new-privileges`, `privileged=False`, `init=True` |
| Système de fichiers jetable | racine en lecture seule ; `/espace` (taille = quota disque), `/tmp`, `/home/agent` en tmpfs, détruits avec le conteneur |
| Quotas | `nano_cpus`, `mem_limit` = `memswap_limit` (pas d'échange), `pids_limit`, délai (`wait(timeout)` puis `kill`) |
| Montages | uniquement le certificat public, en lecture seule ; `verifier_montages` refuse tout montage en écriture, le socket Docker et les chemins système |
| Fin de passe | `executer` supprime conteneur, réseau et configuration du proxy dans un `finally` protégé (`asyncio.shield`), après succès, échec, délai, erreur de lancement ou annulation ; `nettoyer_orphelins` rattrape un runner arrêté brutalement (étiquettes `cadence.passe`) |

`demarrer` est idempotent par `passe_id` (contrat de `AdaptateurAgent`, ADR 0007) : une reprise ne relance jamais une passe.

**Disque** : le quota disque est la taille du tmpfs `/espace`. L'option `storage_opt size` de Docker n'est utilisable qu'avec certains pilotes de stockage (overlay2 sur xfs avec `pquota`), absents de l'environnement cloud et non garantis sur l'hôte. Conséquence : les fichiers de travail comptent aussi dans la mémoire du conteneur ; le quota mémoire doit couvrir le dépôt de travail.

### 4. Mode réduit : nombre de passes simultanées

`CADENCE_BAC_A_SABLE_PASSES_SIMULTANEES_MAX` (défaut 2 ; 1 = mode réduit de l'audit du VPS). Le runner compte les conteneurs de passe existants (étiquettes Docker, donc vrais pour tout l'hôte) sous un verrou de fichier `fcntl.flock` (bibliothèque standard) du dossier d'état, partagé par tous les runners de l'hôte qui utilisent ce dossier : le plafond est strict même avec plusieurs workers (correction n° 1, R3) ; au-delà, `demarrer` lève `CapaciteAtteinte` sans rien créer. L'attente et la relance sont celles de Temporal (`RetryPolicy` de l'activité appelante, sessions 19 et 20) : le runner n'a ni file d'attente ni boucle de relance.

### 5. Images de passe de base

`infra/images/passe-python` (Python 3.12.16, git, curl, uv 0.13.13) et `infra/images/passe-node` (Node.js 24.23.0, npm, git, curl ; `NODE_USE_ENV_PROXY=1` pour que `fetch` suive `HTTPS_PROXY`, constaté avec Node 24.23.0). Images Debian bookworm « slim » épinglées par empreinte. Utilisateur uid 1000, dossier personnel `/home/agent` ; les CLI d'agents s'installent sans root dans le dossier personnel (`uv tool install`, `npm install -g` avec `NPM_CONFIG_PREFIX`). L'installation effective des CLI (Vibe, Claude Code, OpenHands) est faite par les sessions 19 et 20.

### 6. Construction des images dans l'environnement cloud (correction n° 1, R4)

Les Dockerfiles utilisent les sources apt par défaut de Debian (HTTP, paquets signés par apt). Le proxy de l'environnement cloud de Claude Code refuse l'HTTP en clair et réécrit le TLS avec sa propre autorité : passer les sources en HTTPS ne suffirait pas (l'autorité de l'environnement devrait aussi entrer dans l'image), et l'image Node « slim » n'a pas de certificats avant `apt-get install ca-certificates`. Les Dockerfiles restent donc inchangés (ils se construisent en CI et sur l'hôte) ; la construction en cloud est documentée dans `docs/DEVELOPPEMENT.md` (copie temporaire hors dépôt avec sources HTTPS et autorité de l'environnement).

### 7. Docker rootless

Le runner ne demande aucun privilège à l'hôte : il suffit de pointer `DOCKER_HOST` vers le socket du démon rootless. Le proxy peut recevoir un utilisateur explicite (`CADENCE_BAC_A_SABLE_UTILISATEUR_PROXY`). **`non vérifié`** : les tests tournent sur un démon Docker classique (environnement cloud et CI) ; un essai sur démon rootless est à faire au déploiement (session 27). Points à surveiller : réseaux `internal` et limites cgroup (délégation cgroup v2 requise pour `mem_limit`, `nano_cpus`, `pids_limit` en rootless).

### 8. Détection du dépassement de mémoire (correction transverse « stabilité du pilotage »)

Le runner lisait seulement `State.OOMKilled`, instable en CI (cgroup v2). Vérifié à la source :

- Docker (moby, `daemon/monitor.go`) ne pose `OOMKilled = true` qu'à la réception d'un événement OOM de containerd ; la sortie du conteneur est traitée indépendamment de cet événement.
- containerd (`pkg/oom/v2/v2.go`), sous cgroup v2, ne publie cet événement que s'il lit une hausse du compteur `oom_kill` de `memory.events` ; le canal se ferme quand le cgroup est supprimé. L'événement peut donc manquer : un `OOMKilled` faux ne prouve rien.
- Le noyau (`mm/oom_kill.c`, `__oom_kill_process`) incrémente `oom_kill` puis envoie **SIGKILL** à la victime (`Documentation/admin-guide/cgroup-v2.rst` : `oom_kill`, « The number of processes belonging to this cgroup killed by any kind of OOM killer »).
- Le conteneur tourne avec `init=True` (docker-init, c'est-à-dire tini) ; tini sort en `128 + numéro du signal` quand son enfant est tué par un signal (`src/tini.c`, `reap_zombies`), soit **137** pour SIGKILL.

Décision : `memoire_depassee` est vrai si `OOMKilled` est vrai, **ou** si le conteneur s'est arrêté avec le code 137 sans que le runner l'ait tué (le seul SIGKILL du runner est celui du délai dépassé ; une annulation supprime le conteneur sans lire son résultat). Le compteur `memory.events` n'est pas lu directement : le runner n'utilise que l'API Docker (hôte distant ou rootless possible) et le cgroup disparaît avec le conteneur.

Limites : un agent qui tue lui-même son processus principal par SIGKILL est compté en dépassement de mémoire (sans conséquence de sécurité : la passe échoue dans les deux cas) ; une victime OOM autre que le processus principal (sous-processus de l'agent) ne donne pas 137 et n'est signalée que si Docker a reçu l'événement OOM.

### 9. Registres de paquets et résultat de la CI (correction transverse « passe 4 du pilote », D-P4-6)

Constat : aucune passe ne recevait de registre de paquets. La spécification (§ 3.2) les prévoit pourtant (« GitHub et les registres de paquets autorisés »), mais rien ne renseignait `domaines_reseau`. Un agent ne pouvait donc installer aucune dépendance, ni lancer les tests qu'on lui demande.

- **Élargissement retenu** : `pypi.org` et `files.pythonhosted.org`, pour les passes de session (développement, recette, correction, mise à jour). La planification, qui n'exécute rien, ne les reçoit pas. Réglage : `CADENCE_PASSES_DOMAINES_PAQUETS` (vide : aucun).
- **Risque** : ces deux hôtes servent l'index et les fichiers ; la publication passe par un autre hôte (`upload.pypi.org`), qui reste refusé. Aucun secret n'est posé vers eux. Reste le risque d'un paquet malveillant : il s'exécute dans le bac à sable, sans vraie valeur de secret, et les dépendances ajoutées sont contrôlées après la passe (osv-scanner, ADR 0013).
- **Non retenu** : `registry.npmjs.org`, qui reçoit aussi les publications sur le même hôte. Un projet JavaScript l'ajoute par le réglage, en connaissance de cause.
- **Résultat de la CI** : l'état des contrôles d'un commit se lit par `api.github.com` (`/commits/{sha}/check-runs`), déjà autorisé, et le prompt de session donne l'adresse. Les journaux des jobs et les artefacts sont servis par un hôte de stockage partagé, où un tiers peut aussi écrire : ils restent refusés. L'Orchestrateur, lui, lit l'artefact `junit` et transmet les contrôles en échec à la passe suivante.

## Mécanismes écrits à la main (règle « Ne pas réinventer »)

| Mécanisme | Brique envisagée | Pourquoi |
| --- | --- | --- |
| Addon de filtrage et d'injection (≈ 100 lignes) et règles pures (≈ 250 lignes) | `proxyauth`, `blocklist`, `modifyheaders` de mitmproxy | Ces addons sont statiques (options chargées au démarrage, sans notion de passe) ; l'addon de Cadence est le point d'extension prévu par mitmproxy et réutilise les fonctions de `proxyauth`. |
| Attente de l'état « healthy » du proxy (`_attendre_pret`, sondage de l'état Docker toutes les 200 ms, au plus 60 s) | événements Docker | Attente de disponibilité au démarrage, pas une relance d'opération ; le contrôle de santé lui-même est celui de Docker. |
| Verrou du plafond de passes (`_verrou_hote`, 10 lignes) | `fcntl.flock` (bibliothèque standard) ; `filelock` non présent | Un appel de la bibliothèque standard ; aucune dépendance ajoutée. |
| Détection des adresses IP | `ipaddress` + `socket.inet_aton` (bibliothèque standard) | Aucune logique propre : deux appels de la bibliothèque standard. |

## Conséquences

- Les sessions 19 (OpenHands) et 20 (Vibe, Claude Code) construisent un `OrdreExecution` (image, commande, domaines, `SecretInjecte`) depuis l'`OrdreDePasse` ; la passerelle LLM (17) est un domaine autorisé comme un autre, avec la clé virtuelle de la passe injectée par le proxy.
- Les secrets sont écrits en clair dans `passes/` le temps de la passe (dossier 0700, fichiers 0600, retirés en fin de passe). En production, le dossier d'état doit être sur un disque local non sauvegardé (de préférence un tmpfs) ; à décider en session 27.
- Un outil qui épingle ses certificats (sans tenir compte des variables d'autorité) ne pourra pas passer par le proxy : il faudra le signaler par adaptateur.
- Suites : interdire au proxy les adresses privées résolues par un domaine autorisé (protection contre un DNS qui pointerait vers l'hôte) ; essai rootless (27).
- Complément (session 38, ADR 0033) : les registres de paquets ouverts aux passes de session se choisissent par projet (PyPI, npm) ; le réglage du serveur reste la valeur par défaut.
