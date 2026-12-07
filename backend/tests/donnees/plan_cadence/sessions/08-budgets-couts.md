---
numero: "08"
titre: Budgets, coûts et seuils d'alerte
phase: "A"
depend_de: ["07"]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 2
fichiers_declares:
  - backend/src/cadence/domaine/
  - backend/src/cadence/pilotage/
criteres:
  1: À 100 % d'un plafond, aucune nouvelle passe ne démarre sur le périmètre concerné (test)
  2: Une passe qui dépasse son plafond est arrêtée et comptée en échec (test)
  3: Chaque seuil franchi crée une seule escalade (pas de doublon à chaque passe)
  4: Les quotas d'abonnement et les budgets en euros coexistent dans le même projet (test)
  5: CI verte ; rapport `rapports/08-budgets-couts.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 08 — Budgets, coûts et seuils d'alerte

| Champ | Valeur |
| --- | --- |
| Phase | A — Socle |
| Dépend de | 07 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/08-budgets-couts` |
| Recette | `sessions/08-budgets-couts.recette.md` |

## Objectif

Cadence enregistre le coût de chaque passe (mesuré ou estimé), applique les plafonds configurés par le porteur (projet, mois, clé d'accès, passe) et escalade à chaque seuil franchi.

## Entrées

- `spec/SPECIFICATION.md` § 3.9, 4.4 (budget), 2.6 (catégorie Budget)

## Livrables

1. Modèle des plafonds et seuils (par défaut 80 % et 100 %) dans `domaine`, persistés par projet
2. Accès de type `cle_api` (euros) et `abonnement` (quota : allocation, requêtes, limite horaire ou hebdomadaire)
3. Estimation avant lancement (médiane des passes du même type et du même modèle, sinon valeur par défaut)
4. Garde RG-07 branchée sur l'ordonnancement ; arrêt d'une passe qui dépasse son propre plafond
5. Escalade Budget avec options : relever, attendre la période suivante, basculer sur un autre accès
6. Grille tarifaire datée en fichier de configuration (aucun tarif codé en dur)

## Hors périmètre

Mesure réelle via la passerelle (17), écran Réglages (13).

## Critères d'acceptation

- [ ] À 100 % d'un plafond, aucune nouvelle passe ne démarre sur le périmètre concerné (test)
- [ ] Une passe qui dépasse son plafond est arrêtée et comptée en échec (test)
- [ ] Chaque seuil franchi crée une seule escalade (pas de doublon à chaque passe)
- [ ] Les quotas d'abonnement et les budgets en euros coexistent dans le même projet (test)
- [ ] CI verte ; rapport `rapports/08-budgets-couts.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Les montants sont des Decimal, jamais des flottants.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/08-budgets-couts` (correction : `git checkout session/08-budgets-couts && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-08]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/08-budgets-couts.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
