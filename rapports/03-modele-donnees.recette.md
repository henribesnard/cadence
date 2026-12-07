# Rapport de fin de session — [S-03] Modèle de données et journal des événements (recette)

| Champ | Valeur |
| --- | --- |
| Session | `sessions/03-modele-donnees.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-07 |
| Agent | Claude Code (session distincte de celle du développement) |
| Environnement | `CLOUD` (démon Docker lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/03-modele-donnees` |
| Commit de départ | `1584f87` (main après ouverture de la passe de recette) |
| Dernier commit | commit du présent rapport ; commit recetté `fa22c0b` (dernier commit de code `a021273`) |
| PR | #6 |
| Durée approximative | 30 min |

## État à la fin de la session

Recette **VALIDÉE** : tous les critères bloquants passent, aucun défaut constaté dans la PR. Une suite proposée (durcissement du journal face à un superutilisateur), hors critères.

## Ce qui a été fait

- Clone propre de la branche dans un répertoire temporaire, uv 0.13.13 en venv temporaire, `dockerd` lancé à la main.
- Commandes de la PR rejouées depuis zéro, checklist commune et checklist spécifique déroulées, essais négatifs faits à la main en SQL brut.

## Critères d'acceptation

Voir « Checklist spécifique » ci-dessous.

## Écarts par rapport au prompt de session

Aucun.

## Non vérifié / hypothèses

- Aucun.

## Problèmes rencontrés

- Démon Docker absent au démarrage : lancé à la main.
- uv 0.11.32 fourni par l'environnement, refusé par `required-version` : uv 0.13.13 installé depuis PyPI dans un venv temporaire.
- Avertissement de uv sur la variable d'environnement `UV_NATIVE_TLS` dépréciée (propre à l'environnement cloud, sans effet).

## Prochaine étape

Fusion de la PR #6 par l'agent de recette ; sessions 05 et 06 restent en attente de la session 04.

# Recette n° 1

| Champ | Valeur |
| --- | --- |
| PR | #6 |
| Commit recetté | `fa22c0b` |
| Date | 2026-12-07 |
| Environnement | `CLOUD` |
| Agent de recette | Session distincte de celle du développement : oui |
| **Verdict** | `VALIDÉE` |

## Commandes rejouées

