---
numero: "20"
titre: 'Adaptateurs CLI d''abonnement : Vibe et Claude Code'
phase: "D"
depend_de: ["15", "18"]
environnement: CLOUD
precision_environnement: essai réel en CLOUD-SECRETS si H03 est levé
secrets:
  - 'essai réel : `CADENCE_TEST_MISTRAL_VIBE_KEY`, `CADENCE_TEST_CLAUDE_OAUTH_TOKEN`'
complexite: 3
fichiers_declares:
  - backend/src/cadence/adaptateurs/
criteres:
  1: Les deux adaptateurs passent les tests sur CLI simulées (succès, échec, quota épuisé, délai)
  2: Le conteneur ne contient jamais la vraie valeur du jeton (test)
  3: 'Si H03 : une session de référence réussie avec Vibe, consignée avec l''enveloppe consommée'
  4: CI verte ; rapport `rapports/20-adaptateurs-abonnement.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 20 — Adaptateurs CLI d'abonnement : Vibe et Claude Code

| Champ | Valeur |
| --- | --- |
| Phase | D — Agents |
| Dépend de | 15, 18 |
| Environnement | `CLOUD` (essai réel en CLOUD-SECRETS si H03 est levé) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun (essai réel : `CADENCE_TEST_MISTRAL_VIBE_KEY`, `CADENCE_TEST_CLAUDE_OAUTH_TOKEN`) |
| Branche | `session/20-adaptateurs-abonnement` |
| Recette | `sessions/20-adaptateurs-abonnement.recette.md` |

## Objectif

Cadence exécute des passes avec les CLI officielles Vibe (`vibe --prompt`) et Claude Code (`claude -p`), authentifiées par l'abonnement du porteur, et suit leur quota.

## Entrées

- `spec/SPECIFICATION.md` § 3.5 (deux types d'accès, tableau des fournisseurs, règles)
- Documentation officielle de Vibe CLI et de Claude Code (mode sans interface, authentification)

## Livrables

1. Base commune `cli_abonnement` : lancement de la CLI non modifiée dans le conteneur de passe, fausse clé dans l'environnement, vraie valeur injectée par le proxy pour la passe, lecture du code de sortie et des exports
2. Adaptateur `vibe` : `--prompt-file`, `--auto-approve`, `--trust`, `--max-turns`, `--time-limit`, `--output json`, `--output-dir` ; lecture d'`export.json`
3. Adaptateur `claude_code` : `claude -p` avec jeton `claude setup-token`
4. Détection d'épuisement de quota et signalement à la sélection (bascule) et au budget
5. Interdiction technique d'utiliser un jeton d'abonnement hors de son adaptateur (test)
6. Tests sur CLI simulées ; essais réels si H03 est levé

## Hors périmètre

Codex, Antigravity et Copilot (suites proposées).

## Critères d'acceptation

- [ ] Les deux adaptateurs passent les tests sur CLI simulées (succès, échec, quota épuisé, délai)
- [ ] Le conteneur ne contient jamais la vraie valeur du jeton (test)
- [ ] Si H03 : une session de référence réussie avec Vibe, consignée avec l'enveloppe consommée
- [ ] CI verte ; rapport `rapports/20-adaptateurs-abonnement.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Respecter les règles de la spécification § 3.5 : CLI officielle non modifiée, pas de partage, pas d'usage pour d'autres utilisateurs.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/20-adaptateurs-abonnement` (correction : `git checkout session/20-adaptateurs-abonnement && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-20]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/20-adaptateurs-abonnement.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
