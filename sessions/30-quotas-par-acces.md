# Session 30 — Quotas et consommation par accès et par modèle

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 08, 13, 20, 21, 29 |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/30-quotas-par-acces` |
| Recette | `sessions/30-quotas-par-acces.recette.md` |

## Objectif

Le porteur voit ce que chaque accès consomme réellement, choisit quand s'arrêter, et Cadence reprend seule à la bonne heure.

## Entrées

- `rapports/26-pilote-reel.md`, section « Exigences du porteur sur les quotas » : les cinq exigences, l'existant et l'écart. **Elles font foi.**
- `rapports/29-essai-poste.md` sur la branche `session/29-essai-poste` : DP-2 et DP-10, mesures réelles de consommation.
- `spec/SPECIFICATION.md` § 3.9, 4.4, RG-07 ; ADR 0011, 0015, 0017, 0018 ; `docs/DESIGN.md`.
- Documentation officielle à jour de Claude Code et de Vibe : ce que chaque CLI publie vraiment sur la consommation, les limites et l'heure de réinitialisation. À citer dans l'ADR.

## Livrables

1. **Un mode par accès** : pourcentage pour un abonnement, montant pour une clé à l'usage. Ne jamais inventer un pourcentage : s'il n'est pas publié par le fournisseur, il est calculé sur une allocation que le porteur déclare ou étalonne, et l'écran dit « estimé » avec sa source.
2. **Seuil d'arrêt réglable** par accès, distinct de la limite et des seuils d'alerte ; un accès arrêté n'arrête pas les autres, et la sélection de modèle en tient compte.
3. **Fenêtres** : 5 h glissantes, hebdomadaire, mensuelle, ancrables sur la date de renouvellement du forfait ; plusieurs fenêtres par accès. Reprise automatique, heure de reprise affichée, événements d'arrêt et de reprise au Journal.
4. **L'heure annoncée par le fournisseur passe avant la règle configurée** quand la CLI officielle la publie ; message illisible → règle configurée, jamais une erreur.
5. **Suivi et limite par modèle** à l'intérieur d'un accès, en plus de l'accès.
6. **DP-10** : l'encart Budget de la Vue d'ensemble et l'écran Coûts montrent une jauge par accès (unité, consommé, seuil, limite, réinitialisation) ; les euros n'occupent la place principale que s'ils servent. Une consommation non mesurée est dite « non mesurée », jamais 0.
7. **DP-2** : dans Réglages, test volontaire d'un accès par abonnement par un appel minimal de la CLI officielle dans son image, avec consommation annoncée avant et enregistrée. Aucun autre usage du jeton d'abonnement.
8. Réglages : formulaire simple, valeurs de départ raisonnables, aide courte à chaque champ ; quotas existants repris par la migration sans perte ni changement d'effet.
9. Spécification, ADR 0011 et `docs/DEVELOPPEMENT.md` à jour ; rapport `rapports/30-quotas-par-acces.md`.

## Critères d'acceptation

1. Un abonnement réglé à 80 % s'arrête à 80 %, laisse travailler les autres accès et reprend seul à l'heure affichée, sans action du porteur.
2. Une heure de réinitialisation annoncée par la CLI remplace la règle configurée ; testée sur des messages réels documentés, fuseaux et changement d'heure compris.
3. Une limite sur un modèle n'arrête pas les autres modèles du même accès.
4. RG-07 inchangée pour les clés à l'usage : le montant fixé n'est jamais dépassé par un lancement.
5. Les quotas du poste du porteur (30 `usd_cli` par semaine, 50 millions de `jetons` par mois, 15 € par mois) gardent le même effet après migration.
6. Le test d'un abonnement distingue clé valide, clé refusée, quota épuisé et service injoignable, sans afficher ni journaliser de secret.
7. Parcours Réglages, Vue d'ensemble et Coûts couverts par Playwright, à 1 280 px et sur mobile.

## Contraintes

- Toute commande de workflow ajoutée, retirée ou déplacée passe par `workflow.patched`, avec rejeu d'historiques de `main`, attentes longues comprises.
- « Ne pas réinventer » : Temporal, LiteLLM et les CLI officielles. Aucun appel à une adresse non documentée, aucun test affaibli.
- La correction « essai de livraison » avance en parallèle : lui laisser les escalades, notifications, planification et livraison. Migration Alembic : intégrer `main` avant de terminer et renuméroter si besoin.

## Hors périmètre

- Nouveaux fournisseurs ; facturation ; déploiement (session 27).
