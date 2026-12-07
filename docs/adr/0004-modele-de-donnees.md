# ADR 0004 — Modèle de données : identifiants, contraintes et journal en ajout seul

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 03, en attente de recette) |
| Date | 2026-12-07 |
| Contexte | `spec/SPECIFICATION.md` § 3.3, 2.2, 2.6, 3.5 ; `docs/ARCHITECTURE.md` (Règles transverses) |

## Contexte

La spécification fixe seize tables, des colonnes communes (`organisation_id`, `cree_le`, `maj_le`), des identifiants UUID v7 et un journal `evenement` en ajout seul « par règle SQL ». Elle laisse ouverts la génération des UUID v7, la représentation des valeurs énumérées, le comportement à la suppression et la tenue de `maj_le`.

## Décision

- **UUID v7 générés par l'application** (`cadence.persistance.identifiants.uuid7`), écrits d'après la RFC 9562 (§ 5.7 pour la disposition des bits, § 6.2 méthode 1 pour le compteur dans la milliseconde). Ni Python 3.12 (`uuid.uuid7` arrive en 3.14) ni PostgreSQL 16 (`uuidv7()` arrive en 18) n'en fournissent ; une bibliothèque tierce pour vingt lignes n'apporte rien. Les identifiants d'un processus sont strictement croissants : le journal se lit dans l'ordre des `id`.
- **Valeurs énumérées** : colonnes `VARCHAR` contrôlées par des contraintes `CHECK` nommées (`ck_<table>_<colonne>`), en majuscules et sans accent (`docs/ARCHITECTURE.md`, vocabulaire). Pas de type `ENUM` PostgreSQL, dont l'évolution (ajout ou retrait d'une valeur) est plus lourde à migrer. Seule exception : `agent.type_acces` vaut `cle_api` ou `abonnement`, en minuscules comme dans la spécification (§ 3.5).
- **Suppression** : toutes les clés étrangères sont en `ON DELETE RESTRICT`. Supprimer un projet qui a des sessions, des événements, des coûts… est refusé par la base. Un projet se clôt par son état (`CLOTURE`), il ne s'efface pas : c'est cohérent avec le journal en ajout seul et l'exigence de traçabilité (§ 2.10).
- **Journal en ajout seul** : la fonction `cadence_evenement_ajout_seul()` lève une erreur (`restrict_violation`) depuis deux déclencheurs sur `evenement` : `BEFORE UPDATE OR DELETE … FOR EACH ROW` et `BEFORE TRUNCATE … FOR EACH STATEMENT`. Un déclencheur s'applique aussi au propriétaire des tables, contrairement à un simple retrait de droits ; une `RULE … DO INSTEAD NOTHING` ferait échouer les mises à jour en silence, ce qu'on refuse.
- **`maj_le`** : tenu par la base, déclencheur `BEFORE UPDATE` (`cadence_maj_le()`) sur toutes les tables sauf `evenement`, pour qu'une mise à jour en SQL brut le mette à jour aussi.
- **`organisation_id`** : `UUID NOT NULL` indexé sur toutes les tables, sans table `organisation` ni clé étrangère (la spécification n'en définit pas ; mode multi-organisation hors plan). Les dépôts filtrent toute lecture par organisation et posent la colonne à l'écriture. Un test lit le catalogue de PostgreSQL et échoue si une table (hors `alembic_version`) n'a pas la colonne.
- **Migrations** : la révision `0002` est générée par `alembic revision --autogenerate` puis relue et complétée des déclencheurs ; `alembic check` (test d'intégration) vérifie que le schéma migré correspond exactement aux modèles.

## Écarts et compléments par rapport au § 3.3

| Table | Écart | Raison |
| --- | --- | --- |
| toutes | Colonne `id` (UUID v7) ajoutée aussi à `dependance`, `session_jalon`, `verdict`, `abonnement_notif`, qui n'en citent pas | Règle « identifiants UUID v7 » uniforme ; l'unicité métier est portée par une contrainte `UNIQUE` (`(session_id, depend_de_session_id)`, `(session_id, jalon_id)`, `passe_id`, `(utilisateur_id, categorie, canal, cible)`) |
| `agent` | `type_acces` (`cle_api` / `abonnement`) et `quota_restant` (jsonb) ajoutés | Version révisée du catalogue (§ 3.5) : un accès par abonnement a un budget en quota, pas en euros |
| `plan` | `etat` : `PROPOSE`, `APPROUVE`, `REMPLACE`, `REJETE` ; index unique partiel « un seul `APPROUVE` par projet » | La spécification ne liste pas les états du plan ; « un seul plan approuvé actif » |
| `jalon` | `etat` : `A_FAIRE`, `LEVE` | États non listés par la spécification |
| `passe` | `etat` : `EN_COURS`, `TERMINEE`, `BLOQUEE`, `ECHEC`, `ANNULEE` | Non listés ; tirés de `EtatPasse` (§ 3.5), du compte rendu (`terminée`/`bloquée`) et de l'arrêt d'une passe (§ 2.7) |
| `escalade` | `categorie` : les neuf catégories du § 2.6 plus `TECHNIQUE` | Escalade technique sur transition non prévue (§ 3.4) |
| `abonnement_notif` | `canal` : `COURRIEL`, `MOBILE`, `WEBHOOK`, `ISSUE_GITHUB` ; `utilisateur_id` sans clé étrangère | Canaux du § 2.8 ; la table des utilisateurs arrive avec l'authentification (session 09) |
| `escalade`, `abonnement_notif` | `repondu_par`, `approuve_par`, `leve_par` en texte | Pas encore de table d'utilisateurs |

## Conséquences

- Les sessions suivantes ajoutent leurs tables par une nouvelle révision Alembic ; le test `organisation_id` et `alembic check` les contrôlent.
- Corriger un événement erroné se fait par un nouvel événement, jamais par modification.
- Le jeu de démonstration (`cadence-demo`) ne peut pas être effacé : il est idempotent (identifiant de projet fixe).

## Non vérifié

- Aucun.
