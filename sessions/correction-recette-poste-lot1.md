# Correction transverse — recette sur le poste, lot 1

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse) |
| Dépend de | S-30 (#43) et correction « essai de livraison » (#44), fusionnées. **S-31 est en cours : c'est voulu**, décision du porteur du 2026-12-24 |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-recette-poste-lot1` |
| Recette | `sessions/correction-recette-poste-lot1.recette.md` |

## Objectif

Corriger sans attendre la fin de S-31 les défauts dont la cause est connue et qui comptent le plus. Le poste du porteur sera mis à jour après la livraison v1 du projet d'essai ; son itération v2 éprouvera ces corrections en réel. Le reste de la liste fera un lot 2.

## Entrées

- `sessions/correction-recette-poste.md` : liste unique des défauts, avec preuves et attendus. Relis-la avant de terminer, sans élargir ce lot.
- `rapports/31-recette-poste.md` sur la branche `session/31-recette-poste` (provisoire).
- `rapports/30-quotas-par-acces.recette.md` (recette n° 2, réserve 2) ; `rapports/correction-essai-livraison.recette.md` (R4).
- `spec/SPECIFICATION.md` (§ 2.3, 2.6, 3.6, RG-01, RG-08, RG-11), `docs/GITHUB-APPS.md`, `docs/FORMAT-PLAN.md`, ADR 0023.

## Livrables (par priorité)

1. **RP-3, protection de `main`.** `creer_rulesets` existe mais n'est appelé nulle part.
   - Protéger le dépôt au bon moment de la vie du projet, puis **relire GitHub** pour vérifier que c'est effectif. Idempotent.
   - Un projet déjà en cours sans protection est rattrapé, ou le porteur est prévenu avec une action simple. Le projet d'essai du poste est dans ce cas.
   - Un échec (droit manquant de l'App, offre GitHub qui ne le permet pas, règles déjà posées par le porteur) est visible et expliqué ; il ne bloque pas silencieusement et n'écrase aucune règle existante. Vérifie les droits et les offres nécessaires dans la documentation officielle de GitHub.
   - Vérifie que les règles prévues n'empêchent **aucun** flux réel : branches `plan/*` et `session/*` écrites par l'App Agents, commits `[DECISION]` et tag de l'Orchestrateur, fusion squash, session de réparation, modification de la PR du plan par le porteur (option prévue à l'approbation), noms réels des checks. Corrige les règles si besoin. Si le porteur ne peut plus pousser sur `main`, dis-le clairement dans l'interface et la documentation.
2. **RQ-2, session de réparation en trop.** Relire la CI de `main` juste avant de la créer. `test_ci_rouge_sur_main_session_de_reparation` doit être stable : le prouver par de nombreux passages, aussi sous charge.
3. **RP-18, contexte d'escalade coupé à trois lignes** (`versEscalade`, `web/src/donnees/conversion.ts`). Contexte complet sur l'écran de réponse, résumé propre sur la carte, question non répétée. Avec lui, la part de RL-4 qui trompe : une option d'agent qui dit « autoriser » ou « élargir » sans le faire n'est pas proposée à côté de l'option que Cadence exécute. Cas réel à rejouer : escalades des sessions 06 et 07 du projet d'essai (`decisions/` du dépôt public `henribesnard/atelier-partage-reservations`, en lecture).
4. **RP-4, premier plan à revoir.** Le porteur peut renvoyer un premier plan au planificateur avec un motif obligatoire ; nouvelle passe sur la même PR, nouvelle proposition, motif transmis et consigné (RG-11), autant de fois que nécessaire dans la limite d'un garde-fou expliqué. L'approbation n'est plus présélectionnée.
5. **RP-1, dépôt sans accès des Apps.** Contrôle réel des **deux** Apps avant la création ; refus clair, avec la marche à suivre. Une panne de GitHub n'est pas présentée comme un accès manquant.
6. **RP-15 et RP-13, liens cassés de la fiche de session.** Chemins réels du plan, sur la branche ou le commit qui contient le document, avant comme après la fusion.
7. **RP-19, jalon humain (ajouté le 2026-12-24, bloquant : à traiter en premier parmi ce qui reste).** L'API sait lever un jalon, l'interface non. Le rendre possible depuis la Vue d'ensemble (« Ce qui vous attend ») et le Plan, avec son objet complet, les sessions débloquées et une confirmation ; prévenir le porteur quand le jalon devient attendu. Si la notification demande trop, livrer d'abord l'action et l'affichage, et reporter le courriel au lot 2 en le disant.
8. Documentation à jour ; rapport `rapports/correction-recette-poste-lot1.md` : chaque défaut corrigé avec son test, ou reporté avec sa raison ; procédure de mise à jour du poste.

Si le lot est trop gros, livre dans cet ordre et reporte la fin au lot 2, en le disant.

## Contraintes

- **Un projet réel tourne sur le poste** avec le code de `main` : sessions en cours, escalades ouvertes. Toute commande de workflow ajoutée, retirée ou déplacée passe par `workflow.patched`, avec rejeu d'historiques produits par `main`, attentes longues comprises (approbation du plan, session bloquée, livraison en attente), et une reprise réelle ancien worker → nouveau worker.
- « Ne pas réinventer » : Temporal, le client GitHub et les bibliothèques en place.
- Aucun test désactivé, ignoré, supprimé ni affaibli.
- Aucune écriture dans `henribesnard/atelier-partage-reservations` ni dans un autre dépôt réel : GitHub est simulé dans les tests.

## Hors périmètre

- Les autres défauts de la liste (lot 2), le déploiement (S-27).
