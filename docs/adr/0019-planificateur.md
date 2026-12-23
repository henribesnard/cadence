# ADR 0019 — Agent planificateur et PR [PLAN]

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 22, en attente de recette) |
| Date | 2026-12-15 |
| Date de vérification | 2026-12-15 (documentation GitHub « Webhook events and payloads », événement `pull_request_review` : action `submitted`, champ `review.state` ; SDK Temporal Python : mises à jour avec validateur, `ParentClosePolicy.ABANDON`) |
| Contexte | `spec/SPECIFICATION.md` § 1.4 (principe 3), 2.3 (phases 2 à 4), 2.6, 3.5, 3.8 ; ADR 0006 (format du plan), 0007 (workflows), 0008 (escalades), 0010 (prompts), 0012 (GitHub), 0018 (sélection) |

## Contexte

La session 22 fait produire le plan par un agent : critique de la spécification, questions au porteur, plan au format de la session 05 dans une PR `[PLAN]`, approbation par le porteur avant toute exécution. La règle « Ne pas réinventer » impose de réutiliser Temporal, `PasseWorkflow` (S-06, S-17), la sélection des modèles (S-21), les adaptateurs (S-19, S-20), `EscaladeWorkflow` (S-07), la validation du plan (S-05), l'import en base (S-05) et la fusion GitHub (S-14).

## Décisions

### 1. Un workflow Temporal, `PlanificationWorkflow`

