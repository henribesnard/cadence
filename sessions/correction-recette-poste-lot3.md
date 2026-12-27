# Correction transverse — recette sur le poste, lot 3

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse) |
| Dépend de | S-31 terminée, lot 2 (#47) et S-33 (#49) fusionnés. S-32 avance en parallèle : reprendre `main` dès sa fusion |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-recette-poste-lot3` |
| Recette | `sessions/correction-recette-poste-lot3.recette.md` |

## Objectif

Corriger ce qui fait perdre une réponse, trompe le porteur ou retarde le travail. Principe : **rien de ce que le porteur ou un agent écrit n'est perdu, et l'écran donne la vraie raison.** Les défauts d'affichage forment le [lot 4](correction-recette-poste-lot4.md).

## Entrées

- `sessions/correction-recette-poste.md` : liste unique, avec preuves et attendus. Elle fait foi pour chaque numéro cité ici.
- `rapports/31-recette-poste.md`, `-mission-A.md` et `-mission-B.md` sur la branche `session/31-recette-poste`.
- Rapports de recette de #44 à #49 pour les réserves RL et RQ.
- Dépôt public `henribesnard/atelier-partage-reservations`, en lecture : cas réels (PR 16 et 17, `decisions/`).

## Livrables (par priorité)

1. **RL-16, réponse perdue.** Une réponse envoyée worker arrêté survit à un redémarrage de Temporal : consignée en base, rattrapée une seule fois, message exact.
2. **RP-33, RP-34, RP-35, RL-22, RL-23, assistant juste.** Il répond à la question posée, avec les passes par session ; il dit que le projet attend les essais du porteur ; il n'affirme que ce que Cadence sait. RP-29 et RP-30 : il nomme la condition qui manque, et son modèle ne dépend plus des exclusions des agents, ou l'effet est annoncé au moment d'exclure.
3. **RP-47, raison d'une recette refusée.** Défauts et réserves de l'agent enregistrés en entier (secrets masqués) et affichés. Les anciennes recettes restent lisibles.
4. **RP-44, RP-46, RP-48, RP-51 et RL-8, dire et réduire l'attente.** La fiche, la Vue d'ensemble et l'assistant nomment les sessions qui occupent les fichiers ; une fusion retenue par la pause le dit ; à égalité, une session déjà commencée passe d'abord. Documenter pourquoi une session bloquée libère ses fichiers.
5. **RP-5 et suite de RP-20, plans.** Consigne sur les points d'extension partagés et sur la recherche de **tous** les essais existants que le changement contredit ; à l'approbation, dire quelles sessions pourront avancer ensemble.
6. **Réponses et limites** : RL-17 (à reproduire d'abord), RL-18, RL-20, RL-24, RL-25, RL-26, RQ-3.
7. **Fiabilité des contrôles et des essais** : RL-1, RL-3, RL-5, RL-14, RL-15, RL-21, RL-27.
8. **RL-19 et démarrage du poste** : sauvegarde commune de PostgreSQL et de Temporal ; relance après redémarrage du PC en une commande ; port 55432 parfois réservé par Windows (WSL), avec le remède vérifié le 2026-12-27 : `netsh int ipv4 add excludedportrange protocol=tcp startport=55432 numberofports=1 store=persistent`, en administrateur, avant d'ouvrir Docker.
9. Rapport `rapports/correction-recette-poste-lot3.md` : chaque défaut corrigé avec son essai, ou reporté avec sa raison ; procédure de mise à jour du poste.

Si le lot est trop gros, livre dans cet ordre et reporte la fin, en le disant.

## Contraintes

- Compatibilité des workflows : toute commande ajoutée, retirée ou déplacée passe par `workflow.patched`, avec rejeu d'historiques et reprise réelle ancien worker → nouveau worker. La base fait foi.
- S-32 modifie Réglages et le catalogue : limiter les recouvrements, intégrer `main` après sa fusion, sans réécrire l'historique. Si S-32 a pris le même numéro de migration, renuméroter celle de ce lot.
- « Ne pas réinventer » : Temporal, l'API, LiteLLM, les composants et les bibliothèques en place.
- Aucun test désactivé, ignoré, supprimé ni affaibli. Aucune écriture dans un dépôt GitHub réel depuis les tests.
- Interface professionnelle, intuitive et moderne (`docs/DESIGN.md`) ; textes simples ; captures à 1 280 px et 390 px dans la PR.

## Hors périmètre

Lot 4 (affichage), RP-25 (S-32), RP-32 (S-34), déploiement (S-27).
