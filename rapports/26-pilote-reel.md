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