Identifiant `planification-{projet}` (une planification à la fois par projet). Il enchaîne : ouverture du plan `EN_PREPARATION`, passe de **critique**, escalades des questions bloquantes et **suspension** (`workflow.wait_condition` jusqu'aux signaux `escalade_resolue`), passe de **plan**, contrôle, proposition, attente de l'approbation (mise à jour `approuver`). Aucune boucle de relance, file ni table d'état écrite à la main : les attentes sont celles de Temporal.

### 2. Deux passes du planificateur, par `PasseWorkflow`

La passe de planification est une passe ordinaire : même `PasseWorkflow` (prompt rendu et versionné, clé de passerelle, suivi, délai, plafond, coût). Nouveau type de passe `PLANIFICATION`, rattaché au **plan** et non à une session : migration 0009, chaînée sur la 0008 de S-13 (`passe.session_id` nullable, `passe.plan_id`, contrainte `ck_passe_rattachement`). Les contrôles après passe de S-16 ne s'appliquent pas à elle : son contrôle propre est celui du plan (décision 4). Le type est exclu de la machine à états des sessions (`TYPES_PASSE_SESSION`).

Le gabarit `prompts/planification.md.j2` a deux étapes (`critique`, `plan`). Le modèle est choisi par `domaine.selection` (rôle `PLANIFICATION` : meilleur niveau disponible, S-21) ; le catalogue simulé a un planificateur `simule-planificateur`.

**La PR du plan** (DP-6) : les gabarits de planification reçoivent la même consigne GitHub que ceux de session (outils de l'image, jeton d'App). Si le plan complet est poussé **par cette passe** sans PR, l'Orchestrateur ouvre la PR `[PLAN]` lui-même, sans nouvelle passe. Une question de l'agent est alors écartée seulement si elle porte sur un accès ou sur l'ouverture de la PR ; une question de produit est toujours posée. La branche du plan part de `main`, qui porte déjà le plan en vigueur : le plan n'est récupéré que si la passe a poussé des fichiers du plan et s'il change quelque chose ; sinon la question est posée (B1 de la recette n° 1). Ce que le planificateur signale est toujours montré avec le plan, et un plan identique au plan en vigueur est annoncé comme tel. Refus de GitHub : escalade avec le motif, « réessayer » ne relance que l'ouverture. Commandes nouvelles derrière `workflow.patched`.

### 3. Rapport de critique structuré : `sessions/critique.yaml`

Un **besoin humain** déclaré par le planificateur dans son compte rendu suit le même chemin qu'une passe de session : escalade, suspension, puis la décision consignée (RG-11) est remise à chaque passe suivante par `EntreePasse.decisions` et rendue dans la section « Décisions consignées » du prompt (correction n° 1, D1).

Le planificateur écrit sa critique en YAML sur la branche du plan (`plan/vN`) : `manques`, `contradictions`, `hypotheses`, `questions` (`code`, `texte`, `bloquante`, `options` et `recommandation` si bloquante, `hypothese` sinon). Il est validé par un schéma Pydantic strict (`fichiers_plan.lire_critique`). Ce sont les questions **lues dans ce fichier** qui deviennent des escalades (catégorie Décision produit), pas une décision du modèle. Les réponses consignées (RG-11) et les hypothèses sont transmises à la passe de plan dans son prompt.

### 4. Contrôle déterministe avant proposition et avant approbation

`fichiers_plan.verifier_plan_propose` = format et graphe **acyclique** de la session 05 (`lire_plan_fichiers`, la lecture en mémoire de `lire_plan`) + **testabilité** (`domaine.planification.controler_testabilite`) :

- un critère compte au moins trois mots ;
- un qualificatif vague (`rapide`, `intuitif`, `robuste`…, liste `TERMES_VAGUES`) n'est admis qu'avec un nombre, un élément entre accents graves ou un verbe de résultat observable (`MARQUEURS_VERIFIABLES`) ;
- chaque fichier de recette porte au moins une vérification (`- [ ] …` ou ligne de tableau numérotée).

Un plan refusé n'est **jamais proposé** : il reste `EN_PREPARATION` avec ses erreurs, la PR n'est pas passée prête, et une escalade technique propose de relancer le planificateur (avec la liste des erreurs dans le prompt) ou d'abandonner. Le contrôle est **refait à l'approbation** sur la tête actuelle de la PR (le porteur a pu la modifier) ; la fusion exige cette tête vérifiée (`sha`, S-14).

La règle de testabilité est une heuristique : elle écarte les critères manifestement invérifiables, elle ne prouve pas qu'un critère l'est. La recette de chaque session reste le juge final.

### 5. Approbation : une seule porte, trois entrées

La mise à jour Temporal `approuver` (validateur : refus tant qu'aucun plan n'est proposé ; idempotente) est appelée par :

- l'écran « Critique et approbation du plan » via `POST /projets/{id}/plan/approuver` ;
- une revue « Approve » sur la PR `plan/vN`, par un auteur de la liste blanche (webhook `pull_request_review`, action `submitted`, `review.state` = `approved`, comparaison insensible à la casse) ;
- la réponse « Approuver » à l'escalade Validation du plan ouverte à la proposition (elle sert aussi de notification au porteur).

Une revue porte la branche de sa PR : seule celle du plan proposé (`plan/vN` courant) est admise, une revue sur la PR d'une version plus ancienne est refusée (D2). Une approbation par l'escalade refusée (plan modifié devenu invalide) rouvre une escalade Validation du plan qui donne le motif (D4).

Elle fusionne la PR, importe le plan en base (`import_plan.importer_plan`, sessions `PLANIFIEE`) lu **au commit de la fusion** (`sha_fusion`) : exactement le contenu vérifié, même si la branche est modifiée ou supprimée ensuite (D3), passe le plan `APPROUVE` et le projet `EXECUTION`, puis démarre `ProjetWorkflow` comme enfant `ParentClosePolicy.ABANDON` (le pilotage survit à la fin de la planification). Un plan importé à la main (sans planification en cours) reste approuvable par l'API, après un contrôle d'acyclicité des dépendances en base.

### 6. Garde de lancement

`ProjetWorkflow` commence par l'activité `plan_approuve` (`domaine.planification.verifier_lancement`) : sans plan `APPROUVE`, erreur non relançable, aucune session démarrée. Le banc d'essai du pilotage pose désormais un plan approuvé pour ses projets jouets.

## Conséquences

- Le planificateur simulé (`adaptateurs/simule_planification.py`) lit une spécification d'exemple à convention fixe (`## En — titre`, `Dépend de :`, `Critère :`) ; il sert aux essais, pas à la production.
- Suites : contrôles après passe (gitleaks) sur la PR `[PLAN]` ; mode différentiel (session 23) ; affichage des passes de planification dans les écrans de coûts.
