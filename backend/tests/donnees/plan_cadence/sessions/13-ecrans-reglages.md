---
numero: "13"
titre: 'Écran Réglages : budgets, accès, modèles et notifications'
phase: "B"
depend_de: ["12"]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 2
fichiers_declares:
  - web/
  - backend/src/cadence/api/
criteres:
  1: Une valeur de secret saisie n'est plus jamais renvoyée par l'API ni affichée (test)
  2: Les plafonds saisis sont appliqués par l'ordonnancement (test de bout en bout)
  3: L'arrêt d'urgence suspend tout lancement en moins de 5 secondes (test)
  4: CI verte ; rapport `rapports/13-ecrans-reglages.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 13 — Écran Réglages : budgets, accès, modèles et notifications

| Champ | Valeur |
| --- | --- |
| Phase | B — Interface |
| Dépend de | 12 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/13-ecrans-reglages` |
| Recette | `sessions/13-ecrans-reglages.recette.md` |

## Objectif

Le porteur configure depuis l'interface ses budgets et seuils, déclare ses accès (sans jamais voir de valeur après saisie), exclut ou impose des modèles, choisit ses notifications et dispose de la pause et de l'arrêt d'urgence.

## Entrées

- `spec/SPECIFICATION.md` § 4.4 (budget), 2.7, 3.7
- `docs/DESIGN.md`

## Livrables

1. Formulaires validés : plafonds (projet, mois, accès, passe) et seuils
2. Accès : ajout d'une clé ou d'un jeton d'abonnement (saisie unique, chiffrée au repos, affichage masqué ensuite), test de validité, révocation
3. Modèles : exclusion, modèle imposé par session
4. Notifications par catégorie et canal ; heure du récapitulatif ; parallélisme
5. Pause, reprise, arrêt d'urgence (confirmation forte)
6. Chiffrement des secrets au repos côté backend (libsodium ou équivalent, clé maître hors base) si absent jusque-là

## Hors périmètre

Passerelle LLM réelle (17).

## Critères d'acceptation

- [ ] Une valeur de secret saisie n'est plus jamais renvoyée par l'API ni affichée (test)
- [ ] Les plafonds saisis sont appliqués par l'ordonnancement (test de bout en bout)
- [ ] L'arrêt d'urgence suspend tout lancement en moins de 5 secondes (test)
- [ ] CI verte ; rapport `rapports/13-ecrans-reglages.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Les secrets transitent une seule fois du navigateur à l'API, en HTTPS ; jamais dans les journaux.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/13-ecrans-reglages` (correction : `git checkout session/13-ecrans-reglages && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-13]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/13-ecrans-reglages.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
