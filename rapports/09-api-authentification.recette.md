# Rapport de recette — [S-09] API REST, authentification et flux temps réel

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/09-api-authentification.recette.md` |
| Type | Recette n° 1 |
| PR | #18 (remplace #16) |
| Commit recetté | `71fd126` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-08 |
| Agent | Claude Code (session distincte de celle du développement : oui) |
| Environnement | `CLOUD` (démon Docker lancé à la main ; Docker Hub a répondu sans 429) |
| Secrets utilisés | aucun |
| Branche | `session/09-api-authentification-v2` |
| Commit de départ | `ebb67aa` (main, passe de recette ouverte) |
| Durée approximative | 1 h 30 |
| **Verdict** | **`REFUSÉE`** |

## État à la fin de la session

Recette **REFUSÉE** pour deux défauts de sécurité bloquants sur ce point d'entrée exposé : (D1) un flux SSE ouvert continue d'émettre après le retrait du compte et après l'expiration de la session ; (D2) le blocage « 5 codes faux » du second facteur se contourne par des requêtes parallèles (17 à 18 codes faux essayés et consignés). Le reste est solide : 401 partout sans session, rôles respectés, webhook HMAC correct de bout en bout, audit en ajout seul, reprise SSE sans perte ni doublon, aucune valeur de secret renvoyée par les routes testées, CI 6/6. Les corrections sont courtes ; sept réserves mineures sont à traiter dans la même passe ou en suites.

## Commandes rejouées

Depuis l'état de la branche, base et Temporal neufs :

```bash
# Outils : uv 0.13.13 (l'environnement fournissait 0.11.32, refusé par pyproject),
# gitleaks 8.30.1 et osv-scanner 2.7.1 téléchargés, sommes SHA-256 identiques à celles de la CI.
cd backend
uv sync --frozen
make infra-up && make migrer                 # PostgreSQL, Temporal, Mailpit sains ; migration jusqu'à 0007
uv run ruff check && uv run ruff format --check   # propres (234 fichiers)
uv run mypy                                  # Success: no issues found in 173 source files
uv run lint-imports --no-cache               # 1 contrat tenu
uv run cadence-openapi --verifier            # schéma publié à jour (39 opérations)
uv run pytest --deselect tests/integration/bac_a_sable   # 1128 passed, 19 désélectionnés (bac à sable, joués en CI), couverture 95,81 %
cd ../web && pnpm install --frozen-lockfile && pnpm api:generer && git diff --exit-code -- src/api
pnpm typecheck && pnpm lint && pnpm test     # diff vide, compilation OK, 67 tests Vitest verts
gitleaks git --log-opts="origin/main..HEAD" .   # 2 commits, no leaks found
```

Essais d'attaque de la recette : un fichier de tests temporaire (non commité) copié dans `backend/tests/integration/api/` pour réutiliser les fixtures, puis supprimé. Résultats ci-dessous.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 06, 07, 08 `✅ Fusionnée` dans `ROADMAP.md` |
| Périmètre respecté | ✅ | Voir « Points à juger » 2 : `abandonner` et `POST /webhooks/github` sont au § 3.10 ; la route webhook n'est qu'un appel à `recevoir_livraison`, explicitement laissé à S-09 par le rapport de S-14 |
| CI verte, tests rejoués | ✅ | CI 6/6 verte sur `71fd126`, `mergeable_state` clean ; suite rejouée localement (hors bac à sable) |
| Aucun test désactivé | ✅ | Tests existants adaptés à la migration 0007 (révision attendue, tables, déclencheur `maj_le`), rien d'ignoré ni de supprimé |
| Aucun secret | ✅ | gitleaks propre sur les 2 commits ; recherche manuelle des motifs : valeurs factices de test seulement |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | OIDC GitHub, parcours OAuth réel, httpx2 |
| Journal de `ROADMAP.md` sur `main` complet pour la session ; la PR ne modifie pas `ROADMAP.md` (§5) | ✅ | Passe 1 présente et fidèle au rapport ; la PR ne touche ni `ROADMAP.md` ni le `README.md` |
| Aucun détail sensible d'infrastructure dans le dépôt | ✅ | Seulement `127.0.0.1` et des domaines `exemple.test` |
| `organisation_id` sur toute nouvelle table ; `evenement` en ajout seul | ✅ | `utilisateur` et `audit` portent `organisation_id` ; `audit` en ajout seul (UPDATE, DELETE, TRUNCATE refusés, vérifié) |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Parcourir l'OpenAPI et appeler chaque route avec et sans authentification | oui | ✅ | Les 39 opérations de `web/src/api/openapi.json` appelées en anonyme, en `RELECTEUR` et en `ADMIN` : 401 sur toute route métier en anonyme ; `RELECTEUR` 200 en lecture et 403 sur toute action d'administration (création, réglages, pause, reprise, arrêt d'urgence, plan, jalon, abandon, comptes, agents, audit) ; `ADMIN` 200/404/409/422 selon le cas ; **aucune 500**. Cookie forgé avec une autre clé : 401 ; cookie bien signé mais à l'étape « second facteur » : 401 |
| 2 | Couper puis rétablir la connexion SSE : reprise sans perte | oui | ✅ (mais voir D1) | `test_reprise_apres_coupure_sans_perte_ni_doublon` et `test_transaction_lente_jamais_sautee` relus et rejoués (uvicorn et PostgreSQL réels) : 4 événements écrits pendant la coupure puis 1 après, tous reçus dans l'ordre, rien en trop ; transaction lente jamais sautée |
| 3 | Tenter de lire une valeur de secret par l'API | oui | ✅ | `GET /projets/{id}/secrets` : `id`, `nom`, `domaine`, `en_tete` seulement ; `/utilisateurs` sans secret TOTP ; le secret TOTP n'est renvoyé qu'à l'inscription et n'est plus jamais relisible (`409` à une seconde inscription) ; clés de l'API dans `valeurs_secretes()` et masquées dans journal, CSV et flux. Voir R3 pour la fiche de passe |
| 4 | Chaque critère d'acceptation vérifié par la recette | oui | ✅ | Voir ci-dessous |

### Critères d'acceptation de la session

| Critère | Résultat | Preuve |
| --- | --- | --- |
| Toute route métier refuse un appel non authentifié (test paramétré sur toutes les routes) | ✅ | `test_routes_protegees.py` énumère les routes de l'application assemblée (31 métier, 8 publiques justifiées) ; recoupé par mon parcours de l'OpenAPI |
| Le client TypeScript généré compile | ✅ | `pnpm api:generer` : diff vide ; `pnpm typecheck` vert ; étape CI « Client de l'API à jour » |
| Un événement de transition arrive sur le flux SSE en moins d'une seconde en test local | ✅ | `test_transition_recue_en_moins_d_une_seconde` vert (uvicorn réel, 5 mesures) ; mes essais SSE reçoivent l'événement immédiatement |
| L'export CSV du journal respecte les filtres | ✅ | `test_export_csv_respecte_les_filtres` vert ; formules neutralisées (test unitaire) |
| CI verte ; rapport poussé ; aucun secret ni détail sensible | ✅ | CI 6/6 ; `rapports/09-api-authentification.md` présent et fidèle |

### Essais négatifs

| Essai | Résultat |
| --- | --- |
| Session expirée | ✅ refus (401) sur toute requête… ❌ mais le flux SSE déjà ouvert continue (D1) |
| Compte hors liste blanche | ✅ refusé au rappel, audité `REFUSEE` |
| Compte retiré en cours de session | ✅ 401 à la requête suivante ; ❌ flux SSE ouvert non coupé (D1) |
| Arrêt d'urgence par un `RELECTEUR` | ✅ 403, audit `REFUSEE` |
| Relecteur qui se promeut `ADMIN` (`PATCH /utilisateurs/{soi}`) | ✅ 403 |
| Rôle rétrogradé en base pendant la session | ✅ relu à la requête suivante (`/audit` 200 → 403) |
| Second facteur ou inscription sans étape GitHub | ✅ 401 |
| Réinscription d'un nouveau secret TOTP par qui a passé GitHub | ✅ 409 |
| 5 codes faux à la suite, puis le bon code, puis nouvelle connexion GitHub | ✅ 429 (bloqué 15 min) |
| 20 codes faux **en parallèle** (ASGI), 100 en parallèle (uvicorn réel) | ❌ 18 et 17 codes faux réellement essayés et consignés (D2) |
| Webhook réel (`PiloteTemporal` + Temporal local) : sans signature, signature fausse, corps altéré | ✅ 401, aucun workflow démarré |
| Webhook bien signé puis rejoué | ✅ 202 puis 200 (idempotent) ; sans secret configuré : 503 |
| Audit : `UPDATE`, `DELETE`, `TRUNCATE` | ✅ refusés par déclencheur |

## Points à juger (demandés par le pilote)

1. **Arrêt d'urgence sans interruption des passes en cours** : conforme à la lettre de la spécification. Le § 2.4 (point 5) et le § 2.7 (Réglages) définissent un « interrupteur d'arrêt » qui suspend les **lancements** ; « arrêter une passe » est une action distincte du § 2.7, absente des livrables de la session. L'écart est documenté (ADR 0014 § 1, docstring de la route, rapport) et proposé en suite. Effet identique à la pause, seul l'audit diffère : l'interface (S-11/S-12) devra le dire clairement.
2. **Routes ajoutées** : `POST /sessions/{id}/abandonner` figure au § 3.10 et au § 2.7, et passe par le signal existant `abandon` (aucune transition dans l'API). `POST /webhooks/github` figure au § 3.10 ; le rapport de S-14 laissait explicitement cette route à S-09 ; elle ne fait qu'appeler `recevoir_livraison` (vérifié de bout en bout). Dans le périmètre.
3. **Une organisation par instance** (`CADENCE_ORGANISATION_ID`) : acceptable pour la v1, toute requête filtre l'organisation, `test_isolation_entre_organisations` vert ; multi-organisation en suite (ADR 0014 § 8).
4. **Couverture avec `concurrency = ["thread", "greenlet"]`** : option documentée de coverage.py pour le code SQLAlchemy asynchrone (greenlet) ; elle mesure plus juste, elle ne masque rien. Accepté.
5. **gitleaks et osv-scanner sur le `PATH`** pour les tests de pilotage : exigence héritée de S-16, installée par la CI avec sommes de contrôle ; rejouée ainsi en local. Accepté (à rappeler dans `docs/DEVELOPPEMENT.md` si ce n'est pas déjà fait par S-16).

**Ne pas réinventer** : FastAPI/Pydantic, Authlib (client Starlette, `state`), pyotp, Fernet (`cryptography`), `SessionMiddleware` (itsdangerous), `fastapi.sse`, `LISTEN/NOTIFY` de PostgreSQL, Temporal pour toute action (signaux `interrupteur_arret`, `abandon`, `jalons_changes`, mise à jour `repondre`, démarrage du `ProjetWorkflow`) : conforme. Le compteur de blocage lu dans `audit` évite une table de verrouillage maison (mais voir D2). L'API ne décide d'aucune transition de session ; elle écrit seulement des données humaines (plan approuvé, jalon levé, `projet.pause`, réglages), ce qui est cohérent avec le § 3.10.

## Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| D1 | **bloquant** | Le flux SSE ne revérifie ni la liste blanche ni l'expiration de la session une fois ouvert : un compte retiré, ou une session expirée, continue de recevoir tout le journal du projet tant que l'onglet reste ouvert (sans limite de durée). Contredit « liste blanche relue à chaque requête : retirer un compte coupe ses sessions ouvertes » (`contexte.py`, ADR 0014 § 2) et l'exigence de sessions courtes. | (a) Se connecter, ouvrir `GET /projets/{id}/evenements` ; passer `utilisateur.actif` à `false` (ou `cadence-utilisateur retirer`) ; vérifier que `GET /projets` répond 401 avec le même cookie ; écrire un événement dans le journal du projet. (b) Même chose avec un cookie valide qui expire 2 s plus tard, en attendant 3 s. | Le flux se ferme (ou cesse d'émettre) dès que le compte est retiré ou que la session expire. | L'événement est reçu dans les deux cas (`event: session.essai_apres_retrait`, `event: apres.expiration`). Cause : `utilisateur_connecte` n'est évalué qu'à l'ouverture ; la boucle de `_flux` ne revérifie rien. |
| D2 | **bloquant** | Le blocage après 5 codes faux se contourne par concurrence : `second_facteur` compte les échecs **avant** de prendre le verrou `FOR UPDATE` sur l'utilisateur, si bien que des requêtes parallèles lisent toutes un compteur inférieur à 5. Le plafond réel n'est borné que par la taille du pool de connexions. | Passer l'étape GitHub d'un compte autorisé (déjà inscrit au TOTP), puis envoyer 20 (ou 100) `POST /auth/second-facteur` simultanés avec un code faux. Compter les lignes `audit` `auth.second_facteur` `REFUSEE`. | Au plus 5 codes faux évalués dans la fenêtre ; les suivants reçoivent 429 sans vérification. | 18 codes faux évalués sur 20 (ASGI), 17 sur 100 (uvicorn réel), tous consignés `REFUSEE` ; seules 2 et 83 requêtes reçoivent 429. |

## Réserves et suites proposées

Mineures ; à traiter de préférence dans la passe de correction, sinon en suites :

- **R1** — Un code TOTP déjà utilisé est accepté de nouveau dans sa fenêtre (± 30 s) : une seconde connexion avec le même code a répondu 200. Mémoriser le dernier pas accepté (`totp_dernier_pas`) et refuser un pas inférieur ou égal.
- **R2** — Cookie sans état : une copie du cookie reste valable après `POST /auth/deconnexion` jusqu'à son expiration (rejoué : 200). Acceptable avec une durée de 30 min, mais à documenter dans l'ADR ; une révocation serveur (génération de session sur `utilisateur`) réglerait aussi D1.
- **R3** — `GET /passes/{id}` (`prompt`, `compte_rendu`) et les champs d'escalade ne passent pas par le masquage appliqué au journal (`valeurs_secretes`) : défense en profondeur incohérente (les prompts sont déjà enregistrés sans secret par S-18, mais le compte rendu vient de l'agent).
- **R4** — `POST /webhooks/github` lit tout le corps avant de vérifier la taille de 25 Mo : route publique, mémoire non bornée sans proxy en amont. Vérifier `Content-Length` d'abord ou borner la lecture.
- **R5** — Une connexion PostgreSQL dédiée par flux SSE, sans plafond par utilisateur : un compte connecté peut épuiser les connexions. Plafonner (ou écouteur partagé, déjà en suite).
- **R6** — L'identité est le **login** GitHub, modifiable et réattribuable, comparé en respectant la casse : enregistrer l'identifiant numérique GitHub à la première connexion et le comparer ensuite.
- **R7** — `GET /auth/connexion` efface la session : un simple lien tiers (navigation de premier niveau, permise par `SameSite=Lax`) déconnecte l'utilisateur. Gêne seulement.
- Suites de la PR reprises : arrêt des passes en cours, `relancer` et `changer-agent`, réglages à chaud, écouteur `LISTEN` partagé, CLI `orch`, `ReconciliationWorkflow` à l'approbation, httpx2.

## Conclusion

Non fusionnable en l'état : D1 et D2 cassent deux garanties de sécurité que la PR annonce (révocation immédiate, blocage du second facteur) sur le point d'entrée exposé de l'orchestrateur. Correction attendue sur la même branche (D1, D2, idéalement R1 à R4), puis recette n° 2.

## Recette n° 2

| Champ | Valeur |
| --- | --- |
| Session | `sessions/09-api-authentification.recette.md` |
| Type | Recette n° 2 (après la correction n° 1) |
| PR | #18 |
| Commit recetté | `ea45c23` (correction `1aa5a6a` puis intégration de `main` avec S-17) |
| Date | 2026-12-13 |
| Agent | Claude Code (session distincte du développement et de la correction : oui) |
| Environnement | `CLOUD` (démon Docker lancé à la main, volumes de la base recréés) |
| Secrets utilisés | aucun |
| Branche | `session/09-api-authentification-v2` |
| Commit de départ | `03f7860` (main, passe de recette ouverte) |
| Durée approximative | 1 h |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

### État à la fin de la session

D1 et D2 sont levés, vérifiés par mes propres essais d'attaque (les mêmes qu'à la recette n° 1, plus des contournements). R1 à R7 sont traitées et vérifiées. La non-régression de S-17 est vérifiée (merge relu, suite complète verte). Il reste deux réserves mineures, de documentation et de déploiement, qui deviennent des suites.

### Commandes rejouées

```bash
cd backend
uv sync --frozen                                     # uv 0.13.13 ; gitleaks 8.30.1 et osv-scanner 2.7.1 sur le PATH
make infra-down ; docker volume rm <volumes cadence> ; make infra-up && make migrer   # base neuve, jusqu'à 0007
uv run alembic check ; uv run alembic heads          # aucune opération en attente ; une seule tête, 0007
uv run ruff check && uv run ruff format --check      # propres (248 fichiers)
uv run mypy                                          # Success: no issues found in 187 source files
uv run lint-imports --no-cache                       # 1 contrat tenu
uv run cadence-openapi --verifier                    # à jour
uv run pytest --deselect tests/integration/bac_a_sable   # 1219 passed, 19 désélectionnés (bac à sable, en CI), couverture 96,02 %
cd ../web && pnpm install --frozen-lockfile && pnpm api:generer && git diff --exit-code -- src/api   # diff vide
pnpm typecheck && pnpm test                          # compilation OK, 67 tests
gitleaks git --log-opts="origin/main..HEAD" ..       # no leaks found
git merge-tree --write-tree origin/main HEAD         # aucun conflit avec main
```

Essais d'attaque : un fichier de tests temporaire, non commité, copié dans `backend/tests/integration/api/` puis supprimé, avec 22 essais.

### Défauts de la recette n° 1

| # | Essai de la recette | Recette n° 1 | Recette n° 2 |
| --- | --- | --- | --- |
| D1 | Flux SSE ouvert, puis compte retiré (`actif = false`), puis événement écrit | événement reçu | ✅ rien reçu |
| D1 | Flux SSE ouvert avec une session qui expire 2 s plus tard, puis événement écrit à 3 s | événement reçu | ✅ rien reçu |
| D2 | 20 codes faux en parallèle (ASGI) | 18 évalués | ✅ 5 × 401, 15 × 429 ; 5 échecs audités ; ensuite même le bon code donne 429 |
| D2 | 100 codes faux en parallèle (uvicorn réel) | 17 évalués | ✅ 5 × 401, 95 × 429 ; 5 échecs audités |
| R1 | Même code TOTP rejoué pour une seconde connexion | 200 | ✅ 401 (refus audité « code déjà utilisé ») |
| R2 | Copie du cookie rejouée après `POST /auth/deconnexion` | 200 | ✅ 401 ; cookie bien signé avec une génération future ou booléenne : 401 |
| R3 | Masquage de la fiche de passe et des escalades | absent | ✅ code relu (`masquer_modele`) et `test_fiche_de_passe_et_escalade_masquees` |
| R4 | Webhook trop gros | lu en entier | ✅ `Content-Length` contrôlé avant lecture, lecture par morceaux bornée (`test_webhook_trop_gros_refuse_sans_lecture`) ; HMAC réel inchangé : 401 sans signature, signature fausse ou corps altéré, puis 202 et 200 au rejeu |
| R5 | 7 flux ouverts par le même compte | sans limite | ✅ 5 × 200 puis 2 × 429 ; place libérée à la fermeture (nouveau flux : 200) |
| R6 | Login GitHub repris par un autre compte, ou compte renommé | login seul | ✅ casse ignorée au premier rattachement ; un autre identifiant numérique avec le même login est refusé ; le compte renommé est accepté |
| R7 | `POST` d'une autre origine | accepté | ✅ 403 pour `Origin` tiers, `null`, `Referer` tiers et suffixe trompeur (`tableau.exemple.test.attaquant…`) ; même origine (casse ignorée) ou sans en-tête : accepté ; déconnexion tierce : 403, la session reste ouverte |

Non-régression des autres essais de la recette n° 1 : l'appel des 39 opérations OpenAPI en anonyme, relecteur et admin ne donne aucune 500, avec 401 et 403 comme attendu. Rôle relu à chaque requête, relecteur qui se promeut refusé, audit en ajout seul (UPDATE, DELETE, TRUNCATE refusés), reprise SSE sans perte ni doublon (tests rejoués) : inchangés.

Constat sans gravité : après une connexion acceptée avec le code du pas suivant (horloge du téléphone en avance), le code du pas courant est refusé jusqu'au pas d'après. C'est l'effet attendu de l'usage unique (RFC 6238 § 5.2).

### Choix à juger

1. **La déconnexion révoque toutes les sessions du compte** (génération unique par compte) : accepté. C'est plus sûr qu'une révocation par appareil et ça suffit pour un outil à un porteur. Le choix est documenté dans l'ADR 0014. Une révocation par session pourra venir avec le multi-organisation.
2. **Plafond de flux en mémoire du processus** : accepté pour la v1 (un seul processus `cadence-api`, § 3.12). Il est libéré par une dépendance FastAPI à la fin de la réponse (vérifié). Plusieurs processus multiplieraient le plafond par processus (réserve R9).
3. **Vérification d'origine écrite à la main** : acceptée. Starlette ne fournit pas de protection CSRF, et la vérification de `Origin`/`Referer` est la défense recommandée en plus de `SameSite`. Elle tient en une quinzaine de lignes, avec une comparaison stricte d'origine (schéma, hôte, port), justifiée dans l'ADR 0014 comme l'exige « Ne pas réinventer ». Elle n'est pas signalée dans la description de la PR (réserve R8).

**Ne pas réinventer** : pyotp (`at`, `timecode`) pour le pas TOTP, `hmac.compare_digest`, verrou `FOR UPDATE` de PostgreSQL, dépendance FastAPI à portée « request » pour le plafond. Aucune file, aucun ordonnanceur ni aucune boucle de relance maison. Le flux garde sa boucle `LISTEN` existante et y ajoute la revérification.

### Non-régression avec S-17

Le merge `ea45c23` a été relu avec `git show --remerge-diff`. Les 4 conflits sont résolus en juxtaposant les deux côtés : cibles `passerelle-up/down` et `api` du `Makefile` ; `itsdangerous` gardé ; `model_validator` et `Fernet` importés ; clés de la passerelle **et** de l'API dans `valeurs_secretes()`. `uv.lock` est régénéré, S-17 n'apporte pas de migration et la seule tête reste 0007. La suite complète, tests de S-17 compris, est verte (voir ci-dessus). La CI 6/6 est verte sur `ea45c23`.

### Checklist commune

Inchangée depuis la recette n° 1 (tous ✅). Points revus : la PR ne touche ni `ROADMAP.md` ni le bloc d'état du `README.md` (les différences viennent de `main`). Aucun test désactivé : 91 tests ajoutés, et `connecter` des aides prend le pas suivant pour les reconnexions, justifié par l'usage unique. gitleaks propre. Journal fidèle (passes 1 et 2).

### Réserves et suites proposées

- **R8** (documentation) : la description de la PR n'a pas été mise à jour pour la correction n° 1. Elle ne signale pas la vérification d'origine écrite à la main que CLAUDE.md demande de signaler, ni les nouvelles colonnes de la migration 0007. Le rapport de développement et l'ADR le disent.
- **R9** (déploiement) : le plafond de flux est par processus. Si l'API passe à plusieurs processus ou instances, il faudra un plafond partagé (ou l'écouteur `LISTEN` partagé, déjà en suite).
- Suites reprises : arrêt des passes en cours, `relancer` et `changer-agent`, réglages à chaud, écouteur partagé, CLI `orch`, `ReconciliationWorkflow` à l'approbation, httpx2.

### Conclusion

Fusionnable : les deux défauts bloquants sont levés, vérifiés par des essais d'attaque indépendants, R1 à R7 traitées, CI verte et aucun conflit avec `main`. Les réserves R8 et R9 sont mineures.
