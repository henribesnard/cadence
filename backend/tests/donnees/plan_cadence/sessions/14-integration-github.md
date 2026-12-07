---
numero: "14"
titre: 'Intégration GitHub : Apps, webhooks, réconciliation et fusion'
phase: "C"
depend_de: ["06"]
environnement: CLOUD
precision_environnement: essai réel en CLOUD-SECRETS si H01 est levé
secrets:
  - 'essai réel : `CADENCE_TEST_GH_*`, `CADENCE_TEST_DEPOT`'
complexite: 3
fichiers_declares:
  - backend/src/cadence/github/
  - docs/GITHUB-APPS.md
criteres:
  1: Un webhook rejoué deux fois n'a qu'un effet (test)
  2: Une signature invalide est rejetée (test)
  3: Si un commit arrive entre vérification et fusion, la fusion échoue sans dégât (test sur faux serveur)
  4: Deux passes parallèles écrivant le journal ne créent pas de conflit (test du verrou)
  5: '`docs/GITHUB-APPS.md` permet au porteur de créer les Apps sans aide'
  6: 'Si H01 est levé : essai réel PR → fusion sur le dépôt bac à sable, consigné dans le rapport'
  7: CI verte ; rapport `rapports/14-integration-github.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 14 — Intégration GitHub : Apps, webhooks, réconciliation et fusion

| Champ | Valeur |
| --- | --- |
| Phase | C — GitHub et bac à sable |
| Dépend de | 06 |
| Environnement | `CLOUD` (essai réel en CLOUD-SECRETS si H01 est levé) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun (essai réel : `CADENCE_TEST_GH_*`, `CADENCE_TEST_DEPOT`) |
| Branche | `session/14-integration-github` |
| Recette | `sessions/14-integration-github.recette.md` |

## Objectif

Cadence agit sur un dépôt GitHub avec deux identités séparées, reçoit et traite les webhooks de façon idempotente, réconcilie l'état, fusionne en toute sécurité et tient le journal du dépôt produit.

## Entrées

- `spec/SPECIFICATION.md` § 3.6, 2.5 (fusion, conflits)
- Documentation officielle GitHub (Apps, rulesets, webhooks, fusion)

## Livrables

1. Client GitHub App (JWT, jetons d'installation renouvelés), deux identités « Orchestrateur » et « Agents »
2. Webhooks : vérification HMAC, idempotence par identifiant de livraison, transformation en signaux
3. Réconciliation toutes les 10 minutes
4. Fusion par squash avec le `sha` vérifié ; commits `[ROADMAP]` et décisions sérialisés par un verrou par projet
5. Labels, commentaires de PR (lecture du compte rendu entre marqueurs), réponse aux escalades par issue (`/choix B`) avec liste blanche d'auteurs
6. Création des rulesets à l'initialisation d'un projet (main réservée à l'App Orchestrateur)
7. Faux serveur GitHub pour les tests ; essai réel optionnel sur le dépôt bac à sable
8. `docs/GITHUB-APPS.md` : permissions exactes de chaque App et procédure de création pour H01

## Hors périmètre

Contrôles de contenu (16).

## Critères d'acceptation

- [ ] Un webhook rejoué deux fois n'a qu'un effet (test)
- [ ] Une signature invalide est rejetée (test)
- [ ] Si un commit arrive entre vérification et fusion, la fusion échoue sans dégât (test sur faux serveur)
- [ ] Deux passes parallèles écrivant le journal ne créent pas de conflit (test du verrou)
- [ ] `docs/GITHUB-APPS.md` permet au porteur de créer les Apps sans aide
- [ ] Si H01 est levé : essai réel PR → fusion sur le dépôt bac à sable, consigné dans le rapport
- [ ] CI verte ; rapport `rapports/14-integration-github.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Permissions minimales ; la possibilité de réserver la fusion de main à une App via ruleset se vérifie dans la documentation officielle (spécification § 4.3).

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/14-integration-github` (correction : `git checkout session/14-integration-github && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-14]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/14-integration-github.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
