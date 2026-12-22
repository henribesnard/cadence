# Rapport de fin de session — Correction transverse : réserves de l'interface du pilote réel (S-26)

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-interface-reserves.md` |
| Type | Correction transverse, passes 1 et 2 |
| Date | 2026-12-22 |
| Agent | Claude Code (Claude Opus), session cloud lancée par la session parente |
| Environnement | `CLOUD` (Docker local pour PostgreSQL, Temporal et Mailpit) |
| Secrets utilisés | aucun |
| Branche | `session/correction-interface-reserves` |
| Commit de départ | `c50e271` (main après la fusion de #37) |
| Dernier commit | voir la PR |
| PR | voir le journal de `ROADMAP.md` |
| Durée approximative | 1 h 30 (passe 1), 1 h 30 (passe 2) |

## État à la fin de la session

**Passe 2** (après la fusion de #35, `main` intégré par une fusion normale) : R9 corrigée (champs des passes lus sans déduction, passes du planificateur sur l'écran du plan). Les réserves R3, R5 et R6 de la recette n° 2 de #35 sont corrigées, chacune dans son commit et avec un test qui échoue sur l'ancien code. R4 de #35 est reportée : elle demande de changer ce que les workflows transmettent. L'échec intermittent du redémarrage du worker est analysé ci-dessous. Aucune commande de workflow Temporal n'est modifiée : `backend/src/cadence/pilotage/` est identique à `main`.

**Passe 1** : terminé et prêt pour la recette. Six réserves sont corrigées avec leurs tests (R1 à R5, R8). R7 est corrigée côté API sans migration. R6 est traitée côté interface : l'adresse n'est plus perdue en silence. Garder l'adresse sans abonnement demanderait une migration, ce qui est reporté avec une proposition.

## Ce qui a été fait

| Réserve | Correction | Test |
| --- | --- | --- |
| **R1** — plan figé après « Lancer la planification » | Le flux SSE (`web/src/donnees/temps-reel.ts`) écoute désormais `humain.planification.lancee`, les huit `planification.*`, les huit `plan.*` et `modele.*`. Chaque étape relit le plan courant, le projet et la liste des projets, puisque l'état du projet change. `plan.importe` et `plan.approuve` relisent aussi les sessions et les jalons. | `e2e-api/6-pilote-reel.spec.ts` « R1 », sur l'API réelle. L'écran reste ouvert, la planification se déroule côté serveur et l'écran passe seul à « En préparation », puis à la critique, puis à « Proposé, à approuver ». Une marque posée sur `window` prouve qu'il n'y a pas eu de rechargement. Sur le code d'avant la correction, le test **échoue** : « En préparation » n'apparaît jamais (constaté dans cette session). Unitaires : `conversion.test.ts`, invalidations par type. |
| **R2** — lien hors du cadre à 390 px | Le libellé passe à la ligne (`whitespace-normal`, `max-w-full`, `shrink`) au lieu de sortir du cadre. | `connexion.setup.ts` mesure la boîte du lien dans celle du volet à 390 px. Le test échouait avant la correction (29 px de trop, comme constaté en recette). Capture `00-second-facteur--clair--390`. |
| **R3** — événements de planification bruts | Une phrase pour chaque étape : démarrée, critique rendue (manques, contradictions, hypothèses, questions bloquantes), critique illisible, suspendue, reprise, plan demandé, relancée, abandonnée, contrôle (valide ou refusé), proposé (sessions, n° de PR), importé, rejeté, approbation refusée, sessions en attente, modification transmise, lancement différé. | `conversion.test.ts` : phrases exactes, accords compris. La règle existante « chaque type écouté a une phrase » couvre désormais ces types. Le test e2e R1 vérifie aussi qu'aucune ligne « Événement « plan.… » » ne reste dans le Journal. |
| **R4** — impasse « Déclarer un accès » sans projet | Sans projet, Agents et modèles n'envoie plus vers des réglages absents. Le bouton « Exclure ou imposer un modèle » est retiré. Le catalogue vide explique que les accès se déclarent dans un projet et propose « Créer un projet ». | `6-pilote-reel.spec.ts` « I8 », avec la liste d'agents vide simulée en plus de la liste des projets. |
| **R5** — texte contradictoire de Réglages | « …se règlent pour chaque projet, une fois celui-ci créé. Vos notifications, elles, valent pour tous vos projets : réglez-les dès maintenant ci-dessous. » | `pilote-reel.test.ts` et `6-pilote-reel.spec.ts` « I8 ». |
| **R8** — `modele.aucun_candidat` ignoré | Reproduit d'abord : la commande `choix … --aucun` du serveur de test applique la règle de sélection du domaine (`choisir_modele`) à un catalogue exclu, puis journalise son `AucunCandidat` comme `SessionWorkflow`. La fiche affichait alors « Non renseigné » ou le modèle de la dernière passe. Désormais, `versChoixModele` rend le choix sans candidat. La fiche affiche « Aucun modèle disponible », sa raison et ce qui est attendu du porteur. La liste affiche « Aucun modèle disponible ». Aucun modèle précédent n'est montré. | `6-pilote-reel.spec.ts` « R8 » : échouait avant la correction, passe maintenant. `pilote-reel.test.ts`. Capture `67-aucun-modele-disponible`. |
| **R7** — deux projets sur un même dépôt | `POST /projets` répond 409 si le dépôt, casse ignorée, porte déjà un projet de l'organisation : « Le dépôt … est déjà piloté par le projet « … » : un dépôt ne porte qu'un projet. » Spécification § 1.2 : un projet = un dépôt. Deux projets écriraient les mêmes branches (`plan/v1`, `session/NN-…`). Le message s'affiche tel quel dans l'écran Nouveau projet (« Création refusée : … »). | `tests/integration/api/test_routes.py::test_un_depot_ne_porte_qu_un_projet`. |
| **R6** — adresse perdue sans case Courriel | L'API ne garde l'adresse que sur un abonnement par courriel. L'interface refuse donc l'enregistrement avec « Cochez au moins une catégorie dans la colonne Courriel, ou videz le champ… ». C'est le cas dans les Réglages d'un projet comme dans ceux d'un compte sans projet. L'adresse enregistrée reste en place. | `pilote-reel.test.ts` (`erreurCourriel`) ; `5-reglages.spec.ts` (refus affiché, adresse relue après rechargement). |

### Passe 2 : R9 et réserves de la recette n° 2 de #35

| Réserve | Correction | Test |
| --- | --- | --- |
| **R9** — champs des passes ignorés ou déduits | `versPasse` lit `agent_id`, `adaptateur`, `acces`, `consommation` et `unite_consommation` tels que l'API les publie. L'agent n'est plus déduit du nom du modèle : deux entrées du catalogue peuvent partager un modèle. La carte de passe affiche l'adaptateur publié, le modèle et l'accès. Pour un accès par abonnement, elle affiche la consommation (« 0,42 $ indicatifs (rapportés par la CLI) ») au lieu d'un coût nul en euros. `PlanDetail.passes` est lu : l'écran du plan montre les passes du planificateur (section « Passes du planificateur »), y compris un motif d'échec. Une passe du planificateur affiche « Terminée » et non « PR prête ». `passe.*` relit aussi le plan courant. | `conversion.test.ts` : lecture directe et absence de déduction. Ce test remplace l'ancien « retrouve l'agent d'une passe par son modèle », qui décrivait le défaut (voir « Écarts »). `plan.test.ts` : passes du plan. Invalidations `passe.*`. Test e2e R1, sur l'API réelle : deux vraies passes du planificateur, ouvertes et closes par les activités de production (`ouvrir_passe`, `clore_passe`), l'une par abonnement, l'autre par clé. L'écran affiche adaptateur, modèle, accès, consommation ou coût. Capture `68`. |
| **R6 de #35** (prioritaire) — tests de planification instables | Le workflow écrit `PROPOSE` en base par une activité, *puis* passe en phase `PROPOSEE` et ouvre l'escalade « Validation du plan ». Cinq tests lisaient l'escalade, interrogeaient la phase ou approuvaient dès l'état en base : le scénario complet, l'approbation par l'API après une question, le plan modifié refusé à l'approbation, le scénario « mi-parcours » du changement de spécification et le projet créé par l'API (`test_adaptateur_api.py`). Nouvelle attente bornée `plan_propose_et_validation_ouverte` (`tests/aides/pilotage.py`). Aucune assertion n'est retirée. Les autres lectures après `PROPOSE` n'annulent que le workflow, ou attendaient déjà l'escalade. | Contre-épreuve locale, non poussée : une seconde d'attente ajoutée dans `PlanificationWorkflow` avant la phase `PROPOSEE`. Les anciens tests échouent alors 5 fois (dont « Aucun plan proposé à approuver : la planification est en cours ») ; les nouveaux passent 20 sur 20. Retard retiré, le scénario complet seul passe **30 sur 30**. |
| **R3 de #35** — justification « Plus chers » inexacte | À coût attendu égal, un modèle de niveau plus faible reçoit le motif `MOINS_BON_NIVEAU`, avec « même coût attendu (…), niveau N < M ». Il apparaît sous « Écartés » et non sous « Plus chers ». Le choix ne change pas. | `test_selection.py::test_meme_cout_niveau_plus_faible_n_est_pas_plus_cher` : échoue sur l'ancien code. |
| **R5 de #35** — mot de passe de développement non encodé | `Makefile` : utilisateur et mot de passe passent par une fonction make qui encode `%`, `@`, `/`, `:`, `?`, `#`, `[` et `]`. SQLAlchemy décode ces séquences en lisant l'URL. | `test_makefile.py::test_mot_de_passe_encode_dans_l_adresse` : la valeur fictive `a/b@c:d%e?f#g[h]` est relue à l'identique par `make_url`. Le test échoue sur l'ancien `Makefile`. |
| **R4 de #35** — `passe.agent_id` vide sur un catalogue ambigu | **Reportée.** L'activité `ouvrir_passe` ne reçoit que le modèle et l'adaptateur (`OuverturePasse`). Pour départager deux lignes qui ne diffèrent que par le fournisseur ou le type d'accès, il faut une donnée de plus. Le fournisseur et le type d'accès retenus devraient donc être transmis par `SessionWorkflow` et `PlanificationWorkflow` à `PasseWorkflow`. C'est un changement des données que les workflows transmettent, exclu tant que le projet du porteur attend une escalade. Le journal `modele.choisi` porte l'accès retenu, mais ni le fournisseur ni le type d'accès : le relire depuis l'activité serait une déduction fragile. Sans `agent_id`, l'interface montre désormais l'adaptateur et l'accès publiés par l'API (R9), donc l'information reste visible. **Proposition** : ajouter `fournisseur` et `type_acces` optionnels à `OuverturePasse`, renseignés depuis `ChoixModele`, avec un test de rejeu des historiques du dépôt. À faire dans une session où les workflows peuvent changer, après la passe 4 de S-26. | — |

