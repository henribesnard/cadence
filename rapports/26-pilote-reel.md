# Rapport de fin de session — [S-26] Pilote réel sur le projet jouet

| Champ | Valeur |
| --- | --- |
| Session | `sessions/26-pilote-reel.md` |
| Type | Développement (exploitation), passe 1 |
| Date | 2026-12-21 |
| Agent | Claude Code (cloud) |
| Environnement | `CLOUD-SECRETS` |
| Secrets utilisés | noms seulement : `CADENCE_TEST_DEPOT`, `CADENCE_TEST_GH_ORCH_APP_ID`, `CADENCE_TEST_GH_ORCH_APP_PRIVATE_KEY`, `CADENCE_TEST_GH_ORCH_INSTALLATION_ID`, `CADENCE_TEST_GH_APP_ID`, `CADENCE_TEST_GH_APP_PRIVATE_KEY`, `CADENCE_TEST_GH_INSTALLATION_ID`, `CADENCE_TEST_MISTRAL_STUDIO_KEY`, `CADENCE_TEST_CLAUDE_OAUTH_TOKEN` |
| Branche | `session/26-pilote-reel` |
| Commit de départ | `1edf570` (main après l'ouverture de la passe) |
| Dernier commit | commit de ce rapport |
| PR | aucune (décision du porteur : pas de PR tant que le pilote n'a pas tourné) |
| Durée approximative | 2 h 15, dont environ 1 h d'attente de la décision du porteur |

## Récapitulatif des défauts à corriger (passes 1 à 5, mis à jour le 2026-12-22)

Gravité : **bloquant** (empêche le pilote ou un usage réel), **majeur** (fausse une information ou impose un contournement), **mineur** (confort, clarté). Le détail de chaque défaut est dans la section de la passe indiquée. Les **exigences du porteur sur les quotas** ne sont pas des défauts : elles sont à part, en fin de rapport, pour une session d'évolution distincte.

### Pilote réel, passe 5 (après #39)

Corrigés et constatés en passe 5 : **D-P4-2** (passes acceptées malgré des « non vérifié » reformulés), **D-P4-1** (aucune fausse réparation après six commits sur `main` : quatre décisions et cinq fusions), **D-P4-4** (l'escalade dit la vraie raison), **I11** (« $ indicatifs » dans Sessions), **D-P3-2** pour la planification et en partie pour le développement (`EGALITE` à 20:09, encore `PLUS_CHER` à 20:29).

| Réf. | Gravité | Défaut | Reproduction |
| --- | --- | --- | --- |
| D-P5-4 | majeur | Le niveau en recette d'un modèle ne monte jamais : Vibe a validé cinq recettes et reste au niveau 1. Comme la recette exige au moins le niveau du développeur (`claude-opus-5-5` passé à 2 en développement), **chaque session** ouvre une escalade « Aucun modèle disponible », et la réponse « niveau inférieur » ne vaut que pour une session. | Sessions 02 à 05 : quatre escalades identiques, une par recette. |
| I12 | majeur | La session de l'interface expire 30 min après la connexion (`CADENCE_API_DUREE_SESSION_MINUTES`, `ouvrir_session`), sans être prolongée par l'activité ni annoncée avant : le porteur est déconnecté trois minutes après avoir répondu à une escalade. | Audit : connexions à 19:40:58, 20:15:31 et 20:46:21 ; réponse à 21:13:02, déconnexion à 21:16:21. |
| D-P5-1 | majeur | Répondre « Laisser la session bloquée » à une escalade « Aucun modèle disponible » relance la session (`BLOQUEE` → `PRETE`, transition `reprise-developpement`) : toute réponse vaut reprise. | Passe 4, 17:03:15 : réponse C sur la session 01, puis passe 3 lancée à 17:05:41. |
| D-P5-2 | mineur | La consommation des passes Vibe est enregistrée à 0 : l'usage de l'abonnement Vibe n'est pas suivi. | Cinq recettes Vibe : `consommation` « 0.0 ». |
| D-P5-3 | mineur | Le commentaire « non vérifié » de la PR répète les mêmes éléments sous deux formulations (agent et Orchestrateur). | PR de la session 02. |
| D-P5-5 | mineur | La consigne de développement dit « Ouvre une pull request en brouillon » sans dire comment, alors que l'image n'a pas `gh` (seulement `git` et `curl`) : un agent a conclu à l'absence d'accès sur un 403 de `GET /user`, normal pour un jeton d'installation. | Session 05, passe 1 : escalade `SECRET_OU_ACCES`, une passe de plus. |
| D-P5-6 | mineur | La procédure de reprise attendait cinq `SessionWorkflow`, un `EscaladeWorkflow` et l'escalade de la session 01 ; l'état réel comptait aussi R2 et la passe 01-3 en cours (voir D-P5-1). Une procédure de reprise devrait partir de l'état lu, pas d'un état supposé. | Passe 5, étape 5. |

**Correction de la passe 4.** La section « Passe 4 » dit que l'escalade « Aucun modèle disponible » de la session 01 est « laissée ouverte » à la clôture. C'est faux : le porteur y avait répondu C à 17:03:15, sur une option que l'agent du pilote avait proposée, ce qui a relancé la session (D-P5-1) et créé R2. L'agent du pilote ne l'a constaté qu'à la passe 5.

### Pilote réel, passe 4 (après #35, #37 et #38)

Corrigés et constatés en passe 4 : **D-P3-4** (la critique et le plan sont acceptés), **I10** (adaptateur et accès affichés dans Sessions), **P2-8** (`cadence-api --racine /api`), **P2-2** et **P2-3** (consignes `junit` et `.github/workflows/` dans `AGENTS.md`), **D-P3-5** (le plan écrit `AGENTS.md`). **D-P3-2** est corrigé pour la planification (motif `EGALITE`) mais **pas pour le développement** : à 16:49 et 16:54, les candidats de même coût sont encore écartés comme `PLUS_CHER`.

| Réf. | Gravité | Défaut | Reproduction |
| --- | --- | --- | --- |
| D-P4-2 | **bloquant** | RG-10 (`non_verifies_listes`, `domaine/etats/gardes.py`) exige que chaque « non vérifié » du compte rendu se retrouve **mot pour mot** dans la PR. Un agent réel reformule : un travail correct (CI verte, contrôles réussis) est rejeté et compté comme échec technique. | Session 01 : 4 « non vérifié » listés dans la PR et dans le compte rendu sous des formulations différentes ; deux passes `TERMINEE` restent en `EN_DEVELOPPEMENT` (`echecs_consecutifs` 1 puis 2). |
| D-P4-1 | majeur | Une CI de `main` **en cours** est lue comme rouge (`ci_verte` : « tous terminés et réussis ») : la fusion du plan crée une fausse session de réparation (RG-12). Déjà signalé en réserve R2 de S-16. | Approuver un plan : `reparation.creee` 7 s après la fusion, pendant que la CI de `main` tourne. |
| D-P4-3 | majeur | Le rejet par les vérifications de fin de passe n'a ni motif ni escalade : `passe.terminee` dit `TERMINEE` sans `motif_echec`, la fiche et le Journal n'expliquent rien. | Même reproduction que D-P4-2. |
| D-P4-4 | majeur | Après deux échecs, RG-06 écarte l'agent et relève la complexité ; tant qu'aucun modèle n'est évalué (tous au niveau 1, ADR 0018), le projet bloque au premier double échec. L'escalade « aucun modèle de niveau suffisant » le dit mal, et son option « accepter un niveau inférieur » n'est appliquée par aucun code. | Session 01 à 16:59 : `modele.aucun_candidat`, complexité 2, quatre modèles écartés « niveau 1 < complexité 2 ». |
| D-P4-5 | majeur | L'ordre de passe cite un fichier de session dérivé du titre tronqué (`sessions/01-socle-du-paquet-carnet-et-commande-versi.md`) au lieu du fichier du plan (`sessions/01-socle.md`) : l'agent écrit deux rapports. | Passe de développement de la session 01 : `rapports/01-socle.md` et `rapports/01-socle-du-paquet-carnet-et-commande-versi.md` dans la PR #3. |
| I11 | majeur | L'écran Sessions affiche « 0,00 € » pour une session sur abonnement, sans sa consommation (`usd_cli`) : on ne peut pas suivre l'usage d'un abonnement par session (extension de la réserve V4 de #38). | R1 : 0,4553 `usd_cli` en base, « 0,00 € » à l'écran. |
| D-P4-6 | mineur | Le conteneur de passe Claude Code n'a pas d'interpréteur Python : l'agent ne lance pas les tests localement. Le proxy de sortie refuse (403) la lecture du journal de CI et de l'artefact `junit`. | Compte rendu de la session 01 (« non vérifié »). |
| D-P4-7 | mineur | L'événement `PasseTerminee` porte `nb_tests_avant` = `nb_tests_apres` = 0 alors que le contrôle RG-08 a compté 0 puis 13. | Événements `passe.controles` et `session.transition` de 16:59. |
| D-P4-8 | mineur | La procédure de reprise omet `CADENCE_GITHUB_OAUTH_CLIENT_ID` et `_SECRET` dans `pilote.env` (`cadence-api` refuse de démarrer), et `docker start cadence-pilote-tls` échoue après `make infra-down` (réseau `cadence_default` recréé). | Étapes 4 et 6 de la procédure de #38. |

### Pilotage et adaptateurs (passe 3)

| Réf. | Gravité | Défaut | Reproduction |
| --- | --- | --- | --- |
| D-P3-4 | **bloquant** | Aucun adaptateur réel ne peut conclure une passe de planification : `cli_abonnement.py` et `moteur_neutre.py` passent toujours le compte rendu par `vers_interface`, qui refuse `type_passe: planification`. | Projet piloté par l'API avec un catalogue réel, puis « Lancer la planification » : la passe de critique finit en `ECHEC` (« type de passe « planification » hors de la machine à états »), même si l'agent a poussé `sessions/critique.yaml`. |
| D-P3-3 | majeur | Un échec permanent de `demarrer_passe` (422 : dépôt hors de l'installation de l'App « Agents ») est relancé indéfiniment, une fois par minute, sans escalade ; la passe reste `EN_COURS`. | Retirer le dépôt du projet de l'installation « Agents », lancer une passe : 34 tentatives en 35 min dans le journal du worker, rien dans l'interface. |
| D-P3-5 | majeur | Le gabarit de planification renvoie à `AGENTS.md` et `docs/FORMAT-PLAN.md`, absents du dépôt produit avant la première planification. | Première planification sur un dépôt qui ne contient que `spec/` : la critique signale les deux fichiers manquants. |
| D-P3-1 | majeur | `passe.agent_id` reste vide alors que l'entrée du catalogue existe : le lien passe → agent ne passe que par le nom du modèle (indicateurs par modèle, écrans). | `select agent_id, modele from passe` après n'importe quelle passe réelle. |
| D-P3-2 | mineur | Sélection : à coût et niveau égaux, les candidats non retenus sont présentés comme `PLUS_CHER` ; la `justification` ne les cite pas. | Catalogue de modèles jamais évalués : `modele.choisi` montre trois écarts `PLUS_CHER` à 2,00 €, égal au coût du modèle retenu. |
| D-P3-6 | mineur | Coût d'une passe d'abonnement en échec absent de la passe (`cout_eur` 0, jetons vides) alors que `cout` porte la consommation (`usd_cli`). | Passe de planification de la passe 3 : `passe.cout_eur` = 0, `cout.quantite` = 0,3551 `usd_cli`. |

### Réserves de la recette de la correction #34

| Réf. | Gravité | Défaut | Reproduction |
| --- | --- | --- | --- |
| R1 | majeur (avant tout usage hors pilote) | Le worker enregistre toujours `AdaptateurSimule` sur un `FauxDepot`, même avec GitHub actif ; une ligne `simule` au catalogue échappe au contrôle d'accès et de budget (`ADAPTATEURS_SANS_ACCES`). | `cadence-demo` sur l'organisation de production, puis une passe : elle « réussit » dans un dépôt fictif. |
| R2 | mineur | La planification et le webhook ne transmettent pas les `reglages` du projet (heure du récapitulatif). | Régler l'heure du récapitulatif, lancer la planification : l'entrée du workflow porte la valeur par défaut. |
| R3 | mineur | `ROLES_ADAPTATEUR.get(…, frozenset(Role))` donne tous les rôles à un adaptateur inconnu ; `choix.adaptateur or entree.adaptateur` transmettrait `"catalogue"` comme nom d'adaptateur. | Lecture du code (`activites_selection.py`) ; non observé en exécution. |
| R4 | mineur | Sans gitleaks ni osv-scanner sur le `PATH`, `test_adaptateur_api.py` échoue par délai dépassé (60 s) au lieu de nommer l'outil manquant. | Retirer gitleaks du `PATH`, lancer le test. |

### Interface web (passe 3)

| Réf. | Gravité | Défaut | Reproduction |
| --- | --- | --- | --- |
| I7 | majeur | Aucun bouton pour créer un projet. | Base vide, interface connectée : aucun écran ne mène à `POST /projets`. |
| I9 | majeur | Aucun écran pour déclarer la spécification, alors que « Lancer la planification » exige qu'elle le soit (409). | Projet sans spécification : écran du plan, « Lancer la planification » refusé, aucun moyen de la déclarer. |
| I10 | majeur | Ni l'adaptateur ni l'accès d'une passe ne sont affichés ; `modele.choisi` apparaît comme « Événement « modele.choisi » » ; `modele_choisi` forcé à `null` (Sessions) ; libellés d'adaptateurs inconnus (`claude_code`, `vibe`). | Lancer une passe réelle, ouvrir Journal, Sessions et Agents. |
| I5 | majeur | Lettre « O » du secret TOTP affichée comme un zéro (`font-mono`) : secret mal saisi, codes toujours refusés. | Inscription au second facteur avec un secret qui contient un « O ». |
| I1 | majeur | Pas de QR code pour le second facteur : seulement le secret en texte et un lien `otpauth://`. | Première connexion, écran « Activer le second facteur ». |
| I3 | mineur | L'étape du second facteur expire après 5 min sans compte à rebours ni bouton pour recommencer. | Attendre 5 min après le rappel GitHub, saisir un code : « Connexion GitHub requise avant le second facteur ». |
| I6 | mineur | Session révoquée pendant le second facteur : l'écran garde le secret obsolète. | Changer `CADENCE_API_CLE_SESSION` pendant l'inscription, puis saisir un code. |
| I2 | mineur | Refus pour état OAuth incohérent présenté comme « GitHub n'a pas confirmé votre identité ». | Ouvrir `/api/auth/rappel` sans paramètre. |
| I4 | mineur | « Code incorrect ou expiré » sans aide ni nombre d'essais restants. | Saisir un code faux. |
| I8 | mineur | Sans projet, tous les menus mènent au même écran vide, sans indication. | Base vide, parcourir le menu. |

### Autres défauts déjà consignés (passe 2)

| Réf. | Gravité | Défaut | Reproduction |
| --- | --- | --- | --- |
| P2-8 | majeur | `cadence-api` ne permet pas de régler la racine `/api` attendue par le relais de Vite : l'adresse de retour OAuth devient `http://localhost:5173/auth/rappel`, non relayée. | `make api` + `VITE_API_URL=/api pnpm dev`, puis connexion. |
| P2-2 | majeur | Le contrat de l'artefact JUnit `junit` (RG-08) n'est transmis ni aux agents (`AGENTS.md`) ni au porteur. | Dépôt produit sans artefact `junit` : tout contrôle RG-08 échoue. |
| P2-3 | majeur | Les Apps n'ont pas la permission `workflows` : aucun agent ne peut créer la CI du dépôt produit. | Un agent pousse `.github/workflows/ci.yml` : GitHub refuse. |
| P2-4 | majeur | Adaptateur `simule` actif en production (FauxDepot alors que GitHub est lu) : voir R1. | — |
| P2-5 | mineur | Coût d'une passe simulée imputé au budget réel du projet. | Passe 2 : 0,10 € imputés. |
| P2-6 | mineur | Grille tarifaire : emplacement de la grille réelle à décider ; pas de champs `source` ni `taux`. | `test_grille_du_depot_valide_et_sans_tarif_invente`. |
| P2-7 | mineur | Changer `CADENCE_DEV_POSTGRES_PORT` impose de réécrire `CADENCE_DATABASE_URL`. | — |
| P2-9 | mineur | Cadence ne distingue pas une clé Vibe d'une clé Studio (conformité § 3.5). | Déclarer une clé Vibe comme accès `cle_api` : acceptée. |

Corrigé : P2-1 (adaptateur `simule` transmis par l'API), par #34.

## État à la fin de la session

**Bloquée.** Le pilote réel ne peut pas tourner dans l'environnement cloud. Le proxy de la plateforme refuse les routes `/app/*` de l'API GitHub. Sans elles, les GitHub Apps « Orchestrateur » et « Agents » n'obtiennent aucun jeton d'installation. Rien n'a été lancé sur le dépôt bac à sable. Hors un essai Claude, aucune dépense.

## Ce qui a été fait

- **Jalons** : H01 et H03 consignés comme levés le 2026-12-21, sur indication du porteur (tableau des jalons et journal de `ROADMAP.md`, commit direct sur `main`). Passe ouverte.
- **Variables** : présence vérifiée par le **nom** seulement, sans afficher aucune valeur.
  - Présentes : `CADENCE_TEST_DEPOT`, les six `CADENCE_TEST_GH_*` des deux Apps, `CADENCE_TEST_GH_WEBHOOK_SECRET`, `CADENCE_TEST_MISTRAL_STUDIO_KEY` et `CADENCE_TEST_CLAUDE_OAUTH_TOKEN`.
  - Absentes : `CADENCE_TEST_OPENROUTER_KEY` et `CADENCE_TEST_MISTRAL_VIBE_KEY`. L'adaptateur Vibe est exclu tant que H04 n'est pas levé.
- **Pile montée dans le conteneur et vérifiée** :
  - démon Docker lancé à la main (`dockerd` en arrière-plan) ;
  - `make infra-up` : PostgreSQL 16, Temporal et Mailpit, tous en état « healthy » ;
  - `make migrer` : migrations Alembic jusqu'à la tête ;
  - `uv sync --frozen` avec uv 0.13.13 ;
  - gitleaks 8.30.1 et osv-scanner 2.7.1 installés depuis les binaires officiels, sommes SHA-256 de `.github/workflows/ci.yml` vérifiées (`OK`).
- **Clés privées** : les deux clés en base64 sur une ligne sont lues par `cadence.config.cle_pem` sans erreur. Le JWT se signe, ce qui confirme le décodage. Aucune valeur n'a été affichée.
- **Claude (abonnement)** : le CLI officiel non modifié répond avec le jeton `CADENCE_TEST_CLAUDE_OAUTH_TOKEN`. Essai `claude -p … --output-format json` : `subtype: success`, `is_error: false`, coût indicatif rapporté par la CLI ≈ 0,10 $ (abonnement, sans facturation à l'usage).
- **Tarifs Mistral relevés à la source** : prix en dollars sur <https://docs.mistral.ai/inference/pricing>, convertis selon la décision du porteur (voir « Décisions du porteur »).
- Worker, API et runner : non lancés. Sans jeton GitHub, le worker tournerait sur le faux dépôt en mémoire, ce qui n'est plus un pilote réel.

## Les trois blocages et les décisions du porteur

| # | Constat | Décision du porteur (2026-12-21) |
| --- | --- | --- |
| 1 | **GitHub Apps** : depuis le conteneur de la session, toute route `/app/*` de l'API GitHub (`GET /app`, `GET /app/installations/{id}`, `POST /app/installations/{id}/access_tokens`) reçoit un 403 du proxy de l'environnement : « Access to this GitHub API path is not permitted through this proxy ». Les deux Apps sont touchées. Cadence ne peut donc ni lire le dépôt bac à sable, ni y pousser, ni fusionner. | Le filtrage vient de la plateforme cloud et ne se lève pas depuis l'environnement. **Aucun contournement.** S-26 sera relancée sur une machine du porteur (`POSTE`) ou sur l'hôte (`HÔTE`). La session passe à ⏸ Bloquée. |
| 2 | **Mistral Studio** : l'environnement porte un secret réseau sur api.mistral.ai, en-tête `Authorization`, pour une autre clé (Vibe, temporaire). Il remplace l'en-tête envoyé avec `CADENCE_TEST_MISTRAL_STUDIO_KEY`, et `GET /v1/models` répond 401 « Invalid API Key ». | Le porteur supprime ce secret réseau. |
| 3 | **Tarifs** : la grille exige des prix en euros vérifiés à la source. La page officielle n'affiche lisiblement que des dollars. Les modèles Devstral (Devstral 2, Devstral Small 2, Devstral Medium 1.0) sont dépréciés ou retirés, et absents du tableau des prix. | Modèles autorisés : `mistral-small-4` et `mistral-large-4`. Prix en euros = prix officiel en dollars converti au taux de référence de la BCE du jour du relevé, avec date et URL dans la grille. Devstral est noté déprécié. |

### Tarifs convertis (à inscrire dans `config/grille-tarifaire.yaml` à la reprise)

- **Source des prix** : <https://docs.mistral.ai/inference/pricing>, tableau « Prices /M Tokens », relevé le 2026-12-21. La page ne nomme pas l'onglet affiché, qui est supposé être « Standard ».
- **Taux** : 1 EUR = 1,0704 USD. C'est la dernière référence publiée par la BCE au moment du relevé (<https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml>), datée du **2026-12-18**. La référence du 21/12 n'était pas encore publiée : la BCE la publie vers 16 h, heure d'Europe centrale.
- **Arrondi** : quatre décimales, au plus proche.

| Modèle (identifiant de l'API) | Entrée $/M | Sortie $/M | Entrée €/M | Sortie €/M |
| --- | --- | --- | --- | --- |
| Mistral Small 4 (`mistral-small-4-0-26-03`) | 0,15 | 0,6 | 0,1401 | 0,5605 |
| Mistral Large 4 (`mistral-large-4-0`) | 0,7 | 2,1 | 0,6540 | 1,9619 |

La grille n'a pas été modifiée dans cette passe, faute de pilote à alimenter et faute de PR. La session de reprise l'inscrira après avoir relu la page et le taux du jour, puis vérifiera les identifiants exacts par `GET /v1/models` (`cadence-catalogue construire`).

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Au moins 4 des 5 sessions fusionnées sans intervention humaine hors escalades prévues | ❌ | Pilote non lancé (blocage n° 1) |
| Au moins une session développée par un modèle et recettée par un modèle d'un autre fournisseur | ❌ | Idem |
| Coût total et coût par session indiqués | ❌ | Aucune passe ; seule dépense : l'essai Claude (≈ 0,10 $ indicatif, abonnement) |
| CI verte ; rapport poussé ; aucun secret ni détail sensible d'infrastructure | partiel | Rapport poussé, sans valeur de secret ; pas de PR, donc pas de CI |

Aucun des indicateurs demandés n'est mesuré : coût par session, taux de validation en première recette par modèle, durées, escalades, incidents du pilote. Les recommandations de réglage par défaut sont donc reportées à la reprise.

## Écarts par rapport au prompt de session

- Pilote non exécuté, à cause du blocage n° 1.
- Pas de PR : le porteur l'a décidé pour cette passe bloquée. Le rapport est poussé sur la branche `session/26-pilote-reel`.

## Non vérifié / hypothèses

- `CADENCE_TEST_OPENROUTER_KEY` et `CADENCE_TEST_MISTRAL_VIBE_KEY` : absentes, donc **non vérifiées**.
- `CADENCE_TEST_MISTRAL_STUDIO_KEY` : validité **non vérifiée**, car la clé est masquée par le secret réseau (blocage n° 2).
- Installations des GitHub Apps sur le dépôt bac à sable et permissions effectives (`docs/GITHUB-APPS.md` § « Non vérifié ») : **non vérifiées**, faute de jeton.
- Montants en euros des tarifs Mistral : la page n'affiche pas d'euros lisibles ; la conversion par le taux de la BCE est une décision du porteur, pas un tarif publié en euros.
- Onglet « Standard » supposé pour le tableau des prix de Mistral.

## Problèmes rencontrés

- Les trois blocages ci-dessus.
- uv 0.11 présent en premier dans le `PATH`, alors que le projet exige la série 0.13 : uv 0.13.13 installé à côté (environnement seulement).

## Prochaine étape — procédure de reprise

**Environnement à indiquer dans `sessions/26-pilote-reel.md`** (proposition ; fichier non modifié) : **`POSTE`** (machine du porteur), parce qu'il est disponible tout de suite. `HÔTE` est l'alternative une fois H02 levé. L'environnement retenu doit offrir :

- Docker (moteur et Compose) ;
- un accès direct à `api.github.com` sur toutes les routes, `/app/*` compris ;
- l'accès à `api.mistral.ai`, `api.anthropic.com` et `api.osv.dev` ;
- aucun proxy qui réécrive l'en-tête `Authorization`.

Étapes :

1. Synchroniser `main`, ouvrir la passe 2 de S-26 dans le journal.
2. Placer les variables, avec les mêmes noms que `CLOUD-SECRETS`, dans un `.env` hors dépôt (`chmod 600`). Les reporter vers les noms de production :
   - Orchestrateur : `CADENCE_TEST_GH_ORCH_*` → `CADENCE_GITHUB_ORCH_APP_ID`, `_PRIVATE_KEY`, `_INSTALLATION_ID` ;
   - Agents : `CADENCE_TEST_GH_*` → `CADENCE_GITHUB_AGENTS_APP_ID`, `_PRIVATE_KEY`, `_INSTALLATION_ID` ;
   - clés privées en base64, transmises telles quelles (PR #32) ;
   - Claude : `CADENCE_TEST_CLAUDE_OAUTH_TOKEN` → `CADENCE_CLAUDE_CODE_JETON` ;
   - Mistral : `CADENCE_TEST_MISTRAL_STUDIO_KEY` → `CADENCE_PASSERELLE_CLE_<ACCÈS>`, dans le fichier des clés de la passerelle ;
   - à compléter : les comptes bot (`CADENCE_GITHUB_ORCH_LOGIN`, `CADENCE_GITHUB_AGENTS_LOGIN`), lus sur les pages des Apps.
3. Vérifier d'abord les jetons d'installation des deux Apps (`POST /app/installations/{id}/access_tokens` → 201) et `GET https://api.mistral.ai/v1/models` → 200.
4. Démarrer la pile :
   - `dockerd` si besoin, puis `make infra-up` et `make migrer` ;
   - gitleaks et osv-scanner aux sommes de contrôle de la CI ;
   - images `passe-openhands` et `passe-claude-code` (`infra/images/`) ;
   - passerelle LiteLLM (`cadence-passerelle configurer`, `make passerelle-up`) avec les tarifs ci-dessus inscrits dans la grille ;
   - worker (`make worker`) et API.
5. Déclarer les accès du projet jouet : clé d'API Mistral pour `mistral-small-4` et `mistral-large-4`, avec un plafond bas ; abonnement Claude, quotas en `usd_cli`. Puis lancer `cadence-catalogue construire`.
6. Mener le projet jouet de S-24 (« Carnet de notes ») sur le dépôt bac à sable :
   - plafond de projet bas, arrêt si le total dépasse 15 € ;
   - réconciliation périodique, sans webhook public ;
   - réponses aux escalades seulement quand elles découlent de la spécification du projet jouet.
7. Rapport : ajouter une section « Passe 2 » à ce fichier, avec coût par session, taux de validation en première recette par modèle, durées, escalades, incidents et recommandations. Puis ouvrir la PR.

Point d'attention pour la reprise : d'après l'ADR 0018 § 2, un modèle jamais évalué a le niveau 1. Il n'obtient donc que des sessions de complexité 1. Si le plan du projet jouet comporte une complexité 2, il faudra imposer le modèle ou faire passer `cadence-catalogue evaluer` avant le pilote.

---

# Passe 2 — reprise en `POSTE` (2026-12-21)

| Champ | Valeur |
| --- | --- |
| Type | Développement (exploitation), passe 2 |
| Date | 2026-12-21, de 14 h 22 à 18 h 30 environ (heure de Paris) |
| Agent | Claude Code (poste du porteur, WSL2 + Docker Desktop) |
| Environnement | `POSTE` |
| Secrets utilisés | noms seulement, lus dans un fichier hors dépôt (`chmod 600`) : `CADENCE_TEST_DEPOT`, `CADENCE_TEST_GH_ORCH_APP_ID`, `CADENCE_TEST_GH_ORCH_APP_PRIVATE_KEY`, `CADENCE_TEST_GH_ORCH_INSTALLATION_ID`, `CADENCE_TEST_GH_APP_ID`, `CADENCE_TEST_GH_APP_PRIVATE_KEY`, `CADENCE_TEST_GH_INSTALLATION_ID`, `CADENCE_TEST_GH_WEBHOOK_SECRET`, `CADENCE_TEST_MISTRAL_STUDIO_KEY`, `CADENCE_TEST_CLAUDE_OAUTH_TOKEN` |
| Branche | `session/26-pilote-reel` |
| Commit de départ | `1e01c58` (main après l'ouverture de la passe 2) ; branche à `f90112f` |
| PR | voir le journal de `ROADMAP.md` (PR brouillon ouverte par cette passe) |

## État à la fin de la passe

**Bloquée** sur un défaut de Cadence (décision du porteur : arrêt, pas de contournement). Les routes de l'API qui lancent la planification et le projet ne transmettent jamais l'adaptateur du projet. Un projet créé par l'API est donc **toujours piloté par les agents simulés**, même avec un vrai catalogue (détail en « Défaut bloquant »). La pile réelle a été montée et vérifiée de bout en bout jusqu'au lancement de la planification. Aucun agent réel n'a tourné.

## Ce qui a été fait (étapes 1 à 6 de la procédure de reprise)

1. **Passe ouverte** sur `main` (`1e01c58`). La poussée a attendu la connexion `gh` du porteur, voir « Problèmes rencontrés ».
2. **Variables** : présence vérifiée par le nom seulement, avec valeur non vide pour chacune. Les dix variables `CADENCE_TEST_*` ci-dessus sont présentes ; `CADENCE_TEST_OPENROUTER_KEY` et `CADENCE_TEST_MISTRAL_VIBE_KEY` sont absentes. Elles sont reportées vers les noms de production dans un fichier hors dépôt :
   - `CADENCE_GITHUB_ORCH_*` et `CADENCE_GITHUB_AGENTS_*`, clés privées en base64 transmises telles quelles ;
   - `CADENCE_CLAUDE_CODE_JETON` ;
   - `CADENCE_PASSERELLE_CLE_MISTRAL_STUDIO`, dans le fichier des clés de la passerelle ;
   - les comptes bot, lus par `GET /app` : `CADENCE_GITHUB_ORCH_LOGIN` = `cadence-orchestrateur-henribesnard[bot]`, `CADENCE_GITHUB_AGENTS_LOGIN` = `cadence-agents-henribesnard[bot]` ;
   - les secrets propres au pilote, générés localement : clé de session, clés Fernet de l'API et du coffre, clé maîtresse et sel de la passerelle.
3. **Accès vérifiés**, codes HTTP seulement :
   - App « Orchestrateur » : `GET /app` 200, jeton d'installation 201, lecture du dépôt bac à sable 200. Permissions : actions `read`, administration `write`, checks `read`, contents `write`, issues `write`, metadata `read`, pull_requests `write`, statuses `read`.
   - App « Agents » : 200, 201, 200. Permissions : actions `read`, checks `read`, contents `write`, issues `write`, metadata `read`, pull_requests `write`.
   - Mistral `GET /v1/models` : 200.
4. **Pile démarrée et vérifiée** :
   - `make infra-up` et `make migrer`. PostgreSQL est sur le port 55432 (`CADENCE_DEV_POSTGRES_PORT`), car le 5432 est pris côté Windows.
   - gitleaks 8.30.1 et osv-scanner 2.7.1 aux sommes SHA-256 de `.github/workflows/ci.yml` (`OK`).
   - Images construites telles quelles depuis `infra/images/` : `passe-openhands`, `passe-claude-code` et `passe-python`.
   - Passerelle LiteLLM : configuration générée par `cadence-passerelle configurer`, puis `make passerelle-up`. Un appel réel par la passerelle répond 200 pour chacun des deux modèles Mistral (≈ 0,00003 € en tout, hors projet).
   - **TLS de la passerelle** : le moteur neutre exige une passerelle en HTTPS sur le port 443 (ADR 0016 § 56, prévu en S-27). Elle a été montée hors dépôt, en configuration seulement, sans toucher au code : image officielle Caddy 2.11.9 épinglée par empreinte, autorité locale, nom `passerelle.cadence.test` sur le réseau de sortie du bac à sable. L'autorité est ajoutée au paquet `certifi` et fournie au proxy par `CADENCE_BAC_A_SABLE_CA_AMONT`. Résultat : `GET https://passerelle.cadence.test/health/readiness` répond 200 depuis le réseau de sortie.
   - Worker de production (`python -m cadence.pilotage.worker`) : GitHub, App « Agents », passerelle, moteur neutre et Claude Code tous actifs.
   - API de production servie par un script hors dépôt, sur 127.0.0.1 seulement. Seul écart : `FausseIdentite` des tests remplace l'OAuth GitHub, car aucune application OAuth n'existe (décision du porteur). Le second facteur TOTP est le vrai.
5. **Projet jouet déclaré par l'API**, comme le porteur :
   - Projet « Carnet de notes » : budget total 15 €, mensuel 15 €, 3 € par passe, deux passes en parallèle, trois recettes au plus.
   - Accès `mistral-studio` (`cle_api`, plafond mensuel 15 €) pour `mistral-small-2603` et `mistral-large-4`.
   - Accès `claude-abonnement` (`abonnement`, quota de 100 `usd_cli` par semaine) pour `claude-sonnet-5-5` et `claude-opus-5-5`.
   - `cadence-catalogue construire` : 4 modèles au catalogue de l'organisation.
6. **Dépôt bac à sable préparé** par le compte du porteur (`gh`, après son accord) : `spec/SPECIFICATION.md` et `.github/workflows/ci.yml` (commit `e171eca`). La CI de `main` est verte et publie l'artefact `junit`. La spécification est déclarée (version 1), puis la planification est lancée par `POST /projets/{id}/planification`.

### Constat qui a bloqué

Le journal du projet montre `modele.choisi` avec `adaptateur: simule`. Le seul candidat était `simule-planificateur`, et les quatre modèles réels n'ont même pas été examinés. La passe simulée s'est terminée (coût simulé 0,10 €, imputé au projet). Elle a écrit dans le faux dépôt en mémoire du worker, alors que le worker lit le vrai dépôt GitHub : la planification s'arrête donc sur `planification.critique_invalide` (« sessions/critique.yaml : fichier absent ») et ouvre une escalade TECHNIQUE. Cadence a aussi créé la branche `plan/v1` sur le dépôt bac à sable.

## Défaut bloquant (à corriger avant la passe 3)

- **Où** : `backend/src/cadence/api/routes/projets.py`. `EntreePlanification(...)` (vers la ligne 211) et `EntreeProjet(...)` (vers la ligne 329) ne renseignent pas `adaptateur`. Ce champ vaut `"simule"` par défaut dans `backend/src/cadence/pilotage/types.py` (`EntreePlanification`, `EntreeProjet`). `ActivitesSelection` lit alors `catalogue_simule()` au lieu de la table `agent` (`backend/src/cadence/pilotage/activites_selection.py`, `if demande.adaptateur_projet == "simule"`). Même chose dans `backend/src/cadence/pilotage/github.py` (`EntreePlanification` d'une livraison de spécification, vers la ligne 452).
- **Reproduction** : worker et API configurés avec GitHub, passerelle et Claude Code actifs ; un accès déclaré ; `cadence-catalogue construire` ; puis `POST /projets/{id}/specification` et `POST /projets/{id}/planification`. Journal : `modele.choisi` avec `adaptateur: simule` et `candidats: ["simule-planificateur"]`.
- **Attendu** : le planificateur, puis les sessions, choisis dans le catalogue de l'organisation (`spec` § 3.5) dès qu'un catalogue réel existe, ou selon un réglage explicite du projet.
- **Obtenu** : agents simulés, écriture dans un faux dépôt en mémoire alors que le dépôt réel est lu, critique « absente », escalade TECHNIQUE.
- **Gravité** : bloquante pour tout usage réel, S-26 comme S-27 et S-28. Aucun test de bout en bout ne la voyait, car S-24 remplace les agents et GitHub.

## Critères d'acceptation (passe 2)

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Au moins 4 des 5 sessions fusionnées sans intervention humaine hors escalades prévues | ❌ | Planification arrêtée par le défaut bloquant ; aucune session créée |
| Au moins une session développée par un modèle et recettée par un modèle d'un autre fournisseur | ❌ | Idem |
| Coût total et coût par session indiqués | ❌ | Aucune session. Seule dépense réelle : ≈ 0,00003 € d'essai de la passerelle. Coût simulé imputé au projet : 0,10 € |
| CI verte ; rapport poussé ; aucun secret ni détail sensible d'infrastructure dans la PR | partiel | Rapport poussé. Aucune valeur de secret : 15 valeurs cherchées dans les journaux du pilote, 0 occurrence. CI de la PR : voir la PR |

Les indicateurs (coût par session, taux de validation en première recette, durées, escalades, incidents) et les recommandations de réglage par défaut ne sont pas mesurables : aucun agent réel n'a tourné.

## Tarifs Mistral relevés (grille du pilote, hors dépôt)

Les tarifs sont inscrits dans une grille **hors dépôt**, désignée par `CADENCE_GRILLE_TARIFAIRE`, avec date et sources en commentaire : le chargeur refuse les champs inconnus (`extra="forbid"`). Ils ne sont pas dans `config/grille-tarifaire.yaml`, car le test `tests/unitaires/test_grille_tarifaire.py::test_grille_du_depot_valide_et_sans_tarif_invente` exige que la grille du dépôt ne contienne que des agents simulés. Un premier essai dans le dépôt l'a fait échouer. Le modifier serait un changement de code, hors périmètre ; voir la suite n° 6.

| Modèle (identifiant de l'API) | Entrée $/M | Sortie $/M | Entrée €/M | Sortie €/M |
| --- | --- | --- | --- | --- |
| Mistral Small 4 (`mistral-small-2603`) | 0,15 | 0,6 | 0,1401 | 0,5604 |
| Mistral Large 4 (`mistral-large-4`) | 0,7 | 2,1 | 0,6538 | 1,9613 |

Taux : 1 EUR = 1,0707 USD, référence BCE du 2026-12-21, relue à 18 h 25. À 14 h 24, seule celle du 18/12 (1,0704) était publiée. La passerelle de cette passe a été configurée avec ce taux du 18/12 ; l'écart est d'au plus 0,0006 €/M. **Identifiant** : l'API n'expose aucun `mistral-small-4`. Small 4 y figure sous `mistral-small-2603` (alias `mistral-small-latest`, `mistral-vibe-cli-fast`) ; Large 4 sous `mistral-large-4` (alias `mistral-large-4-0`, `mistral-large-latest`). La décision du porteur (« mistral-small-4 ») est appliquée à ce modèle.

## Écarts par rapport au prompt de session

- Pilote non mené, à cause du défaut bloquant (décision du porteur : arrêt).
- **Spécification du projet jouet** : les cinq exigences de S-24 sont reprises mot pour mot. L'introduction, qui parlait du planificateur simulé, est remplacée. Une section « Contraintes techniques » est ajoutée : Python 3.12, pytest, CI publiant l'artefact `junit`. Raisons : voir défauts n° 2 et 3.
- **CI du dépôt produit** posée par le porteur. Actions officielles épinglées aux mêmes empreintes que la CI de Cadence (`checkout` v7.0.1, `setup-python` v7.1.0, `upload-artifact` v7.0.2, vérifiées sur l'API GitHub).
- API servie avec `FausseIdentite` (décision du porteur), TLS de la passerelle monté localement : tout cela hors dépôt, sans modification du code.

## Non vérifié / hypothèses

- Noms de modèles Claude acceptés par Claude Code 2.1.346 avec l'abonnement (`claude-sonnet-5-5`, `claude-opus-5-5`) : **non vérifiés**, aucune passe Claude n'a tourné.
- Onglet « Standard » de la page des prix Mistral : toujours supposé (la page propose Standard, Batch et Priority, ainsi qu'un affichage en euros qui n'a pas été capturé).
- Comportement du proxy de sortie avec `CADENCE_BAC_A_SABLE_CA_AMONT` hors tests (variable documentée « Tests uniquement ») : **non vérifié** en passe réelle.
- Le dépôt bac à sable est **public** : tout ce que les agents y pousseront sera visible.

## Problèmes rencontrés

- Le poste n'avait aucune authentification GitHub : `gh` 2.108.0 a été installé dans `~/.local/bin` depuis la publication officielle (somme SHA-256 vérifiée), puis le porteur s'est connecté.
- Port 5432 occupé côté Windows : PostgreSQL de développement déplacé sur 55432.

## Suites proposées (défauts de Cadence trouvés)

1. **Bloquant** : transmettre l'adaptateur ou le catalogue réel aux workflows depuis l'API et depuis la livraison de spécification (voir « Défaut bloquant »). Ajouter un test qui échoue quand un projet créé par l'API choisit `simule` alors qu'un catalogue réel existe.
2. **Contrat de l'artefact JUnit non transmis** : RG-08 exige un artefact `junit` dans la CI du dépôt produit (ADR 0013 : artefact absent, contrôle en échec). Pourtant, ni `AGENTS.md`, ni les gabarits, ni la documentation du porteur ne le disent. Il faut l'écrire dans `prompts/modeles/AGENTS.md.j2` et dans un guide de préparation du dépôt produit.
3. **Les agents ne peuvent pas créer la CI** : les Apps n'ont pas la permission `workflows` (`docs/GITHUB-APPS.md`), et GitHub refuse à une App toute écriture sous `.github/workflows/`. Choisir entre une CI posée par le porteur avant la planification (à documenter) et la permission `workflows` pour l'App « Agents » (à évaluer pour la sécurité).
4. **Modèle simulé en production** : quand le dépôt réel est actif, l'adaptateur `simule` écrit dans `FauxDepot`, alors que les activités lisent GitHub. Il faudrait refuser `simule` dès que `github_actif` est vrai.
5. **Passe simulée facturée** : la passe simulée (0,10 €) est imputée au budget réel du projet.
6. **Grille tarifaire** : (a) décider où vit la grille réelle (dans le dépôt, avec un test qui admet les tarifs relevés à la source, ou hors dépôt seulement) ; (b) sans champ de source ni de taux de change, ces informations ne vivent qu'en commentaires. Prévoir des champs `source` et `taux`.
7. **Port PostgreSQL de développement** : changer `CADENCE_DEV_POSTGRES_PORT` impose de réécrire `CADENCE_DATABASE_URL` à la main (déjà noté dans `.env.example`, mais facile à oublier).
8. **Racine `/api` impossible à régler sur `cadence-api`** (constaté en préparant la passe 3). `web/README.md` et `web/vite.config.ts` disent que l'API est « servie avec la racine `/api` (uvicorn `root_path`) » derrière le relais de Vite, qui retire le préfixe. Pourtant, `cadence-api` (`backend/src/cadence/api/application.py`, `main`) n'accepte que `--hote` et `--port`, et construit `uvicorn.Config` sans `root_path`. Conséquence : l'adresse de retour OAuth, calculée par `request.url_for("rappel")`, devient `http://localhost:5173/auth/rappel`, que Vite ne relaie pas vers l'API. La connexion par l'interface échoue donc avec la commande de production. Seuls les tests (`bout_en_bout.serveur`, `root_path="/api"`) règlent cette racine. Contournement du pilote, hors dépôt : le script de service force `root_path="/api"` sur `uvicorn.Config`. Correction proposée : une option `--racine` ou une variable `CADENCE_API_RACINE`, avec un test.

## Prochaine étape

1. Session de correction transverse pour la suite n° 1, au minimum ; idéalement aussi n° 2 à 4.
2. **Passe 3 de S-26** en `POSTE`, en reprenant tel quel ce qui est monté hors dépôt dans `~/cadence-pilote/` et `~/cadence-secrets/` : scripts de l'API et du porteur, Caddyfile, configuration de la passerelle, fichier `pilote.env`.
   - Avant de lancer : supprimer la branche `plan/v1` du dépôt bac à sable, et repartir d'une base neuve ou d'un nouveau projet. Le projet de la passe 2 est en `ANALYSE`, avec une escalade TECHNIQUE ouverte.
   - Relire le taux BCE du jour de la passe 3 et réécrire la grille.
   - Point d'attention inchangé (ADR 0018 § 2) : un modèle jamais évalué a le niveau 1. Imposer le modèle (`PUT /sessions/{id}/modele-impose`) si le plan contient une complexité 2.

## Préparation de la passe 3 (interface web, 2026-12-21)

À la demande du porteur, les actions de porteur de la passe 3 se feront dans l'interface web, en mode API (`VITE_API_URL=/api`, `pnpm dev`, <http://localhost:5173>), avec la vraie connexion OAuth GitHub. Préparé le 21/12 au soir, **sans démarrer aucun projet** : le lancement attend la fusion de la PR #34 (adaptateur transmis par l'API).

- **Outils** : Node.js 24.23.0 installé dans WSL, depuis nodejs.org, somme `SHASUMS256.txt` vérifiée. C'est la version `NODE_VERSION` de la CI. Le seul `pnpm` présent était celui de Windows. pnpm 12.26.0 activé par corepack (version de `packageManager`), puis `pnpm install --frozen-lockfile`.
- **Base et file neuves** : base `cadence_pilote3` migrée, file de tâches Temporal `pilote-s26-p3`. Le projet simulé de la passe 2, avec sa planification en attente sur l'ancienne file, ne peut pas reprendre.
- **Compte du porteur** autorisé en `ADMIN` (`cadence-utilisateur ajouter`).
- **API** : `cadence-api` de production, avec les variables OAuth lues dans le fichier des secrets hors dépôt (noms seulement : `CADENCE_GITHUB_OAUTH_CLIENT_ID`, `CADENCE_GITHUB_OAUTH_CLIENT_SECRET`) et la racine `/api` forcée (suite n° 8).
- **Vérifié** :
  - `GET /api/sante` par le relais de Vite : 200 ;
  - `GET /api/auth/connexion` : 302 vers GitHub, avec `redirect_uri=http://localhost:5173/api/auth/rappel`, l'URL déclarée dans l'OAuth App.

### Première connexion du porteur par l'interface (2026-12-21, 19 h 10 à 19 h 25)

Échec de la connexion. Diagnostic d'après le journal d'accès de l'API et la table `audit` :

1. **1er essai** : `GET /api/auth/rappel` reçu **sans aucun paramètre** (ni `code` ni `state`). L'audit consigne `auth.connexion` `REFUSEE` (« mismatching_state »), et l'écran affiche « GitHub n'a pas confirmé votre identité » (`/connexion?erreur=github`). La cause de ce rappel vide n'est pas établie (rechargement ou retour arrière sur l'adresse de rappel probables). Ce n'est pas un problème de configuration : le même navigateur réussit l'essai suivant.
2. **2e essai** : rappel GitHub accepté (`auth.connexion` `ACCEPTEE`), `GET /auth/etat` 200, `POST /auth/second-facteur/inscription` 200. **La session a donc bien survécu au rappel.** Trois codes sont ensuite refusés comme faux (`auth.second_facteur` `REFUSEE`, sans rejeu). Une 4e tentative arrive après l'expiration de l'étape du second facteur (5 minutes, `DUREE_ETAPE_SECOND_FACTEUR`) : elle reçoit « Connexion GitHub requise avant le second facteur » (401), sans audit.
3. **Configuration vérifiée et inchangée** :
   - cookie `cadence_session` en `SameSite=Lax`, chemin `/`, sans exigence HTTPS (`CADENCE_API_COOKIE_SECURISE=false`) ;
   - même hôte `localhost:5173` de bout en bout, `CADENCE_DASHBOARD_URL=http://localhost:5173` (contrôle d'origine) ;
   - horloge de WSL à 5 s de celle de GitHub, alors que la vérification tolère un pas de 30 s de part et d'autre (`FENETRE_TOTP`) ;
   - TOTP standard (pyotp : SHA-1, 6 chiffres, 30 s).

   Les codes refusés viennent donc, selon toute vraisemblance, d'un secret mal enregistré à la main dans l'application d'authentification.
4. **Secret régénéré** : l'ancien secret a été partiellement exposé dans une capture. Il n'avait jamais été activé (`utilisateur.totp_chiffre` vide) et ne vivait que dans le cookie de session. La clé de signature des sessions (`CADENCE_API_CLE_SESSION`, hors dépôt) a été remplacée et l'API redémarrée : tout cookie existant est invalide, et l'ancien secret ne peut plus être activé. La prochaine connexion crée un nouveau secret.

**Défauts de l'interface** (suites proposées) :

- **I1 — Pas de QR code** : l'écran « Activer le second facteur » (`web/src/ecrans/connexion.tsx`, `SecretAEnregistrer`) n'affiche que le secret en texte, par groupes de quatre, et un lien `otpauth://`. Ce lien n'ouvre rien sur un poste sans application associée, et la saisie à la main favorise les erreurs. L'API fournit pourtant l'adresse `otpauth` complète : un QR code est attendu (`docs/DESIGN.md`, accessibilité : garder aussi le texte).
- **I2 — Message trompeur au rappel** : un refus pour état OAuth incohérent (`mismatching_state`) est présenté comme « GitHub n'a pas confirmé votre identité », sans dire de recommencer depuis le bouton de connexion.
- **I3 — Expiration silencieuse de l'étape du second facteur** : après 5 minutes, l'écran reste sur la saisie du code et ne répond que « Connexion GitHub requise avant le second facteur ». Il n'affiche ni compte à rebours ni bouton pour recommencer la connexion.
- **I5 — Lettre « O » confondue avec le chiffre zéro (cause des codes refusés)** : le secret est en base32 (RFC 4648 : lettres A à Z et chiffres 2 à 7, ni 0, ni 1, ni 8, ni 9). L'écran l'affiche en `font-mono`, où le « O » ressemble à un zéro : le porteur l'a saisi comme un zéro, d'où un secret différent et des codes toujours faux (constaté au 3e essai, 19 h 32). L'écran n'offre pas non plus de bouton pour copier le secret. Corrections proposées : un QR code (I1), un bouton de copie, une police qui distingue « O » de « 0 », et une phrase rappelant que le secret ne contient pas de zéro. Le secret de ce 3e essai figurait en entier dans une capture : la clé de session a de nouveau été remplacée et l'API redémarrée (19 h 34), donc ce secret ne peut plus être activé.
- **I6 — Secret obsolète laissé à l'écran** : quand la session expire ou est révoquée pendant l'étape du second facteur (ici après le remplacement de la clé de session), l'écran garde le secret déjà invalide et la saisie du code. Il ne répond que « Connexion GitHub requise avant le second facteur ». Il devrait effacer le secret et renvoyer à la connexion GitHub. Constaté le 21/12 vers 19 h 40.
- **I4 — Codes refusés sans aide** : « Code incorrect ou expiré » ne rappelle ni de vérifier le secret saisi ni le réglage « basé sur le temps ». Il n'indique pas non plus le nombre d'essais restants (cinq par quinze minutes).

### Point de conformité : clé Vibe utilisée hors de Vibe CLI (passe 2)

Le porteur a signalé le 22/12 que `CADENCE_TEST_MISTRAL_STUDIO_KEY` contenait jusqu'alors **une clé Vibe**, et non une clé Studio. La spécification (§ 3.5) interdit de remettre une clé Vibe à un autre outil que Vibe CLI. Pendant la passe 2 (21/12), cette clé a pourtant servi hors de Vibe CLI :

- `GET https://api.mistral.ai/v1/models`, appelé directement : vérification d'accès de l'étape 3, puis relecture des identifiants des modèles ;
- `cadence-catalogue construire` (même appel, depuis Cadence) ;
- la passerelle LiteLLM, qui l'a portée sous `CADENCE_PASSERELLE_CLE_MISTRAL_STUDIO` : **deux appels d'essai** `POST /v1/chat/completions` (`mistral-small-2603`, `mistral-large-4`), ≈ 0,00003 € selon les tarifs de la grille. La passerelle est aussi restée démarrée avec cette clé, du 22/12 à 07 h 14 jusqu'à son arrêt à 08 h 00 environ, sans recevoir d'appel ;
- le coffre de la base de la passe 2 (`cadence`), où elle est enregistrée, chiffrée, pour l'accès `mistral-studio` de ce projet abandonné.

Aucun agent n'a tourné avec elle. La passe 1, en cloud, n'avait pu l'utiliser : le secret réseau de l'environnement remplaçait l'en-tête.

**Mesures du 22/12** :
- passerelle arrêtée, puis fichier de clés réécrit avec la nouvelle clé Studio ; cette clé est vérifiée par `GET /v1/models` (200) ;
- la clé Vibe est désormais portée par `CADENCE_TEST_MISTRAL_VIBE_KEY`, reportée vers `CADENCE_VIBE_CLE` pour la seule CLI Vibe ;
- l'appel au point d'accès du catalogue de Vibe (`/model-catalog`) avec cette clé a été écarté pour la même raison.

**Suite proposée** : Cadence ne peut pas distinguer une clé Vibe d'une clé Studio (même format, même hôte). Il faudrait au moins en avertir dans l'écran de déclaration d'un accès `cle_api` Mistral.

## Passe 3 — pilote réel, actions du porteur dans l'interface (2026-12-22)

| Champ | Valeur |
| --- | --- |
| Type | Développement (exploitation), passe 3 |
| Début | 2026-12-22 07 h 13 (heure de Paris), après la fusion de #34 (`4b3da9e`) |
| Environnement | `POSTE` |
| Secrets utilisés | ceux de la passe 2, plus `CADENCE_TEST_MISTRAL_VIBE_KEY`, `CADENCE_GITHUB_OAUTH_CLIENT_ID` et `CADENCE_GITHUB_OAUTH_CLIENT_SECRET` (noms seulement) |

### Mise en place

- **Code et workflows** : `main` intégrée dans la branche de session. Les workflows de la passe 2 (`planification-…` et son escalade) sont arrêtés (`terminate`), et le worker comme l'API ont redémarré sur ce code. Base `cadence_pilote3` neuve, file `pilote-s26-p3`.
- **Adaptateurs actifs** : moteur neutre (passerelle en HTTPS par la terminaison TLS locale), Vibe CLI 3.2.3 (image `infra/images/passe-vibe`, telle quelle), Claude Code CLI 2.1.346, App « Orchestrateur ».
- **Projet** « Carnet de notes » créé **par l'API**, faute de bouton dans l'interface (I7) : budget total et mensuel 15 €, 3 € par passe, deux passes en parallèle, trois recettes. L'appel passe par une seconde instance de l'API de production sur 127.0.0.1:8001, avec l'identité factice d'un compte de service `porteur-pilote` et le vrai TOTP. Le porteur reste connecté par OAuth sur l'instance de l'interface.
- **Accès déclarés par l'API** :

| Accès | Type | Modèles | Plafond |
| --- | --- | --- | --- |
| `mistral-studio` | `cle_api` (moteur neutre) | `mistral-small-2603` (Small 4), `mistral-large-4` | 15 € par mois |
| `mistral-vibe` | `abonnement` (Vibe CLI) | `mistral-large-4-0` | 15 `usd_cli` par semaine glissante |
| `claude-abonnement` | `abonnement` (Claude Code CLI) | `claude-sonnet-5-5`, `claude-opus-5-5` | 15 `usd_cli` par semaine glissante |

- **Identifiants vérifiés** :
  - Mistral : `mistral-small-4` est absent de `GET /v1/models`, d'où `mistral-small-2603`.
  - Vibe : seul l'alias inscrit dans le code de Vibe 3.2.3 (`DEFAULT_ACTIVE_MODEL_CONFIG`, `mistral-large-4-0`) est déclaré. Les autres alias viennent d'un catalogue que seule la CLI télécharge, et l'alias de Small 4 dans Vibe est **non vérifié**.
  - Claude : `claude-sonnet-5-5` et `claude-opus-5-5` répondent au CLI officiel sur l'abonnement (`subtype: success`, coût indicatif 0,03 $ et 0,06 $).
- **Passerelle** régénérée (`cadence-passerelle configurer`) aux tarifs de la grille hors dépôt, au taux BCE du 21/12, dernier publié le 22/12 au matin. **Catalogue** : 5 modèles réels, aucune ligne `simule`.

### Défauts de l'interface (suite)

- **I7 — Aucun bouton pour créer un projet** : l'interface n'offre aucun moyen de créer un projet, alors que `POST /projets` existe. Le projet du pilote a donc été créé par l'API.
- **I8 — Sans projet, tous les menus affichent le même écran vide** : avant la création du premier projet, chaque entrée du menu mène au même écran vide. Rien n'indique quoi faire ni comment créer un projet.

- **I9 — Aucun écran pour déclarer la spécification** : `POST /projets/{id}/specification` existe, mais aucun écran ne l'appelle, alors que l'interface propose « Lancer la planification » (écran du plan). Or l'API refuse la planification tant qu'aucune spécification n'est déclarée (409). La spécification du pilote (commit `e171eca`, `spec/`) a donc été déclarée par l'API le 22/12 à 08 h 15.

### Agent de la passe `passe-01a29c8c-…-plan-v1-1` (constat du 22/12 à 08 h 36)

**Quel agent**, d'après la base `cadence_pilote3` :

- Table `passe`, id `01a29c93-0c8f-7004-b5cf-8fecd481f853` : `PLANIFICATION` n° 1, `EN_COURS` depuis 08:06:52, `modele = claude-opus-5-5`, **`agent_id` vide**, sans coût ni jetons.
- Table `agent` : l'entrée du catalogue pour ce modèle existe (`01a29c8d-caca-…`, adaptateur `claude_code`, `abonnement`). La passe ne la référence pourtant pas. **Défaut D-P3-1** : `passe.agent_id` n'est pas renseigné, et le lien passe → agent n'est donc lisible que par le nom du modèle.
- Table `evenement`, `modele.choisi` (08:06:51) : `adaptateur: claude_code`, `acces: claude-abonnement`, `modele: claude-opus-5-5`, étape `critique`, complexité 1. Candidats : `claude-opus-5-5`, `claude-sonnet-5-5`, `mistral-large-4` et `mistral-small-2603`. `mistral-large-4-0` (Vibe) est écarté pour son rôle : « adaptateur vibe sans ce rôle », Vibe ne planifiant pas.
  - **Défaut D-P3-2** : les trois autres candidats sont écartés comme `PLUS_CHER` (« coût attendu 2,00 € par session validée »), alors que le modèle retenu a le même coût attendu. Tous les modèles, jamais évalués, ont le même niveau (1) et le même coût par défaut : le départage est en fait un ordre alphabétique, présenté comme un écart de coût. De plus, la `justification` ne cite que l'écart de Vibe.

**Ce que dit le journal du worker** : l'agent n'a **jamais démarré**.
- L'activité `demarrer_passe` échoue à chaque tentative (34 à 08:35, une par minute, reprises de Temporal), parce que la demande du jeton de l'App « Agents » limité au dépôt (`POST /app/installations/{id}/access_tokens`, `repositories: [cadence-bac-a-sable]`) reçoit **422** : « There is at least one repository that does not exist or is not accessible to the parent installation ».
- **Cause** : l'installation de l'App « Agents » ne donne accès qu'au dépôt `henribesnard/cadence`, celui de Cadence lui-même. Le dépôt bac à sable n'en fait pas partie. L'App « Orchestrateur », elle, est bien installée sur le seul dépôt bac à sable.
- La vérification de la passe 2 (« lecture du dépôt bac à sable : 200 » avec le jeton Agents) était un **faux positif** : ce dépôt est public.
- **À faire par le porteur** (*Settings > Applications > Installed GitHub Apps*, App « Agents ») : ajouter le dépôt bac à sable à l'installation. Il faudrait aussi en retirer le dépôt de Cadence (moindre privilège : un jeton d'agent n'a rien à écrire dans Cadence). La passe reprendra d'elle-même à la tentative suivante.
- **Défaut D-P3-3** : un échec permanent (422 : dépôt hors installation) est relancé indéfiniment, une fois par minute. Cadence ne le classe pas comme erreur de configuration, n'ouvre aucune escalade, et la passe reste `EN_COURS` sans aucun signe visible.

**Les deux requêtes Studio de 08:33** : elles ne viennent d'**aucun composant de Cadence** d'après les traces disponibles.
- Aucune passe n'a tourné. Le moteur neutre n'a pas été choisi, et la passe choisie n'a pas démarré.
- La passerelle n'a relayé **aucun appel** le 22/12. Son journal ne montre depuis son démarrage (08:01) que la liste des modèles chargés, et `LiteLLM_SpendLogs` ne contient que les deux appels d'essai de la passe 2, le 21/12.
- Aucune clé virtuelle n'est ouverte (`LiteLLM_VerificationToken` vide).
- Les seuls appels à Studio depuis ce poste le 22/12 sont deux `GET /v1/models` : ma vérification de la nouvelle clé, vers 08:00, et `cadence-catalogue construire`, vers 08:02. Ce sont deux lectures de liste, sans génération ni jeton.
- **Non expliqué** : soit la console de Mistral compte ces deux lectures avec un décalage d'horodatage, soit la clé Studio a servi ailleurs. Pour trancher, il faut le point d'accès et le modèle que la console associe à ces deux requêtes.

**I10 — L'interface n'affiche ni l'adaptateur ni l'accès d'une passe** :
- **Journal** : `passe.lancee` est résumé en « Passe de planification lancée avec claude-opus-5-5 ». Le modèle apparaît, mais ni l'adaptateur ni l'accès. `modele.choisi`, qui porte l'adaptateur, l'accès, les candidats et la justification, ne s'affiche que comme « Événement « modele.choisi » » (`web/src/donnees/conversion.ts`, cas par défaut de `resumerEvenement`).
- **Sessions** : `versSession` force `modele_choisi: null` (`conversion.ts`). L'écran n'affiche donc jamais le choix réel, et une passe de planification, sans session, n'y figure pas.
- **Agents** : les libellés ne connaissent que `simule`, `moteur_neutre` et `cli_abonnement` (`LIBELLES_ADAPTATEUR`), alors que les adaptateurs réels s'appellent `claude_code` et `vibe`. De même, `agents.tsx` teste `adaptateur === "cli_abonnement"`, ce qui n'est jamais vrai.
- **Aucun écran ne montre l'échec répété de `demarrer_passe`** (D-P3-3) : la passe paraît simplement « en cours ».

### Passe de planification après la correction de l'installation (22/12, 08 h 42 à 08 h 44)

- **08:42:11** : le porteur ajoute le dépôt bac à sable à l'installation de l'App « Agents » (et vérifie celle de l'Orchestrateur). Vérifié : les deux Apps n'accèdent plus qu'au dépôt bac à sable, et le jeton Agents limité au dépôt est accordé (201). La passe démarre d'elle-même à la tentative suivante (reprise de Temporal), derrière le proxy de sortie.
- **L'agent réel fait son travail** : Claude Code CLI, `claude-opus-5-5`, accès `claude-abonnement`, pousse `sessions/critique.yaml` sur `plan/v1` en environ deux minutes, pour un coût indicatif de 0,3551 `usd_cli` (table `cout`). La critique est pertinente. Elle relève dix manques de la spécification : modèle d'une note, mode de saisie, absence de commande de relecture, stockage, sémantique de la recherche, export, emplacement du guide, version, codes d'erreur… Elle note aussi l'absence de `AGENTS.md` et de `docs/FORMAT-PLAN.md`.
- **08:44:18 : Cadence classe pourtant la passe en `ECHEC`**, avec le motif « type de passe « planification » hors de la machine à états ». Elle ouvre l'escalade TECHNIQUE « La passe critique du planificateur a échoué », avec les options « Relancer la passe du planificateur » (recommandée) ou « Abandonner cette planification ».

**Défaut bloquant D-P3-4 — aucun adaptateur réel ne peut conclure une passe de planification.**
- `AdaptateurCliAbonnement` (`backend/src/cadence/adaptateurs/cli_abonnement.py`, vers la ligne 319) et `AdaptateurMoteurNeutre` (`moteur_neutre.py`, `conclure`, vers la ligne 292) traduisent toujours le compte rendu de l'agent par `compte_rendu.vers_interface`.
- Or cette fonction lève `ValueError` pour `type_passe: planification`, comme sa documentation l'annonce (« La planification n'est pas une passe de session (session 22) : elle n'a pas d'équivalent dans la machine à états »).
- Seul l'agent simulé (`simule.py`) traite la planification à part. Les essais de S-22 et de S-24 ne l'ont donc jamais vu, et la correction de l'adaptateur (#34) l'a rendu atteignable.
- **Reproduction** : projet piloté par l'API avec un catalogue réel, puis « Lancer la planification ». La passe de critique se termine en `ECHEC` avec ce motif, quel que soit le travail de l'agent.
- **Attendu** : la passe de planification est acceptée sur son compte rendu (type `planification`), puis la planification contrôle `sessions/critique.yaml`.
- **Conséquence** : relancer la passe (l'option recommandée de l'escalade) reproduirait le même échec et consommerait de nouveau l'abonnement. Le pilote ne peut pas aller au-delà de la critique.

**Défaut D-P3-5 — références absentes du dépôt produit** : le gabarit de planification demande de lire `AGENTS.md` et `docs/FORMAT-PLAN.md`. Ni l'un ni l'autre n'existe dans le dépôt produit avant la première planification : `AGENTS.md` est écrit par l'étape « plan », et `docs/FORMAT-PLAN.md` n'existe que dans le dépôt de Cadence. L'agent le signale comme un manque, et devrait deviner le format du plan à l'étape suivante.

**Défaut D-P3-6 — le coût d'une passe en échec n'apparaît pas sur la passe** : `passe.cout_eur` = 0 et les jetons sont vides, alors que la table `cout` enregistre 0,3551 `usd_cli` pour cette passe.

## Exigences du porteur sur les quotas (session d'évolution après S-26)

Exigences exprimées par le porteur le 22/12, à traiter dans une session d'évolution distincte. Les mécanismes actuels sont **gardés tels quels** pendant le pilote. Pour chaque exigence : l'existant (`backend/src/cadence/domaine/budgets.py`, adaptateurs `vibe.py` et `claude_code.py`), puis l'écart.

1. **Un mode par accès** : pourcentage du forfait pour un abonnement, montant pour une clé à l'usage.
   - *Existant* : `cle_api` → `plafond_mensuel_eur` ; `abonnement` → `LimiteQuota(unite, limite, fenetre, nb)` dans l'unité que rapporte la CLI. Les deux adaptateurs ne rapportent que `usd_cli`, un coût indicatif en dollars (`total_cost_usd` de Claude Code, `cost_usd` de Vibe).
   - *Écart* : aucune notion de pourcentage du forfait. Ni l'allocation ni la consommation du forfait ne sont connues, et aucune CLI ne publie le pourcentage consommé. Le porteur ne peut donc pas écrire « s'arrêter à 80 % de l'allocation Vibe » ; il doit deviner un équivalent en `usd_cli`. Une clé Studio qui puise dans un **crédit inclus** au forfait (Mistral Pro, déjà consommé à 65 %) n'est représentable qu'en euros par mois, sans lien avec ce crédit.
2. **Un seuil d'arrêt réglable**.
   - *Existant* : `enveloppe_bloquante` bloque à 100 % (`atteinte`), ou dès que le coût estimé ferait dépasser une enveloppe en euros. Les seuils réglables (`seuils_alerte`, 80 et 100 par défaut) ne déclenchent que des **alertes**.
   - *Écart* : le seuil d'arrêt est fixé à 100 %. Pour s'arrêter plus tôt, il faut baisser la limite elle-même, ce qui fausse l'affichage de la jauge.
3. **Des fenêtres de réinitialisation (5 h glissantes, hebdomadaire, mensuelle), avec reprise automatique**.
   - *Existant* : `Fenetre.HEURE` avec `nb=5` couvre les 5 heures glissantes. `Fenetre.SEMAINE` compte les 7 derniers jours, `Fenetre.MOIS` le mois civil dans le fuseau du porteur. La reprise est implicite : l'ordonnancement réévalue les enveloppes à chaque tour, et une enveloppe glissante se libère à mesure que les dépenses sortent de la fenêtre.
   - *Écart* : « hebdomadaire » et « mensuelle » ne peuvent pas être **ancrées** sur la date de réinitialisation du fournisseur (jour et heure de renouvellement du forfait). Le mois est civil et la semaine glissante. Aucune heure de reprise n'est calculée ni affichée pour une fenêtre glissante, et la reprise n'est pas annoncée au porteur (pas d'événement « reprise » au journal).
4. **L'heure de reprise annoncée par le fournisseur passe avant la règle configurée**.
   - *Existant* : `QuotaEpuise.reprise` et `SignalementQuota.fin` donnent déjà la priorité à une reprise annoncée. À défaut, un délai fixe s'applique (`DELAI_REPRISE_QUOTA`, 1 h).
   - *Écart* : **aucun adaptateur ne remplit `reprise`**. `quota_claude` garde le message « You've hit your 5-hour limit · resets … » sans en lire l'heure, et `quota_vibe` n'en reçoit aucune. La règle de 1 h s'applique donc toujours. Une fenêtre de quota configurée ne sert pas non plus d'heure de reprise après un épuisement signalé.
5. **Un suivi par accès et par modèle**.
   - *Existant* : les enveloppes sont par projet et par accès (`Depense.acces`). Le coût par modèle n'est exposé que dans les indicateurs (S-25 : coût par session fusionnée, validation par modèle).
   - *Écart* : aucune enveloppe ni jauge **par modèle**. Par exemple, il est impossible de limiter Opus à part de Sonnet sur le même abonnement, alors que Claude annonce une limite propre à Opus (« Opus limit ») : `Depense` ne porte pas le modèle.

### État à la fin de la passe 3 (bloquée) et procédure de reprise

**Bloquée** le 22/12 sur D-P3-4, décision du porteur : arrêt, sans réponse à l'escalade. État conservé :

- projet « Carnet de notes » (`01a29c8c-d8de-73e4-a9f3-5f12c7032e7f`), base `cadence_pilote3` ;
- workflow `planification-01a29c8c-…` en attente de la réponse à l'escalade TECHNIQUE `01a29cb5-51c9-…`, file `pilote-s26-p3` ;
- passe n° 1 de planification en `ECHEC` ; `sessions/critique.yaml` poussé sur `plan/v1` du dépôt bac à sable ;
- dépenses : 0,3551 `usd_cli` sur l'abonnement Claude, aucune sur Studio ni sur Vibe.

**Procédure de reprise** (passe 4, poste du porteur), une fois la correction de D-P3-4 fusionnée (si possible avec D-P3-5) :

1. Synchroniser : `git fetch origin`, puis intégrer `main` dans `session/26-pilote-reel` ; `cd backend && uv sync --frozen` ; `make migrer` si la correction ajoute une migration.
2. Ouvrir la passe 4 dans le journal de `ROADMAP.md` sur `main`.
3. Démarrer la pile avec la même configuration (`set -a; . ~/cadence-secrets/pilote.env; set +a`) :
   - `make infra-up`, qui retrouve les volumes `cadence_postgres` et `cadence_temporal` ;
   - la terminaison TLS (`docker start cadence-pilote-tls`, ou le `docker run` de la passe 2 ; le volume `cadence-pilote-tls-donnees` garde la même autorité) ;
   - `make passerelle-up` ;
   - le worker (`uv run python -m cadence.pilotage.worker`), **sur le nouveau code** ;
   - l'API de l'interface (`~/cadence-pilote/api_interface.py`) et celle de service (`~/cadence-pilote/api_service_8001.py`) ;
   - `VITE_API_URL=/api pnpm dev` dans `web/`.
4. Vérifier : `/api/sante` 200 ; jetons des deux Apps (201) et dépôts accessibles (bac à sable seulement) ; passerelle joignable en HTTPS depuis `cadence-sortie` ; catalogue de 5 modèles sans `simule`. Relire le taux BCE du jour et régénérer la grille et la passerelle s'il a changé.
5. **Ne pas recréer de projet.** Dans l'interface, le porteur répond à l'escalade « La passe critique du planificateur a échoué » par **« Relancer la passe du planificateur »**. La planification reprend dans le même workflow (passe de critique n° 2), avec le code corrigé des activités. Temporal rejoue l'historique du workflow : la correction ne doit pas changer le code des workflows de planification sans les gardes de version prévues (`workflow.patched`). Sinon, l'escalade est à abandonner et la planification à relancer.
6. Supprimer `sessions/critique.yaml` de `plan/v1` n'est pas nécessaire : la nouvelle passe le réécrit sur la même branche.
7. Suivre la suite du parcours : critique, questions du porteur (escalades), plan, approbation dans l'interface, sessions, recettes et fusions. Arrêt si le total dépasse 15 €.

## Passe 4 — reprise sur le même projet (2026-12-22, 16 h 26 à 17 h 15)

Procédure suivie : « Procédure de reprise de la passe 4 de S-26 » de `rapports/correction-interface-reserves.recette.md` (après #35, #37 et #38). Commandes exécutées par l'agent, actions de porteur dans l'interface. Aucun projet recréé, aucun workflow terminé, aucun `down -v`.

### Reprise

- Branche mise à jour par fusion de `main` (`a19d2f0`), `uv sync --frozen`, `pnpm install --frozen-lockfile`.
- Variables : base `cadence_pilote3`, file `pilote-s26-p3`, gitleaks, osv-scanner et docker présents, `CADENCE_AGENT_SIMULE` absente.
- Taux BCE du 2026-12-22 : 1 EUR = 1,0690 USD (au lieu de 1,0707). Grille du pilote mise à jour (Small 4 : 0,1403 / 0,5613 € ; Large 4 : 0,6548 / 1,9645 € par million de jetons) et configuration de la passerelle régénérée.
- Écarts à la procédure (D-P4-8) : `CADENCE_GITHUB_OAUTH_CLIENT_ID` et `_SECRET` ajoutés à `pilote.env` (noms seulement vérifiés) ; terminaison TLS reconnectée au nouveau réseau `cadence_default`, même volume et même autorité.
- Temporal : `PlanificationWorkflow` et `EscaladeWorkflow` toujours `Running`, aucun ancien worker. Le nouveau worker les reprend sans erreur de non-déterminisme.
- Vérifications : `/api/sante` 200, adresse de rappel OAuth `http://localhost:5173/api/auth/rappel`, jetons des deux Apps 201 (bac à sable seulement, sans permission `workflows`), passerelle 200 en HTTPS, 5 modèles sans `simule`, CI du bac à sable présente avec artefact `junit` sur `main`.

### Déroulé

| Heure | Fait |
| --- | --- |
| 16:35 | Le porteur répond « Relancer la passe du planificateur ». Décision consignée dans `decisions/` du bac à sable. |
| 16:35–16:37 | Critique (passe 2, Claude Code, `claude-opus-5-5`, abonnement Claude) **acceptée** : 11 manques, 3 contradictions, 8 hypothèses ; Q2 bloquante, Q3 à Q11 à défaut. |
| 16:39 | Le porteur répond A à Q2 (texte libre et commande `carnet lister`). |
| 16:39–16:44 | Plan (passe 3) : 5 sessions en 3 phases, contrôles du plan réussis, PR [PLAN] #1 à CI verte. Revue de l'agent du pilote : cohérent avec la spécification et la décision Q2 ; sessions toutes en série (04 dépend de 03 sans nécessité). |
| 16:47 | Le porteur approuve le plan. Fusion `5daf469`, 5 sessions créées. **Fausse réparation R1** créée 7 s plus tard (D-P4-1). |
| 16:47–16:49 | R1 : l'agent constate une CI verte, se déclare bloqué et escalade. |
| 16:49 | Session 01 lancée (Claude Code, `claude-opus-5-5`). |
| 16:53 | Le porteur abandonne R1 depuis sa fiche ; l'escalade est annulée d'elle-même. PR #2 du bac à sable restée ouverte. |
| 16:54 | Passe 1 de 01 terminée (PR #3, CI verte) mais rejetée sans motif par RG-10 (D-P4-2) ; relance. |
| 16:59 | Passe 2 de 01 : 9 fichiers, 13 tests, tous les contrôles réussis ; rejetée par RG-10. RG-06 écarte `claude-opus-5-5`, la complexité passe à 2 : « aucun modèle disponible » (D-P4-4), session 01 `BLOQUEE`. |
| 17:05 | Décision du porteur : passe 4 arrêtée, classée bloquée sur D-P4-2. Escalade « Aucun modèle disponible… » laissée ouverte. |

### Mesures

| Élément | Passes | Durée | Consommation | Coût en euros |
| --- | --- | --- | --- | --- |
| Planification (critique en échec, passe 3) | 1 | 37 min (dont 35 min de relances du jeton, D-P3-3) | 0,3551 `usd_cli` | 0 |
| Planification (critique et plan, passe 4) | 2 | 1 min 45 + 4 min 48 | 1,5938 `usd_cli` | 0 |
| R1 (fausse réparation) | 1 | 2 min 07 | 0,4553 `usd_cli` | 0 |
| Session 01 (socle), non fusionnée | 2 | 4 min 48 + 4 min 49 | 1,5805 `usd_cli` | 0 |
| **Total du projet** | 6 | | **3,9847 `usd_cli`** | **0 €** (plafond 15 €) |

Toutes les passes ont tourné sur l'abonnement Claude : la sélection choisit `claude-opus-5-5` par ordre alphabétique faute d'évaluation, et n'a jamais retenu la clé Studio ni Vibe. Aucune session fusionnée : le coût par session fusionnée n'est pas mesurable. Aucune session développée et recettée par des fournisseurs différents.

### Critères d'acceptation de S-26 à la fin de la passe 4

| Critère | État |
| --- | --- |
| Au moins 4 sessions sur 5 fusionnées | ❌ aucune (D-P4-2) |
| Dépense sous 15 € | ✅ 0 € (3,98 `usd_cli` d'abonnement, indicatif) |
| Une session développée et recettée par des fournisseurs différents | ❌ aucune recette lancée |
| Coûts, durées, escalades et incidents mesurés | ✅ ci-dessus |

### État conservé et reprise (passe 5)

Conservés : volumes `cadence_postgres`, `cadence_temporal`, `cadence-pilote-tls-donnees` ; workflows `ProjetWorkflow`, sessions 01 à 05 et escalade « Aucun modèle disponible pour la passe de développement de la session 01 » ouverte ; PR #3 (travail de la session 01, CI verte) et PR #2 (R1, à fermer) dans le bac à sable.

Reprise après la correction de D-P4-2 (avec de préférence D-P4-1, D-P4-3 et D-P4-4) : même procédure que la passe 4 (étapes 1 à 7), en tenant compte de D-P4-8. Puis vérifier que `SessionWorkflow` 01 attend toujours, et que le porteur réponde à l'escalade de la session 01 (« Accepter un modèle de niveau inférieur » ; la correction de D-P4-4 dira laquelle convient). Ne recréer aucun projet. Si la correction change le code d'un workflow sans garde de version (`workflow.patched`), le signaler avant de redémarrer le worker.

## Passe 5 — projet mené à son terme (2026-12-22, 19 h 26 à 21 h 35)

Procédure suivie : « Procédure de reprise de la passe 5 de S-26 » de `rapports/correction-pilote-passe-4.recette.md` (après #39). Commandes exécutées par l'agent, actions de porteur dans l'interface et sur GitHub. Aucun projet recréé, aucun workflow terminé, aucun `down -v`, aucune erreur `TMPRL1100` dans tout le journal du worker.

### Reprise

- Branche mise à jour par fusion de `main` (`19d0fbc`) ; image Claude Code reconstruite (Python 3.12.16, uv 0.13.13, Claude Code 2.1.346).
- Variables, outils et taux BCE vérifiés (1,0690, inchangé : grille non modifiée). Terminaison TLS reconnectée au réseau `cadence_default` (procédure).
- **Écart** : Temporal comptait, en plus des workflows attendus, `SessionWorkflow` R2 et `PasseWorkflow` 01-3, et l'escalade ouverte était celle de R2 (D-P5-1, D-P5-6). Arrêt et information du porteur, qui a décidé de reprendre sur cet état.
- **Sauvegarde demandée par le porteur** avant le worker : infrastructure arrêtée sans `-v`, volumes `cadence_postgres` et `cadence_temporal` archivés hors dépôt (dossier privé du porteur, droits 600), archives relues (base Temporal intègre, 48 tables ; répertoire PostgreSQL complet), infrastructure redémarrée.
- Vérifications : API 200, jetons des deux Apps 201 (bac à sable seulement), passerelle 200 en HTTPS.

### Déroulé

| Heure | Fait |
| --- | --- |
| 19:36 | La passe 01-3 (lancée en passe 4) se termine : l'agent, qui a lu la décision C, se déclare bloqué et demande s'il faut lever le blocage. |
| 20:09 | Le porteur ferme les PR #2 et #4, abandonne R2 (escalade annulée d'elle-même), exclut `mistral-large-4` dans Réglages et répond A sur la session 01. Aucune fausse réparation après le commit de la décision. |
| 20:10–20:13 | Session 01, passe 4 : **acceptée** (13 tests). |
| 20:13–20:17 | Recette de 01 par **Vibe** (`mistral-large-4-0`, abonnement Mistral) : VALIDÉE. Fusion de la PR #3 à 20:17:16. |
| 20:17–20:29 | Session 02 développée du premier coup (86 tests) ; escalade de recette (complexité 2), réponse B ; recette Vibe validée ; PR #5 fusionnée. |
| 20:29–20:40 | Session 03 (119 tests) ; escalade de recette (niveau du développeur, D-P5-4), réponse B ; PR #6 fusionnée. |
| 20:40–20:51 | Session 04 ; même escalade, réponse B ; PR #7 fusionnée. |
| 20:51–20:57 | Session 05, passe 1 : code et guide poussés, mais l'agent n'ouvre pas la PR (D-P5-5) et escalade. |
| 21:13–21:18 | Réponse B ; passe 2 : l'agent ouvre la PR #8, passe acceptée ; escalade de recette, réponse B à 21:24. |
| 21:23–21:28 | Recette Vibe validée ; PR #8 fusionnée à 21:28:21 ; **`projet.termine`** à 21:28:22. CI de `main` verte sur `9274fc8`, aucune PR ouverte. |

### Mesures

Consommations en `usd_cli` : valeur indicative rapportée par Claude Code CLI sur l'abonnement, sans dépense en euros. Durées : du premier lancement à la fusion.

| Session | Passes | Durée | Consommation (Claude) | Remarque |
| --- | --- | --- | --- | --- |
| Planification | 3 | critique 1 min 45, plan 4 min 48 | 1,9489 | dont 0,3551 pour la passe en échec de la passe 3 |
| 01 Socle | 5 (4 dév., 1 recette) | 3 h 28 (dont l'arrêt entre les passes 4 et 5) ; 7 min pour la dernière passe et la recette | 2,4559 | trois passes perdues sur les défauts D-P4-2 et D-P5-1 |
| 02 Saisie et relecture | 2 | 12 min | 0,9663 | dont 3 min d'attente de la réponse du porteur |
| 03 Recherche | 2 | 11 min | 0,7179 | idem |
| 04 Export | 2 | 11 min | 0,9189 | idem |
| 05 Guide | 3 | 37 min | 1,6250 | une passe de plus (D-P5-5), 16 min d'attente du porteur |
| R1, R2 (fausses réparations) | 2 | 2 min chacune | 0,9572 | D-P4-1, corrigé par #39 |
| **Total** | **19** | | **9,5901** | **0 €** sur le plafond de 15 € |

- **Recettes** : cinq, toutes par Vibe, toutes VALIDÉES du premier coup ; consommation Vibe non mesurée (D-P5-2).
- **Escalades** : 12 en tout. 10 répondues (1 validation du plan, 2 décisions produit, 1 accès, 6 techniques), 2 annulées par l'abandon de R1 et R2.
- **Coût par session fusionnée** : 0 € ; en consommation indicative d'abonnement, 9,59 / 5 = 1,92 `usd_cli` en tout, ou 1,34 en moyenne pour les sessions 01 à 05 seules (6,68 / 5).
- La clé Studio n'a jamais été utilisée : la sélection a toujours retenu l'abonnement Claude en développement, Vibe en recette après exclusion de `mistral-large-4`.

### Critères d'acceptation de S-26

| Critère | État |
| --- | --- |
| Au moins 4 sessions sur 5 fusionnées | ✅ 5 sur 5 (PR #3, #5, #6, #7, #8), CI de `main` verte |
| Dépense sous 15 € | ✅ 0 € (9,59 `usd_cli` d'abonnement Claude, indicatif) |
| Une session développée et recettée par des fournisseurs différents | ✅ les cinq : développement Anthropic (`claude-opus-5-5`, Claude Code), recette Mistral (`mistral-large-4-0`, Vibe) |
| Coûts, durées, escalades et incidents mesurés | ✅ ci-dessus et au récapitulatif |

### Recommandations

1. **D-P5-4 avant tout projet plus grand** : sans évaluation des modèles en recette, chaque session coûte une décision au porteur. Faire monter le niveau en recette d'un modèle dont les verdicts sont confirmés, ou permettre une décision valable pour tout le projet.
2. **D-P5-1** : une réponse « laisser bloquée » ne doit pas reprendre la session.
3. **I12** : prolonger la session de l'interface à chaque action, ou prévenir avant l'expiration ; en attendant, porter `CADENCE_API_DUREE_SESSION_MINUTES` à quelques heures en exploitation locale.
4. **D-P5-5** : dire dans la consigne comment ouvrir la PR (API par `curl`, accès posé par le proxy), ou ajouter `gh` à l'image.
5. **D-P5-2** : mesurer la consommation de Vibe, nécessaire aux exigences sur les quotas (section à part).
6. **H04** : l'usage automatisé de Vibe par abonnement reste à décider pour la production ; il n'a été retenu que pour ce pilote.

### État à la fin de la passe 5

Projet « Carnet de notes » terminé (`projet.termine`). Volumes conservés et archive du 22/12 à 19 h 33 hors dépôt. Aucune escalade ouverte.
