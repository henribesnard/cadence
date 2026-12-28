# ADR 0015 — Passerelle LLM (LiteLLM) : clé virtuelle par passe et coût mesuré

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 17, en attente de recette) |
| Date | 2026-12-08 |
| Date de vérification | 2026-12-08 (LiteLLM 1.112.3 : PyPI, registre `ghcr.io/berriai/litellm`, documentation officielle, code source lu dans l'image ; comportements constatés par essai contre l'image) |
| Contexte | `spec/SPECIFICATION.md` § 3.1, 3.2, 3.5, 3.7, 3.9 ; ADR 0009 (bac à sable), ADR 0011 (budgets et coûts) |

> **Complété par l'ADR 0030 (session 34)** : les accès ajoutés depuis l'interface sont posés dans LiteLLM par son API, sans fichier ni redémarrage. La configuration par fichier décrite au § 2 continue pour les installations existantes.

## Contexte

La passerelle LLM est le seul composant qui détient les clés d'API (§ 3.2). Chaque passe reçoit une clé virtuelle plafonnée, révoquée à la fin ; la passerelle mesure jetons et coûts, que Cadence enregistre dans `cout` (§ 3.9). La règle « Ne pas réinventer » (`CLAUDE.md`) impose LiteLLM pour la passerelle et le comptage, Temporal pour toute attente ou reprise, et la réutilisation des budgets de la session 08.

## Décisions

### 1. LiteLLM 1.112.3, image officielle épinglée

Image `ghcr.io/berriai/litellm:v1.112.3@sha256:316c6ca0…85799` : dernière version stable sur PyPI et sur le registre officiel le 2026-12-08 (la même empreinte est publiée sur Docker Hub sous `litellm/litellm:1.112.3`). Depuis la 1.111.0, l'image standard tourne sans root (uid 65532), d'après la page « Docker quick start » de la documentation. LiteLLM n'est **pas** une dépendance Python de Cadence : Cadence ne parle qu'à son API d'administration, par HTTP (`httpx`, déjà présent par githubkit, devenu dépendance explicite).

Service `passerelle-llm` du compose de développement, profil `passerelle` (`make passerelle-up`, image de plus de 3 Go : elle ne ralentit pas `make infra-up`). Sa base `litellm` est sur le même PostgreSQL (bases séparées, § 3.2), créée si elle manque par une tâche ponctuelle `passerelle-llm-base` (`psql`, idempotente) : LiteLLM ne crée pas sa base (constaté : « database "…" does not exist »), et les scripts d'initialisation de l'image postgres ne jouent qu'au premier démarrage d'un volume. Sans clé maîtresse, le conteneur refuse de démarrer (code 2) : LiteLLM tournerait sinon sans authentification. `LITELLM_LOCAL_MODEL_COST_MAP=True` : aucune lecture de la table de prix distante de LiteLLM (constaté : tentative vers `raw.githubusercontent.com` au démarrage sinon).

### 2. Configuration générée depuis les accès `cle_api` et la grille

`uv run cadence-passerelle configurer --sortie <fichier>` lit les accès `cle_api` de tous les projets et la grille tarifaire, et écrit `model_list` (code pur : `passerelle.regles.generer_configuration`) :

- nom public d'un modèle : `<accès>/<modèle>` ; deux accès qui servent le même modèle restent deux entrées (jamais réparties l'une sur l'autre) ; un même accès déclaré dans deux projets donne une seule entrée ;
- route : `mistral/<modèle>` ou `openrouter/<modèle>` (préfixes de `litellm.types.utils.LlmProviders`) ; tout autre fournisseur est refusé, sauf route explicite (`--route faux=openai@http://…` pour le faux fournisseur des tests) ;
- clé d'API : référence `os.environ/CADENCE_PASSERELLE_CLE_<ACCÈS>` ; la commande affiche les **noms** des variables à fournir, jamais de valeur ; les valeurs arrivent dans le conteneur par un fichier hors dépôt (`CADENCE_PASSERELLE_FICHIER_CLES`) ;
- tarifs : `input_cost_per_token` et `output_cost_per_token` de chaque modèle, tirés de la grille (euros par million ÷ 10⁶). La passerelle compte et plafonne donc **en euros, avec la grille de Cadence**, jamais avec sa propre table de prix (en dollars). Un modèle sans tarif d'entrée et de sortie dans la grille est refusé (code 1) : un tarif ne se devine pas.

