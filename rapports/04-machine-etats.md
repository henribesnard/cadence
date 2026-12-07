# Rapport de fin de session — [S-04] Machine à états et règles de gestion (domaine pur)

| Champ | Valeur |
| --- | --- |
| Session | `sessions/04-machine-etats.md` |
| Type | Développement |
| Date | 2026-12-07 |
| Agent | Claude Code (cloud) |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/04-machine-etats` |
| Commit de départ | `97540e3` (`main` après ouverture de la passe) |
| Dernier commit | `97d1404` (passe 1) ; passe 2 : voir « Correction n° 1 » |
| PR | #4 |
| Durée approximative | 1 h 15 |

## État à la fin de la session

Terminé et prêt pour la recette.

## Ce qui a été fait

- **`cadence.domaine.etats`** (paquet pur) :
  - `modele.py` : les neuf états (`Etat`), les états finaux, `TypePasse`, `Verdict`, `CategorieEscalade` (§ 2.6 et escalade technique § 3.4), la valeur immuable `Session` (compteurs RG-05 et RG-06, passe en cours, état avant blocage, drapeau de réparation) et l'exception `TransitionInterdite(etat, evenement)`.
  - `evenements.py` : dix événements portant leurs faits (`DependancesEvaluees`, `CreneauLibre`, `PasseTerminee`, `PasseEchouee`, `DelaiDepasse`, `VerdictRendu`, `ConditionsFusionEvaluees`, `ReponseHumaine`, `BlocageDemande`, `Abandon`).
  - `actions.py` : douze actions-valeurs (`LancerPasse`, `RelancerPasse(changer_agent)`, `ArreterPasse`, `PasserPrPrete`, `VerifierConditionsFusion`, `Fusionner`, `RelacherDependantes`, `EnregistrerSuitesProposees`, `InvaliderRecette`, `CreerEscalade`, `EscaladerDemandeAgent`, `ConsignerDecision`), jamais exécutées dans le domaine.
  - `gardes.py` : gardes pures RG-01 à RG-12 (dépendances, budget, CI de `main`, délai, nombre de tests, fichiers interdits, non vérifiés, agent de recette distinct, recette limitée à son rapport, cohérence du verdict, conditions de fusion).
  - `table.py` : la table déclarative de **63 lignes** (62 annoncées par erreur dans la première version de ce rapport ; 64 après la passe 2) `(état, événement, garde) → (état suivant, actions, effets)` et l'interpréteur pur `appliquer`, qui lève `TransitionInterdite` si aucune ligne ne s'applique **ou** si plusieurs s'appliquent (table ambiguë).
- **`cadence.domaine.ordonnancement`** : boucle d'ordonnancement pure (§ 2.4) : sessions à rendre `PRETE` (RG-01), priorité par chemin critique puis numéro (ordre naturel `2 < 10 < 15 < 15b`), parallélisme (3 par défaut), zones de fichiers disjointes, budget cumulé sur les lancements du tour (RG-07), suspension (interrupteur d'arrêt, CI rouge sur `main` sauf réparation, RG-12) et signal « réparation requise ».
- **Tests** (200 au total, couverture globale 99,8 %, `domaine.etats` 99 %) :
  - `test_table_transitions.py` : un test nommé par ligne (`test_transition[<nom de la ligne>]`) qui vérifie la ligne appliquée, l'état suivant, les actions et les compteurs ; un test garantit que l'ensemble des cas égale l'ensemble des lignes.
  - `test_gardes.py` : RG-01 à RG-12 (règle citée dans le nom ou la docstring), transitions absentes → `TransitionInterdite` avec état et événement, table ambiguë détectée.
  - `test_proprietes.py` (Hypothesis) : séquences de 80 événements dirigées par l'état courant ; propriétés : aucune sortie d'un état final, plafonds RG-05 et RG-06, RG-04, RG-07, RG-12, une passe à la fois, au plus une ligne applicable pour tout couple (session, événement).
  - `test_ordonnancement.py` : cas nominaux et une propriété (parallélisme, budget, RG-12, zones).
  - `test_architecture.py` étendu : le domaine n'importe aucun module d'entrée-sortie ou de hasard de la bibliothèque standard (`os`, `pathlib`, `time`, `random`, `uuid`…), n'appelle ni `open`, ni `print`, ni `input`, et ne lit pas l'horloge (`now`, `today`, `utcnow`) ; démontré par des essais négatifs.
- **Outillage** : Hypothesis 6.170.32 en dépendance de développement (ligne ajoutée à l'ADR 0001), profils Hypothesis `defaut` (200 exemples) et `recette` (2 000) dans `backend/tests/conftest.py`, aides partagées dans `backend/tests/aides/` (`pythonpath` pytest et `mypy_path`), étape CI `coverage report --include='src/cadence/domaine/etats/*' --fail-under=95`.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| 100 % des transitions de la table couvertes par un test nommé | ✅ | `test_transition[...]` × 63 (64 après la passe 2) et `test_toutes_les_transitions_ont_un_cas` (cas = lignes de `TABLE`) |
| Couverture du module `domaine.etats` ≥ 95 % | ✅ | 99 % (seule branche partielle : la sortie du `match` des effets) ; vérifié en CI par `coverage report --fail-under=95` |
| Transition absente → `TransitionInterdite` avec l'état et l'événement | ✅ | `test_verdict_sur_session_planifiee_leve_transition_interdite`, `test_transitions_absentes_levent_une_erreur` |
| RG-01 à RG-12 référencées par au moins un test | ✅ | `grep -o "RG-[0-9]*" backend/tests -r \| sort -u` : RG-01 à RG-12 présentes (tableau ci-dessous) |
| CI verte ; rapport poussé ; aucun secret ni détail sensible | ✅ | CI de la PR #4 ; ce rapport ; aucune valeur de secret, aucun nom d'hôte |

Traçabilité des règles :

| Règle | Tests |
| --- | --- |
| RG-01 | `test_rg01_*` (gardes, ordonnancement), ligne `PLANIFIEE/DependancesEvaluees/*` |
| RG-02 | `test_rg02_*`, ligne `EN_RECETTE/VerdictRendu/invalide-rg02` |
| RG-03 | `test_rg03_*`, ligne `EN_RECETTE/VerdictRendu/invalide-rg03` |
| RG-04 | `test_rg04_*` (dont la propriété `test_rg04_fusion_seulement_depuis_a_fusionner`) |
| RG-05 | `test_rg05_*` (passe 1 : 4e refus → `BLOQUEE` ; passe 2 : 3e refus → `BLOQUEE`, voir ci-dessous ; et la propriété) |
| RG-06 | `test_rg06_*` (délai, changement d'agent au 2e échec, escalade au 3e, propriété) |
| RG-07 | `test_rg07_*` (garde, transition, budget cumulé de l'ordonnancement, propriété) |
| RG-08 | `test_rg08_nombre_de_tests_non_diminue` |
| RG-09 | `test_rg09_*` |
| RG-10 | `test_rg10_non_verifies_listes_dans_la_pr` |
| RG-11 | `test_rg11_decision_consignee_avant_utilisation` |
| RG-12 | `test_rg12_*` (transition, ordonnancement, propriété `test_rg07_rg12_aucun_lancement_interdit`) |

## Écarts par rapport au prompt de session

- L'ordonnancement (livrable 4) est dans `cadence.domaine.ordonnancement`, à côté de `cadence.domaine.etats` (il en réutilise les gardes) : le critère de couverture vise `domaine.etats`, l'ordonnancement est couvert à 100 % de son côté.
- Petits ajouts d'outillage nécessaires aux tests : Hypothesis (ligne ajoutée à l'ADR 0001), `tests/conftest.py`, `tests/aides/`, `pythonpath = ["tests"]` (pytest) et `mypy_path = ["src", "tests"]`, étape de couverture en CI.

## Non vérifié / hypothèses

Versions : Hypothesis 6.170.32 lue sur PyPI le 2026-12-07 (publiée le 2026-12-06) ; l'option `--hypothesis-profile` constatée dans `pytest --help`. Rien d'autre à vérifier à la source.

Choix d'interprétation de la spécification (à confirmer par la recette ou le porteur) :

1. **RG-05** *(remplacé en passe 2, voir « Correction n° 1 »)* : trois refus sont tolérés ; le quatrième refus met la session en `BLOQUEE` avec une escalade « plafond de passes » (lecture cohérente avec l'essai négatif de la recette). Si `recettes_max` est abaissé pendant qu'une session est `A_CORRIGER`, le créneau suivant la bloque. La réponse du porteur à cette escalade remet le compteur de refus à zéro.
2. **RG-06** : une passe que l'Orchestrateur juge non conforme (CI rouge, rapport ou PR absents, RG-08, RG-09, RG-10) compte comme un échec technique, au même titre qu'un plantage ou un délai dépassé. Les relances et le changement d'agent passent par un nouveau créneau (`CreneauLibre`), donc sous RG-07 et RG-12.
3. **Lancement des recettes** : `EN_DEVELOPPEMENT → EN_RECETTE` à la fin de passe conforme ; la recette elle-même est lancée au créneau suivant, pour que **tout** lancement passe par les gardes de budget, d'arrêt et de CI de `main`.
4. **Reprise après blocage** : retour à l'état d'avant blocage (`PLANIFIEE`, `PRETE`, `EN_RECETTE`, `A_CORRIGER`, `A_FUSIONNER` avec revérification), sauf `EN_DEVELOPPEMENT` qui reprend à `PRETE` (la passe interrompue n'existe plus). RG-11 : une réponse non consignée laisse la session `BLOQUEE` et demande `ConsignerDecision`.
5. **Conflit à la fusion** : `A_FUSIONNER → EN_DEVELOPPEMENT` puis passe `MISE_A_JOUR` au créneau suivant ; si elle n'a changé que la résolution du conflit, retour direct à `A_FUSIONNER`, sinon nouvelle recette.
6. **Recette invalidée** (RG-02, RG-03, verdict incohérent) : la session reste `EN_RECETTE` et une nouvelle recette est lancée au créneau suivant ; ces invalidations ne sont pas plafonnées (voir suites).
7. **RG-09** : interdits = `ROADMAP.md`, tout `sessions/`, les rapports des autres sessions et le rapport de recette de la session. Le bloc d'état du `README.md` n'est pas détectable depuis une liste de fichiers (voir suites).
8. **Zones de fichiers** : chevauchement estimé par le préfixe fixe des motifs (avant le premier joker) ; une zone non déclarée ne bloque rien. Le format des zones sera fixé par la session 05.
9. **Changement de spécification** (`BlocageDemande`) : escalade de catégorie « validation du plan ».

## Problèmes rencontrés

- uv 0.11 était installé dans l'environnement alors que le projet exige uv ≥ 0.13.13 : uv 0.13.13 installé par `pip` pour la session.
- Premier jeu de tests par propriétés trop superficiel (les séquences aléatoires n'atteignaient presque jamais la recette) : le générateur tire désormais surtout des événements prévus pour l'état courant, avec des faits biaisés vers le cas nominal (distribution vérifiée : tous les états atteints, plafond RG-05 compris).
- Push du journal sur `main` rejeté une fois (session 02 en parallèle) : `pull --rebase`, conflit résolu en gardant les deux lignes.

## Prochaine étape

Lancer la recette dans une nouvelle session `CLOUD` :

> Récupère la branche de la PR #4 (`git fetch origin && git checkout session/04-machine-etats && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/04-machine-etats.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/04-machine-etats.recette.md`, et fusionne la PR si tu la valides.

Suites proposées (hors périmètre) : plafonner les recettes invalidées successives ; contrôler le bloc d'état du `README.md` dans RG-09 (comparaison de contenu, session 16) ; réévaluer une session `PRETE` dont les dépendances changent après un changement de plan (session 23).

---

## Correction n° 1 — passe 2 (mise à jour et levée des réserves)

| Champ | Valeur |
| --- | --- |
| Type | Correction n° 1 (mise à jour après conflit avec `main`) |
| Date | 2026-12-07 |
| Agent | Claude Code (cloud), même agent que la passe 1, à la demande de la session de pilotage |
| Environnement | `CLOUD` (démon Docker lancé à la main pour les tests d'intégration de S-02) |
| Secrets utilisés | aucun |
| Commit de départ | `5aeb4ba` (tête de la branche après la recette n° 1) ; `main` à `8cad443` |
| Commits | `b5fdac9` (fusion de `main`, S-02), `8e0bbe5` (RG-05 et réserves), `82b1fdd` (rapport), `f2ce6ea` (fusion de `main`, S-03, sans conflit), puis ce complément |
| PR | #4 |

### État à la fin de la passe

Terminé et prêt pour la recette n° 2.

### Ce qui a été fait

- **Fusion de `main`** (S-02 fusionnée entre-temps, merge sans réécriture d'historique). Conflits résolus en gardant les deux sessions :
  - `ci.yml` : le job `pytest` de S-02 tourne sans couverture ; le contrôle `coverage report --include='src/cadence/domaine/etats/*' --fail-under=95` de S-04 est donc placé dans le job `integration`, juste après la suite complète avec couverture ;
  - `pyproject.toml` : dépendances de S-02 (`pytest-asyncio`, `pyyaml`, `types-pyyaml`) et Hypothesis ; `files` de S-02 (avec `migrations`) et `mypy_path = ["src", "tests"]` de S-04 ; ajout de `explicit_package_bases = true`, nécessaire car mypy voyait deux modules `conftest` (`tests/conftest.py` de S-04, `tests/integration/conftest.py` de S-02) ;
  - `uv.lock` : repris de `main` puis regénéré avec uv 0.13.13 (seuls ajouts : `hypothesis`, `sortedcontainers`).
- **RG-05, décision du pilote** (porteur informé) appliquée : la **3e** recette refusée met la session en `BLOQUEE` avec une escalade « plafond de passes » ; il n'y a jamais de 4e recette sans décision humaine. Cette lecture est celle du § 2.6 (« 3 recettes refusées sur une session → `BLOQUÉE` »). Le plafond reste réglable (`recettes_max`). `Session.plafond_recettes_depasse` devient `plafond_recettes_atteint` (`nb_recettes_refusees >= recettes_max`).
- **Réserves de la recette n° 1** :
  1. Nombre de lignes : la table comptait 63 lignes, pas 62 ; corrigé ci-dessus. Elle en compte **64** après cette passe (ligne `reprise-mise-a-jour`).
  2. `BlocageDemande` sur `BLOQUEE` : **interdit par choix, justifié** dans la docstring de `_sorties_communes` et couvert par `test_blocage_d_une_session_deja_bloquee_est_interdit`. La table ne suit qu'une escalade à la fois ; empiler un second motif ferait reprendre la session à la première réponse, l'autre restant ouverte. `TransitionInterdite` devient une escalade technique côté pilotage (§ 3.4), donc le changement de spécification n'est jamais ignoré en silence.
  3. RG-05 : tranché (voir ci-dessus).
  4. Reprise d'un blocage survenu pendant une passe de **mise à jour** : nouvelle ligne `BLOQUEE/ReponseHumaine/reprise-mise-a-jour` → `EN_DEVELOPPEMENT` sans passe, la passe `MISE_A_JOUR` étant relancée au créneau suivant (`test_reprise_d_une_mise_a_jour_relance_une_mise_a_jour`).

### Critères d'acceptation (revérifiés)

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| 100 % des transitions couvertes par un test nommé | ✅ | 64 lignes, 64 `test_transition[...]`, `test_toutes_les_transitions_ont_un_cas` |
| Couverture `domaine.etats` ≥ 95 % | ✅ | 99 % (`coverage report --include=... --fail-under=95`) |
| Transition absente → `TransitionInterdite` (état, événement) | ✅ | tests inchangés, verts |
| RG-01 à RG-12 référencées | ✅ | `grep -rho --include='*.py' "RG-[0-9]*" backend/tests \| sort -u` |
| CI verte, rapport poussé, aucun secret | ✅ | CI de la PR #4 verte (5 jobs) sur `f2ce6ea` ; suite complète rejouée en local avec PostgreSQL et Temporal : 235 tests verts avant S-03, 304 après l'intégration de S-03 ; propriétés au profil `recette` (2 000 exemples) vertes |

### Écarts

Aucun par rapport à la demande de passe 2. S-03 a été fusionnée pendant la passe : `main` a été intégré une seconde fois (sans conflit), pour que la recette n° 2 porte sur une branche à jour. Le contrôle de couverture de `domaine.etats` change de job (de `pytest` à `integration`) du fait de la réorganisation de la CI par S-02.

### Non vérifié / hypothèses

Aucun nouvel élément. Les interprétations 2 à 9 de la passe 1 restent valables ; l'interprétation 1 (RG-05) est remplacée par la décision ci-dessus.

### Prochaine étape

Recette n° 2 dans une nouvelle session `CLOUD` (avec Docker pour le job `integration`) :

> Récupère la branche de la PR #4 (`git fetch origin && git checkout session/04-machine-etats && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/04-machine-etats.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/04-machine-etats.recette.md`, et fusionne la PR si tu la valides.

Note pour la recette : l'essai négatif « Quatrième recette refusée → `BLOQUEE` » de `sessions/04-machine-etats.recette.md` se lit désormais « troisième recette refusée → `BLOQUEE` » (décision RG-05 ci-dessus) ; le fichier de recette, qui relève du plan, n'est pas modifié par cette PR (RG-09).

