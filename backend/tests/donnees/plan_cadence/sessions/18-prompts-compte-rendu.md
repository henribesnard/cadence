---
numero: "18"
titre: Prompts des passes, AGENTS.md et compte rendu structuré
phase: "D"
depend_de: ["06"]
environnement: CLOUD
secrets: []
complexite: 2
fichiers_declares:
  - prompts/
  - backend/src/cadence/adaptateurs/
criteres:
  1: Un compte rendu invalide est rejeté avec la liste des champs fautifs (test)
  2: Les gabarits rendus ne contiennent aucune syntaxe propre à un fournisseur (test de contenu)
  3: Au moins 6 sessions de référence avec critères vérifiables automatiquement
  4: CI verte ; rapport `rapports/18-prompts-compte-rendu.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 18 — Prompts des passes, AGENTS.md et compte rendu structuré

| Champ | Valeur |
| --- | --- |
| Phase | D — Agents |
| Dépend de | 06 |
| Environnement | `CLOUD` — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/18-prompts-compte-rendu` |
| Recette | `sessions/18-prompts-compte-rendu.recette.md` |

## Objectif

Les ordres de passe sont produits par des gabarits neutres et versionnés, le dépôt produit reçoit un `AGENTS.md` unique, et le compte rendu structuré des agents est validé de façon stricte.

## Entrées

- `spec/SPECIFICATION.md` § 3.5 (compte rendu), 3.8
- `CLAUDE.md` et `docs/PROCESSUS.md` de ce dépôt (règles éprouvées)

## Livrables

1. Gabarits Jinja2 : planification, développement, recette, correction, mise à jour, synthèse d'escalade
2. Modèle `AGENTS.md` pour les dépôts produits
3. Schéma Pydantic du compte rendu ; extraction depuis la sortie de l'agent ou d'un commentaire de PR entre marqueurs ; une relance avec rappel du format
4. Enregistrement du prompt rendu, de la version du gabarit et du modèle utilisé par passe
5. Jeu de sessions de référence (petites tâches avec critères vérifiables) pour évaluer les modèles (servira en 21)

## Hors périmètre

Rien de particulier au-delà des autres sessions du plan.

## Critères d'acceptation

- [ ] Un compte rendu invalide est rejeté avec la liste des champs fautifs (test)
- [ ] Les gabarits rendus ne contiennent aucune syntaxe propre à un fournisseur (test de contenu)
- [ ] Au moins 6 sessions de référence avec critères vérifiables automatiquement
- [ ] CI verte ; rapport `rapports/18-prompts-compte-rendu.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Aucun au-delà de `CLAUDE.md`.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/18-prompts-compte-rendu` (correction : `git checkout session/18-prompts-compte-rendu && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-18]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/18-prompts-compte-rendu.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
