# ADR 0007 — Workflows de pilotage, agent simulé et tests en temps simulé

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 06, en attente de recette) |
| Date | 2026-12-07 |
| Date de vérification | 2026-12-07 (SDK `temporalio` 1.37.0 installé, aucune nouvelle dépendance) |
| Contexte | `spec/SPECIFICATION.md` § 2.2, 2.4, 2.5, 3.4, 3.5, 3.13 ; ADR 0002 |

## Contexte

La session 06 fait piloter un projet de bout en bout par Temporal, avec l'adaptateur `simule`, en appliquant la machine à états (session 04) et l'ordonnancement pur du domaine. La règle « Ne pas réinventer » (`CLAUDE.md`) impose que toute l'orchestration durable passe par Temporal : workflows, activités, minuteries, signaux, requêtes, reprises.

## Décisions

### 1. Trois workflows, des identifiants déterministes

| Workflow | Identifiant | Rôle |
| --- | --- | --- |
| `ProjetWorkflow` | `projet-{projet}` | Lit le plan (activité), démarre un `SessionWorkflow` enfant par session non finale, fait tourner la boucle d'ordonnancement du domaine (`ordonnancer`) à chaque changement et au moins toutes les 5 minutes (minuterie de `wait_condition`). |
| `SessionWorkflow` | `session-{projet}-{numero}` | Garde la `Session` du domaine, applique la table de transitions à chaque événement, exécute les actions rendues (activités, passes enfants, escalades). |
| `PasseWorkflow` | `passe-{projet}-{numero}-{n}` | Lance l'agent, le suit jusqu'à la fin ou au délai maximal, l'annule si besoin, lit son résultat et les faits du dépôt. |

Le workflow ne décide rien : les décisions sont dans `cadence.domaine` (table, gardes, ordonnancement) et dans `cadence.pilotage.regles` (choix d'agent provisoire, traduction des faits en événement), testés unitairement.

### 2. Événements d'une session : signaux et résultat des passes enfants

Signaux de `SessionWorkflow` : `dependances_evaluees`, `creneau_libre` (envoyés par le projet), `reponse_humaine`, `abandon`, `blocage` (changement de spécification), `ci_changee`. Requêtes : `vue`, `historique`, `agents_ayant_touche`. Le projet reçoit `session_changee` après chaque événement traité, et `interrupteur_arret`.

**Écart à la spécification (§ 3.4)** : la fin d'une passe n'arrive pas par des signaux `passe_terminee` / `verdict` mais par le **résultat du workflow enfant** `PasseWorkflow`. C'est plus sûr (le résultat est rattaché à la passe qui l'a produit, sans risque de signal orphelin) et tout aussi durable. Un résultat d'une passe déjà arrêtée (abandon, blocage) est écarté et journalisé (`passe.resultat_ignore`). Les signaux de la spécification restent l'entrée des faits externes (session 14 : webhooks GitHub → signaux).

Depuis l'ADR 0025, un projet ou une session de longue durée renouvelle son historique (`continue_as_new`). Le résultat d'un enfant démarré avant un renouvellement n'arrive plus au parent : l'enfant dit sa fin par le signal `enfant_clos`, et le parent relit la base.

Les événements reçus sont rangés dans une liste en mémoire du workflow et traités un par un (`workflow.wait_condition`). C'est le schéma ordinaire de traitement des signaux dans un workflow Temporal (l'état est reconstruit par rejeu de l'historique), pas une file d'attente externe.

### 3. Suivi d'une passe : activité courte à battements de cœur et minuterie durable

