# Rapport de fin de session — Correction transverse « adaptateur transmis par l'API » (S-22, S-26)

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-adaptateur-api.md` |
| Type | Correction transverse (passe 1) |
| Date | 2026-12-21 |
| Agent | Claude Code (cloud) |
| Environnement | `CLOUD` : démon Docker lancé à la main ; uv 0.13.13 installé par pip (l'image fournit la 0.11) ; gitleaks 8.30.1, osv-scanner 2.7.1 et promtool 3.13.7 installés hors dépôt, sommes SHA-256 de la CI vérifiées |
| Secrets utilisés | aucun |
| Branche | `session/correction-adaptateur-api` |
| Commit de départ | `c905fc1` (`main`, ouverture de la passe dans `ROADMAP.md`) |
| Dernier commit | voir la PR #34 |
| PR | #34 |
| Durée approximative | 2 h 30 |

## État à la fin de la session

Terminé et prêt pour la recette. Un projet mené par l'API, ou relancé par la poussée de sa spécification, choisit désormais ses agents dans le catalogue de l'organisation. `simule` n'est plus jamais une valeur par défaut.

## Ce qui a été fait

### 1. Source de l'adaptateur

**Constat confirmé.** `lancer_planification` et `approuver_plan` (`api/routes/projets.py`) ne renseignaient pas `adaptateur`. La valeur par défaut `"simule"` des dataclasses de `pilotage/types.py` s'appliquait donc. `ActivitesSelection._catalogue_et_session` lisait alors `catalogue_simule()` au lieu de la table `agent`. Il en est sorti `simule-planificateur` sur le pilote S-26.

Le même défaut touchait un **troisième chemin** : la poussée de la spécification sur `main` (`pilotage/github.py`, webhook, signal-with-start de `PlanificationWorkflow`, session 23) construisait aussi `EntreePlanification` sans adaptateur.

**Source retenue : le catalogue de l'organisation** (table `agent`). Raisons, tirées des textes :

- `spec/SPECIFICATION.md` § 3.5 : l'adaptateur `simule` sert aux « Tests ».
- ADR 0018, Conséquences : « `simule` pour les tests et la démonstration […]. Toute autre valeur fait lire le catalogue de l'organisation, et l'adaptateur de chaque passe devient celui du modèle choisi. »
- Les accès déclarés du projet filtrent déjà ce catalogue (ADR 0018 § 5 et 5 bis : un modèle sans accès est écarté, motif `SANS_ACCES`). Ils ne sont donc pas une seconde source.
- Aucun texte ne prévoit d'adaptateur propre à un projet. En ajouter un aurait créé une colonne et une seconde source de vérité, ce qui serait une invention.

La valeur transmise est la constante `CATALOGUE_ORGANISATION = "catalogue"`, la valeur que les essais de la session 21 (`test_selection.py`) employaient déjà. `ADAPTATEUR_SIMULE = "simule"` nomme l'autre valeur. La décision est consignée dans l'ADR 0018 (§ 9, et puce corrigée des Conséquences).

### 2. Transmission de bout en bout (Temporal, mécanismes existants)

- **API** : les deux routes transmettent `adaptateur=CATALOGUE_ORGANISATION`.
- **Webhook** : `ActivitesGitHub` (poussée de `spec/`) transmet la même valeur.
- **Workflows** : rien à ajouter. `PlanificationWorkflow` transmet `entree.adaptateur` à `choisir_modele` (`adaptateur_projet`) et au `ProjetWorkflow` enfant. Le `ProjetWorkflow` le passe à chaque `SessionWorkflow` et à `etat_budget`. La session le passe à `choisir_modele`, et la passe reçoit l'adaptateur du modèle choisi. Un seul ajustement : `LectureBudget` dans `ProjetWorkflow` reçoit `adaptateur_projet=` par nom (le champ est devenu nommé seulement).

### 3. `simule` réservé aux tests et à la démonstration explicite

- Plus aucune valeur par défaut `"simule"` dans `pilotage/types.py`. `adaptateur` est obligatoire dans `EntreePlanification`, `EntreeProjet`, `EntreeSession` et `EntreePasse`. `CloturePasse.adaptateur` et `adaptateur_projet` (`DemandeSelection`, `LectureBudget`) sont obligatoires et nommés (`field(kw_only=True)`, car ils suivent des champs à défaut). Un appelant qui oublie la valeur est refusé par mypy et lève `TypeError` à l'exécution : il ne bascule plus en silence sur les agents simulés.
- `activites_selection` compare à `ADAPTATEUR_SIMULE` au lieu d'une chaîne en dur.
- Essais : les bancs qui simulent le disent en toutes lettres.
  - `Banc.planifier` et `Banc.demarrer` prennent un paramètre `adaptateur` qui vaut `ADAPTATEUR_SIMULE`.
  - `PiloteBoutEnBout` (S-24) et `PiloteEssai` (`test_api_pilotage.py`) **vérifient** que l'API a transmis `CATALOGUE_ORGANISATION`, puis le remplacent explicitement par `ADAPTATEUR_SIMULE` : le catalogue de leur organisation est vide.
  - Les cinq constructions directes des essais d'intégration ajoutent la valeur.
- Démonstration : `cadence-demo` déclare ses agents (`adaptateur="simule"`) **dans le catalogue de l'organisation**. Elle passe donc par la même source que la production, sans changement.

### 4. Essais (échouent sur le code d'avant)

| Essai | Ce qu'il vérifie |
| --- | --- |
| `tests/integration/api/test_routes.py::test_lancer_la_planification_exige_une_specification` | `EntreePlanification.adaptateur == CATALOGUE_ORGANISATION` |
| `tests/integration/api/test_routes.py::test_approuver_le_plan_demarre_le_pilotage` | `EntreeProjet.adaptateur == CATALOGUE_ORGANISATION` (approbation hors planification) |
| `tests/integration/pilotage/test_github.py::test_poussee_de_la_specification_planifie_avec_le_catalogue` | sans planification en cours, la poussée démarre `PlanificationWorkflow`, dont l'entrée, relue dans l'**historique Temporal** (`fetch_history`, décodée par le convertisseur du client), porte `CATALOGUE_ORGANISATION` |
| `tests/integration/pilotage/test_adaptateur_api.py::test_projet_cree_par_l_api_n_utilise_jamais_les_agents_simules` | **contre-épreuve de bout en bout**, détaillée ci-dessous |

La contre-épreuve s'exécute sur Temporal en temps simulé, avec une base réelle et le `PiloteTemporal` de production, sans substitution de l'adaptateur.

- Le projet est créé par `POST /projets`, sa spécification déclarée par l'API, puis l'essai lance `POST …/planification`, attend le plan proposé et appelle `POST …/plan/approuver`.
- Le catalogue est « réel » : deux modèles servis par `moteur_neutre`, chacun rattaché à un accès du projet. Le moteur neutre est remplacé par un **espion du même nom**, qui note chaque ordre reçu et délègue à l'agent simulé, seul moyen d'aller au bout sans fournisseur.
- Vérifications :
  - des passes de planification, de développement et de recette sont toutes reçues par l'espion, avec un modèle du catalogue ;
  - chaque passe en base est une passe de l'espion ;
  - tous les `modele.choisi` portent l'adaptateur `moteur_neutre`, et aucun un modèle `simule-*`.

Le scénario couvre aussi le changement d'agent après deux échecs (RG-06), au sein du catalogue.

**Contre-épreuve exécutée** : `CATALOGUE_ORGANISATION` remplacé par `"simule"` dans les deux routes et dans le webhook, hors commit. **11 essais échouent** :

- les 2 essais de contrat des routes ;
- l'essai du webhook ;
- l'essai de bout en bout. Sans le contrôle intermédiaire de l'entrée, il expire aussi : l'espion ne reçoit aucune passe, car la planification part sur `simule-planificateur` ;
- les 7 essais de `test_api_pilotage.py`, dont le pilote vérifie le contrat de l'API.

Fichiers rétablis ensuite (`git status` propre).

### 5. Inventaire des autres valeurs `simule` qui masqueraient la configuration réelle

Recherche : `grep -rn simule backend/src web/src config .env.example`, et lecture des appelants des dataclasses d'entrée.

| # | Endroit | Risque | Suite |
| --- | --- | --- | --- |
| 1 | `pilotage/types.py` : 7 champs `adaptateur` / `adaptateur_projet` à `"simule"` par défaut | cause du défaut | **corrigé** (obligatoires) |
| 2 | `api/routes/projets.py` : planification et approbation | défaut constaté sur S-26 | **corrigé** |
| 3 | `pilotage/github.py` : poussée de la spécification | même défaut, par le webhook | **corrigé** |
| 4 | `pilotage/worker.py` : le worker de production enregistre **toujours** `AdaptateurSimule`, branché sur un `FauxDepot` en mémoire, même quand GitHub est actif | une ligne `agent` d'adaptateur `simule` dans le catalogue d'une organisation réelle ferait « réussir » des passes qui n'écrivent que dans un dépôt fictif | proposé : n'enregistrer l'agent simulé que sur configuration explicite (ou le refuser quand GitHub est actif) |
| 5 | `domaine/selection.py` : `ADAPTATEURS_SANS_ACCES` contient `simule` | une telle ligne échappe au contrôle d'accès et de budget (ADR 0018 § 5) ; aggrave le n° 4 | à traiter avec le n° 4 |
| 6 | `persistance/demo.py` (`cadence-demo`) : insère deux agents `simule` dans le catalogue de l'organisation configurée | lancé par erreur sur l'organisation de production, il y introduit des agents simulés de niveau 2 et 3 que la sélection peut retenir | proposé : refuser si l'organisation a déjà un catalogue réel, ou exiger une organisation de démonstration |
| 7 | `activites_selection.ROLES_ADAPTATEUR.get(adaptateur, frozenset(Role))` | un adaptateur inconnu (dont `simule`) reçoit tous les rôles : défaut permissif | mineur, à noter |
| 8 | Même motif sans `simule` : `lancer_planification` et le webhook ne transmettent pas `reglages` (`heure_recapitulatif`), alors que l'approbation directe le fait. Un projet démarré par la planification prend l'heure par défaut (08:00) jusqu'au premier signal `reglages_modifies` | réglage du porteur masqué par une valeur par défaut | proposé : construire `Reglages` depuis le projet dans les trois chemins |
| 9 | `tests/aides/pilotage.py` (`Banc`), `PiloteBoutEnBout`, `PiloteEssai` | essais seulement, choix désormais explicite | sans objet |
| 10 | `catalogue/commande.py` (`cadence-catalogue evaluer`), `config/grille-tarifaire.yaml`, `web/src/donnees` | évaluation limitée au simulé (documentée, S-21), tarifs nuls des agents simulés, libellé d'affichage | sans objet |

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Les routes transmettent `CATALOGUE_ORGANISATION` | ✅ | `test_routes.py` (2 essais) |
| La poussée de la spécification aussi | ✅ | `test_github.py::test_poussee_de_la_specification_planifie_avec_le_catalogue` |
| Contre-épreuve de bout en bout, aucun `simule-*` | ✅ | `test_adaptateur_api.py`, 6 exécutions sur 6 réussies ; 11 échecs avec l'ancien comportement |
| Plus de valeur par défaut `simule` | ✅ | `grep -n '"simule"' backend/src/cadence/pilotage/types.py` → seule la constante ; mypy |
| Suite complète et bout en bout verts ; CI | ✅ (local), CI : voir la PR | voir « Résultats » |
| Inventaire | ✅ | § 5 ci-dessus, repris dans la PR |
| Temporal et briques existantes ; aucun test désactivé | ✅ | aucun mécanisme ajouté ; aucun `skip` ; les essais existants n'ont été modifiés que pour choisir `simule` explicitement |

Résultats :

- **CI de la PR : 8/8 verte** sur `bf289b4` (ruff, mypy, pytest, gitleaks, web, web-api, integration, bout-en-bout). Au premier passage, le job `bout-en-bout` a échoué dans `test_succes` : le projet était mené à ses cinq fusions, puis la vérification du bac à sable a échoué. Le script du conteneur a levé une exception réseau en joignant le faux domaine autorisé par le proxy (réponse sans `statut`, délai de 10 s), ce qui est sans lien avec ce diff. Le job est vert sur `main` et a été relancé une fois (« re-run failed jobs ») : vert.
- `ruff check`, `ruff format --check`, `mypy` (259 fichiers) : sans erreur.
- Unitaires : 1 326 réussis.
- Suite backend hors bout en bout : 1 580 réussis et couverture totale de 97 %. Les 7 échecs de `test_api_pilotage.py` venaient de la première exécution, avant le commit `b90624b` : 8/8 après. Les 30 erreurs sont toutes la construction des images de passe (`cadence-passe-python`, `-vibe`, `-openhands` : `apt-get` échoue dans `docker build` derrière le proxy du conteneur cloud). C'est la limite déjà relevée par la recette S-24 et la correction RG-12, sans lien avec ce diff : ces essais tournent dans le job `integration` de la CI.
- Scénarios de bout en bout (`tests/bout_en_bout`, pile réelle, API par `PiloteBoutEnBout`) : 7 sur 8 réussis. Le 8ᵉ, `test_succes`, exige la même image `cadence-passe-python` (même limite qu'au rapport de la correction RG-12) ; il tourne dans le job `bout-en-bout` de la CI. Les 7 scénarios vérifient au passage que l'API transmet `CATALOGUE_ORGANISATION` (assertion de `PiloteBoutEnBout`).

## Écarts par rapport au prompt de session

- Le prompt citait deux routes ; un troisième chemin (webhook de la spécification) avait le même défaut et est corrigé, car il relève directement de la transmission de l'adaptateur.
- Le défaut voisin sur `reglages` (inventaire n° 8) n'est **pas** corrigé : il ne touche pas l'adaptateur et devient une suite.

## Non vérifié / hypothèses

- Comportement avec un vrai moteur neutre ou une vraie CLI : l'espion porte le nom `moteur_neutre` mais délègue à l'agent simulé. La passe 3 de S-26 le vérifiera sur le poste du porteur.
- Les workflows déjà lancés avec l'ancienne entrée (sur le poste du porteur) gardent `simule` dans leur historique. Il faut les terminer et relancer la planification après la fusion. Aucun essai de reprise d'un historique antérieur n'a été fait. La forme sérialisée est inchangée : mêmes champs, seul le défaut disparaît.

## Problèmes rencontrés

- uv 0.11 dans l'image, le projet exige 0.13.13 : installé par pip.
- Démon Docker arrêté au démarrage : lancé à la main.
- gitleaks, osv-scanner et promtool absents : la contre-épreuve échouait d'abord sur le contrôle « secrets » (trois échecs techniques, escalade RG-06). Outils installés hors dépôt, sommes de la CI vérifiées.
- `PiloteEssai` (`test_api_pilotage.py`) comptait sur le défaut `simule` : rendu explicite, avec vérification du contrat de l'API.

## Suites proposées

- Inventaire n° 4 et 5 : ne pas enregistrer l'agent simulé dans le worker de production sans configuration explicite, ou le refuser quand GitHub est actif.
- Inventaire n° 6 : protéger `cadence-demo` contre une organisation qui a déjà un catalogue réel.
- Inventaire n° 8 : transmettre les `Reglages` du projet (heure du récapitulatif) depuis la planification et le webhook.
- S-26, passe 3 : terminer les workflows de planification et de projet lancés lors de la passe 2, puis relancer par l'API.

## Prochaine étape

Lancer la recette dans une nouvelle session (`CLOUD`, Docker requis) :

> Récupère la branche de la PR #34 (`git fetch origin && git checkout session/correction-adaptateur-api && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/correction-adaptateur-api.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/correction-adaptateur-api.recette.md`, et fusionne la PR si tu la valides.
