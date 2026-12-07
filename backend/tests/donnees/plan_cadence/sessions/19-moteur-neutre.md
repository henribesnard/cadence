---
numero: "19"
titre: Adaptateur moteur neutre (OpenHands)
phase: "D"
depend_de: ["15", "17", "18"]
environnement: CLOUD
precision_environnement: essai réel en CLOUD-SECRETS si H03 est levé
secrets:
  - 'essai réel : `CADENCE_TEST_MISTRAL_STUDIO_KEY` ou `CADENCE_TEST_OPENROUTER_KEY`'
complexite: 3
fichiers_declares:
  - backend/src/cadence/adaptateurs/
criteres:
  1: Le test d'intégration fait passer une session de référence simple de bout en bout (faux fournisseur)
  2: 'Annulation d''une passe en cours : conteneur et clé virtuelle libérés (test)'
  3: Options de ligne de commande utilisées vérifiées à la source ou marquées `non vérifié`
  4: CI verte ; rapport `rapports/19-moteur-neutre.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 19 — Adaptateur moteur neutre (OpenHands)

| Champ | Valeur |
| --- | --- |
| Phase | D — Agents |
| Dépend de | 15, 17, 18 |
| Environnement | `CLOUD` (essai réel en CLOUD-SECRETS si H03 est levé) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun (essai réel : `CADENCE_TEST_MISTRAL_STUDIO_KEY` ou `CADENCE_TEST_OPENROUTER_KEY`) |
| Branche | `session/19-moteur-neutre` |
| Recette | `sessions/19-moteur-neutre.recette.md` |

## Objectif

Une passe de développement ou de recette s'exécute avec OpenHands sans interface dans un conteneur de passe, branché sur la passerelle LLM, et produit un compte rendu valide.

## Entrées

- `spec/SPECIFICATION.md` § 3.5
- Documentation officielle d'OpenHands (mode sans interface)

## Livrables

1. Adaptateur `moteur_neutre` conforme à l'interface commune
2. Image de passe avec OpenHands
3. Récupération du résultat, des journaux et du coût
4. Test d'intégration sur faux fournisseur scripté ; essai réel sur une session de référence si H03 est levé

## Hors périmètre

Choix automatique du modèle (21).

## Critères d'acceptation

- [ ] Le test d'intégration fait passer une session de référence simple de bout en bout (faux fournisseur)
- [ ] Annulation d'une passe en cours : conteneur et clé virtuelle libérés (test)
- [ ] Options de ligne de commande utilisées vérifiées à la source ou marquées `non vérifié`
- [ ] CI verte ; rapport `rapports/19-moteur-neutre.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Aucun au-delà de `CLAUDE.md`.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/19-moteur-neutre` (correction : `git checkout session/19-moteur-neutre && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-19]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/19-moteur-neutre.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
