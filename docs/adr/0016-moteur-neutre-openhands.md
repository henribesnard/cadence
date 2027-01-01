# ADR 0016 — Moteur neutre : OpenHands CLI sans interface dans le bac à sable

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 19, en attente de recette) |
| Date | 2026-12-13 |
| Date de vérification | 2026-12-13 (PyPI ; documentation officielle d'OpenHands : pages « Headless Mode », « Command Reference », « LiteLLM Proxy » ; code source d'OpenHands CLI 1.16.0 et du SDK 1.21.0 lu dans le paquet installé ; comportements constatés par essai dans le bac à sable) |
| Contexte | `spec/SPECIFICATION.md` § 1.4, 3.5, 3.7, 3.9 ; ADR 0009 (bac à sable), 0010 (compte rendu), 0015 (passerelle LLM) |

## Contexte

Le moteur d'agent par défaut de Cadence est OpenHands, en mode sans interface, dans un conteneur de passe, branché sur la passerelle LLM (§ 3.5). La règle « Ne pas réinventer » impose d'utiliser OpenHands tel quel, le runner et le proxy de la session 15, la clé virtuelle de la session 17, les gabarits et le compte rendu de la session 18, et Temporal pour toute attente ou reprise.

## Décisions

### 1. OpenHands CLI 1.16.0, mode `--headless --json`

Commande lancée dans le conteneur :

```
openhands --headless --json --override-with-envs -f /tmp/cadence/tache.md
```

| Option ou variable | Source | Rôle |
| --- | --- | --- |
| `--headless` | « Headless Mode », « Command Reference » | Sans interface ; toujours en approbation automatique (documenté : non désactivable) |
| `--json` | idem | Un événement JSON par ligne sur la sortie standard (`json_callback` : `print(json.dumps(event.model_dump()))`, code lu) |
| `-f <fichier>` | idem | Ordre de la passe lu dans un fichier (préféré à `-t` : texte long, multiligne) |
| `--override-with-envs` | idem, et `stores/agent_store.py` | Applique `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY` ; sans fichier de réglages, le CLI crée l'agent depuis ces variables (`LLM_MODEL` et `LLM_API_KEY` obligatoires) |
| `LLM_MODEL=litellm_proxy/<accès>/<modèle>` | « LiteLLM Proxy » | Préfixe `litellm_proxy/` pour un proxy LiteLLM ; constaté : le modèle reçu par la passerelle est `<accès>/<modèle>` |
| `OPENHANDS_WORK_DIR` | `locations.py` | Dossier de travail de l'agent (`/espace/depot`) |
| Codes de sortie 0, 1, 2 | « Command Reference » | Succès, échec, arguments invalides |

**Version.** 1.16.0 est la dernière version publiée du paquet `openhands` (PyPI, 2026-05-08). **La documentation officielle indique désormais que ce CLI n'est plus activement maintenu** (« The OpenHands CLI is no longer actively maintained »), au profit d'Agent Canvas, une application avec interface et serveur. Le CLI reste le seul mode sans interface documenté qui se lance tel quel dans un conteneur ; il est retenu, épinglé, et son remplacement est une suite proposée (§ Conséquences).

**Dépendances.** Résolues aujourd'hui, les dépendances d'OpenHands 1.16.0 ne fonctionnent plus : `fastmcp` 4 ne tire plus `authlib`, que le SDK 1.21.0 importe (constaté : `ModuleNotFoundError: authlib`). `requirements.txt` est donc résolu à la date de publication du CLI (`uv pip compile --exclude-newer 2026-05-09T00:00:00Z --generate-hashes`) et installé par `pip --require-hashes --no-deps` : 171 paquets épinglés par version et empreinte.

### 2. Image de passe `infra/images/passe-openhands`

