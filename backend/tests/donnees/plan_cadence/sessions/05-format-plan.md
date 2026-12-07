---
numero: "05"
titre: Format du plan et des fichiers de session
phase: "A"
depend_de: ["03", "04"]
environnement: CLOUD
secrets: []
complexite: 2
fichiers_declares:
  - docs/FORMAT-PLAN.md
  - backend/src/cadence/domaine/plan/
  - backend/src/cadence/persistance/
criteres:
  1: Un plan avec cycle est refusé avec le cycle nommé
  2: 'Aller-retour : importer puis régénérer `ROADMAP.md` ne perd aucune ligne du journal'
  3: 'Import exécuté deux fois : aucun doublon'
  4: Le format est documenté avec un exemple complet
  5: CI verte ; rapport `rapports/05-format-plan.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 05 — Format du plan et des fichiers de session

| Champ | Valeur |
| --- | --- |
| Phase | A — Socle |
| Dépend de | 03, 04 |
| Environnement | `CLOUD` — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/05-format-plan` |
| Recette | `sessions/05-format-plan.recette.md` |

## Objectif

Cadence lit et écrit un plan de projet versionné dans le dépôt produit (fichiers de session avec en-tête structuré, ROADMAP générée), le valide et l'importe en base.

## Entrées

- `spec/SPECIFICATION.md` § 2.3, 3.8, 3.5 (complexité)
- Ce dépôt comme exemple réel (`ROADMAP.md`, `sessions/`)

## Livrables

1. Spécification du format (`docs/FORMAT-PLAN.md`) : en-tête YAML des fichiers `sessions/NN-nom.md` (numéro, titre, dépendances, jalons, environnement, fichiers déclarés, complexité 1 à 3, critères numérotés)
2. Analyseur et validateur dans `domaine` : dépendances existantes, graphe acyclique, critères présents, numéros uniques
3. Générateur de `ROADMAP.md` (tableau des sessions, jalons, journal préservé) à partir de l'état
4. Import en base (`persistance`) idempotent
5. Import du plan de Cadence lui-même comme jeu de test (après ajout des en-têtes requis dans une copie de test)

## Hors périmètre

Génération du plan par un LLM (22).

## Critères d'acceptation

- [ ] Un plan avec cycle est refusé avec le cycle nommé
- [ ] Aller-retour : importer puis régénérer `ROADMAP.md` ne perd aucune ligne du journal
- [ ] Import exécuté deux fois : aucun doublon
- [ ] Le format est documenté avec un exemple complet
- [ ] CI verte ; rapport `rapports/05-format-plan.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Le format doit rester lisible et éditable à la main : c'est le principe de réversibilité (§ 2.10).

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/05-format-plan` (correction : `git checkout session/05-format-plan && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-05]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/05-format-plan.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
