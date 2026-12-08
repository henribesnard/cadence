# Rapport de recette — [S-14] Intégration GitHub : Apps, webhooks, réconciliation et fusion

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/14-integration-github.recette.md` |
| Type | Recette n° 1 |
| PR | #14 |
| Commit recetté | `355ca2e` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-08 |
| Agent | Claude Code (session distincte de celle du développement : oui) |
| Environnement | `CLOUD` (démon Docker lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/14-integration-github` |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la session

Recette VALIDÉE AVEC RÉSERVES : tous les critères bloquants passent ; six réserves mineures deviennent des suites. H01 n'est pas levé : l'essai réel reste hors périmètre, la recette porte sur le faux serveur GitHub.

## Commandes rejouées

Depuis un environnement neuf (`.venv` supprimé, base et Temporal relancés) :

```bash
cd backend
uv sync --frozen                         # uv 0.13.13 installé (l'environnement fournissait 0.11.32, refusé par pyproject)
uv run ruff check                        # All checks passed
uv run ruff format --check               # 189 fichiers déjà formatés
uv run mypy                              # Success: no issues found in 128 source files
uv run lint-imports                      # 1 contrat tenu, 0 rompu
uv run pytest tests/unitaires/github --no-cov            # 68 passed
make infra-up && make migrer             # PostgreSQL, Temporal, Mailpit sains ; migrations à jour
uv run pytest tests/integration/pilotage/test_github.py --no-cov   # 10 passed
uv run pytest                            # 849 passed, 17 errors ; couverture totale 98 %
```

Les 17 erreurs sont toutes dans `tests/integration/bac_a_sable/` : `ImageNotFound: cadence-passe-python:test` (images de passe de S-15 non construites dans ce conteneur). Hors périmètre de S-14, aucun fichier du bac à sable n'est touché par la PR, et le job CI `integration` (qui construit ces images) est vert sur `355ca2e`. Couverture des modules livrés : `github/client.py` 94 %, `github/webhooks.py` 99 %, `github/commandes.py` 100 %, `github/journal.py` 100 %, `pilotage/github.py` 96 %.

CI sur `355ca2e` : 6/6 verte (ruff, mypy, pytest, integration, web, gitleaks). Aucun conflit avec `main` (`git merge-tree`).

## Essais supplémentaires de la recette

23 tests écrits par la recette dans un fichier temporaire (non commité, code non modifié), tous verts :

