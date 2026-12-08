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

## Recette n° 2

| Champ | Valeur |
| --- | --- |
| Session | `sessions/18-prompts-compte-rendu.recette.md` |
| Type | Recette n° 2 (après la correction n° 1) |
| PR | #9 |
| Commit recetté | `aa316be` (dernier commit de code de la PR) |
| Date | 2026-12-08 |
| Agent | Claude Code (n'a ni développé ni corrigé la session) |
| Environnement | `CLOUD` (démon Docker lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/18-prompts-compte-rendu` |
| Commit de départ | `259f672` (main) |
| **Verdict** | **`VALIDÉE`** |

### État à la fin de la recette

`VALIDÉE`. Les réserves R1 à R4 de la recette n° 1 sont levées, sans régression de S-07 ni de S-15. La PR est fusionnable : CI verte, aucun conflit, une seule tête Alembic.

### Commandes rejouées

```bash
git checkout session/18-prompts-compte-rendu        # aa316be
cd backend && uv sync --frozen                      # uv 0.13.13
uv run ruff check && uv run ruff format --check     # verts (175 fichiers)
uv run mypy && uv run lint-imports --no-cache       # 114 fichiers sans erreur ; 1 contrat tenu
uv run pytest tests/unitaires --no-cov              # 672 réussis
docker compose ... down -v && make infra-up         # base neuve
uv run alembic heads                                # 0004 (head), une seule tête
uv run alembic history                              # base -> 0001 -> 0002 -> 0003 (S-07) -> 0004 (S-18)
uv run alembic upgrade head ; downgrade base ; upgrade head ; check   # sans erreur, « No new upgrade operations detected »
uv run alembic downgrade 0003                       # les 4 colonnes de `passe` disparaissent ; upgrade head les rétablit
# images de passe de S-15 construites selon docs/DEVELOPPEMENT.md (copie hors dépôt, Dockerfiles inchangés)
uv run pytest                                       # 785 réussis, couverture 98,53 %
```

CI de la PR sur `aa316be` : 6/6 vertes. `git merge-tree` avec `main` : aucun conflit.

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 06 |
| Périmètre respecté | ✅ | Le diff avec `main` ne touche que S-18 : gabarits, compte rendu, prompt de passe, sessions de référence, migration 0004, ADR 0010. Le prompt provisoire de S-07 est remplacé par le gabarit, comme attendu. |
| CI verte, tests rejoués | ✅ | 785 tests en local, dont le bac à sable |
| Aucun test désactivé | ✅ | |
| Aucun secret | ✅ | gitleaks vert ; seuls des noms et des valeurs factices dans les tests |
| Aucune donnée réelle | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal `ROADMAP.md` complet ; PR sans `ROADMAP.md` ni bloc d'état du `README.md` | ✅ | Passes 1 et 2 consignées |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` ; écrans | sans objet | |
| Ne pas réinventer | ✅ | Le masquage réutilise `cadence.notifications.masquage.masquer` (S-07), sans nouvelle copie |

### Réserves de la recette n° 1 : vérification par mes propres essais

| Réserve | Résultat | Preuve |
| --- | --- | --- |
| R1 migration | ✅ | `0004_prompt_de_passe`, `down_revision = "0003"` ; une seule tête ; montée et descente sur base neuve |
| R2 synthèse d'escalade | ✅ | Valeur connue (passée par `valeurs_secretes`), jeton `ghp_…`, clé `sk-…`, `NOM_API_KEY=valeur` et mot de passe dans une URL, placés dans `motif`, `details`, `bloque`, `options_proposees` et `recommandation` : **aucun** ne reste dans le texte rendu. Le gabarit ne demande plus au modèle de masquer. |
| R3 valeurs de l'agent dans les messages | ✅ | Clé inconnue `ghp_…` donne `` `[valeur masquée]` : champ inconnu `` ; un code `sk-…` en double donne `code « [valeur masquée] » en double` ; une clé de 200 caractères est tronquée à 24 ; le motif d'`EchecTechnique` ne contient pas de valeur brute |
| R4 français | ✅ | « attendu : « VALIDÉE », « VALIDÉE AVEC RÉSERVES » ou « REFUSÉE » » |

### Non-régression de S-07

- **Décisions réinjectées dans le prompt (RG-11)** : une décision consignée est rendue sous « Décisions du porteur à appliquer (RG-11) » avec son fichier et son texte (essai direct, plus `test_escalades.py` et `test_projet_jouet.py`, verts).
- **Masquage de bout en bout** : le texte de la décision est masqué en amont par `ActivitesEscalade.ecrire_decision`. `test_escalades_masquage.py` vérifie que le prompt remis à l'agent, qui est aussi celui enregistré dans `passe.prompt`, ne contient aucun secret. Il est vert.

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Gabarits rendus et relus pour un cas réel | oui | ✅ | Relu en recette n° 1 ; seuls la partie « Décisions » (texte de la décision maintenant inclus) et la consigne de la synthèse d'escalade ont changé, relues à nouveau |
| 2 | Critères d'acceptation | oui | ✅ | Inchangés depuis la recette n° 1, tests verts ; essai négatif `VALIDÉE` avec critère bloquant en échec toujours rejeté |

### Défauts

Aucun.

### Réserves et suites proposées

- Sans `valeurs_secretes`, une valeur sans forme reconnaissable (ni préfixe de jeton, ni `NOM=valeur`) passe le masquage. C'est la limite connue de la brique de S-07. Quand la synthèse d'escalade sera branchée (elle n'est appelée nulle part aujourd'hui), l'appelant devra transmettre les valeurs de secret de la configuration, comme le fait `ActivitesEscalade._masquer`.
- Suites de la PR maintenues (19, 20, 21, 22, 27, spécification § 3.3 et 3.5).

### Écarts par rapport au prompt de recette

Aucun.

### Non vérifié / hypothèses

Aucun.

### Problèmes rencontrés

`uv` 0.11 dans le PATH par défaut : `uv` 0.13.13 utilisé. J'ai lancé le démon Docker à la main. J'ai construit les images de passe de S-15 hors du dépôt, selon `docs/DEVELOPPEMENT.md`.

### Prochaine étape

Fusion de la PR #9 par l'agent de recette, puis mise à jour de `ROADMAP.md` et du `README.md` sur `main`.
