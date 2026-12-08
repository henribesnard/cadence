# Rapport de recette — [S-08] Budgets, coûts et seuils d'alerte

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/08-budgets-couts.recette.md` |
| Type | Recette n° 1 (de la passe 2, mise à jour après la fusion de S-18) |
| PR | #13 |
| Commit recetté | `1a8817c` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-08 |
| Agent | Claude Code, session distincte de celles du développement et de la mise à jour : oui |
| Environnement | `CLOUD` (Docker lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/08-budgets-couts` |
| Durée approximative | 1 h |
| **Verdict** | **`REFUSÉE`** |

### État à la fin de la recette

`REFUSÉE` : un défaut bloquant (B1) contourne la garde RG-07. Tout le reste est conforme : les quatre critères d'acceptation sont atteints, la chaîne Alembic n'a qu'une tête, les montants sont des `Decimal`, chaque seuil n'est escaladé qu'une fois, même au rejeu et au redémarrage.

### Commandes rejouées

```bash
git fetch origin && git checkout session/08-budgets-couts      # 1a8817c
cd backend
uv sync --frozen                    # uv 0.13.13 (version exigée par pyproject)
make infra-up                       # PostgreSQL, Temporal, Mailpit : sains
make migrer                         # base neuve → 0005
uv run alembic heads                # 0005 (head) : une seule tête
uv run alembic history              # 0001 → 0002 → 0003 → 0004 → 0005
uv run alembic downgrade 0004 && uv run alembic upgrade head && uv run alembic check
                                    # descente et remontée propres ; « No new upgrade operations detected »
uv run pytest --deselect tests/integration/bac_a_sable
                                    # 827 passed, 19 deselected ; couverture totale 95,59 %
                                    # (activites_budget 100 %)
```

Les 19 tests du bac à sable (S-15) sont écartés en local : leurs images ne se construisent pas dans ce conteneur (défaut connu, sans lien avec la PR ; ils passent en CI). CI de la PR sur `1a8817c` : 6/6 jobs verts (`ruff`, `mypy`, `pytest`, `integration`, `web`, `gitleaks`). Aucun conflit avec `main` (`git merge-tree`).