`PasseWorkflow` appelle `suivre_passe` (activité qui observe l'agent pendant au plus `fenetre_suivi`, en envoyant des battements de cœur, `heartbeat_timeout` = `battement_max`), puis attend `intervalle_suivi` par une minuterie (`workflow.sleep`) avant d'observer de nouveau ; il s'arrête au délai maximal (RG-06, 3 h par défaut), calculé sur `workflow.now()`. On n'a pas retenu une seule activité longue de 3 h pour trois raisons :

- **constaté** sur le serveur de test du SDK 1.37.0 : il ne saute pas le temps tant qu'une activité est en cours (un essai d'activité à battements de cœur avec `schedule_to_close_timeout` de 3 h n'a pas expiré en 120 s réelles) ; le délai de 3 h ne serait pas testable en temps simulé ;
- le délai maximal reste une minuterie durable de Temporal, qui survit au redémarrage du worker ;
- une reprise ne relance jamais l'agent : `demarrer` est idempotent par `passe_id` (contrat de `AdaptateurAgent`), et une fois l'activité `demarrer_passe` terminée, son résultat est dans l'historique.

Toutes les relances sont celles de Temporal (`RetryPolicy`, intervalle plafonné à 1 minute). Les relances **métier** (RG-06 : relancer après un échec technique, changer d'agent, escalader) sont décidées par la table d'états ; l'échec d'un agent est une valeur (`EtatPasse.ECHEC`), pas une exception relancée par Temporal. Une donnée introuvable lève `DonneeIntrouvable` (non relançable).

### 4. Idempotence des écritures

Les identifiants des événements, passes, escalades et décisions sont des UUID v7 calculés **dans le workflow** à partir de `workflow.now()`, `workflow.random()` et d'un compteur propre au workflow (`persistance.identifiants.uuid7_depuis`, `pilotage.journal.nouvel_id`). Un rejeu redonne les mêmes identifiants ; les activités insèrent avec `ON CONFLICT DO NOTHING` et les mises à jour posent des valeurs absolues. Une activité rejouée n'écrit donc jamais deux fois (test `test_ecritures_idempotentes`). Chaque transition écrit l'état de la session et son événement `session.transition` dans une même transaction ; l'ouverture et la clôture d'une passe écrivent aussi `passe.lancee` / `passe.terminee` dans leur transaction.

### 5. Convertisseur de données

`temporalio.contrib.pydantic.pydantic_data_converter` (fourni par le SDK) : il sérialise les dataclasses du domaine et du pilotage avec `Decimal`, `UUID`, `datetime`, `timedelta`, énumérations, n-uplets et ensembles. Le client (`worker.connecter`) et les environnements de test l'utilisent.

### 6. Ordonnancement : créneau accordé et zones de fichiers

Le projet considère qu'une session à qui il vient d'envoyer un signal est « en attente » jusqu'à son rapport : elle ne reçoit pas d'autre signal, un créneau accordé compte comme occupé et, si la session était `PRETE`, elle est présentée au domaine comme `EN_DEVELOPPEMENT` (sa zone de fichiers est occupée). Sans cette projection, deux sessions aux zones recouvrantes pouvaient partir ensemble entre deux rapports (défaut constaté pendant le développement, corrigé et couvert par le test du projet jouet).

**Priorité d'un tour à l'autre** (correction transverse « stabilité du pilotage ») : une session dont la prévision change pendant un tour (signal de fin de passe reçu entre la lecture des budgets et la décision) n'a pas encore d'estimation et ne part pas (RG-07). Elle garde alors son créneau et, si elle est `PRETE`, sa zone : une session moins prioritaire ne les prend pas, et le tour suivant, immédiat, la lance (`domaine.ordonnancement.ordonnancer`, § 2.4 étapes 2 et 3). C'était la cause de l'instabilité de `test_budgets` (S-08).

### 7. Faits du dépôt et agent simulé

- `cadence.github.faux_depot.FauxDepot` : dépôt en mémoire du processus du worker (branches, commits, PR, CI, nombre de tests, conflit). Il sera remplacé par le client GitHub App (session 14). Il ne survit pas à l'arrêt du processus.
- `cadence.adaptateurs.simule.AdaptateurSimule` : implémente `AdaptateurAgent` ; le scénario fixe le comportement par (session, type de passe, rang) : succès, réserves, refus, blocage, échec technique, délai, CI rouge, recette qui pousse du code, conflit ou CI rouge après la recette.
- Pour RG-09, les fichiers contrôlés à la fin d'une passe de développement sont ceux de la PR **sans** le rapport de recette de la session, que l'agent de recette y pousse légitimement.
- Un agent de recette qui a poussé du code (RG-03) est ajouté aux agents ayant touché à la session : la recette suivante est confiée à un autre (RG-02).
- Choix d'agent provisoire (`regles.choisir_agent`) : premier développeur, le suivant après deux échecs ; premier recetteur n'ayant pas touché à la session. La sélection d'après le catalogue arrive en session 21.

### 8. Arrêt du worker

`creer_worker` fixe `graceful_shutdown_timeout` à 10 s : sur SIGTERM, les activités courtes en cours se terminent avant l'arrêt. Après un arrêt brutal, Temporal les reprend à l'expiration de leur délai d'exécution (1 minute) ou de battement de cœur.

### 9. Mode de test (suite de l'ADR 0002)

| Besoin | Outil retenu |
| --- | --- |
| Projet jouet, scénarios d'exception, délai de 3 h, minuteries de 5 min | `WorkflowEnvironment.start_time_skipping()` (serveur de test du SDK, temps simulé) |
| Déterminisme | `temporalio.worker.Replayer` : tous les historiques du projet jouet (projet, sessions, passes) sont rejoués |
| Redémarrage du worker | Serveur de développement du compose (vrai serveur), worker arrêté puis recréé |
| Activités isolées (battements de cœur) | `temporalio.testing.ActivityEnvironment` |

- `start_time_skipping()` (v1) plutôt que `start_time_skipping_v2()` : la v2 est marquée « experimental and unstable » dans le SDK 1.37.0 ; la v1 suffit (signaux, enfants, minuteries, requêtes). Le binaire du serveur de test est téléchargé au premier usage depuis `https://temporal.download/` (vu dans le module natif du SDK) puis gardé dans le répertoire temporaire ; la CI et l'environnement cloud y ont accès.
- **Constaté** : après l'arrêt d'un worker, le serveur de test ne rend pas au nouveau worker les tâches de workflow de la file « collante » de l'ancien (requête bloquée 30 s). Les tests de redémarrage tournent donc sur le vrai serveur de développement, comme le test de reprise de la session 02.

### 10. Fermeture d'une session et annulation de sa passe (correction transverse « stabilité du pilotage »)

Réserve R1 de la recette S-19 : `SessionWorkflow` démarrait `PasseWorkflow` sans `parent_close_policy`, donc avec `TERMINATE` (valeur par défaut du SDK `temporalio` 1.37.0, `workflow/_workflow_ops.py`). Une session fermée avant sa passe la faisait tuer sans nettoyage. Corrections, toutes sur les mécanismes de Temporal :

- **`parent_close_policy=REQUEST_CANCEL`** pour les passes : si la session se ferme (terminée, en échec, finie avant l'annulation de sa passe), le serveur demande l'annulation de la passe. Vérifié contre le vrai serveur (compose) ; le serveur de test à temps contrôlé du SDK n'applique pas cette politique (essai hors dépôt : l'enfant y reste en cours), d'où `test_fermeture_session.py` sur le serveur de développement.
- **Nettoyage quelle que soit la phase** : une annulation reçue pendant une activité remonte en `ActivityError` (cause `CancelledError`), pas en `asyncio.CancelledError` ; `PasseWorkflow` la reconnaît par `temporalio.exceptions.is_cancelled_exception` (aide du SDK) et, dans tous les cas, arrête l'agent lancé, clôt la passe `ANNULEE` puis révoque la clé.
- **Opérations qui créent quelque chose abritées par `asyncio.shield`** (ouverture de la passe, clé, démarrage de l'agent, clôture ; mécanisme documenté du SDK, « Asyncio Cancellation ») : une annulation reçue pendant l'une d'elles attend sa fin, pour que le nettoyage connaisse ce qu'elle a créé.
- **Observations abritées aussi** (`suivre_passe`, dépense courante) : une annulation attend la fin de l'observation en cours (au plus `fenetre_suivi`) au lieu d'annuler l'activité. Sinon, une demande d'annulation pouvait croiser une activité qui venait de finir ; le serveur de test la refuse (`ACTIVITY_UNKNOWN`) et le workflow restait bloqué (constaté : 2 échecs sur 21 de `test_scenarios.py` avant, 0 sur 40 après).
- L'attente de l'annulation par la session reste celle du SDK : `ChildWorkflowCancellationType.WAIT_CANCELLATION_COMPLETED` (valeur par défaut), la session attend la fin de sa passe annulée avant de finir.

Déterminisme : la suite des commandes d'une passe sans annulation est inchangée ; une passe annulée émet ses activités de nettoyage dans un ordre fixe. Aucune version en production à rejouer (aucun déploiement à ce jour).

### 11. Session de réparation de `main` (RG-12, correction transverse « réparation RG-12 »)

Réserve R1 de la recette S-24 : le domaine calculait `Decision.reparation_requise`, mais `ProjetWorkflow` ne l'exploitait pas ; un `main` rouge suspendait tout, indéfiniment (`spec` § 2.4, étape 5 : « il crée une session de réparation prioritaire »). Décisions :

- **Création par `ProjetWorkflow`, dans un tour d'ordonnancement.** Quand le domaine rend `reparation_requise` (CI de `main` rouge et aucune réparation non finale), le workflow appelle l'activité idempotente `creer_session_reparation` (ligne `session` `PLANIFIEE` et événement `reparation.creee`, dans une transaction, identifiants fixés par le workflow), démarre le `SessionWorkflow` de la nouvelle session exactement comme les autres, puis refait un tour aussitôt. Aucune file ni boucle écrite à la main : la session suit le cycle normal (RG-01, créneau, développement, recette, fusion) sous Temporal.
- **Numéro `R<n>`** (`domaine.ordonnancement.numero_reparation_suivant`) : les numéros du plan sont « deux chiffres et une lettre facultative » (`MOTIF_NUMERO`), il n'y a donc aucune collision, et le numéro suffit à reconnaître une réparation (`est_reparation`) au redémarrage du projet ou d'une session, sans colonne ni migration. Le drapeau `reparation` de la `Session` du domaine et de `SessionPlan` en découle ; les gardes RG-12 existantes s'appliquent telles quelles.
- **Zone `**` pour le contrôle du périmètre seulement** (`ZONES_REPARATION`) : la panne peut être n'importe où ; les fichiers interdits restent refusés par leur propre contrôle. L'ordonnancement ne lui prête aucune zone, pour qu'elle ne soit jamais retenue par le recouvrement d'une session active.
- **Pas de fichier de session** : le plan (`sessions/`) n'est pas modifié. Les gabarits de développement, de recette et de correction donnent, pour une réparation, le périmètre « rendre la CI de `main` verte » au lieu du fichier de session (`SessionPrompt.reparation`).
- **`main` encore rouge après la fusion** : la réparation est finale, le tour suivant en crée une nouvelle (`R2`…).
- **Simulation** : la fusion d'une branche du faux dépôt ne rend `main` verte que si elle porte un correctif (`repare_main`, poussé par l'agent simulé d'une session de réparation) et que sa CI est verte.

Déterminisme : un projet dont `main` reste verte émet la même suite de commandes qu'avant. Aucune version en production à rejouer.

## Conséquences

- `uv run pytest` exige l'infrastructure locale (PostgreSQL, Temporal) et l'accès à `temporal.download` au premier lancement.
- Le job `integration` de la CI contrôle en plus une couverture d'au moins 90 % pour `cadence.pilotage` (`spec` § 3.13).
- Escalades réelles (relances 24 h / 72 h, notifications, ADR de décision) : session 07. La décision est ici consignée en base (`escalade` répondue, `decision` avec le chemin de l'ADR à écrire).

## Non vérifié

- Comportement du serveur de test (pas de saut de temps pendant une activité, file collante non réaffectée) : constaté par essai sur 1.37.0, pas lu dans une documentation.
- Disponibilité durable de `temporal.download` pour la CI : vérifiée par l'exécution de la CI de la PR seulement.
