---
numero: "04"
titre: Machine à états et règles de gestion (domaine pur)
phase: "A"
depend_de: ["01"]
environnement: CLOUD
secrets: []
complexite: 3
fichiers_declares:
  - backend/src/cadence/domaine/
criteres:
  1: 100 % des transitions de la table couvertes par un test nommé
  2: Couverture du module `domaine.etats` ≥ 95 %
  3: Une transition absente de la table lève `TransitionInterdite` avec l'état et l'événement
  4: Les règles RG-01 à RG-12 sont chacune référencées par au moins un test (nom ou docstring)
  5: CI verte ; rapport `rapports/04-machine-etats.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 04 — Machine à états et règles de gestion (domaine pur)

| Champ | Valeur |
| --- | --- |
| Phase | A — Socle |
| Dépend de | 01 |
| Environnement | `CLOUD` — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/04-machine-etats` |
| Recette | `sessions/04-machine-etats.recette.md` |

## Objectif

La table déclarative des transitions de session et les règles de gestion RG-01 à RG-12 existent en code pur, testées exhaustivement, sans aucune entrée-sortie.

## Entrées

- `spec/SPECIFICATION.md` § 2.2, 2.4, 2.5, 2.9, 3.4

## Livrables

1. `cadence.domaine.etats` : états, événements, table `(état, événement, garde) → (état suivant, actions)`
2. Gardes pures (CI verte, rapport présent, fichiers interdits, nombre de tests, budget, agent de recette distinct…) prenant des faits en entrée
3. Actions exprimées comme des valeurs (commandes à exécuter par le pilotage), jamais exécutées ici
4. Ordonnancement pur : sessions prêtes, priorité par chemin critique, parallélisme, zones de fichiers disjointes, suspension (budget, arrêt, CI rouge sur main)
5. Tests : chaque transition de la table ; transition non prévue → erreur explicite ; tests par propriétés (Hypothesis) : aucune séquence d'événements ne fait sortir d'un état final, plafonds RG-05 et RG-06 respectés
6. Test d'architecture étendu : `domaine` reste pur

## Hors périmètre

Exécution des actions (06), persistance (03).

## Critères d'acceptation

- [ ] 100 % des transitions de la table couvertes par un test nommé
- [ ] Couverture du module `domaine.etats` ≥ 95 %
- [ ] Une transition absente de la table lève `TransitionInterdite` avec l'état et l'événement
- [ ] Les règles RG-01 à RG-12 sont chacune référencées par au moins un test (nom ou docstring)
- [ ] CI verte ; rapport `rapports/04-machine-etats.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Session parallélisable avec 02 et 03 : ne dépend que du socle.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/04-machine-etats` (correction : `git checkout session/04-machine-etats && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-04]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/04-machine-etats.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