Scénarios propres à la recette : un fichier de tests temporaire dans `tests/integration/pilotage/`, sur le même banc Temporal à temps simulé que la PR, puis supprimé (non commité). Une sonde du domaine pur (`cadence.domaine.budgets`) en script, hors du dépôt.

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 07 fusionnée (#12). La chaîne de migrations dépend aussi de S-18 (#9), fusionnée. |
| Périmètre respecté | ✅ | Budgets, coûts, seuils, grille tarifaire. Pas d'écran (13) ni de mesure réelle (17). |
| CI verte, tests rejoués | ✅ | CI 6/6 sur `1a8817c` ; 827 tests rejoués en local. |
| Aucun test désactivé | ✅ | Deux tests existants adaptés à la nouvelle révision 0005 (`test_migrations`, `test_base_de_donnees`) et à la nouvelle table (`test_modeles`) ; aucun `skip` ni suppression. |
| Aucun secret | ✅ | `gitleaks` vert ; recherche manuelle (`KEY`, `SECRET`, `TOKEN`, `PASSWORD`, `BEGIN PRIVATE`) : uniquement des noms (`ForeignKeyConstraint`, `key=`, commentaires). |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Grille tarifaire sans tarif de fournisseur, seulement les agents simulés. |
| Éléments « non vérifié » listés | ✅ | Dans la PR et l'ADR 0011 (unités des quotas, tarifs réels, montée en charge). |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie pas `ROADMAP.md` ni le bloc d'état du `README.md` | ✅ | Passes 1 et 2 présentes et fidèles au rapport de développement. |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` sur toute nouvelle table ; `evenement` en ajout seul | ✅ | Table `acces` : `organisation_id`, index, déclencheur `maj_le`. Le journal des seuils n'utilise que des insertions. |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Budget mensuel atteint en cours de projet : blocage et escalade | oui | ✅ | Scénario R1 : plafond mensuel 0,20 €, 2 passes à 0,10 €. Plus aucune passe pendant 3 h de boucles simulées. Escalades « 80 % » puis « 100 % du plafond mensuel du projet (2026-12) », une seule chacune. **Deux courriels envoyés tout de suite**, sans attendre le récapitulatif. Options à 100 % : « Relever la limite (0.20 € aujourd'hui) », « Attendre la période suivante (le 01/01/2027) » (recommandée), « Ne rien changer ». **Rejeu** de l'historique du `ProjetWorkflow` par `temporalio.worker.Replayer` : déterministe. **Redémarrage** (workflow terminé puis relancé sur le même projet) : toujours 2 escalades, pas de doublon. |
| 2 | Changer le seuil d'alerte et vérifier la nouvelle escalade | oui | ✅ | Scénario R2 : plafond total 0,20 € avec le seul seuil `{100}`, puis une seule escalade « 100 % ». Seuils passés à `{50,100}` → une seule nouvelle escalade « 50 % », rien de plus après 2 h de boucles. Seuils `{62.5,100}` → une seule escalade « 62.5 % ». Pas de nouvelle passe. |
| 3 | Chaque critère d'acceptation vérifié par la recette | oui | ✅ (voir B1) | Tableau ci-dessous. |

| Critère d'acceptation | Résultat | Preuve |
| --- | --- | --- |
| À 100 % d'un plafond, aucune nouvelle passe ne démarre sur le périmètre concerné | ✅ | Test de la PR `test_plafond_total_atteint_…` ; R1 (mensuel) ; R3 (plafond total à 0 : aucune passe, sessions `PRETE`) ; R4 (accès `cle_api` « openrouter » à 0 € pour les modèles de recette : les 2 développements passent, les 2 recettes restent en attente, seul l'accès est bloqué). |
| Une passe qui dépasse son plafond est arrêtée et comptée en échec | ✅ | Test de la PR `test_passe_au_dela_de_son_plafond_…` rejoué : arrêt net en cours (agent annulé) et contrôle à la fin, passe `ECHEC` avec son coût, relance RG-06. Sonde : à 0,50 € tout juste, pas de dépassement ; à 0,500001 €, dépassement. |
| Chaque seuil franchi crée une seule escalade | ✅ | R1, R2, rejeu et redémarrage ci-dessus ; clé de seuil stable (`80` = `80.00`). |
| Quotas d'abonnement et budgets en euros coexistent dans le même projet | ✅ | Test de la PR `test_quota_d_abonnement_…` rejoué. Domaine : un abonnement avec un plafond en euros, ou une clé d'API avec un quota, est refusé avec un message clair, et la base a les mêmes contraintes. |
| CI verte ; rapport poussé ; aucun secret | ✅ | Voir la checklist commune. |

#### Points demandés par le pilote

| Point | Résultat | Constat |
| --- | --- | --- |
| Montants en `Decimal`, arrondis, devises | ✅ (réserve R1) | Aucun `float` dans le code livré. La grille YAML refuse un montant écrit en flottant. Sondes : 3 × 0,1 = 0,30 exactement (100 %, atteint) ; 79,99 % ne franchit pas 80 %, 80,00 % le franchit ; médiane paire `Decimal('0.175')` ; RG-07 avec 0,25 + 0,05 ≤ 0,30 accepté, + 0,06 refusé ; dépense du 30/11 à 23 h 30 UTC comptée en décembre (fuseau du porteur) ; `cout_jetons` en `Decimal`, `None` sans tarif. Colonnes `NUMERIC(12,2)` (plafonds) et `NUMERIC(12,6)` (coûts). |
| Seuils franchis une seule fois, y compris au rejeu | ✅ | Seuils déjà signalés relus dans le journal `evenement` ; rejeu Temporal déterministe ; redémarrage sans doublon (R1). |
| Arrêt à 100 % effectif | ✅ | R1, R3, R4. |
| Clé d'API (euros) et abonnement (quota) distincts | ✅ | Domaine, contraintes SQL, R4 et le test de coexistence. |
| Escalade Budget immédiate | ✅ | Catégorie `BUDGET` en `ModeEnvoi.IMMEDIAT` ; 2 courriels envoyés tout de suite dans R1. Escalades non suspensives : le blocage vient des plafonds, comme dans la spécification (§ 4.4, « sur le périmètre concerné »). |
| Masquage des secrets dans les alertes | ✅ (réserve R3) | R7 : une valeur de secret factice placée dans le nom d'un accès est masquée dans l'escalade en base, son sujet et son corps de courriel. Elle reste en clair dans les données de l'événement `budget.seuil_franchi`. |
| Chaîne Alembic : une seule tête 0005 après 0004 | ✅ | `alembic heads` → `0005 (head)` ; `down_revision = "0004"` ; descente et remontée, `alembic check` propre. |
| Rien de générique écrit à la main | ✅ | Boucle, minuteries, reprises et rejeu par Temporal ; lecture de la grille par `yaml.safe_load` et Pydantic ; médiane par `statistics`. Le dédoublonnage relit le journal existant, sans nouvelle table d'état (ADR 0011 § 4). |

#### Essais négatifs

| Essai | Résultat | Constat |
| --- | --- | --- |
| Plafond à 0 : aucune passe ne démarre, message clair | ✅ | R3 : 0 passe ; `budget.lancements_refuses` au journal ; escalades « 80 % » et « 100 % du plafond total du projet atteint : que faire ? », avec le contexte « Consommé : 0.00 € sur 0.00 € (100.0 %) » et « Aucune nouvelle passe ne démarre sur le projet ; les passes en cours se terminent. » |
| Grille tarifaire absente pour un modèle : estimation par défaut signalée, pas de plantage | ❌ partiel | Pas de plantage, et la valeur par défaut est bien choisie (`estimer_cout` → défaut de la grille). En revanche, **elle n'est pas toujours appliquée (B1)** et elle n'est signalée nulle part (R2). Une grille absente ou invalide arrête le worker avec un message clair (code 2, `GrilleInvalide`). |

### Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| B1 | **bloquant** | **La garde RG-07 est contournée par une estimation à 0 €.** Dans `ProjetWorkflow._tour`, les prévisions sont envoyées à `etat_budget` *avant* les attentes du tour. Une session dont la vue change pendant ces attentes (signal `session_changee` : `PLANIFIEE → PRETE`, fin de passe…) n'a donc pas d'estimation. `_estimation()` (`backend/src/cadence/pilotage/projet.py:280`) prend alors `SessionPlanifiee.cout_estime_passe_eur`, qui vaut toujours `Decimal(0)` (`charger_plan` ne le renseigne pas). La passe part avec un coût estimé de 0 € : ni `enveloppe_bloquante`, ni `budget_suffisant` dans `CreneauLibre`, ni l'engagement ne voient son coût. Le cas est courant : il suffit d'un signal pendant un tour, ce qui arrive au démarrage et à chaque fin de passe. | Projet de 2 sessions indépendantes, `budget_total_eur = 1`, grille `GrilleTarifaire(date(2026,12,7), Decimal(2))` (aucun modèle, défaut 2 €), banc `Banc` de la PR, `parallelisme_max` par défaut, 1 h simulée. | Aucune passe ne démarre : 0 + 2 € > 1 € (RG-07). Le journal le dit (`budget.lancements_refuses` pour 01 **et** 02). | **2 passes lancées.** 01 est bien refusée au premier tour, mais 02 part dans le même tour. Historique Temporal : `etat_budget` reçoit `previsions=[01]` seulement, puis `creneau_libre` part vers 02 avec `"budget_eur":"1.00","cout_engage_eur":"0","cout_estime_passe_eur":"0"`. 01 part ensuite sur la médiane légitime (0,10 €) de la passe de 02. |

Piste de correction, à l'appréciation de l'agent de correction : ne jamais estimer à 0 € par défaut. Par exemple, ne lancer au tour courant qu'une session présente dans `budget.estimations` (les autres attendent le tour suivant, déjà provoqué par `_change`), ou bien relire les prévisions après les attentes. Ajouter un test qui reproduit ce scénario (estimation par défaut supérieure à la marge, sessions qui deviennent `PRETE` pendant le tour).

### Réserves et suites proposées

Défauts mineurs, à traiter de préférence dans la correction :

- **R1. Format des montants affichés au porteur.** Les escalades et les courriels écrivent « 0.20 € » et « 62.5 % », alors qu'en français on écrit « 0,20 € » et « 62,5 % » (`docs/DESIGN.md` principe 8). `quantize` arrondit au pair : 0,025 € s'affiche « 0.02 € ». Cela ne touche que l'affichage : les calculs restent exacts.
- **R2. L'estimation par défaut n'est pas signalée.** Rien n'indique, ni au journal ni dans `EtatBudget`, qu'une passe a été estimée par la valeur par défaut de la grille plutôt que par une médiane ou par la valeur du modèle. L'essai négatif de la recette le demande.
- **R3. Masquage du journal des seuils.** Les données de `budget.seuil_franchi` (clé, nom de l'accès) ne passent pas par `masquer`. Seuls des libellés de configuration y figurent, mais un nom d'accès qui contiendrait une valeur de secret resterait en clair dans le journal (scénario R7). L'escalade et le courriel, eux, sont bien masqués.
- **R4. Documentation.** La docstring du modèle `Acces` (`persistance/modeles.py`) cite une colonne `secret_ref` qui n'existe pas.

Suites hors périmètre (déjà listées dans la PR) : estimer la consommation des quotas avant le lancement ; appliquer « basculer sur un autre accès » (21) ; agréger les dépenses en SQL ; `continue_as_new` du `ProjetWorkflow`, dont l'historique grandit d'un `etat_budget` par tour.

### Conclusion

La PR n'est pas fusionnable en l'état : RG-07, un livrable de la session, est contourné dès qu'une session change d'état pendant un tour d'ordonnancement, et une passe peut alors partir alors que son coût estimé dépasse la marge. Une correction ciblée (B1, avec son test), puis une nouvelle recette, suffiront. Le reste est solide.

### Prochaine étape

Session de correction (`docs/PROCESSUS.md` §6) :

> Récupère la branche de la PR #13 (`git fetch origin && git checkout session/08-budgets-couts && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après le rapport de recette `rapports/08-budgets-couts.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

## Recette n° 2

| Champ | Valeur |
| --- | --- |
| Session | `sessions/08-budgets-couts.recette.md` |
| Type | Recette n° 2 (de la passe 3, correction n° 1) |
| PR | #13 |
| Commit recetté | `377a143` (dernier commit de code de la PR) |
| Date | 2026-12-08 |
| Agent | Claude Code. Même agent que la recette n° 1 ; distinct du développement et de la correction : oui |
| Environnement | `CLOUD` (Docker lancé à la main) |
| Secrets utilisés | aucun |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

### État à la fin de la recette

`VALIDÉE AVEC RÉSERVES` :

- B1 est corrigé, et la contre-épreuve le prouve.
- R1 à R4 sont levés.
- Aucune régression.
- Il reste deux réserves de confort sur l'escalade « marge insuffisante », ajoutée par la correction.

### Commandes rejouées

```bash
git checkout session/08-budgets-couts                          # 377a143
cd backend && uv sync --frozen
docker compose -f ../infra/docker-compose.dev.yml down -v && make infra-up && make migrer   # base neuve
uv run alembic heads                                           # 0005 (head) : une seule tête
uv run alembic downgrade 0004 && uv run alembic upgrade head && uv run alembic check
                                                               # 0004 → 0005, « No new upgrade operations detected »
uv run pytest --deselect tests/integration/bac_a_sable         # 838 passed, 19 deselected
uv run ruff check . && uv run ruff format --check . && uv run mypy   # propres (122 fichiers)
```

Les 19 tests du bac à sable (S-15) ne sont toujours pas jouables dans ce conteneur ; ils passent en CI. CI sur `377a143` : 6/6 verte. Pas de conflit avec `main` (`git merge-tree`). Les scénarios de la recette ont été joués dans un fichier de tests temporaire, sur le banc Temporal à temps simulé de la PR, puis supprimé (non commité).

### Défaut bloquant de la recette n° 1

| # | Résultat | Preuve |
| --- | --- | --- |
| B1 | ✅ corrigé | **Scénario exact** (2 sessions, plafond total 1 €, rien de consommé, grille sans modèle avec un défaut de 2 €, 1 h simulée) : 0 passe, **0 signal `creneau_libre`** dans l'historique du `ProjetWorkflow`, adaptateur jamais appelé. 13 refus journalisés pour 01 et 02, chacun avec `{"montant_eur": "2", "source": "DEFAUT_GRILLE", "type_passe": "DEVELOPPEMENT", "agent": "simule-dev-a"}`. Une seule escalade Budget. **Contre-épreuve** : la recette a remis un repli à 0 € dans `_estimation`. `test_rg07_estimation_par_defaut_…` échoue alors (`assert liste == []`, la passe de 01 est partie). Avec le code d'origine restauré, les 6 tests de `test_budgets.py` passent. **En cours de projet** : 3 sessions, plafond 0,35 €, défaut 0,10 €, passes à 0,10 €, 3 h. Chaque créneau porte une estimation de 0,10 €, jamais 0, et respecte `engagé + estimé ≤ budget`. Au total, 3 passes, 0,30 €. Le **rejeu** de l'historique par `Replayer` est déterministe. |

Le nouveau tour immédiat (`Decision.a_estimer`, puis `_change = True`) ne peut pas boucler sans fin. Une session n'est « à estimer » que si sa vue a changé pendant le tour, sous l'effet d'un signal, donc un nombre fini de fois. Les candidates de l'ordonnancement suivent la même règle que `besoin_de_passe`, qui fixe les prévisions.

### Réserves de la recette n° 1

| # | Résultat | Preuve |
| --- | --- | --- |
| R1 Format français | ✅ | Les escalades et les courriels affichent « 0,20 € », « 62,5 % », « Il reste 1,00 € sur 1,00 € (consommé : 0 %) », avec des espaces insécables. L'arrondi se fait au plus proche (0,025 → 0,03), tests paramétrés à l'appui. Le motif d'arrêt d'une passe est en français. |
| R2 Source de l'estimation | ✅ | `budget.lancements_refuses` donne l'estimation et la source de chaque session (voir B1). `budget.estimation_par_defaut` est journalisé à chaque lancement sur une valeur par défaut : 4 dans le scénario de relèvement, 2 dans le test de la PR. |
| R3 Masquage | ✅ | Une valeur de secret factice est placée dans le nom d'un accès `cle_api`. Elle est absente des escalades (« cle [valeur masquée] »), des courriels et de **toutes** les données du journal. Le dédoublonnage tient : 1 escalade « 100 % » pendant 2 h, puis 1 seule « 62,5 % » quand le seuil passe à `{62.5, 100}`. Le masquage a lieu avant le calcul des clés : la clé reste stable d'un tour à l'autre. |
| R4 Docstring `Acces` | ✅ | Elle cite `agent.cle_api_ref`, qui existe (clé étrangère vers `secret_ref`, migration 0002). |

### Non-régression

- La checklist spécifique de la recette n° 1 a été rejouée :
  - budget atteint : blocage, puis escalades 80 % et 100 % envoyées tout de suite, une seule par seuil ;
  - changement de seuil : une seule nouvelle escalade ;
  - plafond à 0 et accès `cle_api` épuisé : seul le périmètre concerné est bloqué ;
  - quotas et euros dans le même projet ;
  - plafond de passe dépassé : passe arrêtée net.
- Tests de la PR et scénarios de la recette : tous verts.
- Montants : toujours en `Decimal`.
- Alembic : une seule tête `0005` sur `0004`. L'ADR 0011 décrit la correction (§ 9).

### Escalade « marge insuffisante » (ADR 0011 § 9, ajout non demandé)

| Point | Résultat | Constat |
| --- | --- | --- |
| Documentée | ✅ | ADR 0011 § 9 ; écart signalé dans le rapport de correction. |
| Dédoublonnée | ✅ | Une clé par plafond (`<enveloppe>@marge`), dans le même journal que les seuils. 1 seule escalade après 3 h. Le **redémarrage** du `ProjetWorkflow` (terminé puis relancé) ne la réémet pas. Un relèvement encore insuffisant (1 € → 1,50 €) n'en crée pas d'autre. Après un relèvement suffisant (10 €), elle est journalisée `budget.seuil_retabli` et le projet aboutit (01 et 02 `FUSIONNEE`). |
| Testée | ✅ | Test de la PR (scénario exact, une seule escalade) et domaine `marges_insuffisantes`. |
| Conforme à la spécification § 4.4 | ✅ | « Toute limite atteinte lui est remontée par une escalade ». Sans elle, des sessions attendraient en silence avec un plafond non atteint (RG-07). Catégorie Budget, envoi immédiat. Options de § 4.4 : relever la limite, attendre la période suivante si le plafond est mensuel, basculer sur un autre accès s'il y en a un, ne rien changer. |

Elle est acceptable, avec les réserves R5 et R6 ci-dessous.

### Réserves (mineures, deviennent des suites)

- **R5. Sessions citées dans l'escalade « marge insuffisante ».** Elle ne cite que les sessions bloquées au moment où elle est émise. Dans le scénario exact, elle dit « session(s) 01 » et « Les sessions 01 attendent », alors que 02, estimée au tour suivant, attend aussi. Elle n'est pas mise à jour ensuite.
- **R6. Relèvement encore insuffisant.** Quand le porteur relève un plafond sans que la marge suffise (1 € → 1,50 € pour une passe estimée à 2 €), il ne reçoit aucune nouvelle escalade. La première reste ouverte, mais avec un contexte périmé (« Il reste 1,00 € sur 1,00 € »). La vue Réglages (13) pourra montrer la marge réelle.

Observation hors périmètre : après `terminate` du `ProjetWorkflow` et redémarrage d'un nouveau sur le même projet, aucune passe ne repart, même avec le plafond relevé. La recette n'a utilisé ce redémarrage que pour vérifier le dédoublonnage. Ce comportement relève du pilotage (S-06) et n'a pas été investigué.

### Conclusion

La PR est fusionnable : B1 est corrigé et prouvé par une contre-épreuve, R1 à R4 sont levés, il n'y a pas de régression, la CI est verte et il n'y a pas de conflit. R5 et R6 deviennent des suites.

### Fusion différée

Juste avant la fusion, GitHub signale la PR en conflit (`mergeable: false`, `dirty`). S-14 (#14, `7ef2e90`) a été fusionnée sur `main` pendant la recette. `git merge-tree origin/main 398a29e` trouve des conflits dans `backend/src/cadence/config.py`, `pilotage/activites.py`, `pilotage/passe.py`, `pilotage/session.py`, `pilotage/types.py`, `pilotage/worker.py` et `tests/aides/pilotage.py`.

La condition « aucun conflit avec `main` » (`docs/PROCESSUS.md` §7) n'est pas remplie : **la PR n'est pas fusionnée**. Il faut une passe de mise à jour : intégrer `main`, garder les deux côtés, vérifier que la CI est verte et qu'Alembic n'a qu'une tête. Une recette d'intégration courte suivra : non-régression de S-08 et de S-14, puis fusion. Le verdict ci-dessus vaut pour le code de S-08 au commit `377a143`.

## Recette n° 3 (intégration)

| Champ | Valeur |
| --- | --- |
| Type | Recette d'intégration de la passe 4 (mise à jour, correction n° 2) |
| PR | #13 |
| Commit recetté | `f71b057` (merge d'intégration `1ccd8e5`) |
| Date | 2026-12-08 |
| Agent | Claude Code, distinct du développement et des corrections : oui |
| Environnement | `CLOUD` (Docker lancé à la main) |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** (réserves R5 et R6 de la recette n° 2, en suites) |

### Vérifications

| Point | Résultat | Preuve |
| --- | --- | --- |
| Résolution des 7 conflits sans perte | ✅ | Le diff combiné (`git show --cc 1ccd8e5`) ne contient que des juxtapositions. `config.py` : grille tarifaire et App GitHub. `activites_du_pilotage` : `ActivitesBudget(fabrique, grille, secrets)` et `ActivitesDepot(depots, verrou)`, `ActivitesEscalade(…, verrou)`, `github` facultatif. `ci_main_verte` reçoit le dépôt (S-14) et le tour garde la lecture du budget (S-08). Imports `github.faits` (S-14) avec `domaine.budgets` (S-08). `__all__` : `Prevision` et `RefBranche`. Banc d'essai : `grille` et `depots`. |
| Code de S-08 intact | ✅ | `git diff 377a143 f71b057` est vide pour `domaine/budgets.py`, `pilotage/activites_budget.py` et les tests de budgets. Le code recetté en n° 2 est donc inchangé. |
| Code de S-14 intact | ✅ | Les tests GitHub (webhooks, configuration, journal, dépôt) et les tests d'intégration passent sur la tête de la PR. |
| Alembic | ✅ | Base neuve, `alembic heads` → `0005 (head)` seule. Descente vers `0004`, remontée et `alembic check` propres. S-14 n'ajoute pas de migration. |
| ADR distincts | ✅ | `0011-budgets-et-couts.md` (S-08) et `0012-integration-github.md` (S-14), sans doublon de numéro. |
| Suite complète | ✅ | `pytest` : 919 passed, 19 deselected (bac à sable S-15, non jouable dans ce conteneur, vert en CI). `ruff check` et `ruff format --check` propres, `mypy` propre (135 fichiers), `lint-imports` : 1 contrat respecté, 0 rompu. Ciblé budgets et GitHub : 141 passed. |
| CI et fusionnabilité | ✅ | CI 6/6 verte sur `f71b057`. GitHub : `mergeable: true`, `mergeable_state: clean`. |
| Périmètre | ✅ | La PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`. |

### Conclusion

La PR est fusionnable. L'intégration de S-14 ne perd rien, ni du budget ni de GitHub. Les réserves R5 et R6 deviennent des suites.