```bash
git clone --branch session/03-modele-donnees https://github.com/henribesnard/cadence.git  # tête fa22c0b
cd backend
uv sync --frozen                                   # OK
make infra-up                                      # postgres, temporal, mailpit : Healthy
make migrer                                        # OK
uv run ruff check && uv run ruff format --check    # All checks passed ; 40 files already formatted
uv run mypy                                        # no issues found in 39 source files
uv run lint-imports --no-cache                     # 1 kept, 0 broken
uv run pytest                                      # 132 passed, couverture 99,32 % (seuil 90 %)
uv run alembic check                               # No new upgrade operations detected.
make demo && make demo                             # « chargé », puis « déjà présent … rien n'a été écrit »
```

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | S-02 `✅ Fusionnée` (#3) avant le début du développement |
| Périmètre respecté | ✅ | 22 fichiers sous `backend/`, `docs/DEVELOPPEMENT.md`, `docs/adr/0004`, `rapports/03-modele-donnees.md` ; ni `ROADMAP.md` ni `README.md` |
| CI verte, tests rejoués | ✅ | 5 jobs verts sur `fa22c0b` ; suite complète rejouée sur clone propre (132 tests) |
| Aucun test désactivé | ✅ | Aucun `skip`, `xfail` ni test supprimé dans le diff |
| Aucun secret | ✅ | Job gitleaks vert ; recherche manuelle `KEY`/`SECRET`/`TOKEN`/`PASSWORD`/`BEGIN PRIVATE` : seulement `PrimaryKey`/`ForeignKey`, `secret_ref`, `cle_api_ref`, `SECRET_OU_ACCES` |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Démo fictive : dépôt `exemple/carnet-de-recettes`, courriel `porteur@exemple.invalid` |
| Éléments « non vérifié » listés | ✅ | Aucune nouvelle dépendance ; hypothèses de modélisation listées dans la PR et l'ADR 0004 |
| Journal de `ROADMAP.md` sur `main` complet pour la session ; la PR ne modifie pas `ROADMAP.md` (§5) | ✅ | Passe 1 Développement présente et fidèle au rapport |
| Aucun détail sensible d'infrastructure dans le dépôt | ✅ | Seulement `127.0.0.1` et identifiants de dev documentés |
| `organisation_id` sur toute nouvelle table (à partir de 03) | ✅ | 16 tables sur 16 ; test automatique `test_schema.py` |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Migrations montante, descendante, montante sur base vide | oui | ✅ | Base neuve `recette_vide` : `upgrade head` → 17 tables (16 + `alembic_version`) ; `downgrade base` → seule `alembic_version`, 0 fonction dans `public` ; `upgrade head` → 17 tables, `alembic check` sans écart |
| 2 | UPDATE/DELETE sur `evenement` en SQL brut : refusé | oui | ✅ | `UPDATE evenement SET type = type` → `evenement est en ajout seul : UPDATE refusé` ; `DELETE FROM evenement` → `DELETE refusé` ; `TRUNCATE evenement` → `TRUNCATE refusé` ; 9 événements intacts |
| 3 | Table de test sans `organisation_id` : le test échoue | oui | ✅ | `CREATE TABLE table_recette_sans_org (id uuid primary key)` puis `pytest tests/integration/test_schema.py` → `AssertionError: assert ['table_recette_sans_org'] == []` ; après `DROP TABLE` : 7 passed |
| 4 | Tables et colonnes comparées au § 3.3 ; écarts justifiés | oui | ✅ | Lecture de `information_schema.columns` : toutes les colonnes du § 3.3 présentes pour les 16 tables, plus `organisation_id`, `cree_le`, `maj_le` ; valeurs `CHECK` conformes (états de `projet`, types de `passe`, états d'`escalade`, verdicts, source de `cout`). Ajouts (`id` sur les tables d'association, `agent.type_acces`/`quota_restant`, états de plan/jalon/passe, catégorie `TECHNIQUE`, canaux) justifiés dans l'ADR 0004 et la PR |
| 5 | Critères d'acceptation de `sessions/03-modele-donnees.md` vérifiés | oui | ✅ | Migrations (#1) ; journal (#2) ; test `organisation_id` (#3) ; `uq_session_projet_id_numero` et FK en RESTRICT (essais négatifs) ; `secret_ref` = `id, organisation_id, projet_id, nom, domaine, en_tete, coffre_chemin, cree_le, maj_le`, aucune colonne de valeur ; CI verte, rapport poussé, aucun secret |

### Essais négatifs

| Essai | Résultat |
| --- | --- |
| Session en double (même projet, même numéro) | ✅ Refusée : `duplicate key value violates unique constraint "uq_session_projet_id_numero"` |
| Supprimer un projet ayant des sessions (projet créé avec une seule session, transaction annulée) | ✅ Refus explicite : `violates foreign key constraint "fk_session_projet_id_projet"` ; comportement documenté dans l'ADR 0004 (RESTRICT, un projet se clôt par son état) |

## Défauts

Aucun.

## Réserves et suites proposées

- **Durcissement du journal (suite proposée, hors critères)** : un rôle superutilisateur peut contourner les déclencheurs (`SET session_replication_role = replica` puis `DELETE FROM evenement` réussit ; essai fait dans une transaction annulée). C'est une limite connue de PostgreSQL, pas un défaut de la session. Pour la production : faire tourner l'application avec un rôle non superutilisateur, non propriétaire des tables, et lui retirer `UPDATE`, `DELETE` et `TRUNCATE` sur `evenement` en plus des déclencheurs.
- Suites déjà proposées par la PR, reprises : clés étrangères composites `(x_id, organisation_id)` ; alignement des valeurs énumérées avec le domaine de la session 04.

## Conclusion

Fusionnable : tous les critères bloquants passent sur un clone propre, CI verte, aucun conflit avec `main`.
