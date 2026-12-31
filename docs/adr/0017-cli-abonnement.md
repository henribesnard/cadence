# ADR 0017 — CLI d'abonnement : Mistral Vibe et Claude Code dans le bac à sable

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 20, en attente de recette) |
| Date | 2026-12-14 |
| Date de vérification | 2026-12-14 (PyPI et npm ; documentation officielle de Vibe : `docs/programmatic-mode.md` du dépôt `mistralai/mistral-vibe`, pages « Work with the CLI », « API keys and profiles », « Configuration reference » de docs.mistral.ai ; documentation officielle de Claude Code : « Run Claude Code programmatically », « CLI reference », « Authentication », « Environment variables », « Network configuration », « Errors », « Legal and compliance » ; code du paquet `mistral-vibe` 3.2.3 lu après installation ; `claude --help` de la version 2.1.346 ; comportements constatés par essai contre un faux serveur local) |
| Contexte | `spec/SPECIFICATION.md` § 3.5, 3.7, 3.9, 4.4 ; ADR 0009 (bac à sable), 0010 (compte rendu), 0011 (budgets), 0016 (moteur neutre) |

## Contexte

Un accès `abonnement` (§ 3.5) ne s'utilise que par la CLI officielle de son éditeur, non modifiée, en mode non interactif, dans un conteneur de passe. La session 20 livre les adaptateurs `vibe` et `claude_code`. La règle « Ne pas réinventer » impose de réutiliser l'interface commune, l'adaptateur du moteur neutre comme modèle, le runner et le proxy de la session 15, le compte rendu de la session 18 et Temporal pour toute attente.

## Décisions

### 1. Socle commun extrait du moteur neutre

