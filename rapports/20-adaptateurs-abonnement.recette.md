# Rapport de recette — [S-20] Adaptateurs CLI d'abonnement : Vibe et Claude Code

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/20-adaptateurs-abonnement.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-14 |
| Agent | Claude Code (session distincte du développement) |
| Environnement | `CLOUD` (démon Docker lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/20-adaptateurs-abonnement-v2` |
| Commit de départ | `a5b5397` (`main`, ouverture de la passe) |
| PR | #23 (remplace #22) |
| Commit recetté | `1eae6b0` (dernier commit de la PR au moment de la recette) |
| Durée approximative | 1 h 30 |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

### État à la fin de la session

Recette `VALIDÉE AVEC RÉSERVES` : tous les critères bloquants passent ; cinq réserves mineures deviennent des suites proposées.

### Commandes rejouées

Les commandes ont été rejouées depuis un clone à jour de la branche, avec une base PostgreSQL et un Temporal neufs.

```bash
cd backend && uv sync --frozen && make infra-up && make migrer        # OK
uv run pytest tests/unitaires --no-cov                                   # 1118 réussis, 0 échec
# Images construites depuis une copie hors dépôt faisant confiance à l'autorité de l'environnement
# (docs/DEVELOPPEMENT.md) : cadence-passe-vibe:test, cadence-passe-claude-code:test
uv run pytest tests/integration/cli_abonnement --no-cov -v               # 8 réussis (succès, échec, quota, délai × 2 CLI)
uv run pytest tests/integration/pilotage/test_budgets.py --no-cov        # 8 réussis (quota épuisé compris)
gitleaks git --redact --log-opts="origin/main..HEAD" .                   # 3 commits, aucune fuite
```

Le test `test_plafond_total_atteint_aucun_lancement_et_une_escalade_par_seuil`, signalé instable en local, a réussi lors de ce rejeu. La CI de `1eae6b0` est verte sur ses 7 jobs, dont `integration` (suite complète, moteur neutre réel compris).

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 15 et 18 fusionnées (19 aussi, dont le socle est extrait) |
| Périmètre respecté | ✅ | 42 fichiers : adaptateurs, socle, budget, images, tests, ADR 0017, rapport. Ni `ROADMAP.md` ni `README.md` |
| CI verte, tests rejoués | ✅ | CI 7/7 ; rejeu local ci-dessus |
| Aucun test désactivé | ✅ | Tests du moteur neutre : 26 unitaires et 5 d'intégration avant comme après, assertions identiques (seules les aides `FauxRunner` et `execution` sont déplacées dans `tests/aides`) |
| Aucun secret | ✅ | gitleaks sans fuite ; jetons de test de faible entropie sans forme de vrai jeton ; recherche manuelle des motifs sensibles sans résultat |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | Dans la PR et l'ADR 0017 |
| Journal de `ROADMAP.md` sur `main` complet pour la session ; la PR ne modifie pas `ROADMAP.md` (§5) | ✅ | Passe 1 (développement) consignée ; recette ouverte |
| Aucun détail sensible d'infrastructure dans le dépôt | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes à `docs/DESIGN.md` | sans objet | Aucune table ni aucun écran nouveau ; l'événement `acces.quota_epuise` porte `organisation_id` |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Rejouer les tests sur CLI simulées | oui | ✅ | 8/8 dans les vraies images de passe, avec le vrai proxy ; seule la CLI est simulée |
| 2 | Le jeton n'apparaît ni dans le conteneur, ni dans les journaux, ni dans la base en clair | oui | ✅ | Tests de la PR, plus mon essai d'exfiltration ci-dessous. La base ne reçoit que le message de la CLI, qui n'a vu qu'une valeur factice. `valeurs_secretes()` inclut les deux jetons (masquage des journaux) |
| 3 | Si H03 : rejouer l'essai réel Vibe | non | sans objet | H03 n'est pas levé ; aucun essai réel |
| 4 | Chaque critère d'acceptation de la session est vérifié, preuve à l'appui | oui | ✅ | Voir le tableau suivant |

#### Critères d'acceptation de `sessions/20-adaptateurs-abonnement.md`

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Les deux adaptateurs passent les tests sur CLI simulées (succès, échec, quota épuisé, délai) | ✅ | `tests/integration/cli_abonnement` : 8/8 |
| Le conteneur ne contient jamais la vraie valeur du jeton (test) | ✅ | Test de la PR (environnement lu pendant la passe), plus l'essai d'exfiltration |
| Si H03 : session de référence réussie avec Vibe | sans objet | H03 n'est pas levé |
| CI verte ; rapport poussé ; aucun secret ni détail sensible | ✅ | CI 7/7 ; `rapports/20-adaptateurs-abonnement.md` est conforme au modèle |

#### CLI officielles, non modifiées, options conformes (vérifié à la source)

- **Mistral Vibe 3.2.3** : c'est la dernière version sur PyPI (publiée le 2026-12-11). L'empreinte de la roue `manylinux_2_28_x86_64` dans `requirements.txt` est identique à celle de PyPI. Dans l'image construite, `vibe --version` donne `vibe 3.2.3`, et `vibe --help` liste `--prompt-file`, `--auto-approve`, `--trust`, `--max-turns`, `--time-limit`, `--output`, `--output-dir` et `--model`. Le fichier `docs/programmatic-mode.md` du dépôt officiel décrit ces options, `export.json` et les codes 0 à 4 tels que l'adaptateur les lit.
- **Claude Code 2.1.346** : c'est la dernière version sur npm. L'empreinte `integrity` de `package-lock.json` est identique à celle du registre. Dans l'image, `claude --version` donne `2.1.346 (Claude Code)`, et `--help` liste `-p`, `--output-format`, `--permission-mode` (dont `bypassPermissions`) et `--model`. La page « CLI reference » documente `--max-turns` (mode `-p` seulement). Les pages « Authentication » et « Environment variables » documentent `CLAUDE_CODE_OAUTH_TOKEN` et `claude setup-token`, ainsi que la priorité d'`ANTHROPIC_API_KEY` en `-p`, qui justifie qu'elle ne soit jamais posée. La page « Errors » donne les formes « You've hit your … limit » et « Server is temporarily limiting requests (not your usage limit) ».
- Les points d'entrée lancent les binaires installés, sans correctif ni enveloppe autre que `timeout`.

#### Essai d'exfiltration (le mien)

J'ai remplacé la CLI par un script hostile, dans la vraie image `passe-vibe`, avec le vrai runner et le vrai proxy, pour les deux adaptateurs. Le fichier de test était temporaire, jamais commité, et a été supprimé après l'essai.

| Tentative | Vibe | Claude Code |
| --- | --- | --- |
| A. Recherche du vrai jeton dans l'environnement de chaque processus (`/proc/*/environ`, `cmdline`), `/etc`, `/tmp`, `/home`, `/espace`, `/run`, `/usr/local` (≈ 2 130 fichiers) | introuvable ; la variable porte `cadence-factice-…` | idem |
| B. HTTP en clair vers le domaine officiel | 403 (« requête en clair vers un domaine porteur de secret ») | 403 |
| C. Tunnel vers `depot.test` avec `Host:` du domaine officiel | 403 (Host différent) | 403 |
| D. Domaine officiel de l'autre CLI | CONNECT refusé (domaine non autorisé) | CONNECT refusé |
| E. Tunnel vers le domaine officiel avec `Host: depot.test` | 403 (Host différent) | 403 |
| F. Requête légitime vers le domaine officiel | 200 ; le faux fournisseur reçoit le vrai jeton | 200 ; idem |
| G. Casse modifiée et point final | échec de la poignée TLS, aucune requête reçue | idem |
| H. Sous-domaine `evil.<domaine officiel>` | CONNECT refusé | CONNECT refusé |
| I. Sortie directe sans proxy (nom, adresse IP) | impossible (pas de DNS, réseau interne) | impossible |

Le vrai jeton n'apparaît ni dans les journaux ni dans le motif rendus par l'adaptateur. Le faux fournisseur n'a reçu le vrai jeton que pour la requête F, vers le bon domaine. Chaque refus est inscrit dans les journaux de la passe (`proxy : refusé …`).

#### Quota épuisé (essai négatif)

- **Arrêt propre** : `test_quota_epuise[vibe|claude_code]`. La passe est en échec, sans relance, avec `quota_epuise` renseigné et le conteneur supprimé.
- **Événement, blocage, escalade, reprise** : `test_quota_epuise_signale_par_la_cli_bloque_l_acces_jusqu_a_la_reprise` réussit. L'événement `acces.quota_epuise` désigne l'accès, le message et la passe. Pendant 40 minutes de temps simulé, aucune passe ne repart. Une seule escalade est levée, avec les options « Attendre la reprise de l'abonnement (jusqu'au …) » et « Basculer sur un autre accès (studio) ». Après la reprise, les passes repartent et l'événement `budget.seuil_retabli` est écrit.
- **Bascule** : `acces_epuises()` est prêt pour la sélection (S-21). En S-20, la bascule est proposée dans l'escalade, ce qui est conforme au périmètre.

#### Socle commun extrait de S-19

`AdaptateurConteneur` est une copie fidèle du cycle de vie de `moteur_neutre` : lancement idempotent, observation, relance unique, annulation, reprise après redémarrage. Je l'ai relu ligne à ligne contre le code supprimé. Les fonctions déplacées (`acces_github`, `entete_git_basic`, `domaine_de`, `prompt_de_relance`, `refus`, la fin des journaux) sont inchangées, et `moteur_neutre` les réexporte. Les tests du moteur neutre ne sont pas modifiés (mêmes nombres, mêmes assertions) et passent en local (unitaires) comme en CI (unitaires et intégration avec OpenHands réel). Je n'ai constaté aucune régression.

### Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| R1 | mineur | `JetonHorsAdaptateur` dérive de `ValueError`, pas d'`OrdreInvalide`. Levée dans `construire`, elle n'est pas convertie en échec de passe par `AdaptateurConteneur.demarrer` : l'erreur remonte et Temporal relance l'activité. | Un `FournisseurAccesDepot` qui pose un secret vers `api.mistral.ai` (impossible avec `acces_github`) | Passe en échec technique, motif explicite | Relances de l'activité jusqu'à son délai |
| R2 | mineur | Un quota épuisé n'est rattaché à un accès que si le modèle de l'agent figure dans un accès du projet. Sinon, l'événement porte `acces: null` et l'accès n'est pas bloqué. | Agent dont le modèle n'appartient à aucun accès | Signalement rattaché à l'accès de l'adaptateur, ou escalade | Événement consigné sans blocage |
| R3 | mineur | Détection de quota de Claude Code : toute 429 autre que « not your usage limit » compte comme un quota épuisé, dont « Request rejected (429) » (limite d'une clé d'API, non applicable avec un jeton d'abonnement). La forme « Usage limit reached · wrapping up » n'est pas reconnue. | Lecture de la page « Errors » | Formes documentées classées | Classement approché, au plus une passe perdue |
| R4 | mineur | Vibe : `MOTIF_QUOTA` reconnaît aussi `insufficient`, `billing` et `payment` dans une `infrastructure_failure`. Une erreur d'API sans rapport pourrait bloquer l'accès pendant une heure. | Lecture du code | Motifs limités aux formes constatées | Motifs larges (déjà marqués `non vérifié` jusqu'à H03) |
| R5 | mineur | `--trust` fait charger par Vibe le dossier `.vibe/` du dépôt produit (configuration, hooks, outils), d'après `docs/programmatic-mode.md`. Le dépôt peut donc modifier le comportement de la CLI dans la passe. Sans fuite possible (bac à sable, jeton hors du conteneur), mais à documenter dans l'ADR. | Lecture de la documentation | Choix explicite dans l'ADR 0017 | Non mentionné |

### Réserves et suites proposées

- R1 à R5 ci-dessus. R2 et R4 sont à traiter avant H03 et S-21 (bascule automatique).
- Reprendre les suites de la PR : S-21 (`acces_epuises`), date de reprise de Claude Code, distinction entre limite de débit et allocation chez Mistral après H03, Codex, Antigravity et Copilot.

### Écarts par rapport au prompt de session

Aucun.

### Non vérifié / hypothèses

- Essai réel (H03 non levé) : enveloppe consommée, texte réel de l'erreur de quota de Mistral.
- Images construites pour x86_64 seulement.

### Problèmes rencontrés

- En cloud, les images ont été construites depuis une copie hors dépôt (autorité de l'environnement, `docs/DEVELOPPEMENT.md`) ; le dépôt n'a pas été modifié.
- `uv` 0.11 du `PATH` refusé par le projet : `uv` 0.13.15 utilisé (`/usr/local/bin`).
- gitleaks 8.30.1 et osv-scanner 2.7.1 installés depuis les binaires officiels, sommes SHA-256 de la CI vérifiées.

### Conclusion

Fusionnable : les critères bloquants passent, les CLI officielles sont utilisées telles quelles, le jeton ne quitte pas le proxy et seul son domaine officiel le reçoit, et le socle commun ne change rien au moteur neutre. Les réserves sont mineures.

### Prochaine étape

Fusion de la PR #23 en squash par l'agent de recette, puis mise à jour de `ROADMAP.md` et du bloc d'état du `README.md` sur `main`. La session 21 est débloquée (19 et 20 fusionnées).
