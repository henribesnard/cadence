# Rapport de recette — [S-18] Prompts des passes, AGENTS.md et compte rendu structuré

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/18-prompts-compte-rendu.recette.md` |
| Type | Recette n° 1 |
| PR | #9 |
| Commit recetté | `e77353c` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-07 |
| Agent | Claude Code (session distincte du développement : oui) |
| Environnement | `CLOUD` (démon Docker lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/18-prompts-compte-rendu` |
| Commit de départ | `1d7ddfd` (main) |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** — fusion **différée** (collision de migration avec S-07) |

### État à la fin de la recette

`VALIDÉE AVEC RÉSERVES`. Tous les critères bloquants passent. La PR n'est **pas fusionnée** : sa migration `0003` porte le même numéro que celle de S-07 (PR #12). Décision du pilote : S-07 garde `0003`, S-18 renumérote la sienne. La fusion attend la fusion de S-07 puis cette renumérotation.

### Commandes rejouées

```bash
git fetch origin session/18-prompts-compte-rendu && git checkout session/18-prompts-compte-rendu   # e77353c
cd backend
uv sync --frozen                         # uv 0.13.13 (celui du PATH par défaut est trop ancien)
uv run ruff check                        # All checks passed
uv run ruff format --check               # 151 fichiers déjà formatés
uv run mypy                              # aucun problème, 90 fichiers
uv run lint-imports --no-cache           # 1 contrat tenu, 0 rompu
uv run pytest tests/unitaires --no-cov   # 472 réussis
dockerd &                                # démon lancé à la main
make infra-up && make migrer             # PostgreSQL, Temporal, Mailpit sains ; alembic à 0003 (head)
uv run pytest                            # 548 réussis, couverture 98,99 %
```

