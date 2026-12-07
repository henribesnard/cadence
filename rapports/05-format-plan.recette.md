# Rapport de fin de session — [S-05] Format du plan et des fichiers de session (recette)

| Champ | Valeur |
| --- | --- |
| Session | `sessions/05-format-plan.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-07 |
| Agent | Claude Code (session distincte de celle du développement) |
| Environnement | `CLOUD` (démon Docker lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/05-format-plan` |
| Commit de départ | `f11f943` (main après ouverture de la passe de recette) |
| Dernier commit | commit du présent rapport ; commit recetté `32e6bfd` (dernier commit de code `e7daff4`) |
| PR | #7 |
| Durée approximative | 45 min |

## État à la fin de la session

Recette n° 1 **REFUSÉE**, uniquement sur la règle « Ne pas réinventer ». Recette n° 2 (après la correction n° 1) : **VALIDÉE**, PR fusionnée (voir « Recette n° 2 » en fin de rapport).

# Recette n° 1

| Champ | Valeur |
| --- | --- |
| PR | #7 |
| Commit recetté | `32e6bfd` |
| Date | 2026-12-07 |
| Environnement | `CLOUD` |
| Agent de recette | Session distincte de celle du développement : oui |
| **Verdict** | `REFUSÉE` (verdict initial `VALIDÉE AVEC RÉSERVES`, revu sur décision du pilote) |

## Commandes rejouées

