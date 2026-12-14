# Rapport de fin de session — [S-20] Adaptateurs CLI d'abonnement : Vibe et Claude Code

| Champ | Valeur |
| --- | --- |
| Session | `sessions/20-adaptateurs-abonnement.md` |
| Type | Développement |
| Date | 2026-12-14 |
| Agent | Claude Code (cloud) |
| Environnement | `CLOUD` (Docker lancé à la main) |
| Secrets utilisés | aucun (H03 non levé : pas d'essai réel) |
| Branche | `session/20-adaptateurs-abonnement-v2` (reprend `session/20-adaptateurs-abonnement`) |
| Commit de départ | `4016212` (`main`), puis `main` intégrée (`6b191d7`, PR #21 fusionnée) |
| Dernier commit | voir la PR |
| PR | #23 (remplace #22) |
| Durée approximative | 4 h |

## État à la fin de la session

Terminé et prêt pour la recette ; essai réel non fait (jalon H03 non levé), marqué « non vérifié ».

## Ce qui a été fait

- **Vérification à la source** des deux CLI (ADR 0017) :
  - Mistral Vibe **3.2.3** (PyPI, 2026-12-11) : options du mode programmatique lues dans `docs/programmatic-mode.md` du dépôt officiel et sur docs.mistral.ai ; schéma de `export.json` (`RunExport`, issues et codes de sortie) et hôte par défaut (`https://api.mistral.ai/v1`) lus dans le code du paquet installé ; en-tête `Authorization: Bearer`, format `--output json` et comportement face aux 429 **constatés** en lançant le vrai Vibe contre un faux serveur local.
  - Claude Code **2.1.346** (npm, 2026-12-11) : options lues dans la documentation officielle et `claude --help` ; en-tête `Authorization: Bearer <CLAUDE_CODE_OAUTH_TOKEN>`, objet JSON `result`, lecture de l'ordre sur l'entrée standard et messages de limite (« You've hit your 5-hour limit · resets … » contre « … (not your usage limit) ») **constatés** avec le vrai binaire contre un faux serveur local.
- **Socle commun** `cadence.adaptateurs.conteneur.AdaptateurConteneur`, extrait tel quel de l'adaptateur `moteur_neutre` (S-19) : lancement idempotent, observation, relance unique avec le rappel du format (S-18), annulation, reprise après redémarrage du worker. Le moteur neutre en hérite (ses tests inchangés, verts).
- **Base `cli_abonnement`** : `JetonAbonnement` lié à un adaptateur (`JetonHorsAdaptateur` sinon) ; jeton posé par le proxy de sortie (S-15) vers le seul domaine officiel fixé dans le code (`api.mistral.ai`, `api.anthropic.com`), valeur factice dans le conteneur ; lecture des marqueurs `cadence:…` ; conclusion (compte rendu, consommation `usd_cli`, quota épuisé sans relance).
- **Adaptateurs** `vibe` (`--prompt-file --auto-approve --trust --max-turns --time-limit --output json --output-dir`, lecture d'`export.json`) et `claude_code` (`claude -p --output-format json --permission-mode bypassPermissions`, jeton `claude setup-token`) ; lien `CLAUDE.md` → `AGENTS.md` dans le conteneur seulement.
- **Images** `infra/images/passe-vibe` (Vibe épinglé par empreinte, 97 paquets) et `infra/images/passe-claude-code` (`package-lock.json` avec empreintes), script commun `infra/images/commun/cadence-preparer-depot`.
- **Quota épuisé** : `ResultatPasse.quota_epuise` → événement `acces.quota_epuise` au journal à la clôture de la passe → `etat_budget` en fait une enveloppe atteinte `QUOTA_EPUISE` sur l'accès jusqu'à la reprise (1 h par défaut) : aucune passe n'y démarre (RG-07), une escalade Budget par signalement (attendre, **basculer sur un autre accès**, ne rien changer), rétablie à l'échéance ; `acces_epuises()` pour la sélection (S-21). Comportement simulé `QUOTA_EPUISE` ajouté à l'agent `simule`.
- **Worker** : `vibe` et `claude_code` enregistrés si leur image, leur jeton (`CADENCE_VIBE_CLE`, `CADENCE_CLAUDE_CODE_JETON`) et l'App « Agents » sont configurés ; jetons ajoutés aux valeurs masquées.
- **Tests** : 35 tests unitaires des adaptateurs (dont le cloisonnement du jeton par analyse des sources), 3 tests du domaine budget, 1 test de workflow (quota → journal → blocage → escalade → reprise), 8 tests d'intégration dans le vrai bac à sable (proxy mitmproxy réel, vraies images de passe dont seule la CLI est remplacée par un simulateur strict sur les options). Couverture des nouveaux modules contrôlée en CI (≥ 90 %).
- ADR 0017, `.env.example`, `infra/README.md`, `docs/DEVELOPPEMENT.md`.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Les deux adaptateurs passent les tests sur CLI simulées (succès, échec, quota épuisé, délai) | ✅ | `uv run pytest tests/integration/cli_abonnement` : 8 réussis (2 CLI × 4 scénarios), vrai runner et vrai proxy ; plus `tests/unitaires/adaptateurs/test_cli_abonnement.py` |
| Le conteneur ne contient jamais la vraie valeur du jeton (test) | ✅ | `test_delai_et_conteneur_sans_le_vrai_jeton` lit l'environnement du conteneur pendant la passe (valeur factice seulement, pas d'`ANTHROPIC_API_KEY`) ; `test_succes_et_jeton_pose_par_le_proxy` : le faux fournisseur reçoit le vrai jeton, le simulateur ne voit qu'une valeur factice ; aucun journal ni motif ne contient le jeton (tous les scénarios) |
| Si H03 : une session de référence réussie avec Vibe, consignée avec l'enveloppe consommée | ❌ non applicable | H03 non levé : non vérifié |
| CI verte ; rapport poussé ; aucun secret ni détail sensible d'infrastructure | ✅ | #23 : 7 jobs verts (1342 tests, couverture totale 98 %, nouveaux adaptateurs 98 %, gitleaks sans fuite) ; valeurs d'essai de faible entropie, sans forme de vrai jeton |

## Écarts par rapport au prompt de session

- Le livrable 4 (« signalement à la sélection ») s'arrête à `acces_epuises()` et aux enveloppes de `EtatBudget` : la sélection automatique n'existe pas encore (session 21), qui s'en servira pour basculer.
- Le cycle de vie du moteur neutre a été déplacé dans un socle commun (refactorisation sans changement de comportement) pour ne pas le dupliquer.

## Non vérifié / hypothèses

- Essai réel Vibe et Claude Code (H03) : enveloppe réellement consommée, qualité du compte rendu.
- Texte de l'erreur de Mistral quand l'allocation Vibe est épuisée ; limite de débit et allocation épuisée sont traitées pareil (quota épuisé pendant 1 h).
- Ancienne forme « Claude AI usage limit reached ».
- Délai par défaut de 1 h sans date de reprise : choix de Cadence.
- Unité de consommation `usd_cli` : coût indicatif calculé par chaque CLI, pas une mesure de l'éditeur.
- Poussée sur GitHub avec le jeton posé par le proxy (H01), comme en S-19.
- Images construites pour x86_64 seulement.

## Problèmes rencontrés

- Docker Hub a répondu 429 (limite de téléchargement) pendant une partie de la session ; les images ont été construites quand il a de nouveau répondu. Dans l'environnement cloud, construction depuis une copie temporaire qui fait confiance à l'autorité de l'environnement (`docs/DEVELOPPEMENT.md`), Dockerfiles inchangés.
- `test_plafond_total_atteint_aucun_lancement_et_une_escalade_par_seuil` (S-08) échoue en local par délai, **à l'identique sur `main` sans les changements de cette session** ; il passe en CI (#23) : propre à l'environnement local.
- **Faux positif `gitleaks`** sur #22 : deux valeurs d'essai de jetons (`essai-abonnement-…-0001`) dans `tests/aides/cli_abonnement.py`, règle `generic-api-key`, commit intermédiaire `dda22db`. Valeurs remplacées par des valeurs de faible entropie (`ac4b49d`) ; `gitleaks` analysant tout l'historique du commit testé, le contenu est repris en un seul commit sur `session/20-adaptateurs-abonnement-v2` (#23), #22 fermée, sans exception ni réécriture d'historique (comme S-07 et S-09). Vérifié avec gitleaks 8.30.1 : aucune fuite sur l'arbre ni sur l'historique de la nouvelle branche.
- Redémarrage du worker de la session en cours de route : travail déjà sur disque, poussé aussitôt.

## Prochaine étape

Lancer la recette (phrase dans la PR), dans une nouvelle session `CLOUD` avec Docker. Puis H03 pour l'essai réel.