Même base que `passe-python` (Python 3.12.16 « slim », épinglée par empreinte), git, curl, utilisateur uid 1000. Le runner monte `/home/agent`, `/tmp` et `/espace` en tmpfs : OpenHands est donc installé hors de ces dossiers, dans un environnement virtuel en lecture seule (`/opt/openhands`). Variables fixes : `OPENHANDS_SUPPRESS_BANNER=1`, `LITELLM_LOCAL_MODEL_COST_MAP=True` (aucune lecture de la table de prix distante de LiteLLM, comme en session 17), `GIT_PAGER=cat` et `PAGER=cat` (constaté : sans eux, `git log` attend une touche dans le terminal de l'agent).

**Outils du projet (S-39).** `uv` 0.13.13 et Node.js 24.23.0 avec npm, repris des images épinglées de `passe-python` et `passe-node` par des étapes de construction : mêmes versions que `passe-claude-code`. Sans eux, l'agent ne pouvait pas lancer les tests d'un projet Python géré par `uv` ni d'une interface web. L'image passe de 1,06 à 1,32 Go.

Le point d'entrée `cadence-passe-openhands` (script `sh`) écrit l'ordre dans `/tmp/cadence/tache.md`, clone le dépôt, se place sur la branche de la session (créée depuis le commit de départ si elle n'existe pas), lance OpenHands sous `timeout` (durée de la passe ; RG-06 reste appliquée par `PasseWorkflow`) et encadre sa sortie par `cadence:debut-agent` et `cadence:fin-agent <code>`.

**« Skills » publics.** OpenHands CLI 1.16.0 clone à chaque démarrage, sans version, le dépôt public `github.com/OpenHands/extensions` (code lu : `load_public_skills=True` en dur). Ce contenu entrerait dans le contexte de l'agent, hors de tout contrôle de Cadence, et le jeton du dépôt de la passe serait posé sur cette requête vers `github.com`. Le point d'entrée détourne cette adresse vers un domaine réservé (`git config url.<…>.insteadOf`, mécanisme standard de git) : le proxy la refuse (constaté), le démarrage continue.

### 3. Secrets : aucun dans le conteneur

| Secret | Domaine | Injection par le proxy (ADR 0009) | Valeur vue dans le conteneur |
| --- | --- | --- | --- |
| Clé virtuelle de la passe (`cle_de_passe(sel, passe_id)`, ADR 0015) | domaine de `CADENCE_MOTEUR_NEUTRE_URL_PASSERELLE` | `Authorization: Bearer …` | valeur factice dans `LLM_API_KEY` |
| Jeton d'installation de l'App « Agents », limité au dépôt (`jeton_installation`, session 14) | `github.com` | `Authorization: Basic base64(x-access-token:…)` | aucune |
| Même jeton | `api.github.com` | `Authorization: Bearer …` | aucune |

L'adaptateur recalcule la clé depuis le sel : elle n'est ni en base, ni dans l'historique Temporal, ni dans le conteneur. Le nom du modèle dans la passerelle (`<accès>/<modèle>`) est ajouté à l'ordre par `PasseWorkflow` quand la clé est ouverte (`OrdreDePasse.modele_passerelle`) ; une passe sans clé (modèle hors accès `cle_api`) est en échec technique, sans conteneur.

Le proxy n'injecte un secret que sur une requête chiffrée, vers les ports 80 et 443 : **la passerelle doit être exposée en HTTPS sur le port 443** sur le réseau de sortie du proxy (`CADENCE_MOTEUR_NEUTRE_URL_PASSERELLE` ; l'adaptateur refuse toute autre adresse). Le service de développement (`passerelle-llm`, HTTP sur le port 4000) ne convient pas tel quel : la terminaison TLS est à faire au déploiement (session 27).

### 4. Résultat, relance et journaux

- **Fin** : `etat` suit le conteneur (runner) ; à sa fin, la sortie est relue (`lire_sortie`), le conteneur supprimé, le résultat gardé en mémoire (appels suivants idempotents).
- **Compte rendu** : cherché dans le message de l'outil `finish` (`ActionEvent`, `action.kind == "FinishAction"`), puis dans les messages de l'agent (`MessageEvent` de source `agent`), du plus récent au plus ancien, par `compte_rendu.decider` (session 18). Formats constatés avec OpenHands 1.16.0.
- **Relance** : compte rendu absent ou invalide → une seule relance dans un nouveau conteneur, avec le gabarit `rappel_compte_rendu` suivi de l'ordre initial ; l'agent retrouve son travail sur la branche, déjà poussé. Puis l'échec technique. La reprise de la même conversation (`--resume`) demanderait de garder `~/.openhands` entre deux conteneurs (montage en écriture, refusé par le runner) : non retenue.
- **Journaux** (`ResultatPasse.journaux`, gardés dans l'historique Temporal) : une ligne de bilan, les requêtes refusées par le proxy, les 40 dernières lignes non JSON de la sortie (300 caractères au plus chacune). Aucun secret possible : le conteneur n'en voit pas.
- **Coût** : `cout_eur = 0`, `cout_mesure = False` ; le coût est celui que mesure la passerelle (session 17), que `PasseWorkflow` substitue. `Capacites.mesure_cout = True`.

### 5. Annulation

`annuler` supprime conteneur, réseau et configuration de la passe dans le proxy (`runner.supprimer`, idempotent) : plus aucune requête de la passe ne sort, et la clé n'est plus injectée. `PasseWorkflow` révoque ensuite la clé virtuelle (session 17). Vérifié par un test d'intégration au niveau de l'adaptateur et au niveau de `PasseWorkflow` (annulation pendant la passe).

### 6. Reprises (Temporal)

L'adaptateur n'a ni boucle ni attente : `suivre_passe` et ses minuteries observent la passe. `demarrer` est idempotent (mémoire, et existence du conteneur dans le runner). `CapaciteAtteinte` remonte, au lancement comme à la relance, et Temporal relance l'activité ; une relance décidée mais pas encore lancée est retentée à l'observation suivante. Après un redémarrage du worker, l'état vient du conteneur (étiquettes Docker) ; l'ordre n'étant plus connu, la relance n'est plus possible (échec technique si le compte rendu manque).

## Impact de la réserve R1 de la recette S-17

Une requête encore en vol plus de 20 s après le blocage de la clé n'est pas mesurée. Avec le moteur neutre :

- en fin normale, OpenHands a terminé (conteneur arrêté) avant la révocation : aucune requête en vol ;
- à l'annulation, au délai ou au plafond, `PasseWorkflow` arrête d'abord le conteneur (`annuler_passe`), puis révoque la clé. La connexion du client est coupée, mais la passerelle peut terminer l'appel en cours chez le fournisseur (comportement de LiteLLM à la déconnexion du client : **non vérifié**). OpenHands fait un appel de modèle à la fois (le résumé de contexte, `condenser`, est séquentiel lui aussi) : le coût sous-estimé est d'**au plus un appel par passe interrompue**. La correction reste hors périmètre (suite de S-17).

## Mécanismes écrits à la main (règle « Ne pas réinventer »)

| Mécanisme | Brique envisagée | Pourquoi |
| --- | --- | --- |
| Lecture de la sortie JSON (≈ 40 lignes) | SDK OpenHands (modèles d'événements) | Le SDK n'est pas une dépendance du service (il tire LiteLLM et 170 paquets) ; on ne lit que deux types d'événements, par leurs champs `kind`. |
| Point d'entrée `sh` (≈ 30 lignes) | — | Préparation du dépôt (git) avant de lancer le CLI tel quel. |
| Faux serveur de test (fournisseur scripté + `git http-backend`) | image tierce | Double de test, bibliothèque standard et `git http-backend` officiel. |

## Conséquences

- Worker : l'adaptateur est enregistré quand `CADENCE_MOTEUR_NEUTRE_IMAGE`, `CADENCE_MOTEUR_NEUTRE_URL_PASSERELLE`, la passerelle et l'App « Agents » (`CADENCE_GITHUB_AGENTS_APP_ID`, `_PRIVATE_KEY`, `_INSTALLATION_ID`) sont configurés. Le choix de l'adaptateur et du modèle par passe reste à la session 21.
- Suites : remplacer le CLI non maintenu (SDK OpenHands ou serveur d'agent) ; TLS de la passerelle sur 443 (27) ; renouveler le jeton d'installation (une heure) pour les passes plus longues ; essai réel (H03, H01).

## Non vérifié

- Essai réel avec Mistral Studio ou OpenRouter (jalon H03 non levé) : qualité des appels d'outils, compte rendu produit par un vrai modèle.
- Poussée sur GitHub avec le jeton d'installation posé en en-tête `Basic` par le proxy (jalon H01 non levé) ; vérifié seulement contre un dépôt `git http-backend`.
- Comportement de LiteLLM à la déconnexion du client pendant un appel (impact de R1 ci-dessus).
- Construction de l'image sur une autre architecture que x86_64 (`requirements.txt` résolu pour `x86_64-manylinux_2_28`).
