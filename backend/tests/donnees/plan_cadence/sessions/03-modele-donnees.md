---
numero: "03"
titre: Modèle de données et journal des événements
phase: "A"
depend_de: ["02"]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 2
fichiers_declares:
  - backend/src/cadence/persistance/
  - backend/migrations/
  - docs/adr/
criteres:
  1: Migration montante et descendante testées sur une base vide
  2: Un UPDATE ou DELETE sur `evenement` échoue (test)
  3: Le test `organisation_id` échoue si l'on ajoute une table sans cette colonne
  4: 'Index uniques : (projet_id, numero) pour session ; contraintes de clés étrangères testées'
  5: '`secret_ref` ne contient aucune colonne de valeur de secret'
  6: CI verte ; rapport `rapports/03-modele-donnees.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 03 — Modèle de données et journal des événements

| Champ | Valeur |
| --- | --- |
| Phase | A — Socle |
| Dépend de | 02 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/03-modele-donnees` |
| Recette | `sessions/03-modele-donnees.recette.md` |

## Objectif

Toutes les tables de la spécification existent avec leurs contraintes, des dépôts typés permettent de les manipuler, et le journal des événements est garanti en ajout seul.

## Entrées

- `spec/SPECIFICATION.md` § 3.3, 2.2, 2.6
- `docs/ARCHITECTURE.md` (vocabulaire, règles)

## Livrables

1. Modèles SQLAlchemy et migration Alembic : projet, specification, plan, session, dependance, jalon, session_jalon, agent (catalogue des modèles), passe, verdict, escalade, decision, evenement, cout, secret_ref, abonnement_notif
2. Colonnes communes `organisation_id`, `cree_le`, `maj_le`, identifiants UUID v7
3. `evenement` en ajout seul : règle ou déclencheur SQL refusant UPDATE et DELETE
4. Dépôts (repositories) asynchrones par agrégat, avec tests
5. Test automatique : toute table (hors tables techniques listées) a `organisation_id`
6. Jeu de données de démonstration fictif (`uv run cadence-demo`) pour l'interface et les tests

## Hors périmètre

Logique d'états (04), API (09).

## Critères d'acceptation

- [ ] Migration montante et descendante testées sur une base vide
- [ ] Un UPDATE ou DELETE sur `evenement` échoue (test)
- [ ] Le test `organisation_id` échoue si l'on ajoute une table sans cette colonne
- [ ] Index uniques : (projet_id, numero) pour session ; contraintes de clés étrangères testées
- [ ] `secret_ref` ne contient aucune colonne de valeur de secret
- [ ] CI verte ; rapport `rapports/03-modele-donnees.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Le catalogue des modèles (table `agent`) suit la version révisée de la spécification : adaptateur, fournisseur, modèle, type d'accès (`cle_api` ou `abonnement`), niveau par rôle, budget restant.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/03-modele-donnees` (correction : `git checkout session/03-modele-donnees && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-03]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/03-modele-donnees.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