### Échec intermittent de `test_redemarrage_du_worker_pendant_une_passe` (`httpx.ReadError`)

Enquête brève : l'échec relève vraisemblablement de l'outillage du test, pas d'un défaut du produit.

- La requête a échoué au niveau du transport, pendant `GET /projets/{id}/journal`, la route publique en lecture du journal. L'erreur est survenue dans la première attente du test, avant l'arrêt du worker. Elle ne vient pas d'un statut HTTP d'erreur.
- La pile du test fait tourner l'API (uvicorn), le client `httpx` et le worker dans **la même boucle d'événements**. uvicorn ferme une connexion gardée ouverte après 5 secondes d'inactivité (valeur par défaut). Si la boucle est bloquée assez longtemps pendant les relances du test, le serveur peut fermer la connexion au moment où le client la réutilise : c'est la course classique du « keep-alive ». `httpx` ne relance pas une requête après un `ReadError`. Hypothèse cohérente avec le symptôme, **non vérifiée** : la CI n'a laissé aucune trace côté serveur.
- Fréquence : sur les 26 derniers passages du job `bout-en-bout` du dépôt, c'est le **seul** échec. En local, 8 lancements isolés du test ont réussi 8 fois.
- Aucun code touché par cette PR n'intervient : le pilotage, le journal et la pile de test sont inchangés.
- **Proposition**, si l'échec se reproduit : dans `tests/bout_en_bout/pile.py`, donner à uvicorn un `timeout_keep_alive` supérieur au délai d'attente du test, ou relancer une lecture `GET` sur `httpx.ReadError`. Ce n'est pas fait ici, faute de reproduction.

