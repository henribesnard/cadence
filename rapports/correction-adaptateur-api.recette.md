# Rapport de recette — Correction transverse « adaptateur transmis par l'API » (S-22, S-26)

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-adaptateur-api.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-21 |
| Agent | Claude Code (agent de recette, n'a pas développé la correction) |
| Environnement | `CLOUD` (dockerd lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/correction-adaptateur-api` |
| Commit de départ | `d27010a` (`main`, ouverture de la passe) |
| Dernier commit recetté | `7013182` |
| PR | #34 |
| Durée approximative | 1 h 30 (hors interruption par la limite d'usage) |

## État à la fin de la session

**VALIDÉE AVEC RÉSERVES.** Le défaut bloquant de S-26 (passe 2) est corrigé : un projet créé, planifié et approuvé par l'API choisit ses agents dans le catalogue de l'organisation, jamais `simule-*`. Le worker de production qui enregistre encore l'agent simulé **ne bloque pas** la passe 3 de S-26 (analyse au § « Point critique ») ; il reste une réserve à traiter.

## Point critique : l'agent simulé du worker de production bloque-t-il S-26 ?

**Non, pas dans la configuration de S-26.** Analyse du code et essais :

1. `pilotage/worker.py` enregistre toujours `AdaptateurSimule(FauxDepot())`, en plus du moteur neutre et des CLI configurées. Mais avec GitHub actif, **toutes** les activités de dépôt (planification, contrôles, escalades, livraison) passent par `depots_github` : le faux dépôt n'est atteint que par l'adaptateur `simule` lui-même.
2. L'adaptateur d'une passe est celui du **modèle choisi** (`choix.adaptateur`, `planification.py` et `session.py`). Avec `CATALOGUE_ORGANISATION`, la sélection ne lit que la table `agent` de l'organisation (`activites_selection.py`). L'adaptateur `simule` ne peut donc être choisi que si le catalogue de l'organisation contient une ligne `adaptateur = simule`.
3. Le catalogue de S-26 est construit par `cadence-catalogue construire` (rapport S-26, passe 2 : 4 modèles). `catalogue/construction.py` ne produit que `moteur_neutre` (clés d'API), `vibe` ou `claude_code` (abonnements) : jamais `simule`. Seul `cadence-demo` (`persistance/demo.py`) en insère.
4. Essai hors dépôt (fichier temporaire supprimé, non commité) : le test de contre-épreuve rejoué avec un worker qui enregistre **à la fois** l'adaptateur réel et `AdaptateurSimule`, comme en production : réussi, aucune passe ni `modele.choisi` en `simule`.
5. Essai hors dépôt : catalogue vide, projet mené par l'API, worker avec `simule` enregistré : la planification ouvre une escalade, aucune passe, aucun `modele.choisi`, l'agent simulé n'est jamais appelé.

**Conditions pour la passe 3 de S-26** (à vérifier par son agent, pas des défauts de cette PR) :

- aucune ligne `agent` avec `adaptateur = 'simule'` dans l'organisation du pilote (ne pas lancer `cadence-demo` sur cette organisation) ;
- terminer les workflows `planification-*` et `projet-*` de la passe 2, dont l'historique garde `simule`, puis relancer la planification par l'API ;
- redémarrer worker et API sur le code fusionné.

Le risque n'est pas nul hors de ces conditions : réserve R1.

## Ce qui a été fait

- Lecture du diff, de l'ADR 0018 § 9, de la spécification § 3.5 (`simule` : « Tests »).
- Préparation : `uv` 0.13.17 (version exigée par le projet), `make infra-up`, `make migrer`, gitleaks 8.30.1, osv-scanner 2.7.1 et promtool 3.13.7 téléchargés aux sommes SHA-256 de `ci.yml` (vérifiées).
- Lint, format, mypy strict ; essais ciblés ; contre-épreuve ; suite complète hors bout en bout ; scénarios de bout en bout ; essais négatifs et essais propres à la recette (ci-dessus).

## Checklist spécifique

| # | Vérification | Résultat | Comment |
| --- | --- | --- | --- |
| 1 | Source « catalogue de l'organisation » justifiée (§ 3.5, ADR 0018) et consignée (ADR 0018 § 9) | ✅ | § 3.5 réserve `simule` aux tests ; ADR 0018 § 9 ajouté ; aucune source inventée, pas de champ « adaptateur » sur le projet |
| 2 | Routes de planification et d'approbation transmettent `CATALOGUE_ORGANISATION` ; essais de contrat | ✅ | `api/routes/projets.py` ; `test_routes.py` |
| 3 | Poussée de la spécification transmet `CATALOGUE_ORGANISATION` | ✅ | `pilotage/github.py` ; `test_poussee_de_la_specification_planifie_avec_le_catalogue` (entrée relue dans l'historique Temporal) |
| 4 | Plus de défaut `"simule"` dans `pilotage/types.py` | ✅ | `grep -n '"simule"'` ne rend que la ligne 35 (`ADAPTATEUR_SIMULE`) ; `adaptateur` et `adaptateur_projet` obligatoires (7 champs) |
| 5 | Transmission planification → projet → sessions → `choisir_modele` / `etat_budget` | ✅ | lecture : `planification.py` 417, 456, 609 ; `projet.py` 409, 509 ; `session.py` 375, 536 |
| 6 | `test_adaptateur_api.py` rejoué au moins 5 fois | ✅ | 6/6 réussis (≈ 3 s chacun) |
| 7 | Contre-épreuve : `"simule"` remis dans les routes et le webhook (hors dépôt) | ✅ | **11 échecs** sur les 4 fichiers ciblés : le test de bout en bout, les 2 contrats de route, le contrat du webhook et 7 essais de `test_api_pilotage.py`. Code restauré (`git status` propre) |
| 8 | Simulation explicite dans les bancs ; aucun test désactivé ni affaibli | ✅ | `ADAPTATEUR_SIMULE` en toutes lettres (`aides/pilotage.py`, `aides/pilote_e2e.py`, `bout_en_bout/pile.py`) ; aucune assertion retirée, aucun `skip`/`xfail` ajouté dans le diff |
| 9 | Suite complète, bout en bout, CI | ✅ (réserve d'environnement) | Suite hors bout en bout : **1 587 réussis**, couverture **97,35 %** ; 30 erreurs = construction des images de passe derrière le proxy (17 bac à sable, 8 CLI d'abonnement, 5 moteur neutre ; mêmes 30 que le rapport de développement). Bout en bout : **7/8**, le 8ᵉ exige la même image (refus 429 du registre). CI de la PR 8/8 verte sur `bf289b4` ; `7013182` ne touche que le rapport |
| 10 | Aucun mécanisme maison | ✅ | seules les entrées existantes des workflows Temporal changent ; une constante et des champs obligatoires de dataclass, rien d'autre |
| 11 | Inventaire des autres `simule` exact et complet | ✅ | `grep -rn simule backend/src` refait : `worker.py`, `selection.py` (`ADAPTATEURS_SANS_ACCES`), `demo.py`, `regles.py` (catalogue simulé, voulu), `catalogue/commande.py` (évaluation réservée au simulé, voulu), `faux_depot.py` (voulu). Rien d'omis qui masque la configuration réelle |

## Essais négatifs

| Essai | Résultat |
| --- | --- |
| `EntreeProjet` / `EntreePlanification` sans `adaptateur` | ✅ refusé par mypy (champ sans défaut) et `TypeError` à la construction de la dataclass |
| Catalogue vide, projet mené par l'API | ✅ escalade, aucune passe, aucun `modele.choisi`, agent simulé jamais appelé (essai hors dépôt) |
| Plan approuvé par la route d'approbation directe | ✅ `test_approuver_le_plan_demarre_le_pilotage` vérifie `CATALOGUE_ORGANISATION` dans l'`EntreeProjet` ; il échoue à la contre-épreuve |

## Règle « ne pas réinventer »

Conforme. Aucune file, boucle de relance, table d'état ou mécanisme générique : la valeur transite par les entrées existantes des workflows Temporal. L'espion du test délègue à `AdaptateurSimule` au lieu de réécrire un agent.

## Réserves

- **R1 (avant tout usage hors pilote)** : le worker de production enregistre toujours `AdaptateurSimule` sur un `FauxDepot`, même avec GitHub actif, et `ADAPTATEURS_SANS_ACCES` laisse une ligne `simule` du catalogue échapper au contrôle d'accès et de budget. Une seule ligne `simule` dans le catalogue (par `cadence-demo` sur la mauvaise organisation) suffirait à faire « réussir » des passes dans un dépôt fictif. Ne bloque pas S-26 (§ « Point critique ») ; à corriger par une session dédiée : `simule` enregistré seulement sur configuration explicite, refusé si `github_actif` (inventaire n° 4, 5, 6 de la PR).
- **R2** : la planification et le webhook ne transmettent pas les `reglages` du projet (heure du récapitulatif) : inventaire n° 8, suite déjà proposée.
- **R3 (mineure, préexistant)** : `ROLES_ADAPTATEUR.get(…, frozenset(Role))` donne tous les rôles à un adaptateur inconnu ; `choix.adaptateur or entree.adaptateur` transmettrait `"catalogue"` comme nom d'adaptateur si un choix sans adaptateur était lancé (non observé : un choix sans candidat escalade avant).
- **R4 (outillage des essais)** : sans gitleaks ni osv-scanner sur le `PATH`, `test_adaptateur_api.py` échoue par délai dépassé (60 s) au lieu d'un message qui nomme l'outil manquant. La préparation de la fiche les exige ; diagnostic à améliorer.

## Écarts par rapport au prompt de session

Aucun. La contre-épreuve « sur l'ancien code » est rejouée en remettant `"simule"` aux trois endroits (équivalent exact de l'ancien comportement : l'ancien code n'y passait rien et le défaut valait `"simule"`). Les nouveaux essais importent `CATALOGUE_ORGANISATION`, absent de `main`, et ne peuvent pas tourner tels quels sur l'ancien `types.py`.

## Non vérifié / hypothèses

- Comportement avec un vrai moteur neutre, une vraie CLI et les vraies GitHub Apps : objet de S-26 passe 3.
- Absence de ligne `simule` dans le catalogue de l'organisation du pilote S-26 : déduite du rapport S-26 (`cadence-catalogue construire`, 4 modèles) et du code de construction, non vérifiée en base (base sur le poste du porteur).
- Le 8ᵉ scénario de bout en bout et les 30 essais à image : non rejoués ici (proxy, quota du registre Docker), verts en CI.

## Problèmes rencontrés

- `uv` 0.11 dans le conteneur ; installé 0.13.17 (exigence `>=0.13.13,<0.14` du projet).
- Session interrompue par la limite d'usage ; conteneur recyclé, dockerd et infrastructure relancés.

## Prochaine étape

Fusion de la PR #34 par l'agent de recette (CI verte, sans conflit). **S-26 peut reprendre sa passe 3** sur le poste du porteur, après : arrêt des workflows de la passe 2, redémarrage du worker et de l'API sur `main`, vérification qu'aucun agent `simule` n'est au catalogue de l'organisation. R1 à confier à une session de correction avant S-27.