### 3. Clé virtuelle d'une passe

`PasseWorkflow` appelle `ouvrir_cle_passe` avant de lancer l'agent. Une clé n'est créée que si le modèle de la passe relève d'un accès `cle_api` du projet et qu'une passerelle est configurée (`CADENCE_PASSERELLE_URL`, `_CLE_MAITRE`, `_SEL_CLES`, toutes ou aucune) ; sinon rien ne change (agents simulés, abonnements).

| Propriété | Réglage (`POST /key/generate`) |
| --- | --- |
| Valeur | `cle_de_passe(sel, passe_id)` : `sk-cadence-` + HMAC-SHA256 (bibliothèque standard) du sel et de l'identifiant de passe. Dérivée, jamais stockée ni rendue par une activité : elle n'est ni en base ni dans l'historique Temporal. L'adaptateur du moteur neutre (session 19) la recalcule pour la confier au proxy de sortie (ADR 0009). |
| Alias | `cadence-passe-<passe_id>` |
| Modèles | le seul modèle de la passe (`<accès>/<modèle>`) |
| Budget | `max_budget` = le plus petit du plafond de la passe (`projet.plafond_passe_eur`) et de la marge de l'enveloppe la plus serrée au lancement (plafond moins consommé, transmise par le créneau) ; aucun si aucun plafond ne s'applique (ADR 0011) |
| Fenêtre de comptage | `budget_limits: [{max_budget, budget_duration: "30d"}]` : donne le compteur de dépense **en temps réel** (`budget_limits_usage`) ; sans budget, limite de comptage très haute (le seul rôle est de compter) |
| Durée | durée maximale de la passe + 1 h (`duration`) : filet si la révocation n'a pas pu se faire |
| Type | `llm_api` (routes d'inférence seulement) |

Idempotence (reprises Temporal) : la clé étant dérivée, une seconde ouverture la retrouve par son empreinte (`GET /key/info`) ; une clé déjà révoquée ou supprimée n'est **jamais recréée** (erreur non relançable). Un refus de la passerelle clôt la passe en échec technique (RG-06), sans lancer l'agent.

LiteLLM refuse tout appel d'une clé dont la dépense a atteint `max_budget` (HTTP 422, `budget_exceeded`). Constaté : l'appel qui franchit le budget passe (la vérification précède l'appel), les suivants sont refusés. Pendant la passe, si un plafond de passe est réglé, `PasseWorkflow` relit la dépense de la clé (`depense_cle_passe`, compteur temps réel) à chaque observation et arrête l'agent au-delà (même règle qu'en session 08).

### 4. Révocation en fin de passe, quelle que soit l'issue

Avant toute clôture (fin, échec technique, délai, plafond, abandon), et dans un bloc `finally` pour une erreur imprévue, `revoquer_cle_passe` **bloque** la clé (`POST /key/block`) : tout appel est refusé aussitôt (401 « Key is blocked », constaté). La clé est ensuite **supprimée** (`POST /key/delete`) par `mesurer_cle_passe`, une fois la mesure faite. L'ordre compte : le compteur temps réel n'est lisible que tant que la clé existe (constaté : `budget_limits_usage` absent après suppression). Révoquer ou supprimer une clé absente n'est pas une erreur (404 traité comme fait). Événements `passerelle.cle_ouverte` et `passerelle.cle_revoquee` au journal.

### 5. Coût mesuré

LiteLLM écrit sa base **par lots** (`proxy_batch_write_at`, 10 s par défaut, plus un aléa d'au plus 5 s, `litellm/constants.py` et `proxy_server.py`) ; la dépense de la clé (`spend`) et le journal des appels (`/spend/logs/v2`) sont écrits par des lots distincts (constaté : journal complet alors que `spend` vaut encore 0, et l'inverse). Seul le compteur de la fenêtre de comptage est à jour à chaque appel.

Après la révocation, `PasseWorkflow` attend `Reglages.delai_mesure_passerelle` (20 s, minuterie Temporal), puis `mesurer_cle_passe` :

1. lit le journal des appels de la clé (jetons d'entrée et de sortie par appel) et son compteur temps réel ;
2. si la somme des dépenses du journal n'atteint pas le compteur (tolérance des flottants), l'activité échoue et **Temporal la relance** (`MesureIncomplete`, politique `RELANCES_MESURE`) ; passé 5 minutes réelles depuis la révocation (instant rendu par `revoquer_cle_passe`, horloge du worker, gardé dans l'historique), la mesure est rendue telle quelle et marquée `mesure_complete: false` au journal. La borne est une durée et non un nombre de tentatives : constaté en CI, dans l'environnement de test à temps simulé les relances partent sans délai réel et dix tentatives s'épuisaient avant l'écriture du lot ;
3. recalcule le coût **en `Decimal`** : jetons × tarifs de la grille (`domaine.budgets.cout_jetons`, déjà utilisé en session 08), arrondi au millionième (précision de `cout.montant_eur`). La dépense en flottants de LiteLLM ne sert que de contrôle.

La mesure remplace le coût rapporté par l'agent : `passe.cout_eur`, `passe.jetons_entree`, `passe.jetons_sortie`, ligne `cout` de source `MESURE` (même écriture idempotente qu'en session 08), y compris pour une passe en échec, arrêtée ou abandonnée.

### 6. Faux fournisseur compatible OpenAI

`backend/tests/aides/faux_fournisseur_llm.py` : serveur `http.server` (bibliothèque standard) qui répond à `/v1/chat/completions` avec des jetons déterministes (mots des messages en entrée, `max_tokens` en sortie) et garde les requêtes reçues (dont l'en-tête `Authorization`). Il tourne dans l'image LiteLLM (Python présent), sans installation ni réseau. Les tests d'intégration lancent un PostgreSQL jetable, le faux fournisseur et LiteLLM sur un réseau Docker propre ; l'image de LiteLLM est lue dans le compose, ils ne divergent jamais.

## Mécanismes écrits à la main (règle « Ne pas réinventer »)

| Mécanisme | Brique envisagée | Pourquoi |
| --- | --- | --- |
| Client de l'API d'administration (≈ 150 lignes, `httpx`) | SDK Python `litellm` | Le paquet `litellm` (serveur complet, des centaines de dépendances) n'offre pas de client typé de son API d'administration ; quatre points d'accès HTTP suffisent. |
| Dérivation de la clé (HMAC, 5 lignes) | stockage de la clé (base, coffre) | `hmac` de la bibliothèque standard ; évite tout stockage du secret et toute fuite dans l'historique Temporal. |
| Attente de la mesure | boucle de relance | Minuterie Temporal puis relances Temporal de l'activité : aucune boucle écrite ici. |
| Faux fournisseur (≈ 100 lignes) | image tierce de simulation OpenAI | Double de test déterministe sur la bibliothèque standard ; aucune image tierce à épingler et vérifier. |

## Conséquences

- Les sessions 19 (moteur neutre) et 21 (sélection) utilisent `cle_de_passe(sel, passe_id)` et `modele_passerelle(accès, modèle)` ; le domaine de la passerelle est un domaine autorisé de la passe, la clé est injectée par le proxy de sortie.
- La production (session 27) reprend le service, avec un fichier de clés hors dépôt (`chmod 600`) et la clé maîtresse du coffre.
- Le worker a besoin de la clé maîtresse (administration des clés) et du sel ; l'adaptateur d'agent n'a besoin que du sel.

## Limites connues

- Une requête déjà en cours au moment du blocage peut se terminer et être facturée après la mesure si elle finit au-delà de la minuterie et des relances : son coût resterait alors hors de `cout` (la dépense de LiteLLM le garde).
- Le dernier appel d'une passe peut dépasser son budget (vérification avant l'appel, § 3) : le dépassement est borné par le coût d'un appel.
- La fenêtre de comptage de 30 jours se cale sur le 1er du mois (documentation de `/key/info`) : une passe à cheval sur deux mois voit son compteur repartir de zéro ; le plafond `max_budget`, lui, reste global.

## Non vérifié

- Essai réel avec Mistral Studio et OpenRouter (jalon H03 non levé) : routes `mistral/…` et `openrouter/…`, comptage des jetons renvoyés par ces fournisseurs, comportement de `drop_params` non réglé.
- Tarifs réels des modèles : aucun relevé ; la grille livrée n'en contient pas (session 21).
- Charge : nombre de clés et volume du journal des dépenses de LiteLLM sur un long projet.