### Changements d'API (à signaler à la session parallèle, PR #35)

- `POST /projets` : nouveau refus 409 (R7). Le schéma ne change pas, seule la description OpenAPI change. Pas de migration.
- Aucune autre route ni aucun schéma ne change. Le calcul de l'arbre fusionné avec la tête actuelle de la #35 (`git merge-tree`) ne montre aucun conflit.

### Outillage de test

- `tests/aides/serveur_e2e.py` :
  - `planifier <projet_id> --pause s` déroule les **activités de production** de la planification (`ouvrir_planification`, `lire_critique`, `verifier_plan`, `changer_etat_planification`). La critique et le plan viennent du planificateur simulé, sur un faux dépôt. Seuls l'agent et GitHub sont simulés.
  - `choix … --aucun` journalise un `AucunCandidat` calculé par la règle du domaine.
- `planifier` (passe 2) ouvre et clôt aussi les deux passes du planificateur par les activités du pilotage (`ouvrir_passe`, `clore_passe`), avec leur entrée du catalogue et leur accès, l'un par abonnement et l'autre par clé.
- `e2e-api/outils.ts` : `cote_serveur_en_fond`, la même commande sans bloquer le test, pour que la page reçoive le flux SSE pendant ce temps.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| R1 en direct, test sur l'API réelle qui échoue sur le code actuel | ✅ | Test R1 : échec constaté avant la correction, réussite après. API réelle, activités de production. |
| R2, R3, R4, R5, R8 | ✅ | Voir le tableau ci-dessus. R2 et R8 ont été vus échouer avant leur correction. |
| R6, R7 : petits et sans migration, sinon reportés | ✅ / partiel | R7 corrigée. Pour R6, refus expliqué dans l'interface ; la conservation de l'adresse est reportée (voir ci-dessous). |
| Accessibilité, captures | ✅ | axe-core sans violation sur les captures 00 (390 px), 62, 63, 67 et 68, en clair et sombre. |
| Pas de régression | ✅ | Passe 1 : lint, typecheck, Vitest 149/149, build, maquettes 67/67, e2e-api 76/76. Passe 2 : Vitest 152/152, build, maquettes et e2e-api complets (voir la PR), tests unitaires du backend (1 356), tests de pilotage concernés, ruff, mypy, lint-imports. |
| R9 et réserves de #35 (passe 2) | ✅ / R4 reportée | Tableau « Passe 2 ». Aucune commande de workflow modifiée. |
| Aucune valeur ressemblant à un secret | ✅ | gitleaks 8.30.1 (binaire officiel, somme vérifiée) avant chaque commit : aucune fuite. |