| Thème | Essai | Résultat |
| --- | --- | --- |
| HMAC | En-tête absent, vide, `sha256=` seul, signature SHA-1, hexadécimal sans préfixe, préfixe `SHA256=`, hexadécimal en majuscules, autre secret, signature allongée | 401 dans les 9 cas |
| HMAC | Secret configuré vide (même avec une signature calculée sur un secret vide) | refusé |
| HMAC | `hmac.compare_digest` réellement appelé (espion) | 1 appel par vérification |
| Rejeu | Identifiant de livraison vide, `../x`, avec espace, 65 caractères, `;`, accentué | 400 (aucun workflow démarré) ; l'identifiant ne peut pas détourner l'identifiant de workflow |
| Rejeu | Même livraison deux fois (test de la PR rejoué) | 202 puis 200 « déjà reçue », un seul signal, un seul événement |
| `/choix` | Liste blanche vide, auteur vide, préfixe d'un auteur autorisé (`porteur-bis`) | refusé ; casse et espaces normalisés seulement |
| `/choix` | Commande hors début de ligne, option `E`, `/choixA`, commande en code | ignorée |
| `/choix` | Issue avec marqueur mais ouverte par un autre compte que l'Orchestrateur ; commentaire édité | `Ignoree` |
| Fusion | CI en cours, échouée, annulée, expirée, `action_required`, aucun contrôle, statut combiné `pending` | `ci_verte` faux ; `faits_fusion` faux sur une PR dont le check échoue |
| Fusion | Commit poussé entre la vérification et la fusion (tests de la PR rejoués, unitaire et workflow de session) | 409 → `FusionRefusee("tete_modifiee")`, `main` inchangée, PR ouverte, aucune transition `FUSIONNEE`, `fusion.refusee` journalisé |
| Jetons | Journaux capturés au niveau DEBUG pendant faits, fusion et émission d'un jeton pour le conteneur | aucun jeton d'installation dans les journaux |

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | S-06 fusionnée |
| Périmètre respecté | ✅ | 34 fichiers, tous dans le périmètre (GitHub, pilotage, faux serveur, docs, ADR, rapport) |
| CI verte, tests rejoués | ✅ | CI 6/6 ; suite rejouée (bac à sable : images absentes du conteneur, voir ci-dessus) |
| Aucun test désactivé | ✅ | aucun `skip` ni `xfail` ajouté |
| Aucun secret | ✅ | gitleaks vert ; recherche manuelle : seul motif `ghs_faux…` (jetons factices générés par le faux serveur) ; clés PEM générées à l'exécution, aucune dans le dépôt |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | PR, ADR 0012 et `docs/GITHUB-APPS.md` |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie pas `ROADMAP.md` | ✅ | passe 1 consignée ; ni `ROADMAP.md` ni `README.md` dans la PR |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans | sans objet | aucune migration, aucun écran |
| « Ne pas réinventer » | ✅ | githubkit (JWT, jetons, relances, pagination non recodés), `hmac` de la bibliothèque standard, idempotence par identifiant de workflow Temporal (`REJECT_DUPLICATE`, aucune table), réconciliation par minuterie Temporal, verrou consultatif PostgreSQL ; ADR 0012 |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Rejouer les tests sur faux serveur | oui | ✅ | 68 unitaires + 10 d'intégration verts, plus 23 essais de la recette |
| 2 | Relire `docs/GITHUB-APPS.md` à la place du porteur | oui | ✅ (réserve R3) | Procédure complète et ordonnée : dépôt, deux Apps, permissions par App avec la raison, installation limitée au seul dépôt, variables à saisir, rulesets créés par Cadence. Petits manques listés en R3 |
| 3 | Si H01 est levé : essai réel | non | sans objet | H01 non levé |
| 4 | Critères d'acceptation vérifiés | oui | ✅ | voir ci-dessous |

### Critères d'acceptation de `sessions/14-integration-github.md`

| Critère | Atteint | Preuve |
| --- | --- | --- |
| Webhook rejoué deux fois : un seul effet | ✅ | `test_webhook_rejoue_deux_fois_n_a_qu_un_effet` (Temporal réel) : 202 puis 200, témoin à 1 signal |
| Signature invalide rejetée | ✅ | `test_signature_invalide_rejetee_sans_aucun_effet` (aucun workflow, aucun événement) + 9 variantes de la recette |
| Commit entre vérification et fusion : échec sans dégât | ✅ | `test_commit_entre_verification_et_fusion` (faux serveur) et `test_session_commit_entre_verification_et_fusion` (workflow de session) |
| Deux passes parallèles écrivant le journal sans conflit | ✅ | `test_deux_passes_ecrivent_le_journal_sans_conflit` et `test_verrou_postgresql_exclusif` (PostgreSQL réel) ; témoin sans verrou → 409 |
| `docs/GITHUB-APPS.md` suffit au porteur | ✅ | relu, réserve R3 |
| Essai réel si H01 levé | sans objet | H01 non levé |
| CI verte, rapport poussé, aucun secret | ✅ | CI 6/6, `rapports/14-integration-github.md` présent |

### Points de sécurité demandés

| Point | Résultat |
| --- | --- |
| HMAC à temps constant, rejet sans signature ou signature fausse | ✅ `hmac.compare_digest` ; 401 sans rien démarrer |
| Rejeu d'un même identifiant de livraison | ✅ identifiant de workflow `github-livraison-{id}` + `REJECT_DUPLICATE` ; identifiant contrôlé par motif. Limite documentée : rétention Temporal à comparer à la conservation des livraisons GitHub (non vérifié) |
| Liste blanche de `/choix` | ✅ auteur hors liste : ignoré et journalisé (`github.commande_ignoree`), aucune réponse transmise ; issue exigée de l'Orchestrateur, avec marqueur, projet concordant ; commentaires de PR ignorés |
| Fusion refusée si la tête a changé | ✅ `sha` transmis, 409 → aucune transition |
| Fusion refusée si la CI n'est pas verte | ✅ `ci_verte` exige au moins un contrôle, tous terminés et réussis, statut combiné `success` ; la table d'états (S-04) ne fusionne pas sans CI verte ; le ruleset `cadence-main` impose en plus les checks |
| Aucun jeton dans les journaux | ✅ aucun journal émis par les modules ; jeton jamais conservé ; clé et secret de webhook dans `SecretStr` et dans `valeurs_secretes` (masquage). Réserve R1 sur la représentation d'`IdentiteApp` |
| Droits minimaux des deux Apps | ✅ Agents conformes à la spécification § 3.6 (sans Administration ni Workflows) ; Orchestrateur limité à ce qu'il fait, installations limitées au seul dépôt, jetons limités au dépôt. Réserve R3 sur Administration |

## Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| R1 | mineur | La représentation d'`IdentiteApp` contient la clé privée en clair | `repr(IdentiteApp(1, "<PEM>", 2, "x"))` | champ `cle_privee` masqué (`field(repr=False)` ou `SecretStr`) | la PEM complète apparaît. Aucun chemin actuel ne la journalise (objet gardé en mémoire du worker, jamais passé à Temporal) : défense en profondeur |
| R2 | mineur | `DepotGitHub.fusionner` accepte `sha=None` et fusionne alors sans vérifier la tête | `fusionner(branche, None, titre)` sur une PR ouverte | en mode GitHub, refus sans `sha` | fusion sans contrôle de tête. Le workflow transmet toujours la tête lue par `faits_fusion` ; pas de chemin d'exploitation constaté |
| R3 | mineur (doc) | `docs/GITHUB-APPS.md` § 5 ne cite pas `CADENCE_TEST_GH_WEBHOOK_SECRET` (listée dans `docs/ENVIRONNEMENTS.md`) ni de variable de test pour les comptes bot ; la permission Administration (lecture-écriture) de l'Orchestrateur, large, n'est utile qu'à l'initialisation | lecture | variables alignées ; indiquer que Administration peut être retirée après la création des rulesets | — |
| R4 | mineur | `github_auteurs_autorises` : `Field(Field(description=…))` imbriqué, la description est perdue | `Configuration.model_fields["github_auteurs_autorises"].description` | la description | `None` |
| R5 | mineur | Sur `/choix` refusé, le commentaire sur l'issue est posté avant la journalisation : une relance de l'activité peut doubler le commentaire | lecture de `ActivitesGitHub._repondre` | commentaire idempotent | doublon possible |
| R6 | mineur | Le « jeton expiré pendant une opération » est couvert par le renouvellement anticipé de githubkit ; un jeton révoqué avant son expiration (401) n'est pas renouvelé | `test_jeton_d_installation_renouvele_avant_expiration` | — | comportement de githubkit, acceptable ; à confirmer à l'essai réel (H01) |

## Réserves et suites proposées

- R1 à R5 : petite correction groupée (session de suite ou S-16/S-22).
- R6 et non vérifiés de la PR (permissions exactes par route, règle `update` sur la fusion, rétention des livraisons) : essai réel à jouer quand H01 sera levé (S-26).
- **Numérotation** : l'ADR 0012 est fusionné alors que l'ADR 0011 (S-08, PR #13) ne l'est pas encore : trou provisoire 0011 sur `main`, comblé à la fusion de #13.
- uv : l'environnement cloud fournit uv 0.11.32, refusé par `pyproject.toml` (>= 0.13.13) ; installer la bonne version dans le script d'installation de l'environnement.
- Suites de la PR reprises telles quelles (S-04, S-09, S-16, S-19/20, S-22, S-25) ; passage de githubkit à httpx2.

## Écarts par rapport au prompt de session

Aucun. Le code n'a pas été modifié ; les essais supplémentaires sont restés hors dépôt.

## Non vérifié / hypothèses

Essai réel (H01 non levé). Tests du bac à sable non rejoués localement (images absentes), couverts par la CI.

## Conclusion

Fusionnable : tous les critères bloquants passent, la sécurité des webhooks, de `/choix` et de la fusion est vérifiée sur faux serveur et Temporal réel, CI verte sans conflit ; les défauts relevés sont mineurs et deviennent des suites.
