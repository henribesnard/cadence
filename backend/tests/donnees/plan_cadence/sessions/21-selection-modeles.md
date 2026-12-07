---
numero: "21"
titre: Catalogue des modèles et sélection automatique
phase: "D"
depend_de: ["19", "20"]
environnement: CLOUD
precision_environnement: essai réel en CLOUD-SECRETS si H03 est levé
secrets:
  - 'essai réel : `CADENCE_TEST_*` de H03'
complexite: 2
fichiers_declares:
  - backend/src/cadence/domaine/
  - backend/src/cadence/adaptateurs/
criteres:
  1: 'Tests de la règle de choix couvrant : complexité, exclusion, modèle imposé, budget épuisé, recette différente du développement, aucun candidat'
  2: Un modèle jamais évalué n'obtient que des sessions de complexité 1 (test)
  3: 'Si H03 : évaluation réelle d''au moins deux modèles, résultats dans le rapport'
  4: CI verte ; rapport `rapports/21-selection-modeles.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 21 — Catalogue des modèles et sélection automatique

| Champ | Valeur |
| --- | --- |
| Phase | D — Agents |
| Dépend de | 19, 20 |
| Environnement | `CLOUD` (essai réel en CLOUD-SECRETS si H03 est levé) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun (essai réel : `CADENCE_TEST_*` de H03) |
| Branche | `session/21-selection-modeles` |
| Recette | `sessions/21-selection-modeles.recette.md` |

## Objectif

Cadence construit son catalogue de modèles à partir des accès déclarés, mesure leur niveau sur les sessions de référence, et choisit automatiquement le modèle de chaque passe selon la complexité, avec une justification enregistrée.

## Entrées

- `spec/SPECIFICATION.md` § 3.5 (sélection automatique), 3.9
- Sessions de référence (18)

## Livrables

1. Construction du catalogue (liste des modèles des API Mistral et OpenRouter, entrées d'abonnement)
2. Évaluation : exécution des sessions de référence, calcul du niveau par rôle, mise à jour continue par les résultats réels
3. Règle de choix pure dans `domaine` (candidats, coût attendu par session validée, RG-02, budget), montée en gamme après échec
4. Escalade « aucun candidat » avec options
5. Justification du choix enregistrée et exposée par l'API (affichée sur la fiche de session)

## Hors périmètre

Rien de particulier au-delà des autres sessions du plan.

## Critères d'acceptation

- [ ] Tests de la règle de choix couvrant : complexité, exclusion, modèle imposé, budget épuisé, recette différente du développement, aucun candidat
- [ ] Un modèle jamais évalué n'obtient que des sessions de complexité 1 (test)
- [ ] Si H03 : évaluation réelle d'au moins deux modèles, résultats dans le rapport
- [ ] CI verte ; rapport `rapports/21-selection-modeles.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Le LLM estime la complexité ; le code choisit (principe 3).

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/21-selection-modeles` (correction : `git checkout session/21-selection-modeles && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-21]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/21-selection-modeles.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