## Écarts par rapport au prompt de session

- **R6, report partiel.** Pour garder une adresse sans abonnement par courriel, il faut la stocker ailleurs que dans `abonnement_notif.cible`, par exemple dans une colonne `courriel` de `utilisateur`. Cela demande une migration Alembic, exclue de cette session. **Proposition** : ajouter `utilisateur.courriel` (nullable), le lire et l'écrire dans `/moi/notifications`, garder `cible` pour l'envoi. L'interface n'aura alors plus besoin du refus. En attendant, la perte silencieuse est remplacée par un refus expliqué.
- **Test existant remplacé (passe 2).** Dans `src/donnees/conversion.test.ts`, « retrouve l'agent d'une passe par son modèle » vérifiait la déduction de l'agent par le nom du modèle. C'est exactement ce que R9 retire. Il est remplacé par deux tests plus stricts : lecture directe de tous les champs, et aucune déduction quand l'API ne publie pas `agent_id`. Les assertions sur le verdict sont gardées.
- **R4 de #35 reportée** (voir « Passe 2 ») : elle demande de changer les données transmises par les workflows.
- **Test existant modifié.** Dans `src/donnees/pilote-reel.test.ts`, l'assertion `versChoixModele({ modele: null }) → null` décrivait exactement le défaut R8. Elle est remplacée par l'attente correcte, qui est plus stricte : choix rendu avec `aucun_candidat`. Aucun test n'est désactivé ni affaibli.