CI de la PR sur `e77353c` : 6/6 vertes (ruff, mypy, pytest, intégration, web, gitleaks). Aucun conflit avec `main` (`git merge-tree`).

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 06 fusionnée (#8) |
| Périmètre respecté | ✅ | Gabarits, `AGENTS.md`, compte rendu, enregistrement du prompt, sessions de référence, ADR 0008 |
| CI verte, tests rejoués | ✅ | CI 6/6 ; 548 tests rejoués localement |
| Aucun test désactivé | ✅ | Deux tests existants ajustés au nouveau numéro de tête de migration, rien de désactivé |
| Aucun secret | ✅ | gitleaks vert ; recherche manuelle `KEY|SECRET|TOKEN|PASSWORD|BEGIN PRIVATE` : seuls des noms fictifs (`METEO_API_KEY`, `CADENCE_TEST_CLE`) |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Projets fictifs (`boutique`, `jouet`, météo) |
| Éléments « non vérifié » listés | ✅ | Respect du format par des modèles réels ; modèle = agent simulé en attendant 21 |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie pas `ROADMAP.md` ni le bloc d'état du `README.md` | ✅ | Passe 1 développement consignée ; seul `prompts/README.md` est touché |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans | sans objet | Aucune table nouvelle (4 colonnes ajoutées à `passe`) ; aucun écran |
| Ne pas réinventer | ✅ | Jinja2 (`StrictUndefined`, `meta.find_referenced_templates`), Pydantic strict, `hashlib`, activité Temporal pour le rendu ; aucun mécanisme générique maison. `jinja2==3.1.6` existe. |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Rendre chaque gabarit pour un cas réel et le relire comme un agent qui le recevrait | oui | ✅ | Les 8 gabarits rendus pour un projet fictif « boutique » (session 03, passe 2, PR #14, un nom de secret, un domaine, un fichier prioritaire, une décision). Ordres clairs, actionnables, sans ambiguïté : périmètre, fichiers à lire, étapes numérotées, rapport à pousser, bloc JSON d'exemple valide et règles du bloc. Seuls des **noms** de secrets apparaissent. `AGENTS.md` rendu en public et privé, règles du projet ajoutées. |
| 2a | Un compte rendu invalide est rejeté avec la liste des champs fautifs (test) | oui | ✅ | `test_compte_rendu.py` ; rejoué : un bloc à 7 fautes rend les 7 champs (`type_passe`, `etat`, `criteres[0].code`, `criteres[0].atteint`, `criteres[0].preuve`, `commits[0]`, `autre`) |
| 2b | Gabarits rendus sans syntaxe propre à un fournisseur (test de contenu) | oui | ✅ | `test_gabarits.py::test_aucune_syntaxe_propre_a_un_fournisseur` sur les 8 gabarits ; relecture : aucune balise hormis les deux marqueurs |
| 2c | Au moins 6 sessions de référence vérifiables automatiquement | oui | ✅ | 7 (R01 à R07) ; `test_references.py` : la solution réussit, le dépôt de départ et les comptes rendus complaisants échouent |
| 2d | CI verte ; rapport poussé ; aucun secret ni détail sensible | oui | ✅ | Voir checklist commune |
| — | Prompt, version du gabarit et modèle enregistrés par passe | — | ✅ | `test_projet_jouet.py` : les 16 passes portent `gabarit`, `gabarit_version`, `prompt`, `modele` ; `passe.lancee` porte la version |

### Essais négatifs

| Essai | Résultat |
| --- | --- |
| Verdict `VALIDEE` (sans accent) avec un critère bloquant en échec | Rejeté : `verdict` valeur refusée |
| Verdict `VALIDÉE` avec un critère bloquant en échec | Rejeté : `criteres[0].atteint` critère bloquant en échec avec « VALIDÉE » |
| Verdict `VALIDÉE AVEC RÉSERVES` avec un critère bloquant en échec | Rejeté, même champ |
| Bloc absent ; marqueur de fin absent | `Relancer` à la 1re lecture, `EchecTechnique` après une relance |

### Masquage des secrets

- **Prompt enregistré** (`passe.prompt`, historique Temporal) : construit uniquement à partir de noms (secrets, domaines, chemins, nom de session) ; l'Orchestrateur ne détient pas de valeur de secret à ce stade. Conforme.
- **Événement `passe.lancee`** : n'ajoute que `modele`, `gabarit`, `gabarit_version`, pas le prompt. Conforme.
- **Commentaires de PR** : le compte rendu n'est encore ni lu ni publié par le pilotage (adaptateurs 19 et 20) ; `en_bloc` ne sert qu'aux tests. Pas de fuite possible aujourd'hui, mais voir réserves R2 et R3.

### Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| R1 | mineur (bloque la fusion) | Migration `0003_prompt_de_passe` en collision avec `0003_escalade_contexte` de S-07 (#12), toutes deux `down_revision = "0002"` | Fusionner #12 puis #9 | Une seule tête Alembic | Deux têtes `0003` |
| R2 | mineur | `synthese_escalade` recopie `details` bruts dans le prompt et confie au modèle le soin de masquer les valeurs (« N'écris aucune valeur de secret, même si les détails en contiennent ») : la valeur partirait chez le fournisseur et dans le prompt enregistré | `rendre(Gabarit.SYNTHESE_ESCALADE, {..., "details": "<valeur>"})` | Valeur masquée **avant** rendu, par du code | Valeur présente telle quelle dans le texte rendu. Non branché à ce jour (aucun appel de ce gabarit dans le pilotage). |
| R3 | mineur | Des messages d'erreur reprennent des valeurs écrites par l'agent : clé inconnue (`` `sk-…` : champ inconnu ``) et code en double (`code « … » en double`). Ces messages vont au rappel et au motif d'échec technique | `valider('{"type_passe":"developpement","etat":"terminée","sk-XXXX":1}')` | Aucune valeur libre de l'agent dans un motif destiné aux journaux, ou motif masqué | Valeur reprise telle quelle |
| R4 | mineur | Les erreurs `literal_error` mêlent de l'anglais : « attendu : 'VALIDÉE', 'VALIDÉE AVEC RÉSERVES' or 'REFUSÉE' » | Verdict `VALIDEE` | Message entièrement en français | « or » |

### Réserves et suites proposées

1. **R1 (avant fusion)** : après la fusion de S-07, passe de correction S-18 pour renuméroter la migration en `0004` (`down_revision = "0003"`) et ajuster `test_migrations.py` / `test_base_de_donnees.py` ; recette courte, puis fusion.
2. **R2** : masquer `details` (et `motif`) de `ContexteEscalade` par la brique de masquage de S-07 avant rendu, avec un test ; à faire au plus tard quand le gabarit sera branché.
3. **R3** : masquer le motif d'échec technique et les champs fautifs avant tout enregistrement (adaptateurs 19 et 20), ou ne pas reprendre les clés inconnues.
4. **R4** : formater soi-même la liste `expected` en français.
5. Suites de la PR maintenues (19, 20, 21, 22, 27, spécification § 3.3 et 3.5).

### Écarts par rapport au prompt de recette

Fusion non faite malgré le verdict favorable, sur décision du pilote (collision de migration).

### Non vérifié / hypothèses

Aucun.

### Problèmes rencontrés

`uv` 0.11 dans le PATH par défaut (le projet exige 0.13) : `uv` 0.13.13 utilisé. Démon Docker lancé à la main.

### Prochaine étape

Fusionner S-07 (#12) après sa correction ; puis correction S-18 (renumérotation de la migration, R1), recette courte et fusion de #9.
