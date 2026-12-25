# Correction transverse — recette sur le poste, lot 2

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse) |
| Dépend de | lot 1 (#45) et pilotage de longue durée (#46), fusionnés. **S-31 reste ouverte : c'est voulu**, décision du porteur du 2026-12-25 : corriger Cadence passe avant le projet d'essai |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-recette-poste-lot2` |
| Recette | `sessions/correction-recette-poste-lot2.recette.md` |

## Objectif

Corriger ce qui a bloqué ou trompé le porteur pendant S-31. Principe commun : **une réponse du porteur a l'effet annoncé, et l'écran dit toujours ce que le projet attend, pourquoi et jusqu'à quand.** Les défauts d'affichage mineurs et les réserves sur les essais forment le lot 3.

## Entrées

- `sessions/correction-recette-poste.md` : liste unique, avec preuves et attendus. Elle fait foi pour chaque numéro cité ici.
- Rapports de recette de S-30, #44, #45 et #46 pour les réserves RQ et RL ; `rapports/31-recette-poste.md` sur la branche `session/31-recette-poste`.
- `spec/SPECIFICATION.md` § 2.6, 3.9, 4.4, RG-07, RG-11 ; ADR 0011, 0023, 0025 ; `docs/DESIGN.md`.
- `decisions/` du dépôt public `henribesnard/atelier-partage-reservations`, en lecture : cas réels.

## Livrables (par priorité)

1. **RP-23, relever une limite depuis l'escalade.** La réponse demande la nouvelle limite, préremplie avec une valeur raisonnable, montre l'avant et l'après, l'applique après confirmation par la même règle que Réglages, puis le projet reprend seul. Limite inférieure à la consommation : refusée ou expliquée. Même possibilité par les autres canaux de réponse si la spécification les prévoit ; sinon, dire où aller. Un commentaire libre n'est jamais interprété comme un montant : s'il ne sera pas exécuté, l'écran le dit. Vérifier les **autres** options proposées par Cadence dans toutes les escalades : chacune fait ce qu'elle annonce, ou dit clairement ce qu'il reste à faire.
2. **RP-24 et RQ-1, dire ce qu'on attend.** Quand rien ne peut avancer (accès arrêtés, limite, modèle exclu, règle du modèle différent en recette), la Vue d'ensemble nomme la session, la raison, l'heure de reprise prévue et l'action possible. Le porteur est prévenu une fois quand l'attente dure, planification et vérification finale comprises. « Projet en cours » et « prochaines passes… dès qu'une session sera prête » ne s'affichent plus dans ce cas.
3. **RP-20, essais qui figent une absence provisoire.** Consignes de développement et de recette ; la recette compare les tests ajoutés aux sessions suivantes du plan.
4. **RP-2, projet créé par erreur.** Archivage réversible avec confirmation et arrêt propre des workflows ; rien n'est supprimé ni écrit sur GitHub.
5. **Réponses et écrans fiables** : RL-10 (worker arrêté : le dire vite), RL-12, RL-13, RQ-5, RP-10 (flux en direct interrompu : signalé, puis repris).
6. **Escalades justes** : RL-2, RL-6, le reste de RL-4, RL-11 (alerte de quota inutile en fin de projet), RP-12.
7. **RQ-4** : test d'un abonnement possible quand un seul de ses modèles est arrêté.
8. Documentation à jour ; rapport `rapports/correction-recette-poste-lot2.md` : chaque défaut corrigé avec son test, ou reporté au lot 3 avec sa raison ; **une seule** procédure de mise à jour du poste pour #45, #46 et ce lot.

Si le lot est trop gros, livre dans cet ordre et reporte la fin, en le disant.

## Contraintes

- **Le projet d'essai du poste attend dans l'état « Livré, à vous d'essayer »** (livraison 1, `v0.1.0`, trois réserves non envoyées), avec un code antérieur à #45. Toute commande de workflow ajoutée, retirée ou déplacée passe par `workflow.patched`, avec rejeu d'historiques et reprise réelle ancien worker → nouveau worker, cet état compris.
- La base fait foi, comme pour les jalons et les demandes de #46. Temporal en panne pendant une réponse : ni perte, ni message trompeur.
- « Ne pas réinventer » : Temporal, l'API, les composants et les bibliothèques en place.
- Aucun test désactivé, ignoré, supprimé ni affaibli. Aucune écriture dans un dépôt GitHub réel depuis les tests.
- Interface professionnelle, intuitive et moderne (`docs/DESIGN.md`) ; captures à 1 280 px et 390 px dans la PR.

## Hors périmètre

Lot 3 (RP-5 à RP-9, RP-11, RP-14, RP-16, RP-17, RQ-3, RL-1, RL-3, RL-5, RL-14, RL-15 et ce que la fin de S-31 ajoutera), RP-25 (S-32), dialogue avec Cadence (S-33), déploiement (S-27).
