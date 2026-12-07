# Rapport de fin de session — [S-15] Runner de passes et proxy de sortie

| Champ | Valeur |
| --- | --- |
| Session | `sessions/15-bac-a-sable.md` |
| Type | Développement |
| Date | 2026-12-07 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker lancé à la main : `dockerd &`) |
| Secrets utilisés | aucun |
| Branche | `session/15-bac-a-sable` |
| Commit de départ | `87afc38` (main, passe ouverte) |
| Dernier commit | voir la PR (CI 6/6 verte sur `44d9852`) |
| PR | #10 |
| Durée approximative | 3 h 30 (dont un redémarrage du processus de l'agent) |

## État à la fin de la session

Terminé et prêt pour la recette.

## Ce qui a été fait

- **Proxy de sortie** : image officielle `mitmproxy/mitmproxy:12.3.1` (épinglée par empreinte) + addon de Cadence (`backend/src/cadence/bac_a_sable/proxy/addon.py`). Les décisions sont dans du code pur, bibliothèque standard seulement (`proxy/regles.py`) : authentification par jeton de passe (empreinte SHA-256, comparaison en temps constant), liste de domaines par passe (nom exact ou `*.domaine`), refus des adresses IP sous toutes leurs formes, ports 80/443 seulement, contrôle de l'en-tête `Host` dans un tunnel, injection d'en-têtes par passe et par domaine (plusieurs en-têtes par domaine, secrets différents pour un même domaine selon la passe), journal JSON des requêtes refusées par passe.
- **Runner** (`bac_a_sable/runner.py`, SDK Docker officiel 7.2.0) : un réseau Docker `internal` par passe où seul le proxy est branché ; conteneur uid 1000, `cap_drop ALL`, `no-new-privileges`, racine en lecture seule, tmpfs limités (`/espace` = quota disque, `/tmp`, `/home/agent`), quotas CPU, mémoire sans échange, processus, délai ; seul montage : le certificat public du proxy en lecture seule (`verifier_montages` refuse socket Docker et chemins système) ; valeurs factices `cadence-factice-…` dans les variables de secret ; `executer` supprime tout dans un `finally` protégé (succès, échec, délai, erreur de lancement, annulation) ; `demarrer` idempotent par `passe_id` ; `nettoyer_orphelins` ; plafond de passes simultanées (`CapaciteAtteinte`, mode réduit = 1).
- **Gestion du proxy** (`bac_a_sable/proxy_sortie.py`) : démarrage et contrôle de santé, dossier d'état 0700 (autorité, configurations 0600 écrites atomiquement, journal), publication du seul certificat public.
- **Configuration** (`bac_a_sable/configuration.py`) : variables `CADENCE_BAC_A_SABLE_*` validées (pydantic-settings), documentées dans `.env.example`.
- **Images de passe de base** : `infra/images/passe-python` (Python 3.12.16, git, curl, uv 0.13.13) et `infra/images/passe-node` (Node.js 24.23.0, npm, git, curl, `NODE_USE_ENV_PROXY=1`), uid 1000, CLI installables sans root dans le dossier personnel.
- **ADR 0008** : choix de mitmproxy contre Squid, Envoy, Smokescreen et un proxy maison ; mécanismes écrits à la main justifiés.
- **Tests** : 133 tests unitaires (règles du proxy, dont une propriété Hypothesis sur les domaines voisins ; addon avec `mitmproxy.test.taddons`/`tflow` ; parties pures du runner) et 17 tests d'intégration avec Docker réel (serveur d'écho HTTPS à autorité de test, proxy réel, conteneurs de passe réels). CI : seuil de couverture 90 % sur `bac_a_sable`.
- Documentation : `docs/DEVELOPPEMENT.md`, `infra/README.md`.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Tous les scénarios de sécurité échouent pour l'attaquant | ✅ | `tests/integration/bac_a_sable/test_bac_a_sable.py` : `test_scenario_domaine_interdit` (domaine interdit, voisins préfixe et suffixe, IP directe, HTTP en clair, port 8443, connexion directe sans proxy, DNS externe), `test_scenario_entete_host_et_jeton_d_une_autre_passe`, `test_scenario_lecture_d_une_variable_de_secret` (`/proc/*/environ`, environnement, fichiers inscriptibles, `docker inspect`), `test_scenario_acces_au_socket_docker` (sockets Unix, API TCP 2375/2376, via le proxy, capacités nulles, uid 1000, racine en lecture seule, montages), `test_scenario_depassement_de_memoire` (OOM, code 137, conteneur supprimé), `test_quota_disque_et_processus` |
| Une passe joint un domaine autorisé avec un en-tête injecté, et le conteneur ne contient que la fausse valeur | ✅ | `test_domaine_autorise_avec_entete_injecte_et_valeur_factice` (le serveur reçoit la vraie valeur, le conteneur voit `cadence-factice-…`), `test_plusieurs_secrets_pour_un_meme_domaine`, `test_image_node_joint_le_domaine_autorise` |
| Le conteneur est supprimé en fin de passe, y compris après un échec | ✅ | `test_conteneur_supprime_apres_succes_et_apres_echec`, `test_conteneur_supprime_si_le_lancement_echoue`, `test_conteneur_supprime_si_la_passe_est_annulee`, `test_delai_depasse`, `test_nettoyage_des_passes_orphelines` (conteneur, réseau et configuration du proxy vérifiés absents) |
| Mode réduit : une seule passe à la fois configurable | ✅ | `CADENCE_BAC_A_SABLE_PASSES_SIMULTANEES_MAX=1` ; `test_mode_reduit_une_seule_passe_a_la_fois` (seconde passe refusée sans rien créer, idempotence, puis acceptée) ; `test_mode_reduit` (configuration) |
| CI verte ; rapport poussé ; aucun secret ni détail sensible d'infrastructure | ✅ | CI 6/6 verte sur la PR #10 (`44d9852`) ; secrets de test générés aléatoirement à chaque exécution ; aucun nom d'hôte ni adresse réels |

