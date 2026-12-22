# Correction transverse — réserves de l'interface du pilote réel (S-26)

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse, avant la passe 4 de S-26) |
| Dépend de | correction interface-pilote (fusionnée, #37) ; aucun jalon |
| Environnement | `CLOUD` (Docker requis pour les tests d'intégration et de bout en bout ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-interface-reserves` |
| Recette | `sessions/correction-interface-reserves.recette.md` |
| Session parallèle | `sessions/correction-pilote-reel.md` (pilotage et API, PR #35) |

## Objectif

Lever les réserves R1 à R8 de la recette de la PR #37 (`rapports/correction-interface-pilote.recette.md`) avant la passe 4 de S-26 : le porteur suit la planification en direct et ne rencontre plus d'impasse ni de texte trompeur.

## Entrées

- `rapports/correction-interface-pilote.recette.md` (tableau « Défauts », R1 à R8). Le rapport fait foi.
- Après la fusion de #35 (passe 2) : suite n° 3 de `rapports/correction-pilote-reel.md` (R9) et réserves R3 à R6 de `rapports/correction-pilote-reel.recette.md`.
- `web/src/donnees/temps-reel.ts`, `docs/DESIGN.md`, `web/README.md`, routes existantes de l'API.

## Livrables

1. **R1 (prioritaire)** : l'écran du plan se met à jour en direct après « Lancer la planification » (événements `planification.*` et `plan.*` du flux SSE), sans rechargement. Test sur l'API réelle qui échoue sur le code d'avant la correction.
2. **R2** : lien « Ouvrir dans l'application de cet appareil » dans son cadre à 390 px.
3. **R3** : événements de planification lisibles en phrases dans le Journal.
4. **R4 et R5** : sans projet, pas d'impasse « Déclarer un accès » ; texte de Réglages cohérent avec le formulaire des notifications.
5. **R8** : `modele.aucun_candidat` reproduit d'abord, puis affiché sur la fiche et dans la liste au lieu d'un modèle précédent.
6. **R6 et R7 (API)** : corrigés si le changement est petit, sans migration ni changement de workflow Temporal ; sinon reportés avec la raison et une proposition.
7. Tests (unitaires et Playwright), captures des écrans modifiés, accessibilité vérifiée comme dans les sessions d'interface précédentes.
8. Rapport `rapports/correction-interface-reserves.md` : pour chaque réserve, corrigée (avec test) ou reportée (avec raison et proposition).

### Ajouts de la passe 2 (après la fusion de #35, `main` intégré par une fusion normale)

9. **R9** : l'interface lit `agent_id`, `adaptateur`, `acces`, `consommation` et `unite_consommation` des passes tels que l'API les publie, sans déduction depuis le nom du modèle ; `PlanDetail.passes` montre les passes du planificateur sur l'écran du plan.
10. Réserves de la recette n° 2 de #35, en commits séparés :
    - **R6 (prioritaire)** : courses des tests de planification entre l'état `PROPOSE` en base et l'escalade de validation. Attente bornée sur condition, aucune assertion retirée ; 30/30 lancé seul ; réussite aussi avec l'ouverture de l'escalade retardée d'une seconde (essai local non poussé). Même course cherchée dans les autres tests.
    - **R3** : justification exacte quand le modèle écarté a le même coût mais un niveau plus faible.
    - **R5** : mot de passe PostgreSQL de développement encodé dans l'URL (`Makefile`).
    - **R4** : `passe.agent_id` sur un catalogue ambigu, corrigé si c'est petit et sans migration, sinon reporté avec la raison.
11. Échec intermittent de `test_redemarrage_du_worker_pendant_une_passe` (`httpx.ReadError`) : brève enquête, environnement ou vrai défaut, consignée au rapport.

## Hors périmètre

- Pilotage, adaptateurs, racine `/api` : session parallèle `correction-pilote-reel` (PR #35). Changements d'API limités au strict nécessaire.
- Toute migration de base ou modification de workflow Temporal. Aucun changement des commandes des workflows : le projet du porteur attend une escalade et doit reprendre.

## Règles

Interfaces professionnelles, intuitives et modernes, dans la charte existante. « Ne pas réinventer ». Aucun test désactivé, ignoré ni affaibli. Aucune valeur qui ressemble à un secret dans les tests : gitleaks avant chaque commit. Pas de force-push.
