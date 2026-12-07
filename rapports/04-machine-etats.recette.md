# Rapport de fin de session — [S-04] Machine à états et règles de gestion (domaine pur) (recette)

| Champ | Valeur |
| --- | --- |
| Session | `sessions/04-machine-etats.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-07 |
| Agent | Claude Code (session distincte de celle du développement) |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/04-machine-etats` |
| Commit de départ | `136a66f` (main après ouverture de la passe de recette) |
| Dernier commit | commit du présent rapport ; commit recetté `97d1404` (dernier commit de code `85cee55`) |
| PR | #4 |
| Durée approximative | 45 min |

## État à la fin de la session

Recette **VALIDÉE AVEC RÉSERVES** : tous les critères bloquants passent ; réserves mineures de documentation et d'interprétation, à confirmer par le porteur.

# Recette n° 1

| Champ | Valeur |
| --- | --- |
| PR | #4 |
| Commit recetté | `97d1404` |
| Date | 2026-12-07 |
| Environnement | `CLOUD` |
| Agent de recette | Session distincte de celle du développement : oui |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

## Commandes rejouées

Depuis un environnement propre (`.venv` supprimé ; uv 0.13.13 installé dans un venv temporaire, l'environnement ne fournissant que uv 0.11.32) :

```bash
cd backend
uv sync --frozen                                   # OK
uv run ruff check && uv run ruff format --check    # All checks passed, 27 fichiers formatés
uv run mypy                                        # Success: no issues found in 27 source files
uv run lint-imports --no-cache                     # 1 contrat respecté, 0 rompu
uv run pytest                                      # 200 passed, couverture totale 99,83 %
uv run coverage report --include='src/cadence/domaine/etats/*' --fail-under=95   # 99 %, code de sortie 0
uv run pytest --no-cov --hypothesis-profile=recette \
  tests/unitaires/domaine/test_proprietes.py tests/unitaires/domaine/test_ordonnancement.py
                                                   # 28 passed en 2 min 40 (2 000 exemples par propriété)
grep -rho --include='*.py' "RG-[0-9]*" tests | sort -u   # RG-01 à RG-12
```

Essais complémentaires de la recette (script hors dépôt, aucun fichier du dépôt modifié) : voir « Essais négatifs » ci-dessous. Deux mutations temporaires, annulées aussitôt (`git status` propre après) :

- ajout de `import os` dans `domaine/etats/gardes.py` → `test_domaine_livre_sans_entree_sortie` échoue (le test d'architecture détecte bien l'entrée-sortie) ;
- suppression de la ligne `A_FUSIONNER/ConditionsFusionEvaluees/en-attente` de la table → `test_toutes_les_transitions_ont_un_cas` et 4 autres tests échouent (une ligne oubliée est détectée).

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | S-01 `✅ Fusionnée` (#1) |
| Périmètre respecté | ✅ | `domaine/etats/`, `domaine/ordonnancement.py`, tests, Hypothesis (pyproject, `uv.lock`, une ligne d'ADR 0001), une étape de couverture en CI, rapport. Ajouts d'outillage justifiés dans le rapport de développement. |
| CI verte, tests rejoués | ✅ | 4 jobs verts sur `97d1404` (ruff, mypy, pytest, gitleaks) ; tout rejoué localement |
| Aucun test désactivé | ✅ | Diff : une seule ligne supprimée (`mypy_path = "src"` remplacé par une liste) ; aucun `skip`/`xfail` ajouté |
| Aucun secret | ✅ | gitleaks vert ; recherche manuelle `KEY|SECRET|TOKEN|PASSWORD|BEGIN PRIVATE` : seuls le nom de catégorie `SECRET_OU_ACCES` et des mots du texte |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Données de test fictives |
| Éléments « non vérifié » listés | ✅ | Version Hypothesis sourcée ; interprétations listées dans la PR et le rapport |
| Journal de `ROADMAP.md` sur `main` complet pour la session ; la PR ne modifie pas `ROADMAP.md` (§5) | ✅ | Passe 1 — Développement consignée ; la PR ne touche ni `ROADMAP.md` ni `README.md` |
| Aucun détail sensible d'infrastructure dans le dépôt | ✅ | |
| `organisation_id` sur toute nouvelle table (à partir de 03) ; écrans conformes à `docs/DESIGN.md` (à partir de 10) | sans objet | Domaine pur, ni table ni écran |

## Checklist spécifique

| # | Critère (de `sessions/04-machine-etats.recette.md`) | Bloquant | Résultat | Preuve (commande, sortie, capture) |
| --- | --- | --- | --- | --- |
| 1 | Transitions de la spécification § 2.2 présentes dans la table | oui | ✅ | Tableau de correspondance ci-dessous |
| 2 | Tests par propriétés avec un nombre d'exemples augmenté | oui | ✅ | Profil `recette` (2 000 exemples, 10 × le défaut) : 28 passed |
| 3 | Traçabilité RG-01 à RG-12 → tests | oui | ✅ | Chaque règle citée dans le nom ou la docstring d'au moins un test (`test_gardes.py` pour les douze ; RG-01 à RG-07, RG-11, RG-12 aussi dans la table ou les propriétés) |
| 4 | Critères d'acceptation de la session vérifiés par la recette | oui | ✅ | Voir ci-dessous |

### Transitions de la spécification § 2.2 → lignes de la table

| Spécification | Ligne(s) de `TABLE` |
| --- | --- |
| `PLANIFIÉE` → `PRÊTE` (dépendances fusionnées, jalons levés) | `PLANIFIEE/DependancesEvaluees/satisfaites` |
| `PRÊTE` → `EN_DÉVELOPPEMENT` (créneau libre) | `PRETE/CreneauLibre/lancement` |
| `EN_DÉVELOPPEMENT` → `EN_RECETTE` (PR prête, CI verte) | `EN_DEVELOPPEMENT/PasseTerminee/vers-recette` (+ `PasserPrPrete`) |
| `EN_DÉVELOPPEMENT` → `BLOQUÉE` (agent bloqué) | `EN_DEVELOPPEMENT/PasseTerminee/agent-bloque` |
| `EN_DÉVELOPPEMENT` → `EN_DÉVELOPPEMENT` (échec, relance max 2) | `.../echec-relance` (PasseTerminee non conforme, PasseEchouee, DelaiDepasse) puis `CreneauLibre/relance` et `relance-autre-agent` ; 3e échec → `echec-escalade` (`BLOQUEE`) |
| `EN_RECETTE` → `À_FUSIONNER` (VALIDÉE / AVEC RÉSERVES) | `EN_RECETTE/VerdictRendu/validee`, `validee-avec-reserves` |
| `EN_RECETTE` → `À_CORRIGER` (REFUSÉE) | `EN_RECETTE/VerdictRendu/refusee` |
| `À_CORRIGER` → `EN_DÉVELOPPEMENT` (correction lancée) | `A_CORRIGER/CreneauLibre/correction` |
| `À_CORRIGER` → `BLOQUÉE` (plafond) | `A_CORRIGER/CreneauLibre/plafond` et `EN_RECETTE/VerdictRendu/refusee-plafond` |
| `À_FUSIONNER` → `FUSIONNÉE` (conditions réunies) | `A_FUSIONNER/ConditionsFusionEvaluees/fusion` (+ `Fusionner`, `RelacherDependantes`) |
| `À_FUSIONNER` → `EN_DÉVELOPPEMENT` (conflit, passe de mise à jour) | `A_FUSIONNER/ConditionsFusionEvaluees/conflit` puis `EN_DEVELOPPEMENT/CreneauLibre/mise-a-jour` |
| `BLOQUÉE` → état précédent ou `PRÊTE` (réponse reçue) | `BLOQUEE/ReponseHumaine/reprise-*` (7 lignes) ; `decision-a-consigner` pour RG-11 |
| `ABANDONNÉE` depuis tout état non final | `*/Abandon/*` pour les 7 états non finaux (vérifié avec et sans passe en cours) |
| `FUSIONNÉE`, `ABANDONNÉE` finaux | Aucune ligne ; vérifié : aucun des 10 types d'événement n'a de ligne applicable |

Lignes supplémentaires (refus de lancement RG-07/RG-12/arrêt, recettes invalidées RG-02/RG-03/verdict incohérent, blocage sur changement de spécification § 2.3) : cohérentes avec § 2.4, 2.5 et 2.9.

### Critères d'acceptation de `sessions/04-machine-etats.md`

| Critère | Résultat | Preuve |
| --- | --- | --- |
| 100 % des transitions couvertes par un test nommé | ✅ | `pytest --collect-only` : 63 `test_transition[...]` pour 63 lignes (noms uniques) ; `test_toutes_les_transitions_ont_un_cas` détecte une ligne retirée (mutation) |
| Couverture `domaine.etats` ≥ 95 % | ✅ | 99 % (une branche partielle, sortie du `match` des effets) ; étape CI dédiée |
| Transition absente → `TransitionInterdite` avec état et événement | ✅ | Essai : `Transition interdite : événement VerdictRendu dans l'état PLANIFIEE`, attributs `etat` et `evenement` renseignés |
| RG-01 à RG-12 référencées par un test | ✅ | grep ci-dessus |
| CI verte ; rapport poussé ; ni secret ni détail sensible | ✅ | CI 4/4 ; `rapports/04-machine-etats.md` présent |

## Essais négatifs

| Essai | Attendu | Obtenu |
| --- | --- | --- |
| Verdict envoyé à une session `PLANIFIEE` | Erreur explicite | `TransitionInterdite("Transition interdite : événement VerdictRendu dans l'état PLANIFIEE")` ✅ |
| Quatre recettes refusées de suite (parcours complet depuis `PLANIFIEE`) | 4e refus → `BLOQUEE` + escalade | Refus 1 à 3 → `A_CORRIGER` (compteur 1, 2, 3) ; refus 4 → `BLOQUEE`, action `CreerEscalade(PLAFOND_PASSES, …)` ✅ ; réponse non consignée → reste `BLOQUEE` + `ConsignerDecision` ; réponse consignée → `A_CORRIGER`, compteur remis à 0 |
| CI rouge sur la PR trois fois de suite | Relance, puis changement d'agent, puis escalade (RG-06) | `RelancerPasse(False)`, `RelancerPasse(True)`, puis `BLOQUEE` + escalade `TECHNIQUE` ✅ |
| Budget insuffisant (9 € engagés + 2 € estimés > 10 €) | Pas de lancement | Reste `PRETE` (`lancement-refuse`) ✅ |
| Recette qui pousse du code | Recette invalidée (RG-03) | Reste `EN_RECETTE` + `InvaliderRecette(RG-03 …)` ✅ |
| PR de développement modifiant `ROADMAP.md` / nombre de tests en baisse | Passe refusée (RG-09 / RG-08) | `echec-relance` dans les deux cas ✅ |

## Défauts

| # | Gravité (bloquant / mineur) | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| 1 | mineur | Le rapport de développement et la PR annoncent une table de **62** lignes ; elle en compte **63**. | `uv run python -c "from cadence.domaine.etats.table import TABLE; print(len(TABLE))"` | 62 (selon le rapport) | 63 (et 63 `test_transition[...]`, donc le critère reste atteint) |
| 2 | mineur | Un `BlocageDemande` (changement de spécification) reçu par une session déjà `BLOQUEE` lève `TransitionInterdite`, ce que § 3.4 transforme en escalade technique. | `appliquer(Session("04", etat=Etat.BLOQUEE), BlocageDemande("x"))` | Choix à documenter (ignorer ou cumuler les motifs de blocage) | `TransitionInterdite` ; à traiter côté pilotage (session 06) ou dans la table |

## Réserves et suites proposées

1. Corriger le nombre de lignes (62 → 63) dans le rapport de développement lors d'une prochaine passe touchant la session (défaut 1).
2. **RG-05, à confirmer par le porteur** : la spécification est ambiguë. § 2.2 (« plafonnée à 3 refus ; au-delà… `BLOQUÉE` ») et la checklist de recette (« quatrième recette refusée → `BLOQUEE` ») soutiennent l'implémentation ; § 2.6 (« 3 recettes refusées sur une session → `BLOQUÉE` ») lit le plafond au 3e refus. Le plafond étant réglable (`recettes_max`), le changement serait d'une ligne.
3. Préciser le traitement d'un changement de spécification sur une session déjà `BLOQUEE` (défaut 2), en session 06 ou 23.
4. Reprise d'un blocage survenu pendant une passe de **mise à jour** : la session repart à `PRETE` puis lance une passe de **développement** (interprétation 4 du rapport), et non de mise à jour. Acceptable, à revoir en session 06.
5. Reprendre les suites déjà proposées par le développement : plafonner les recettes invalidées successives ; contrôler le bloc d'état du `README.md` (RG-09, session 16) ; réévaluer une session `PRETE` après changement de plan (session 23).
6. Environnement cloud : uv 0.11.32 préinstallé alors que le projet exige ≥ 0.13.13 (contourné par un venv temporaire, comme en développement) ; à corriger dans le script d'installation de l'environnement.

## Conclusion

Fusionnable : tous les critères bloquants passent, la CI est verte et les écarts relevés sont mineurs (documentation, interprétations à confirmer).

## Problèmes rencontrés

uv 0.11.32 dans l'environnement : uv 0.13.13 installé par `pip` dans un venv temporaire du répertoire de travail de l'agent (hors dépôt).

## Fusion : non effectuée (conflit avec `main`)

Juste avant la fusion (CI 4/4 verte sur `c1c9415`), GitHub signale la PR `dirty` : la fusion de la PR #3 (S-02, `6d59854`) sur `main` pendant la recette entre en conflit avec la PR #4 sur `.github/workflows/ci.yml`, `backend/pyproject.toml` et `backend/uv.lock` (outillage ajouté des deux côtés). Constaté par `git merge-tree --write-tree origin/main origin/session/04-machine-etats` et par l'API (`405 Pull Request has merge conflicts`). Conformément à `docs/PROCESSUS.md` §7, la PR n'est pas fusionnée ; l'agent de recette ne résout pas le conflit (il ne modifie pas le code).

## Prochaine étape

Passe de mise à jour (passe 2) par un agent de développement sur la même branche : fusionner `main` dans `session/04-machine-etats` (sans rebase forcé), résoudre les trois conflits en conservant les ajouts des deux sessions (Hypothesis, `pythonpath`, `mypy_path`, étape de couverture `domaine.etats` ; dépendances et job `integration` de S-02), régénérer `uv.lock` avec uv 0.13.13, CI verte. Puis une nouvelle recette (n° 2), qui pourra se limiter à vérifier la résolution et rejouer la CI et les tests si seul le conflit a été traité, et fusionner. Le verdict de fond de la recette n° 1 reste `VALIDÉE AVEC RÉSERVES`.

# Recette n° 2

| Champ | Valeur |
| --- | --- |
| PR | #4 |
| Commit recetté | `10c00ff` (dernier commit de code `f2ce6ea`) |
| Date | 2026-12-07 |
| Environnement | `CLOUD` (démon Docker lancé à la main pour PostgreSQL et Temporal) |
| Agent de recette | Session distincte de celles du développement et de la correction : oui |
| Commit de départ | `da396fd` (main après ouverture de la passe de recette n° 2) |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

Objet : contrôler la résolution des conflits avec `main` (S-02 puis S-03), la non-régression de S-02 et S-03, la levée des réserves de la recette n° 1 et RG-05 appliquée au 3e refus, comme l'a décidé le pilote. Le reste de la recette n° 1 a été rejoué.

## Commandes rejouées

```bash
cd backend && rm -rf .venv
uv sync --frozen                                   # uv 0.13.13 (venv temporaire)
uv run ruff check && uv run ruff format --check    # OK, 54 fichiers
uv run mypy                                        # Success: no issues found in 53 source files
uv run lint-imports --no-cache                     # 1 contrat respecté
dockerd & ; make infra-up && make migrer           # PostgreSQL, Temporal, Mailpit sains ; migrations appliquées
uv run pytest                                      # 304 passed (unitaires + intégration S-02/S-03), couverture 99,58 %
uv run coverage report --include='src/cadence/domaine/etats/*' --fail-under=95   # 99 %
uv run pytest --no-cov --hypothesis-profile=recette \
  tests/unitaires/domaine/test_proprietes.py tests/unitaires/domaine/test_ordonnancement.py   # 28 passed (2 000 exemples)
```

## Résolution des conflits

| Fichier | Contrôle | Résultat |
| --- | --- | --- |
| `.github/workflows/ci.yml` | Diff avec `main` : seule l'étape de couverture `domaine.etats` est ajoutée, dans le job `integration` (S-02 y exécute la suite complète avec couverture) ; jobs de S-02 inchangés | ✅ |
| `backend/pyproject.toml` | Dépendances S-02/S-03 conservées et Hypothesis ajoutée ; `files` avec `migrations` conservé ; `mypy_path = ["src", "tests"]`, `pythonpath = ["tests"]` ; `explicit_package_bases = true` justifié (deux `conftest`) | ✅ |
| `backend/uv.lock` | `uv sync --frozen` réussit ; seuls ajouts : `hypothesis`, `sortedcontainers` | ✅ |
| Périmètre | Diff `origin/main...HEAD` : 21 fichiers de la session ; ni `ROADMAP.md` ni `README.md` ; une seule ligne supprimée (`mypy_path`) ; aucun `skip`/`xfail` | ✅ |

## Non-régression de S-02 et S-03

- Les **132** tests collectés sur `main` (`origin/main` à `da396fd`) sont tous présents dans la PR (comparaison des identifiants de test, y compris les 5 tests d'architecture et leurs paramètres) ; la PR en collecte 304.
- Suite complète rejouée avec l'infrastructure réelle : 304 passed.
- CI sur `10c00ff` : 5 jobs verts (ruff, mypy, pytest, integration, gitleaks).

## Réserves de la recette n° 1

| Réserve | Résultat | Preuve |
| --- | --- | --- |
| Nombre de lignes annoncé | ✅ levée | Rapport corrigé ; `len(TABLE) == 64`, 64 `test_transition[...]` |
| `BlocageDemande` sur `BLOQUEE` | ✅ levée (choix documenté) | Docstring de `_sorties_communes`, test `test_blocage_d_une_session_deja_bloquee_est_interdit` ; essai : `TransitionInterdite` explicite |
| RG-05 | ✅ tranchée | Voir ci-dessous |
| Reprise d'une mise à jour bloquée | ✅ levée | Essai : conflit → passe `MISE_A_JOUR` → `BlocageDemande` → réponse → `EN_DEVELOPPEMENT` (`reprise-mise-a-jour`) → créneau → `LancerPasse(MISE_A_JOUR)` |

## RG-05 (décision du pilote : 3e refus → `BLOQUEE`)

Essai depuis `PLANIFIEE`, parcours complet :

| Étape | Obtenu |
| --- | --- |
| Refus 1, 2 | `A_CORRIGER`, compteur 1 puis 2 |
| Refus 3 | `BLOQUEE`, `CreerEscalade(PLAFOND_PASSES, "RG-05 : plafond de recettes refusées atteint")` ✅ |
| Créneau libre en `BLOQUEE` | `TransitionInterdite` : aucune 4e recette sans décision ✅ |
| Réponse consignée | `A_CORRIGER`, compteur remis à 0 (`reprise-correction-plafond`) ✅ |
| `recettes_max = 1` (réglable) | 1er refus → `BLOQUEE` ✅ |

Essai négatif « verdict sur `PLANIFIEE` » : `TransitionInterdite("… VerdictRendu dans l'état PLANIFIEE")` ✅.

## Checklist commune et spécifique

Rejouées : toutes ✅ (dépendances fusionnées, périmètre, CI verte et tests rejoués, aucun test désactivé, gitleaks vert, aucune donnée réelle, non vérifiés listés, journal complet sur `main` avec les passes 1 et 2, aucun détail d'infrastructure). § 2.2 toujours entièrement couvert (seule ligne ajoutée : `reprise-mise-a-jour`) ; propriétés à 2 000 exemples vertes ; RG-01 à RG-12 tracées ; critères d'acceptation atteints.

## Défauts

Aucun défaut bloquant.

## Réserves et suites proposées

1. **Consigner la décision RG-05** (RG-11) hors du code : elle n'est écrite que dans la docstring de `RECETTES_REFUSEES_MAX_DEFAUT` et le rapport de développement. À reporter sur `main` par le porteur ou la planification, par exemple dans `decisions/` ou en précisant RG-05 dans `spec/SPECIFICATION.md` § 2.2.
2. Mettre à jour l'essai négatif de `sessions/04-machine-etats.recette.md` (« quatrième » → « troisième recette refusée »), qui relève du plan (sur `main`, hors PR).
3. Suites déjà proposées et toujours ouvertes : plafonner les recettes invalidées successives ; RG-09 sur le bloc d'état du `README.md` (session 16) ; réévaluation d'une session `PRETE` après un changement de plan (session 23) ; uv 0.11.32 et `dockerd` non démarré dans l'environnement cloud.

## Conclusion

Fusionnable : conflits correctement résolus, aucune régression de S-02 ni de S-03, réserves de la recette n° 1 levées, RG-05 conforme à la décision du pilote. Les réserves restantes portent sur la documentation de la décision, hors code.
