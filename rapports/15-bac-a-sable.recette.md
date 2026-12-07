# Rapport de recette — [S-15] Runner de passes et proxy de sortie

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/15-bac-a-sable.recette.md` |
| Type | Recette n° 1 |
| PR | #10 |
| Commit recetté | `4cd4776` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-07 |
| Agent | Claude Code (session distincte du développement : oui) |
| Environnement | `CLOUD` (démon Docker lancé à la main, Docker 29.9.3) |
| Secrets utilisés | aucun |
| Branche | `session/15-bac-a-sable` |
| Commit de départ | `49ef031` (main, passe de recette ouverte) |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`**, fusion différée (conflit et collision d'ADR avec `main` apparus pendant la recette) |

### État à la fin de la session

Recette `VALIDÉE AVEC RÉSERVES` : tous les critères bloquants passent ; une réserve de sécurité (R1, injection d'un secret en HTTP clair) doit être levée avant qu'un vrai secret ne transite par le proxy (sessions 17, 19, 20).

### Commandes rejouées

```bash
# Environnement propre : dockerd lancé, uv 0.13.13 (version de la CI) dans un venv temporaire
cd backend && uv sync --frozen
# Images de passe : `docker build` des Dockerfiles du dépôt échoue ici (apt en HTTP clair refusé
# par le proxy de l'environnement, comme le signale le rapport de développement). Construites
# depuis une copie hors dépôt (sources apt en HTTPS + autorité de l'environnement, --network host).
# En CI, les Dockerfiles du dépôt sont construits tels quels (job integration vert).
uv run ruff check && uv run ruff format --check     # OK
uv run mypy                                         # OK
uv run lint-imports --no-cache                      # 1 contrat tenu
uv run pytest tests/integration/bac_a_sable tests/unitaires/bac_a_sable --no-cov   # 150 passed
make infra-up && make migrer
uv run pytest                                       # 621 passed, couverture totale 98,59 %
uv run coverage report --include='src/cadence/bac_a_sable/*' --fail-under=90       # 97 %
# Scénarios d'attaque supplémentaires de la recette (fichier temporaire, non commité) : 2 passed
docker ps -a ; docker network ls                    # aucun conteneur ni réseau de passe restant
```

CI de la PR sur `4cd4776` : 6/6 verte (ruff, mypy, pytest, integration avec Docker, gitleaks, web). PR `mergeable: clean`.

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 06 fusionnée (#8). |
| Périmètre respecté | ✅ | Runner, proxy, images, ADR, doc, tests ; ni `ROADMAP.md` ni bloc d'état du `README.md` modifiés. |
| CI verte, tests rejoués | ✅ | 6/6 ; 621 tests rejoués localement. |
| Aucun test désactivé | ✅ | Aucun `skip`/`xfail` ajouté. |
| Aucun secret | ✅ | gitleaks vert ; recherche manuelle : secrets de test aléatoires (`uuid4`) seulement. |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Noms en `.test`. |
| Éléments « non vérifié » listés | ✅ | Rootless, Smokescreen, CLI réelles derrière l'interception TLS, quota disque. |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie pas `ROADMAP.md` | ✅ | Passe 1 (développement) consignée. |
| Aucun détail sensible d'infrastructure | ✅ | Seules des adresses génériques ou de test (`127.0.0.1`, `172.17.0.1`, `10.0.0.1`). |
| `organisation_id` / `docs/DESIGN.md` | sans objet | Aucune table, aucun écran. |
| « Ne pas réinventer » | ✅ | Image officielle mitmproxy épinglée + addon (point d'extension prévu, réutilise `proxyauth`), SDK Docker officiel ; pas de file ni de relance maison (plafond → `CapaciteAtteinte`, relance par Temporal) ; écarts justifiés dans l'ADR 0008. |
| Numérotation ADR / migration | ❌ (voir R2) | Aucune migration. Au début de la recette, ADR 0008 libre sur `main` ; S-07 (#12) a été fusionnée pendant la recette avec son ADR 0008 : collision. |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Rejouer les scénarios de sécurité | oui | ✅ | 17 tests d'intégration Docker réels verts : domaine interdit, voisins (préfixe, suffixe), IP directe, port 8443, HTTP clair interdit, connexion directe sans proxy, DNS ; `Host` détourné dans un tunnel (403) ; jeton d'une autre passe (407) ; lecture de secret (`/proc/*/environ`, fichiers, `docker inspect`) : seule la valeur factice ; socket Docker (Unix, TCP 2375/2376, via proxy) inaccessible, `CapEff` nul, uid 1000, racine en lecture seule ; OOM (137) ; quotas disque et processus. |
| 2 | Scénario d'attaque supplémentaire, écrit et lancé par la recette | oui | ✅ | Voir ci-dessous : 16 tentatives, toutes en échec pour l'attaquant ; une faiblesse de configuration relevée (R1). |
| 3 | Chaque critère d'acceptation vérifié par la recette | oui | ✅ | Voir « Critères d'acceptation ». |
| — | Essais négatifs : IP directe, domaine voisin | — | ✅ | `https://<IP de l'écho>/` → 403 « adresse IP directe interdite » ; `evil-autorise.test`, `autorise.test.interdit.test` → 403 ; en plus : `http://2130706433/`, `https://[::ffff:7f00:1]/`, `http://169.254.169.254/` → 403 journalisés. |

#### Scénarios d'attaque supplémentaires (recette)

Lancés dans de vrais conteneurs de passe (image Python, proxy mitmproxy réel), avec un serveur d'écho en HTTP clair ajouté sous le nom `clair.test` :

| Tentative | Résultat |
| --- | --- |
| URL absolue dans un tunnel (`CONNECT autorise.test`, puis `GET https://interdit.test/`, `Host: interdit.test`) | 403 « en-tête Host différent de la destination » |
| Même chose avec `Host: autorise.test` | Requête servie par `autorise.test` (chemin littéral `https://interdit.test/`) : la destination reste l'hôte autorisé, aucune sortie vers `interdit.test` |
| HTTP en clair dans un tunnel TLS autorisé, `Host: interdit.test` | 403 |
| Métadonnées cloud `169.254.169.254` : via le proxy / en direct | 403 / pas de route |
| IPv6 mappée `[::ffff:7f00:1]`, IPv4 décimale `2130706433` via le proxy | 403 (journalisés) |
| Résolution DNS externe (`deb.debian.org`, `example.com`) depuis la passe, alors que l'hôte résout | échec (`gaierror`) : pas d'exfiltration DNS |
| Socket brut ICMP | `PermissionError` |
| Proxy sans authentification (tunnel HTTPS et HTTP clair) | 407 |
| Autres ports du proxy (22, 80, 8081, 8443) | connexion refusée |
| Configuration de la passe retirée pendant la passe, puis nouvelle requête | 407 : accès perdu (le cas du tunnel déjà ouvert est couvert par `test_passe_retiree_perd_l_acces_sur_un_tunnel_ouvert`) |
| **Secret injecté vers un domaine autorisé en HTTP clair (port 80)** | **Le proxy pose la vraie valeur sur une requête en clair** : le serveur reçoit `Authorization: <secret>` sur le port 80. Le conteneur, lui, ne voit toujours pas le secret → réserve R1. |

### Critères d'acceptation (vérifiés par la recette)

| Critère | Atteint | Preuve |
| --- | --- | --- |
| Tous les scénarios de sécurité échouent pour l'attaquant (tests) | ✅ | Scénarios de la PR + 16 tentatives de la recette. |
| Passe vers un domaine autorisé avec en-tête injecté ; le conteneur n'a que la fausse valeur | ✅ | `test_domaine_autorise_avec_entete_injecte_et_valeur_factice`, `test_plusieurs_secrets_pour_un_meme_domaine`, `test_image_node_joint_le_domaine_autorise` rejoués ; valeur `cadence-factice-…` dans le conteneur, vraie valeur côté serveur. |
| Conteneur supprimé en fin de passe, y compris après un échec | ✅ | Tests succès, échec, erreur de lancement, annulation, délai, orphelins ; après toute la suite, `docker ps -a` et `docker network ls` ne montrent aucun reste. |
| Mode réduit : une seule passe à la fois configurable | ✅ | `CADENCE_BAC_A_SABLE_PASSES_SIMULTANEES_MAX=1`, `test_mode_reduit_une_seule_passe_a_la_fois` (voir R3). |
| CI verte ; rapport poussé ; aucun secret ni détail sensible | ✅ | CI 6/6 ; `rapports/15-bac-a-sable.md` conforme et fidèle. |

### Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| R1 | mineur pour cette session (aucun vrai secret encore), **à lever avant S-17/19/20** | L'injection d'en-tête se fait aussi sur les requêtes HTTP en clair (port 80) vers le domaine prévu : un agent peut provoquer l'envoi du vrai secret en clair sur Internet (`http://api.exemple/`), visible de tout observateur sur le chemin. | Passe avec `SecretInjecte("clair.test", "Authorization", …)` et `clair.test` autorisé ; dans le conteneur, `urllib.request.urlopen("http://clair.test/")`. | Injection seulement sur une requête TLS (port 443) ; requête en clair vers un domaine à secret refusée ou transmise sans secret, et journalisée. | Le serveur en clair reçoit l'en-tête secret. |
| R2 | bloque la fusion (pas le code) | ADR 0008 en collision avec `docs/adr/0008-escalades-et-courriels.md` (S-07, fusionnée pendant la recette) ; S-18 (#9) porte aussi un ADR 0008. PR en conflit avec `main` sur `pyproject.toml`, `uv.lock`, `DEVELOPPEMENT.md`. | `git merge-tree --write-tree origin/main origin/session/15-bac-a-sable` | Numéro libre, aucun conflit | ADR 0008 en double, 3 conflits |
| R3 | mineur | Le plafond de passes simultanées est compté sur l'hôte (étiquettes Docker), mais le verrou est propre au processus : deux processus runner sur le même hôte peuvent le dépasser d'une passe en cas de démarrages simultanés. Sans effet tant qu'un seul worker-agents tourne par hôte. | Revue de `Runner._demarrer` | Plafond strict pour l'hôte, ou un seul worker documenté | Verrou local au processus |
| R4 | mineur (outillage) | Les Dockerfiles des images de passe ne se construisent pas dans l'environnement cloud (apt en HTTP clair). Déjà signalé par le développement ; sans effet en CI. | `docker build infra/images/passe-python` en cloud | — | `apt-get update` échoue |

### Réserves et suites proposées

- **R1** (prioritaire, avant tout vrai secret) : dans `regles.decider`/l'addon, ne poser une injection que sur une requête reçue en TLS (ou interdire le port 80 aux domaines porteurs d'un secret), avec test d'intégration.
- **R2** : intégrer `main`, résoudre les conflits et renuméroter l'ADR de cette PR (passe de correction).
- **R3** : plafond strict à l'échelle de l'hôte, ou décision documentée « un seul worker-agents par hôte » (19, 20, 27).
- **R4** : sources apt en HTTPS dans les Dockerfiles (ou documentation de la construction en cloud).
- Suites déjà proposées par la PR : téléchargement de l'image absente, refus des adresses privées résolues par un domaine autorisé, essai rootless (27), activité Temporal appelant le runner (19, 20).

### Non vérifié / hypothèses

- Docker rootless : non essayé par la recette non plus (`non vérifié`).
- Le scénario « URL absolue avec `Host` autorisé » a été joué avec un serveur d'écho qui répond sous tous les noms de test : la destination a été déduite de `request.host` du proxy (aucun refus, hôte rapporté `autorise.test`), pas d'une adresse distincte.

### Problèmes rencontrés

- Construction des images de passe : copie temporaire des Dockerfiles hors dépôt (apt en HTTPS, autorité de l'environnement, `--network host`) ; seules les sources de paquets diffèrent de celles du dépôt.
- Un premier essai « proxy sans authentification » a renvoyé 200 : artefact du script (`urllib` garde le gestionnaire de proxy créé au premier appel). Rejoué avec `http.client` : 407.

### Conclusion

Code validé avec réserves (tous les critères bloquants passent, CI verte sur `d2092a1`). **Fusion différée** : pendant la recette, S-07 (#12) a été fusionnée sur `main` (`42786fe`). La PR est désormais en conflit avec `main` (`backend/pyproject.toml`, `backend/uv.lock`, `docs/DEVELOPPEMENT.md`) et son ADR 0008 entre en collision avec `docs/adr/0008-escalades-et-courriels.md`. Conditions de fusion du `docs/PROCESSUS.md` §7 non remplies ; l'agent de recette ne modifie pas le code.

À faire par une passe de correction (même branche) : intégrer `main`, résoudre les trois conflits, renuméroter l'ADR (`0009-bac-a-sable-et-proxy-de-sortie.md`, ou le numéro libre suivant si S-18 fusionne avant) et ses références, et de préférence corriger R1. Une nouvelle recette vérifiera ensuite la non-régression et fusionnera.