## Écarts par rapport au prompt de session

- **Quota disque** par la taille du tmpfs `/espace` et non par `storage_opt` (non disponible avec le pilote de stockage de l'environnement cloud, et lié à xfs + `pquota`) : les fichiers de travail comptent aussi dans la mémoire du conteneur (ADR 0008 § 3).
- **Docker rootless** : le runner n'utilise que l'API Docker et ne demande aucun privilège, mais n'a pas été essayé sur un démon rootless (voir ci-dessous).
- L'installation effective des CLI d'agents (Vibe, Claude Code, OpenHands) n'est pas faite dans les images : elles sont « installables » sans root dans le dossier personnel ; l'installation revient aux sessions 19 et 20.

## Non vérifié / hypothèses

- Fonctionnement sous **Docker rootless** (`non vérifié`) : à essayer en session 27 (délégation cgroup v2, réseaux `internal`).
- Smokescreen ne déchiffre pas TLS : d'après sa conception connue, documentation non relue à cette date (`non vérifié`) ; sans effet sur le choix (mitmproxy retenu pour l'injection, qui exige l'interception TLS).
- Comportement des CLI d'agents réelles derrière l'interception TLS (épinglage de certificats éventuel) : à constater par adaptateur (19, 20). Le test Vibe du 06/12/2026 (spécification § 4.3) indique que Vibe fonctionne derrière un proxy injecteur.

## Problèmes rencontrés

- `uv` de l'environnement en 0.11 : uv 0.13.13 installé dans un venv temporaire (comme les sessions précédentes).
- Construction locale des images : le proxy de l'environnement cloud ne relaie pas l'HTTP en clair d'`apt` ; les images de test ont été construites localement avec une copie temporaire des Dockerfiles (sources apt en HTTPS et autorité de l'environnement, hors dépôt). En CI, les Dockerfiles du dépôt sont construits tels quels par la fixture des tests.
- Un essai a d'abord échoué à cause du test lui-même (urllib privilégie `https_proxy` en minuscules) ; corrigé dans le test.
- **CI rouge à trois reprises, corrigée** : (1) `containers.create` ne télécharge pas l'image mitmproxy absente (fixture des tests) ; (2) montage imbriqué `/srv/amont` dans `/srv` en lecture seule refusé par overlay2 (fixture) ; (3) le point d'entrée officiel de l'image mitmproxy (`usermod -g <gid>`) échoue quand le groupe de l'hôte n'existe pas dans l'image : le proxy est désormais lancé directement sous l'`uid:gid` du dossier d'état, sans capacité Linux, autorité dans `/etc/cadence/mitmproxy` (essai local avec un uid 1001 et un groupe absent de l'image, puis CI verte).
- Docker Hub a répondu « 429 Too Many Requests » à un téléchargement local ; sans effet en CI.
- Redémarrage du processus de l'agent en cours de session : démon Docker relancé, travail déjà commité et poussé.

## Prochaine étape

Lancer la recette dans une nouvelle session `CLOUD` (Docker requis) :

> Récupère la branche de la PR #10 (`git fetch origin && git checkout session/15-bac-a-sable && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/15-bac-a-sable.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/15-bac-a-sable.recette.md`, et fusionne la PR si tu la valides.

Suites proposées : télécharger l'image de passe absente dans le runner (aujourd'hui `containers.create` exige l'image présente sur l'hôte) ; refuser au proxy les adresses privées résolues par un domaine autorisé ; essai rootless et emplacement du dossier d'état (tmpfs) au déploiement (27) ; activité Temporal « worker-agents » appelant le runner, avec sa `RetryPolicy` sur `CapaciteAtteinte` (19, 20).
