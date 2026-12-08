# ADR 0012 — Intégration GitHub : githubkit, webhooks en signaux Temporal, verrou du journal

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 14, en attente de recette) |
| Date | 2026-12-08 |
| Date de vérification | 2026-12-08 (githubkit 0.17.1, dernière version publiée sur PyPI le 2026-11-06 ; documentation REST de GitHub lue le 2026-12-08) |
| Contexte | `spec/SPECIFICATION.md` § 2.5, 2.6, 3.6, 3.7 ; ADR 0007 (faux dépôt à remplacer) |
| Numérotation | ADR 0011 pris par la session 08 (PR #13) ; aucune migration (voir § 4) |

## Contexte

La session 14 remplace le faux dépôt de l'ADR 0007 par GitHub : deux GitHub Apps, webhooks idempotents, réconciliation, fusion sûre et journal du dépôt sérialisé. La règle « Ne pas réinventer » (`CLAUDE.md`) impose une bibliothèque cliente établie pour l'API et l'authentification d'App, la bibliothèque standard pour HMAC, et Temporal pour toute orchestration durable.

## Décisions

### 1. Client : githubkit 0.17.1 (extra `auth-app`)

Retenu plutôt que PyGithub (2.11.0) : asynchrone natif (le worker est `asyncio`), typé, et il fournit tout ce que la session devrait sinon écrire :

- authentification d'App : JWT RS256 signé par PyJWT, échange contre un **jeton d'installation** limité au dépôt (`as_installation(..., repositories=[nom])`), mis en cache et **renouvelé une minute avant son expiration** (lu dans `githubkit/auth/app.py`) ;
- relances : limite de débit primaire et secondaire, erreurs 5xx (`githubkit/retry.py`) ;
- transport httpx injectable (`async_transport`) : les tests branchent le faux serveur sans toucher au code de production.

Réglages imposés par `creer_client` : `http_cache=False` (une vérification avant fusion doit lire l'état courant) et **un cache propre à chaque client** (`MemCacheStrategy()`). Constaté pendant la session : le cache par défaut de githubkit est global au processus et indexé par identifiant d'App et d'installation ; deux clients de mêmes identifiants (deux serveurs, ou une App recréée) s'échangeaient leurs jetons.

Les réponses sont lues en JSON brut (`Response.json()`) plutôt que par les modèles Pydantic générés : seuls quelques champs servent, et un modèle complet rendrait le faux serveur aussi gros que l'API.

Avertissement émis par githubkit 0.17.1 à l'import : « Using `httpx` with GitHubKit is deprecated; install `httpx2` ». httpx reste une dépendance déclarée de githubkit 0.17.1 ; le passage à httpx2 est une suite (non vérifié).

### 2. Webhooks : HMAC de la bibliothèque standard, idempotence par identifiant de workflow

- Signature : `hmac.new(secret, corps, sha256)` comparée par `hmac.compare_digest` à `X-Hub-Signature-256` (préfixe `sha256=`), comme le demande la documentation GitHub.
- Idempotence : chaque livraison démarre `LivraisonGitHubWorkflow` avec l'identifiant `github-livraison-{X-GitHub-Delivery}` et `WorkflowIDReusePolicy.REJECT_DUPLICATE`. Une relivraison se heurte à l'identifiant déjà pris (`WorkflowAlreadyStartedError` → 200 « déjà reçue ») : **aucune table** de livraisons. Limite : Temporal garde un workflow fermé pendant la durée de rétention de l'espace de noms ; elle doit couvrir la période pendant laquelle GitHub permet de relivrer à la main (**non vérifié** : durée de conservation des livraisons chez GitHub).
- Traitement : l'activité `traiter_livraison` traduit la livraison (fonction pure `webhooks.traduire`) puis envoie le **signal** `ci_changee` à `session-{projet}-{numero}`. Le webhook ne transporte aucune décision : la session relit ses faits sur GitHub.
- Réponse `/choix X` : seulement sur une issue ouverte par l'App Orchestrateur et portant le marqueur `<!-- cadence:escalade projet=… escalade=… -->`, seulement si l'auteur est dans `CADENCE_GITHUB_AUTEURS_AUTORISES` ; elle passe par la mise à jour `repondre` d'`EscaladeWorkflow` (ADR 0008), qui valide et consigne (RG-11). Les autres commandes sont ignorées et journalisées (`github.commande_ignoree`).

### 3. Réconciliation : workflow à minuterie

`ReconciliationWorkflow` (`reconciliation-github-{projet}`) : activité `reconcilier` (états des PR ouvertes `session/*` : tête, brouillon, CI), signal aux sessions dont l'état a changé, `workflow.sleep(10 min)`, `continue_as_new` après 144 tours. Pas d'ordonnanceur maison.

### 4. Journal du dépôt : verrou consultatif PostgreSQL, sans migration

Les commits `[ROADMAP]` et les fichiers `decisions/` sont écrits sous `pg_advisory_xact_lock(clé du projet)` (`journal.VerrouProjet`) : verrou standard de PostgreSQL, tenu par la transaction, relâché à sa fin ou à la perte de la connexion. Chaque écriture transmet en plus l'empreinte du blob lu (`sha` de l'API Contents) : sans verrou, GitHub refuse la seconde écriture (409) au lieu d'écraser (test témoin). Aucune table ni migration : la session ne dépend pas de la migration 0005 de la session 08.

### 5. Fusion avec la tête vérifiée, sans changer la table d'états

`faits_fusion` rend `sha_tete` ; la session le transmet à `fusionner` (`PUT …/merge`, `merge_method=squash`, `sha`). GitHub répond 409 si un commit est arrivé depuis. La fusion est tentée **avant** d'appliquer la transition `A_FUSIONNER → FUSIONNEE` : si elle est refusée (`FusionRefusee`, non relançable), la transition n'a pas lieu, le refus est journalisé (`fusion.refusee`) et les faits sont relus (aussitôt si la tête a changé, après le délai de rappel sinon). La table d'états du domaine n'est pas modifiée.

### 6. Interface `Depot` et sélection par configuration

`github.depot.Depot` (protocole) a deux implémentations : `DepotSimule` (faux dépôt, simulation) et `DepotGitHub`. Les activités reçoivent une fonction « nom du dépôt → `Depot` » ; le worker prend GitHub si l'App Orchestrateur est entièrement configurée (`CADENCE_GITHUB_ORCH_*`), le faux dépôt sinon.

### 7. Faux serveur GitHub pour les tests

`tests/aides/faux_github.py` : transport `httpx.MockTransport` qui reproduit les routes utilisées (jetons d'installation avec JWT vérifié, refs, comparaisons, PR, fusion 405/409, contenus 409, labels, commentaires, issues, rulesets simplifiés, GraphQL `markPullRequestReadyForReview`). Chaque requête cède la main (`asyncio.sleep(0)`) pour que les écritures concurrentes s'entrelacent.

## Conséquences

- Nouvelle dépendance : `githubkit[auth-app]==0.17.1` (tire PyJWT, cryptography, httpx, hishel).
- `PasseWorkflow` lit la tête de la branche avant de lancer l'agent (activité `tete_branche`) : les fichiers de la passe sont le diff depuis cette tête.
- Le nombre de tests (artefact JUnit) n'est pas lu par `DepotGitHub` (0 avant et après) : il relève des contrôles après passe (session 16).
- La route HTTP qui reçoit les webhooks est à brancher par l'API (session 09) sur `recevoir_livraison`.

## Non vérifié

- Permissions exactes exigées par chaque route (pages REST muettes) ; effet de la règle `update` sur la fusion d'une PR par un acteur hors contournement. Essai réel requis (H01).
- Durée de conservation des livraisons de webhook chez GitHub, à comparer à la rétention Temporal.
- Passage de githubkit à httpx2.
