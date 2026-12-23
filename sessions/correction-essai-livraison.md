# Correction transverse — défauts de l'essai de livraison sur le poste (S-29)

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse) |
| Dépend de | S-29 (#41) et correction « Faux positif vérifié » (#42), fusionnées |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-essai-livraison` |
| Recette | `sessions/correction-essai-livraison.recette.md` |

## Objectif

Le porteur a mené une première itération réelle (retours, plan v2, sessions 06 à 09 du projet jouet). Corriger ce qui l'a bloqué, ne l'a pas prévenu ou lui a donné une information fausse. À la fin, un projet doit aller de la spécification à la livraison **sans intervention hors de Cadence**.

## Entrées

- `rapports/29-essai-poste.md` sur la branche `session/29-essai-poste` : tableau des défauts DP-1 à DP-12. **Le rapport fait foi.** L'essai continue : relis-le juste avant de terminer et traite les défauts ajoutés entre-temps qui relèvent de ce périmètre.
- `rapports/29-cloture-projet.recette.md` : réserves R1 à R4.
- `rapports/correction-faux-positif.recette.md`, recette n° 5 : réserves R1 à R4.
- `rapports/26-pilote-reel.md` : tableaux des défauts des passes 1 à 5.
- `spec/SPECIFICATION.md` (§ 2.6 à 2.8, 3.4, RG-01, RG-08, RG-11, RG-12), ADR 0008, 0013, 0019, 0022.

## Livrables (par priorité)

1. **DP-12, conflit entre sessions du plan.** Une session qui change un comportement bute sur un test d'une session précédente, absent de ses fichiers déclarés ; le porteur a dû modifier `main` à la main, deux fois.
   - *Au plan* : la consigne du planificateur et de la critique demande de déclarer les tests et la documentation existants que la session devra adapter.
   - *En cours de session* : l'agent bloqué par le périmètre nomme les fichiers nécessaires dans un champ structuré du compte rendu. L'escalade propose « Autoriser ces fichiers pour cette session », **exécuté par Cadence** : décision consignée, zones élargies pour cette seule session, contrôle de périmètre et consigne des passes suivantes à jour, recette informée de l'élargissement.
   - *Garde-fous* : jamais d'autorisation sans réponse du porteur ; chemins protégés (dont `.github/workflows/`) toujours refusés ; RG-08 entière (un test adapté n'est ni supprimé ni affaibli, la recette le vérifie).
   - Une option proposée par un agent et que les contrôles rejetteraient n'est pas présentée comme praticable. Revoir aussi le cas d'une correction poussée sur `main` par le porteur pendant que la session attend.
2. **DP-7 et DP-8, notifications.** Règle retenue avec le porteur : **toute escalade qui suspend le projet, la planification, la livraison ou une session est notifiée tout de suite** ; le récapitulatif quotidien ne garde que le reste. Aucune escalade en attente n'est perdue à un changement de phase, une fin de projet ou un redémarrage. Regrouper sans retarder si plusieurs escalades s'ouvrent au même moment. Adapter `spec` § 2.6 et 2.8.
3. **DP-6** : la passe de planification (critique, plan, plan différentiel) et la vérification finale savent ouvrir ou commenter une PR avec les outils de leur image ; vérifier **tous** les gabarits, pas seulement celui-là. Un plan complet déjà poussé dont seule la PR manque n'exige pas une nouvelle passe : l'Orchestrateur peut ouvrir la PR.
4. **DP-9 et DP-11** : l'escalade dit quand et par quel canal le porteur est prévenu, et si l'envoi a échoué ou n'est pas configuré ; la Vue d'ensemble ne promet que ce qui est vrai.
5. **DP-5** : le code en ligne des textes d'agents est mis en forme partout (guide, retours, rapport, escalades, plan, journal, courriels). Sous-ensemble sûr, sans HTML, avec la bibliothèque déjà en place si elle existe.
6. **DP-4** : le tag proposé part de la version déclarée par le projet ; un écart est signalé. Après une itération, proposition cohérente avec le tag précédent et la version déclarée.
7. **Réserves de S-29** : R1 (une validation accompagnée d'un commentaire est expliquée partout, pas seulement dans Livraison), R2 (`retours-NN.md` après un plan rejeté), R3 (défaut compté deux fois), R4 (commentaire de « Repartir du code actuel » repris).
8. **Réserves de #42** : R1 à R4 (textes, journal écrit à tort, arrêt de gitleaks à l'annulation, documentation de la rotation de clé).
9. **DP-1 et DP-3** : `docs/DEVELOPPEMENT.md` décrit la mise à jour et l'exploitation d'un poste, avec des résultats attendus exacts.
10. **Inventaire** : relire tous les défauts des tableaux de `rapports/26-pilote-reel.md` et vérifier sur le code de `main` que chacun est corrigé. Corriger ceux qui restent (y compris D-P3-2 pour le développement), ou les reporter avec une raison. Tableau complet dans le rapport.
11. Scénario de bout en bout simulé ajouté : livraison avec retours, plan différentiel, session bloquée par son périmètre puis autorisée, livraison 2, clôture ; toutes les notifications sont reçues.
12. Rapport `rapports/correction-essai-livraison.md` : chaque défaut corrigé (avec test) ou reporté (avec raison).

## Contraintes

- Toute commande de workflow ajoutée, retirée ou déplacée passe par `workflow.patched`, avec rejeu d'historiques produits par le code de `main`, **attentes longues comprises** (défaut B4 de #42), et au moins une reprise réelle ancien worker → nouveau worker : un projet réel attend sur le poste du porteur.
- « Ne pas réinventer » : Temporal et les bibliothèques en place. Aucun test désactivé, ignoré ni affaibli.
- La session 30 avance en parallèle : lui laisser l'encart Budget, l'écran Coûts, les quotas et le test des accès. Migration Alembic : intégrer `main` avant de terminer et renuméroter si besoin.

## Hors périmètre

- DP-2, DP-10 et les quotas (session 30) ; déploiement (session 27).