Depuis un clone neuf de la branche (`git clone --branch session/05-format-plan`), uv 0.13.13 installé dans un venv temporaire (l'environnement ne fournit que uv 0.11.32), démon Docker lancé à la main. Docker Hub a répondu cette fois : l'infrastructure a tourné **en conteneurs** (compose normal), contrairement au développement.

```bash
cd backend
uv sync --frozen                                  # OK
uv run ruff check && uv run ruff format --check   # All checks passed ; 124 fichiers formatés
uv run mypy                                       # Success: no issues found in 63 source files
uv run lint-imports                               # 1 contrat tenu, 0 rompu
uv run pytest tests/unitaires --no-cov            # 336 passed
make infra-up && make migrer                      # PostgreSQL, Temporal, Mailpit healthy ; migrations OK
uv run pytest                                     # 396 passed, couverture totale 99,76 %
uv run coverage report --include='src/cadence/domaine/plan/*,src/cadence/persistance/*plan*'   # 100 % (681 instructions, 248 branches)
```

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 03 (#6) et 04 (#4) fusionnées avant le début du développement. |
| Périmètre respecté | ✅ | Domaine `plan`, persistance (`fichiers_plan`, `import_plan`), docs, ADR 0006, jeu de test, une ligne de `DEVELOPPEMENT.md`, `pyyaml` en dépendance d'exécution. Ni `ROADMAP.md` ni le bloc d'état du `README.md` touchés. La commande `cadence-plan` et `sessions/plan.yaml` sont des ajouts signalés dans les écarts. |
| CI verte, tests rejoués | ✅ | 6/6 jobs verts sur `32e6bfd` ; tests rejoués depuis un clone propre (ci-dessus). |
| Aucun test désactivé | ✅ | Aucun `skip`/`xfail` ajouté, aucun fichier supprimé ; seul `# pragma: no cover` sur `if __name__ == "__main__"`. |
| Aucun secret | ✅ | gitleaks vert ; recherche manuelle `KEY|SECRET|TOKEN|PASSWORD|BEGIN PRIVATE` sur le diff : seulement des noms de variables `CADENCE_TEST_*` et des identifiants de code. |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Le jeu de test est une copie du plan de Cadence (contenu déjà public du dépôt). |
| Éléments « non vérifié » listés | ✅ | Dans la PR et le rapport (estimations `complexite`/`fichiers_declares`, deux libellés d'état ajoutés). |
| Journal de `ROADMAP.md` sur `main` complet pour la session ; la PR ne modifie pas `ROADMAP.md` (§5) | ✅ | Passe 1 de développement consignée, fidèle au rapport. |
| Aucun détail sensible d'infrastructure dans le dépôt | ✅ | Seules des adresses `127.0.0.1` / `0.0.0.0` reprises du plan existant. |
| `organisation_id` sur toute nouvelle table ; écrans conformes à `docs/DESIGN.md` | ✅ / sans objet | Aucune nouvelle table (journal en `evenement`, ajout seul) ; toutes les requêtes de l'import filtrent par `organisation_id`. Pas d'écran. |

### Règle « Ne pas réinventer »

| Mécanisme écrit à la main | Brique existante | Appréciation |
| --- | --- | --- |
| Validation des en-têtes (`_Lecteur` : clés obligatoires, inconnues, types) | Pydantic (présent) | **Justifié** : la session impose le validateur dans `domaine`, que le test d'architecture limite à la bibliothèque standard ; l'ADR 0006 (décision 2) l'explique. Le décodage YAML, lui, passe bien par `yaml.safe_load`. |
| Détection des cycles (parcours en profondeur, `trouver_cycles`) | `graphlib.TopologicalSorter` (stdlib) | **Acceptable, non justifié par écrit** : `graphlib` ne signale qu'un seul cycle (`CycleError`), alors que le format exige de nommer chaque cycle, de façon déterministe. La raison est réelle mais absente de l'ADR et de la PR (réserve R1). |
| Lecture des tableaux Markdown de `ROADMAP.md` (`decouper_cellules`, `_blocs_tableaux`) | aucune bibliothèque Markdown présente ; le domaine n'en accepterait pas | **Acceptable, non justifié par écrit** : la conservation cellule par cellule (texte brut, `\|`) est le besoin ; un analyseur Markdown la rendrait plus difficile. À consigner dans l'ADR (R1). |
| Séparation de l'en-tête « front matter » (`separer_entete`, 10 lignes) | `python-frontmatter` (non présent) | Acceptable (taille minime, domaine pur), à mentionner avec le reste (R1). |

Aucune file, relance, verrou ou orchestration écrits à la main ; rien qui duplique Temporal, SQLAlchemy ou Alembic.

## Checklist spécifique

| # | Critère (de `sessions/05-format-plan.recette.md`) | Bloquant | Résultat | Preuve (commande, sortie, capture) |
| --- | --- | --- | --- | --- |
| 1 | Importer un plan valide de 5 sessions puis régénérer la ROADMAP | oui | ✅ | Plan écrit à la main hors dépôt (2 phases, 5 sessions, dépendances 02/03 → 01, 04 → 02+03, 05 → 04 + jalon H01) : `cadence-plan valider` → « Plan valide : 5 sessions, 1 jalons », code 0. `cadence-plan roadmap` puis ajout manuel d'états (01 ✅ #1, 02 🟡 #2), d'un jalon levé et de 4 lignes de journal (cellule avec `\|`, cellule vide, gras). Import en base PostgreSQL (script ad hoc, transaction annulée) : 5 sessions, 5 dépendances, 1 jalon, 1 lien, 4 lignes de journal + 1 `plan.importe`. Second import : `a_change = False`, comptes identiques. `lire_etat` puis `generer_roadmap` : **fichier identique octet pour octet** à l'original (`diff` vide). Complément : ligne de journal complétée puis réimport → 1 événement ajouté, la nouvelle version remplace l'ancienne dans la ROADMAP, l'état de la session en base reste inchangé (conforme au principe 3). |
| 2 | Plan avec cycle, dépendance inconnue, numéro en double : trois refus explicites | oui | ✅ | Code 1 et messages : `sessions/02-base.md : cycle de dépendances : 02 → 03 → 02` ; cycle long `01 → 05 → 04 → 02 → 01` et `01 → 05 → 04 → 03 → 01` (deux cycles nommés séparément) ; `sessions/05-courriel.md : dépend de `09`, session inexistante` ; `sessions/03-domaine.md : numéro `03` déjà pris par sessions/03-autre.md`. |
| 3 | Relire `docs/FORMAT-PLAN.md` : un humain peut écrire un plan sans lire le code | non | ✅ | J'ai écrit le plan de 5 sessions de l'essai 1 uniquement à partir du document, valide du premier coup. Tableau des clés, raison des guillemets autour des numéros, exemple complet (vérifié par un test), règles de validation et d'import clairs. |
| 4 | Chaque critère d'acceptation de `sessions/05-format-plan.md` vérifié, preuve à l'appui | oui | ✅ | Voir le tableau ci-dessous. |

### Critères d'acceptation de la session

| Critère | Résultat | Preuve |
| --- | --- | --- |
| Un plan avec cycle est refusé avec le cycle nommé | ✅ | Essai 2 (cycles courts et longs) ; tests `test_cycle_refuse_avec_le_cycle_nomme`, `test_deux_cycles_nommes_separement`, `test_cycle_introduit_a_la_main_est_refuse` verts. |
| Aller-retour : importer puis régénérer `ROADMAP.md` ne perd aucune ligne du journal | ✅ | Essai 1 (diff vide) ; `test_aller_retour_ne_perd_aucune_ligne_du_journal` vert sur PostgreSQL en conteneur avec le journal réel de Cadence. |
| Import exécuté deux fois : aucun doublon | ✅ | Essai 1 (comptes identiques dans les 5 tables) ; `test_import_execute_deux_fois_sans_doublon` vert. |
| Le format est documenté avec un exemple complet | ✅ | `docs/FORMAT-PLAN.md` ; `test_exemple_complet_de_la_documentation_est_valide` vert. |
| CI verte ; rapport poussé ; aucun secret ni détail sensible | ✅ | CI 6/6 ; `rapports/05-format-plan.md` présent ; recherches ci-dessus. |

## Essais négatifs

| Essai | Résultat |
| --- | --- |
| En-tête YAML malformé (`complexite: [2` en ligne 8 d'un fichier de session) | ✅ `sessions/04-api.md : YAML illisible (ligne 9) : expected ',' or ']', but got ':'`, code 1. La ligne est celle du **fichier** (décalage de la ligne `---` appliqué) ; PyYAML signale la ligne où il détecte l'erreur, ici la suivante. |
| `sessions/plan.yaml` malformé (ligne 10) | ✅ `sessions/plan.yaml : YAML illisible (ligne 10) : …`, code 1. |
| Numéro sans guillemets (`numero: 02`) + fichier de recette supprimé | ✅ Trois erreurs listées en une fois, dont « doit être un texte entre guillemets (ex. "05"), sinon YAML le lit comme un nombre ». Effet en cascade : la session 02 étant écartée, `04` est signalée « dépend de `02`, session inexistante » (voir R3). |

## Défauts

| # | Gravité (bloquant / mineur) | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| R1 | mineur (documentation) | Trois mécanismes génériques écrits à la main ne sont pas justifiés dans un ADR ni signalés dans la PR, comme l'exige `CLAUDE.md` (« Ne pas réinventer ») : détection des cycles (au lieu de `graphlib`), lecteur de tableaux Markdown, séparation du front matter. Les raisons existent (plusieurs cycles à nommer, domaine limité à la stdlib, conservation brute des cellules). | Lire `docs/adr/0006-format-du-plan.md` et la PR | Paragraphe de justification | Absent |
| R2 | mineur (rapport) | Le rapport de développement annonce « 21 de `ROADMAP.md` » ; `pytest --co` en compte 18 dans `test_plan_roadmap.py` (le total 396 est juste : 59 + 18 + 9 + 6 = 92 nouveaux). | `uv run pytest --co -q --no-cov tests/unitaires/domaine/test_plan_roadmap.py` | 21 | 18 |
| R3 | mineur (confort) | Messages : « 1 jalons », « 1 erreur(s) » ; une session écartée pour un champ invalide provoque aussi « session inexistante » chez celles qui en dépendent. | Essais ci-dessus | Accord au singulier ; erreur secondaire évitée ou signalée comme conséquence | Pluriel figé ; erreur en cascade |

## Réserves et suites proposées

- R1 : compléter l'ADR 0006 (ou un ADR suivant) avec la justification des trois mécanismes écrits à la main.
- R2 : corriger le décompte dans `rapports/05-format-plan.md` lors d'une prochaine passe touchant ce fichier.
- R3 : accorder les messages au nombre et éviter l'erreur en cascade d'une session écartée.
- Suites de la PR reprises : en-têtes sur le plan réel de Cadence et génération de `ROADMAP.md` (décision du porteur) ; alignement des gabarits et des prompts du planificateur (session 22) ; seuil de couverture dédié à `domaine/plan` en CI.

## Conclusion

Fusionnable : tous les critères bloquants passent (aller-retour exact, import idempotent, refus explicites et localisés, CI verte) ; les réserves sont de documentation et de confort.

## Verdict final : REFUSÉE (décision du pilote)

Après la publication du verdict initial et avant la fusion, le pilote du projet (session qui a lancé cette recette) a tranché les trois écarts à la règle « Ne pas réinventer » de `CLAUDE.md`, signalés aussi par l'agent de développement. Ils doivent être corrigés avant la fusion. La recette est donc **REFUSÉE**, limitée à ces points. Rien d'autre n'est à reprendre.

| # | Défaut bloquant | Correction attendue |
| --- | --- | --- |
| B1 | Validation du schéma des en-têtes et de `plan.yaml` écrite à la main (`_Lecteur` dans `domaine/plan/analyse.py`), alors que Pydantic est présent | Modèles Pydantic dans `persistance/fichiers_plan.py` (clés obligatoires, inconnues refusées, types). Le domaine ne garde que les règles entre fichiers : numéros en double, dépendances et jalons existants, phases déclarées, fichiers de recette, cycles. Le contrat « domaine sans dépendance externe » ne change pas. Les messages restent localisés par fichier, et le numéro de ligne du YAML malformé est conservé. |
| B2 | Détection des cycles par un parcours en profondeur maison (`trouver_cycles`), alors que `graphlib.TopologicalSorter` existe | Utiliser `graphlib`. Pour nommer tous les cycles, une boucle sur `CycleError` suffit. Le comportement testé reste : chaque cycle nommé une fois, de façon déterministe. |
| B3 | Lecteur de tableaux Markdown (`decouper_cellules`, `_blocs_tableaux`) non justifié | Acceptable, à condition d'être justifié dans un ADR (conservation cellule par cellule pour un aller-retour sans perte). Le séparateur de front matter peut y être mentionné aussi. |

Les réserves mineures R2 (décompte de tests du rapport) et R3 (accords, erreur en cascade) peuvent être traitées dans la même passe. La prochaine recette rejouera la checklist complète, avec en priorité l'aller-retour exact (essai 1), les refus explicites (essai 2) et le YAML malformé.

# Recette n° 2

| Champ | Valeur |
| --- | --- |
| PR | #7 |
| Commit recetté | `4e70c18` (dernier commit de code `a9c3f20`) |
| Date | 2026-12-07 |
| Environnement | `CLOUD` (démon Docker lancé à la main, infra en conteneurs) |
| Agent de recette | Session distincte du développement et de la correction : oui (même agent que la recette n° 1, sur demande du pilote) |
| Commit de départ | `eab260f` (main après ouverture de la passe) |
| **Verdict** | `VALIDÉE` |

## Commandes rejouées

Depuis un clone neuf de la branche, avec uv 0.13.13 dans un venv temporaire :

```bash
cd backend
uv sync --frozen                                  # OK
uv run ruff check && uv run ruff format --check   # All checks passed ; 124 fichiers formatés
uv run mypy                                       # Success: no issues found in 63 source files
uv run lint-imports                               # 1 contrat tenu, 0 rompu (domaine sans dépendance externe)
uv run pytest tests/unitaires --no-cov            # 344 passed
make infra-up && make migrer && uv run pytest     # 404 passed, couverture 99,75 %
uv run coverage report --include='src/cadence/domaine/plan/*,src/cadence/persistance/*plan*'   # 100 %
```

CI 6/6 verte sur `4e70c18`. Aucun conflit avec `main` (`git merge-tree`). Le diff de la PR par rapport à `main` ne touche ni `ROADMAP.md`, ni `CLAUDE.md`, ni le bloc d'état du `README.md` : ces fichiers ne changent dans la branche que par la fusion de `main`.

## Défauts de la recette n° 1

| # | Résultat | Preuve |
| --- | --- | --- |
| B1 — schéma en Pydantic dans la persistance | ✅ levé | Modèles `EnteteSession`, `EntetePlan`, `PhaseYaml`, `JalonYaml` (`strict=True`, `extra="forbid"`) dans `persistance/fichiers_plan.py`. Le domaine (`valider_plan`) ne garde que les règles entre fichiers. Erreurs traduites en français et rattachées au fichier : complexité `5`, clé inconnue `foo` et environnement `AILLEURS` sont signalés en une passe, avec des messages clairs. `lint-imports` et le test d'architecture sont verts. |
| B2 — cycles par `graphlib` | ✅ levé | `trouver_cycles` boucle sur `TopologicalSorter.prepare()` / `CycleError`. Chaque tour retire un arc, donc la boucle se termine. Sur un graphe à trois cycles qui ne partagent pas d'arc, les trois sont nommés en une passe, identiques quel que soit l'ordre d'entrée. |
| B3 / R1 — justification dans un ADR | ✅ levé | ADR 0006 : décision 2 réécrite (Pydantic, graphlib), section « Mécanismes écrits à la main » (lecteur de tableaux pour l'aller-retour sans perte, front matter). `docs/FORMAT-PLAN.md` § Validation à jour. |
| R2 — décompte des tests | ✅ levé | Section « Correction n° 1 » du rapport : 21 / 18 / 55 / 6. Décompte conforme à `pytest --co`. |
| R3 — accords et cascade | ✅ levé | « 5 sessions, 1 jalon », « Plan refusé (1 erreur) ». Avec `numero: 02` sans guillemets, la session 04 ne reçoit plus « dépend de `02`, session inexistante » : seules les 2 erreurs réelles sont listées. |

### Effet de `graphlib` sur les cycles qui partagent un arc (demande du pilote)

Plan de 5 sessions dans lequel 01 dépend de 05 : deux cycles partagent les arcs `01 → 05 → 04`.

- Passe A : seul `01 → 05 → 04 → 02 → 01` est nommé, code 1.
- Correction par un **autre** arc (02 ne dépend plus de 01). Passe B : `01 → 05 → 04 → 03 → 01` est nommé à son tour.
- Passe C, après la correction du second cycle : plan valide.

Chaque cycle finit donc par être nommé, et le comportement est documenté (`docs/FORMAT-PLAN.md` § Validation, docstring de `trouver_cycles`, ADR 0006). C'est acceptable selon le critère du pilote.

## Absence de régression

| Essai de la recette n° 1 | Résultat |
| --- | --- |
| Plan de 5 sessions écrit à la main : validé, importé deux fois sans doublon (comptes identiques dans 5 tables, `a_change = False`), ROADMAP régénérée | ✅ identique octet pour octet (`diff` vide) |
| Ligne de journal complétée puis réimport | ✅ 1 événement ajouté, nouvelle version affichée, état en base inchangé |
| Cycle court, dépendance inconnue, numéro en double | ✅ refus explicites, code 1 (messages inchangés) |
| YAML malformé (session et `plan.yaml`) | ✅ « YAML illisible (ligne 9) », « (ligne 10) », ligne du fichier |
| Tests de la passe 1 | ✅ aucun `skip`/`xfail`. Les tests de schéma qui ont disparu de `test_plan_analyse.py` (dépendance sur soi-même, recette par défaut, suites, toutes les erreurs…) sont repris dans `test_fichiers_plan.py` (cas paramétrés), avec le code qu'ils couvrent. |
| Checklist commune (secrets, données, infrastructure, périmètre) | ✅ inchangée ; gitleaks vert ; aucun motif de secret dans le diff de la correction |

## Défauts

Aucun.

## Remarque (non bloquante)

- Les messages Pydantic hors de la table de traduction restent en anglais (cas rares, signalés « non vérifié » par la correction). Il est possible de compléter la table au fil de l'eau.

## Conclusion

Fusionnable : les défauts B1 à B3, R2 et R3 sont levés, sans régression. Le contrat du domaine est tenu, la CI est verte et il n'y a pas de conflit.
