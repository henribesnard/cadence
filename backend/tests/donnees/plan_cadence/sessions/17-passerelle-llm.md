---
numero: "17"
titre: Passerelle LLM et mesure des coûts
phase: "D"
depend_de: ["08", "15"]
environnement: CLOUD
precision_environnement: essai réel en CLOUD-SECRETS si H03 est levé
secrets:
  - 'essai réel : `CADENCE_TEST_MISTRAL_STUDIO_KEY`, `CADENCE_TEST_OPENROUTER_KEY`'
complexite: 3
fichiers_declares:
  - backend/src/cadence/passerelle/
  - infra/
criteres:
  1: Une clé virtuelle dépassant son budget est refusée par la passerelle (test)
  2: La clé virtuelle est révoquée en fin de passe, y compris en cas d'échec (test)
  3: Les coûts remontés correspondent aux jetons du faux fournisseur et à la grille (test)
  4: CI verte ; rapport `rapports/17-passerelle-llm.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 17 — Passerelle LLM et mesure des coûts

| Champ | Valeur |
| --- | --- |
| Phase | D — Agents |
| Dépend de | 08, 15 |
| Environnement | `CLOUD` (essai réel en CLOUD-SECRETS si H03 est levé) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun (essai réel : `CADENCE_TEST_MISTRAL_STUDIO_KEY`, `CADENCE_TEST_OPENROUTER_KEY`) |
| Branche | `session/17-passerelle-llm` |
| Recette | `sessions/17-passerelle-llm.recette.md` |

## Objectif

Une passerelle LiteLLM détient seule les clés d'API, délivre une clé virtuelle plafonnée par passe et remonte jetons et coûts à Cadence.

## Entrées

- `spec/SPECIFICATION.md` § 3.1, 3.2, 3.9
- Documentation officielle LiteLLM (clés virtuelles, budgets)

## Livrables

1. Service `passerelle-llm` dans le compose, configuré depuis les accès de type `cle_api`
2. Création et révocation de clés virtuelles par passe avec budget ; révocation en fin de passe
3. Remontée des coûts mesurés dans la table `cout`
4. Faux fournisseur compatible OpenAI pour les tests ; essai réel avec Mistral Studio et OpenRouter si H03 est levé

## Hors périmètre

Moteur d'agent (19).

## Critères d'acceptation

- [ ] Une clé virtuelle dépassant son budget est refusée par la passerelle (test)
- [ ] La clé virtuelle est révoquée en fin de passe, y compris en cas d'échec (test)
- [ ] Les coûts remontés correspondent aux jetons du faux fournisseur et à la grille (test)
- [ ] CI verte ; rapport `rapports/17-passerelle-llm.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Les versions et l'API d'administration de LiteLLM se vérifient à la source.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/17-passerelle-llm` (correction : `git checkout session/17-passerelle-llm && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-17]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/17-passerelle-llm.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