## Non vérifié / hypothèses

- R7 : la vérification se fait dans la route, sans contrainte d'unicité en base. Deux créations simultanées sur le même dépôt pourraient encore passer. Une contrainte unique, sur `lower(depot)` par organisation, demanderait une migration : c'est une suite proposée.
- R7 : un projet terminé bloque aussi son dépôt. C'est un choix prudent ; un projet suivant sur le même dépôt est une décision produit à prendre.
- R9 : `PasseLue` ne publie pas `plan_id`, seul `PasseDetail` le fait, et l'interface ne lit pas ce dernier. Les passes du planificateur sont rattachées au plan par `PlanDetail.passes`.
- Cause de l'échec intermittent du redémarrage du worker : hypothèse argumentée, non reproduite.
- R1 : vérifié avec les activités de production pilotées par le serveur de test, pas avec le worker Temporal et un agent réel. La passe 4 de S-26 le montrera sur la vraie pile.

## Problèmes rencontrés

- Passe 2 : le démon Docker s'était arrêté et a été relancé. Le test `test_adaptateur_api.py` exige `gitleaks` et `osv-scanner` dans le PATH, comme en CI : `osv-scanner` 2.7.1 a été installé depuis la publication officielle, avec l'empreinte vérifiée contre celle de la CI.
- L'infrastructure Docker s'était arrêtée entre deux sessions : relancée avec `make infra-up` et `make migrer`.
- Le premier essai du test R1 voyait « En préparation » sur le code d'avant la correction. Le plan était relu à l'ouverture du flux SSE, qui se produisait après le début de la planification. Le test attend désormais l'ouverture du flux avant de lancer la planification, ce qui le rend déterministe. Il échoue alors bien sur le code d'avant la correction.

- CI, premier passage : `bout-en-bout` a échoué sur `test_redemarrage_du_worker_pendant_une_passe`, avec `httpx.ReadError` à la première lecture du journal pendant l'attente d'une passe en cours (`pile.py:388`, avant tout redémarrage du worker). Vraisemblablement, le serveur API de la pile a coupé une connexion gardée ouverte (« keep-alive », hypothèse non vérifiée) ; aucun code touché par cette PR n'intervient (pilotage, journal et `GET /journal` inchangés). Les sept autres scénarios et tous les autres jobs étaient verts. Le job a été relancé une fois sur le même commit, sans rien modifier ; la CI du dernier commit fait foi (voir le journal). Suite proposée : rendre le client HTTP de la pile tolérant à une connexion fermée (nouvelle tentative sur `ReadError` pour les lectures), si le défaut se reproduit.

## Prochaine étape

Lancer la recette `sessions/correction-interface-reserves.recette.md` sur la PR de cette branche. Suites proposées :

1. `utilisateur.courriel`, migration (R6 complet).
2. Contrainte unique sur le dépôt par organisation, migration (R7 sans course possible).
3. Décider si un projet terminé libère son dépôt.
4. R4 de #35 : `fournisseur` et `type_acces` dans `OuverturePasse`, avec un rejeu des historiques (session où les workflows peuvent changer).
5. Si l'échec du redémarrage du worker se reproduit : `timeout_keep_alive` ou relance de lecture dans `tests/bout_en_bout/pile.py`.
