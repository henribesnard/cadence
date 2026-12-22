# Session 29 — Clôture d'un projet : tag, guide de test, retours et itérations

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 26, correction transverse passe 5 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/29-cloture-projet` |
| Recette | `sessions/29-cloture-projet.recette.md` |

## Objectif

Quand le plan est entièrement exécuté, Cadence le dit, propose un tag, guide le porteur dans ses essais, attend ses retours et les transforme en itération.

## Constat

À la fin du pilote, `ProjetWorkflow` journalise `projet.termine` et s'arrête, mais le projet reste en `EXECUTION` et l'interface affiche « Projet en cours ». Les états `RECETTE_FINALE`, `EN_VALIDATION` et `CLOTURE` et la catégorie d'escalade « Livraison » existent, sans être utilisés de bout en bout.

## Entrées

- `spec/SPECIFICATION.md` § 2.3 (étapes 6 et 7, changement de spécification), § 2.6 (« Livraison »), § 4.4
- ADR 0007 (workflows), 0012 (GitHub), 0019 (planificateur), 0021 (planification différentielle)

## Livrables

1. **État visible** : plan exécuté → le projet quitte « en cours » partout (en-tête, vue d'ensemble, liste des projets), avec un état clair et l'action attendue du porteur. Plus aucun lancement ne s'affiche comme actif s'il n'y a rien à lancer.
2. **Recette finale** (§ 2.3, étape 6) sur `main` ; ses défauts deviennent des sessions de correction.
3. **Rapport final** : couverture de la spécification, sessions, coûts et consommations, réserves ouvertes, éléments « non vérifié ».
4. **Tag** : nom proposé (versionnage sémantique, selon les tags existants), modifiable et contrôlé, posé par l'Orchestrateur sur le commit livré, seulement après accord du porteur et avec une CI verte. Un tag existant n'est jamais déplacé ni supprimé.
5. **Guide de test** : pour chaque fonctionnalité livrée, que faire, avec quelles commandes, et quoi constater. Il s'appuie sur la spécification et le dépôt, sans rien inventer, et s'affiche dans l'interface avec une case par point (conforme, défaut, non testé).
6. **Retours** : le porteur valide (`CLOTURE`), ou saisit des défauts et des améliorations. L'attente est sans limite de durée (relances de § 2.6), jamais une validation par silence.
7. **Itération** : les retours sont consignés dans le dépôt, puis passent par la **planification différentielle existante** (S-23) et l'approbation du plan. Les sessions fusionnées ne changent pas, la numérotation continue. À la fin : nouvelle clôture, nouveau tag.
8. **Projets déjà terminés** : un projet dont le `ProjetWorkflow` s'est achevé avant cette session (cas de « Carnet de notes ») peut entrer en clôture depuis l'interface, sans être recréé.
9. ADR, tests, scénario de bout en bout (plan exécuté → tag → un défaut et une amélioration → itération → nouveau tag → clôture), et procédure d'essai sur le poste du porteur à la fin du rapport.

## Contraintes

- « Ne pas réinventer » : attentes et signaux Temporal, escalades, planification différentielle et client GitHub existants.
- `workflow.patched` et tests de rejeu pour tout changement d'un workflow existant.
- Interface professionnelle, intuitive et moderne, conforme à la charte ; textes en français simple, compréhensibles sans connaître Cadence.
- Permissions GitHub : vérifier à la source celles qu'exige la pose d'un tag. Aucune permission nouvelle sans la signaler au porteur.

## Hors périmètre

- Publication d'un paquet, déploiement du produit, GitHub Releases.
- Quotas par accès.

## Critères d'acceptation

- [ ] Un projet au plan entièrement exécuté n'est plus affiché « en cours »
- [ ] Le tag choisi par le porteur est posé sur le bon commit, une seule fois, même si l'activité est rejouée
- [ ] Le guide de test couvre chaque fonctionnalité livrée
- [ ] Un retour produit une itération approuvée par le porteur, puis une nouvelle clôture
- [ ] Un projet terminé avant cette session peut entrer en clôture
- [ ] CI verte ; rapport `rapports/29-cloture-projet.md` poussé