Le cycle de vie de l'adaptateur `moteur_neutre` (lancement idempotent, observation, relance unique avec le rappel du format, annulation, reprise après redémarrage du worker) est extrait tel quel dans `cadence.adaptateurs.conteneur.AdaptateurConteneur`. Un adaptateur concret n'y ajoute que deux fonctions pures : `construire` (ordre d'exécution du runner) et `conclure` (issue d'une exécution terminée). Le moteur neutre en hérite sans changement de comportement (ses 36 tests unitaires et ses tests d'intégration inchangés). `cadence.adaptateurs.cli_abonnement` ajoute ce qui est propre aux CLI d'abonnement.

### 2. Mistral Vibe 3.2.3

Dernière version publiée du paquet PyPI `mistral-vibe` (2026-12-11), Python 3.12 au moins. Commande lancée par `cadence-passe-vibe` :

```
vibe --prompt-file /tmp/cadence/tache.md --auto-approve --trust --time-limit <s>
     --output json --output-dir /tmp/cadence/sortie [--max-turns <n>] [--model <alias>]
```

| Option ou variable | Source | Rôle |
| --- | --- | --- |
| `--prompt-file` | `docs/programmatic-mode.md` | Ordre lu dans un fichier (mode programmatique, une tâche puis sortie) |
| `--auto-approve` | idem | Sans elle, le mode programmatique refuse tout appel d'outil soumis à approbation |
| `--trust` | « Work with the CLI » | Confiance accordée au dossier de travail pour cette exécution seulement |
| `--max-turns`, `--time-limit` | `docs/programmatic-mode.md` | Limites de tours et de temps (la passe moins 5 min : Vibe écrit son export avant que `PasseWorkflow` n'annule) |
| `--output json`, `--output-dir` | idem | Messages en JSON à la fin ; `export.json` écrit quelle que soit l'issue |
| `MISTRAL_API_KEY` | « API keys and profiles » | Clé lue dans l'environnement ; présente, l'assistant de première connexion ne démarre pas |
| `VIBE_ENABLE_TELEMETRY=false` | README, « Configuration reference » (`VIBE_<CLÉ>` remplace une clé de premier niveau) | Pas de télémétrie |

**Hôte et en-tête.** L'hôte par défaut est `https://api.mistral.ai/v1` (`DEFAULT_MISTRAL_API_BASE`, code lu). Constaté par essai : Vibe envoie la clé dans `Authorization: Bearer <clé>`, sur `/v1/chat/completions` et quelques appels de service (`/v1/users/me`, `/v1/model-catalog`, `/v1/connectors/bootstrap`), tous vers ce même hôte.

**Sortie.** `export.json` suit `RunExport` (schéma 1, code lu) : `outcome` (`finished`, `usage_error`, `config_error`, `infrastructure_failure`, `turn_limit`, `token_limit`, `price_limit`, `deadline`, `terminated`, `length`, `refusal`, `aborted`), `error` (`message`, `code`), `usage`, `cost_usd`, `steps`, `exit_code` (0, 1, 2, 3, 4). La sortie `--output json` est la liste des messages (`role`, `content` en parties `{type, text}`) ; le point d'entrée n'en garde que les dix derniers textes de l'assistant (`textes-assistant.py`), le compte rendu étant dans le dernier.

**Quota épuisé.** Constaté avec Vibe 3.2.3 face à des réponses 429 : Vibe relance pendant environ 4 min 30, puis rend `infrastructure_failure` avec `error.code = "rate_limit"` et le message `API error occurred: Status 429. Body: …` (code 2) ; si `--time-limit` survient avant, il rend `deadline` sans aucun jeton consommé et sans erreur dans l'export. Les deux formes sont traitées comme un quota épuisé. Le texte exact de l'erreur de Mistral quand l'allocation Vibe est épuisée n'est pas documenté : `non vérifié` (H03).

### 3. Claude Code 2.1.346

Dernière version du paquet npm `@anthropic-ai/claude-code` (2026-12-11), installée par `npm ci` depuis `package-lock.json` (empreinte `integrity` de chaque paquet, binaire `linux-x64` compris). Commande lancée par `cadence-passe-claude-code` :

```
claude -p --output-format json --permission-mode bypassPermissions
       [--max-turns <n>] [--model <modèle>] < /tmp/cadence/tache.md
```

| Option ou variable | Source | Rôle |
| --- | --- | --- |
| `-p`, ordre sur l'entrée standard | « Run Claude Code programmatically » ; constaté | Mode non interactif |
| `--output-format json` | idem, « CLI reference » | Un objet `type: "result"` : `subtype`, `is_error`, `result`, `num_turns`, `total_cost_usd`, `api_error_status`, `terminal_reason` (constaté) |
| `--permission-mode bypassPermissions` | « CLI reference » | Aucune demande d'autorisation (conteneur isolé, utilisateur non privilégié) |
| `--max-turns`, `--model` | idem | Limite de tours, modèle |
| `CLAUDE_CODE_OAUTH_TOKEN` | « Authentication », « Environment variables » | Jeton d'un an créé par `claude setup-token`, « pour la CI et les scripts » |
| `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`, `DISABLE_AUTOUPDATER=1` | « Environment variables », « Setup » | Ni mise à jour, ni télémétrie, ni rapport d'erreur |

**Hôte et en-tête.** Constaté par essai avec la version épinglée : le jeton part dans `Authorization: Bearer <jeton>` vers `/v1/messages` de `api.anthropic.com`. `ANTHROPIC_API_KEY` n'est jamais posée : en mode `-p`, elle passe avant le jeton (« Authentication precedence ») et la passe serait facturée à l'usage.

**Durée.** Claude Code n'a pas d'option de limite de temps : le point d'entrée l'arrête par `timeout` (la passe moins 5 min) ; la passe est alors en échec (sortie JSON absente).

**Quota épuisé.** Constaté : une 429 de limite du forfait donne `is_error: true`, `api_error_status: 429` et `result` « You've hit your 5-hour limit · resets … » (la page « Errors » cite « You've hit your session limit », « weekly limit », « Opus limit ») ; une 429 de limitation du serveur donne « Server is temporarily limiting requests (not your usage limit) », qui n'est pas un quota épuisé. Depuis la session 30, l'heure de reprise est lue dans ce message (ADR 0011 § 10).

**Fichier de règles.** Le dépôt produit n'a que `AGENTS.md` (§ 3.5) : le point d'entrée crée un lien `CLAUDE.md` dans le conteneur seulement, exclu de git (`.git/info/exclude`).

### 4. Le jeton n'entre jamais dans le conteneur, ni dans un autre outil

- `JetonAbonnement(adaptateur, valeur)` : le jeton est lié à un adaptateur à la lecture de la configuration (`worker.adaptateurs_abonnement`, seul endroit qui lit `CADENCE_VIBE_CLE` et `CADENCE_CLAUDE_CODE_JETON`). `AdaptateurCliAbonnement` et `construire_execution_cli` refusent tout jeton d'un autre adaptateur (`JetonHorsAdaptateur`).
- Le domaine où le jeton est posé est fixé dans le code (`ProfilCli.domaine` : `api.mistral.ai`, `api.anthropic.com`), jamais par configuration. Aucun autre secret ne peut viser ce domaine.
- Le conteneur reçoit une valeur factice dans la variable de la CLI ; le proxy de sortie (ADR 0009) pose l'en-tête `Authorization` réel, en TLS seulement, vers ce seul domaine. Vérifié par les tests d'intégration : le faux fournisseur reçoit le vrai jeton, l'environnement du conteneur et ses journaux n'en contiennent pas.
- La passerelle LLM ne reçoit que des clés `cle_api` (session 17) : un accès `abonnement` n'y entre pas.

### 5. Consommation et quota épuisé

- **Python dans l'image `claude_code`** (défaut D-P4-6 du pilote réel) : Python 3.12.16 et uv 0.13.13 sont repris de l'image Python épinglée de `passe-python`, par une étape de construction. L'agent lance ainsi les tests d'un projet Python avant de pousser. L'image `vibe` a déjà Python.
- **Consommation** : seule mesure que rendent les deux CLI, le coût indicatif en dollars qu'elles calculent elles-mêmes (`cost_usd`, `total_cost_usd`), rapporté dans `ResultatPasse.quantite` avec l'unité `usd_cli` ; `cout_eur` reste 0 (abonnement, pas de facturation à l'usage). Le porteur déclare les quotas de l'accès dans cette unité (`acces.quotas`).
- **Coût inconnu de Vibe** (D-P5-2 du pilote) : Vibe publie un coût de 0 quand le prix du modèle lui est inconnu, ce qui est le cas du modèle servi par l'abonnement. Un coût nul n'est donc plus une mesure : on retient le total de jetons de `usage` (unité `jetons`). Sans jetons non plus, la consommation est absente et l'interface dit « non mesurée », jamais 0. Un quota déclaré en `usd_cli` ne compte pas ces passes : déclarer le quota Vibe en `jetons`.
- **Quota épuisé** : `ResultatPasse.quota_epuise` (`QuotaEpuise` : message, reprise facultative). La passe est en échec, sans relance. À sa clôture, l'événement `acces.quota_epuise` (accès, adaptateur, message, reprise) est écrit au journal.
- **Heure et pourcentages** (session 30) : `adaptateurs.reprise` lit l'heure annoncée ; `claude_code` lance la CLI en `--output-format stream-json --verbose` et relit les pourcentages publiés (`ResultatPasse.releves`), filtrés dans l'image par `evenements-utiles.py`. Détail et sources : ADR 0011 § 10.
- **Budget** : `etat_budget` relit ces événements (45 jours) ; tant qu'un signalement n'est pas échu (reprise annoncée, sinon la fenêtre réglée par le porteur, sinon `DELAI_REPRISE_QUOTA` = 1 h, choix de Cadence), l'accès a une enveloppe atteinte `QUOTA_EPUISE` : aucune passe n'y démarre (RG-07), une seule escalade Budget par signalement (options : attendre la reprise, basculer sur un autre accès, ne rien changer), rétablie à l'échéance.
- **Sélection** : `domaine.budgets.acces_epuises(enveloppes)` donne les accès à écarter ; la sélection automatique (session 21) s'en sert pour basculer.

### 6. Images de passe

L'image `vibe` a aussi Node.js 24.23.0 et npm depuis la session 39 (de 1,08 à 1,28 Go) et `uv` 0.13.13, comme `passe-python` et `passe-claude-code` : l'agent lance les tests d'un projet Python géré par `uv` (réserve R4 de la recette de #39). Aucune image n'a le client `gh` : les prompts décrivent l'ouverture de la PR avec `curl` et `python3` (D-P5-5).

`infra/images/passe-vibe` (base Python 3.12 de `passe-python`, Vibe dans `/opt/vibe`, `requirements.txt` résolu pour `x86_64-manylinux_2_28` et installé par `pip --require-hashes --no-deps`) et `infra/images/passe-claude-code` (base Node.js 24 de `passe-node`, Claude Code dans `/opt/claude-code`). Le script commun `infra/images/commun/cadence-preparer-depot` (ordre, clone, branche) est partagé : contexte de construction `infra/images`. Sortie relue : `cadence:debut-agent`, `cadence:fin-agent <code>`, `cadence:sortie <base64>`, `cadence:export <base64>` (une ligne chacun, à la fin : la troncature des journaux du runner garde la fin).

## Mécanismes écrits à la main (règle « Ne pas réinventer »)

| Mécanisme | Brique envisagée | Pourquoi |
| --- | --- | --- |
| Lecture de `export.json` et de l'objet `result` (≈ 60 lignes) | Modèles Pydantic du paquet `mistral-vibe` ; SDK Claude Agent | Ni l'un ni l'autre n'est une dépendance du service (ils tirent la CLI entière) ; on ne lit que quelques champs. |
| Recopie base64 de la sortie (≈ 5 lignes `sh`) | Volume de sortie monté | Le runner refuse tout montage en écriture (ADR 0009). |
| CLI simulées et faux fournisseurs (tests) | — | Doubles de test ; le faux dépôt git est celui de la session 19. |

## Conséquences

- Worker : `vibe` est enregistré avec `CADENCE_VIBE_IMAGE`, `CADENCE_VIBE_CLE` et l'App « Agents » ; `claude_code` avec `CADENCE_CLAUDE_CODE_IMAGE`, `CADENCE_CLAUDE_CODE_JETON` et l'App. Le choix de l'adaptateur et du modèle par passe reste à la session 21.
- Usage personnel du porteur uniquement (§ 3.5, conditions de Mistral et d'Anthropic) : un seul jeton par adaptateur, jamais partagé ; un Cadence proposé à d'autres demandera que chaque utilisateur fournisse ses accès.

## Non vérifié

- Essai réel avec une clé Vibe et un jeton `claude setup-token` (jalon H03 non levé) : session de référence, enveloppe réellement consommée (allocation Vibe ou crédit API), qualité du compte rendu.
- Texte de l'erreur de Mistral quand l'allocation Vibe est épuisée ; distinction entre limite de débit et allocation épuisée (toutes deux traitées comme un quota épuisé).
- Forme « Claude AI usage limit reached » (ancienne) ; autres formes de limite du forfait.
- Poussée sur GitHub avec le jeton posé par le proxy (H01), comme en session 19.
- Construction des images sur une autre architecture que x86_64.
