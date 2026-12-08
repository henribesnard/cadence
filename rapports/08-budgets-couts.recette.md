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
