# Rapport de recette — [S-30] Quotas et consommation par accès et par modèle

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/30-quotas-par-acces.recette.md` |
| Type | Recette n° 1 |
| PR | #43 |
| Commit recetté | `d2aae54` |
| Commit de `main` comparé | `0eba99b` (code), `6feaa48` (conflits) |
| Date | 2026-12-23 |
| Environnement | `CLOUD`, Docker |
| Secrets utilisés | aucun |
| Agent de recette | Claude Code, session distincte de celle du développement : oui |
| Durée approximative | 50 min d'essais, puis une interruption de près de 3 h (limite d'usage) avant la rédaction |
| **Verdict** | **`REFUSÉE`** |

## État à la fin de la session

Recette **REFUSÉE** : un accès arrêté à son seuil lance encore des passes de planification (D1), et l'écran attribue à tort à Mistral une limite qui vient d'un choix de Cadence (D3). Le reste est conforme, y compris la migration et la reprise réelle d'un projet en attente.

## Commandes rejouées

```text
backend  ruff, format, mypy (309 fichiers), import-linter     verts
         tests unitaires                                      1 685 réussis
         intégration API et racine                            155 réussis
         quotas, budgets, sélection, reprise                  27 réussis
         clôture, planification, contrôles, escalades         61 réussis
         rejeu d'historiques, outils réels, bac à sable       60 réussis
         CLI d'abonnement (images et proxy réels, CLI simulée) 13 réussis
web      lint, typage, tests unitaires, build                 verts
         test:e2e                                             122 réussis
         test:e2e:api                                         les 89 vus réussis, en deux lancements (*)
gitleaks commits de la PR                                     aucune fuite
CI       d2aae54                                              8 travaux sur 8 verts
```

(*) Le premier lancement a été coupé par le délai de ma commande après 75 réussites, sans échec. Les fichiers 5b, 6 et 7 ont été relancés seuls : 16 réussites.

Essais propres à la recette, hors dépôt :

- deux essais de planification sur un accès arrêté, sur Temporal et PostgreSQL (D1) ;
- une reprise réelle : worker de `main`, migration 0013, puis worker de la PR, sur un vrai serveur Temporal, avec cinq projets en attente ;
- une série de cas limites sur les fenêtres et les messages de réinitialisation.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 08, 13, 20, 21, 29. |
| Périmètre respecté | ✅ | Ni `ROADMAP.md` ni `README.md` modifiés. P2-9 ajouté en cours de session, déclaré. |
| CI verte, tests rejoués | ✅ | Voir ci-dessus et « Non vérifié ». |
| Aucun test désactivé | ✅ | Aucun `skip` ni `xfail`. Les assertions modifiées suivent les changements annoncés. |
| Aucun secret | ✅ | gitleaks et recherche manuelle : clés factices de test seulement. |
| Aucune donnée réelle | ✅ | Captures en données fictives. |
| Éléments « non vérifié » listés | ✅ | Le lancement des planifications sur un accès arrêté (D1) n'y figure pas. |
| Journal de `ROADMAP.md` | ✅ | Complet. |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` ; `docs/DESIGN.md` | ✅ | Nouvelle table conforme ; axe vert, clair et sombre. |

## Checklist spécifique

| # | Vérification | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Critères d'acceptation | oui | ❌ | Critères 1 et 4 non tenus pour la planification (D1). Détail plus bas. |
| 2 | Cinq exigences du porteur | oui | ❌ | Exigence 2 (D1), exigence 3 (D2), exigence 1 (D3). Détail plus bas. |
| 3 | Arrêt et reprise | oui | ✅ pour les sessions | Passe en cours au seuil et redémarrage du worker : tests rejoués et reprise réelle. Fuseaux, changement d'heure, 2 h 30 inexistante ou double, passage d'année : corrects. Deux fenêtres atteintes : la reprise la plus tardive est retenue. Message illisible : règle configurée. Reprise annoncée dans le passé : test de la PR. |
| 4 | Migration depuis 0012 | oui | ✅ | Trois quotas du poste identiques en base avant et après, et même arrêt. Retour arrière : test de migration vert. |
| 5 | Aucun chiffre trompeur | oui | ❌ | Les sources « Publié », « Estimé » et « Non mesuré » sont distinguées, mais l'explication donnée pour Vibe est fausse (D3). Voir aussi R1 et R2. |
| 6 | Test d'un abonnement sans fuite | oui | ✅ | Tests sur l'historique Temporal, le journal et la base ; messages d'erreur fixes. |
| 7 | Rejeu, suite et CI, tests | oui | ✅ | Historiques du dépôt et quatre historiques réels de la reprise rejoués sans écart. |
| 8 | Réglage sans aide, charte, accessibilité | non | ✅ | Parcours à 1 280 px et 390 px verts, captures lisibles. |

### Critères d'acceptation

| # | Critère | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | Arrêt à 80 %, autres accès libres, reprise seule | ❌ | Tenu pour les sessions. Non tenu pour la planification (D1, reproduit) ni pour la vérification finale (D2, lu). |
| 2 | L'heure annoncée remplace la règle | ✅ | Formats de la page « Errors » de Claude Code, fuseaux et changement d'heure compris. |
| 3 | Limite par modèle | ✅ | Opus arrêté, Sonnet encore permis ; la limite commune de l'accès s'applique aux deux. |
| 4 | RG-07 pour les clés à l'usage | ❌ | 15 € consommés sur 15 € : deux passes de planification partent (D1). |
| 5 | Quotas du poste inchangés | ✅ | 30 `usd_cli` par semaine, 50 millions de `jetons` et 15 € par mois. |
| 6 | Test d'un abonnement | ✅ | Clé valide, clé refusée, quota épuisé, service injoignable, avec une CLI simulée dans l'image réelle. |
| 7 | Parcours Playwright | ✅ | 1 280 px et 390 px. |

### Les cinq exigences du porteur

| # | Exigence | Résultat | Constat |
| --- | --- | --- | --- |
| 1 | Un mode par accès | ❌ pour le texte | Pourcentage, quantité ou euros : en place. La limite de Vibe est mal expliquée à l'écran (D3). |
| 2 | Seuil d'arrêt réglable | ❌ | Réglable et respecté par les sessions, ignoré par la planification (D1). |
| 3 | Fenêtres et reprise automatique | ❌ partiel | 5 heures, semaine et mois, ancrables ; reprise à la seconde près pour les sessions. La vérification finale ne repart pas seule (D2). |
| 4 | L'heure du fournisseur d'abord | ✅ | Lue dans l'événement de Claude Code, à défaut dans son message. Vibe n'annonce pas d'heure dans les sorties que Cadence lit. |
| 5 | Suivi par accès et par modèle | ✅ | Jauges, limites et reprise propres au modèle. |

### Ce que publient les CLI

- **Claude Code** : `status`, `resets_at`, `utilization` et `rate_limit_type` sont documentés dans le SDK Agent **Python**. Le SDK TypeScript, cité par l'ADR 0011, ne documente pas `rateLimitType` (R3). `unifiedWindows` n'est documenté nulle part, comme l'annonce la PR.
- **Vibe** : la conclusion « pas de pourcentage publié » est trop large. La [documentation officielle](https://docs.mistral.ai/vibe/code/cli/commands-shortcuts) décrit `/usage` : « Show Vibe plan usage, its reset date, and agent statistics ». Le chiffre existe donc, dans la CLI interactive. Je n'ai rien trouvé de documenté pour le mode non interactif. Le paquet 3.2.3 obtient ce chiffre auprès de `console.mistral.ai`, et Cadence choisit de ne pas y envoyer la clé. Ce choix est défendable ; l'ADR et la PR l'expliquent, pas l'écran.

### Reprise réelle, ancien worker puis nouveau worker

| Projet en attente | Après la mise à jour |
| --- | --- |
| 30 `usd_cli` par semaine atteints | Reprise à la seconde près de l'heure calculée ; un arrêt et une reprise au Journal. |
| 50 millions de `jetons` par mois atteints | Aucune passe, puis reprise environ 1 s après relèvement de la limite. |
| 15 € par mois atteints | Idem. |
| Quota épuisé annoncé par la CLI | Reprise 3 min 48 s après l'heure annoncée (R4). |
| Planification en attente d'une réponse | Réponse prise en compte, plan proposé. |

Aucune erreur de non-déterminisme. Dans cet essai, les sessions finissent ensuite `BLOQUEE` parce que `gitleaks` manquait dans mon environnement d'essai : ce n'est pas un défaut de la PR. L'attente longue d'une clôture est couverte par le rejeu d'historiques, pas par cet essai.

## Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| D1 | **bloquant** | Un accès arrêté lance encore les passes de planification. `_passe` (`backend/src/cadence/pilotage/planification.py`) ne teste que `choix.modele is None` et ignore `choix.en_attente_budget`. `session.py` le traite correctement. | (a) Abonnement réglé à 80 %, relevé publié à 85 %, réinitialisation dans 3 h, puis lancer la planification. (b) Clé d'API plafonnée à 15 €, 15 € consommés, puis lancer la planification. | Aucune passe ; attente, heure de reprise affichée, puis reprise seule (exigence 2, critères 1 et 4, RG-07 telle que la PR la précise). | Deux passes partent et se terminent dans chaque cas. En (a), le Journal porte `modele.choisi` avec `en_attente_budget: true`. |
| D2 | majeur, à traiter avec D1 | Vérification finale d'un produit sur un accès arrêté : `_recette_finale` (`cloture.py`) pose une question au lieu d'attendre. | Lecture du code, **non exécuté**. | Reprise seule à l'heure affichée. | Escalade « La vérification finale du produit n'a pas abouti : que faire ? » ; rien ne repart sans réponse. |
| D3 | **bloquant** (points 2 et 5) | Texte faux pour Vibe : « Le fournisseur ne publie pas ce chiffre » (`expliquerSource`, `web/src/lib/acces.ts`). | Accès Vibe limité en pourcentage, sans allocation déclarée. | Dire la vraie raison : Vibe l'affiche avec `/usage`, mais Cadence ne le lit pas ; déclarer le forfait ou une quantité. | La limite est attribuée au fournisseur. |

**D1 existe déjà sur `main`** : le cas (b) y est reproduit à l'identique (`0eba99b`). La PR ne l'introduit pas, mais elle promet le contraire dans RG-07 et à l'écran (« Aucune passe n'est lancée au-delà », « cet accès ne lance plus rien puis reprend seul à la remise à zéro »), et son rapport ne le signale pas. La PR #44, menée en parallèle, laisse les quotas à S-30 et ne le corrige pas dans la version que j'ai lue.

Pour la correction : toute commande de workflow ajoutée passe par `workflow.patched`, avec rejeu d'une planification et d'une clôture en attente. Des tests doivent couvrir les cas (a), (b) et D2.

## Réserves et suites proposées

- **R1** : un chiffre « Publié » n'indique pas quand il a été lu. Un relevé de 30 % vieux de 4 h reste « Publié 30 % » après trois passes.
- **R2** : quand l'unité de la limite n'est pas celle que rapporte la CLI, l'écran affiche le même texte que D3 au lieu de signaler l'unité.
- **R3** : ADR 0011, remplacer le lien vers le SDK TypeScript par celui du SDK Python.
- **R4** : après la mise à jour, la première reprise d'un projet déjà en attente peut prendre jusqu'à 5 min de retard (minuterie posée par l'ancien code).
- **R5** : l'événement `budget.lancements_refuses` se répète pendant l'attente (déclaré, déjà présent sur `main`).
- **R6** : les limites sont suivies par projet. Une consommation estimée ignore les autres projets et l'usage hors de Cadence.
- **R7** : conflits avec la branche de la PR #44 (`projet.py`, rejeu, `DEVELOPPEMENT.md`, contrat d'API, `vue-ensemble.tsx`). La seconde fusionnée devra intégrer `main` et repasser la CI.

## Écarts par rapport au prompt de session

- Images de passe construites depuis des copies temporaires adaptées au proxy de l'environnement, comme le prévoit `docs/DEVELOPPEMENT.md`.
- Pas de fusion ni de mise à jour du `README.md` : recette refusée.

## Non vérifié / hypothèses

- Vrais abonnements Claude et Vibe : aucun secret dans cette session.
- D2 : établi par lecture du code.
- Rejoués par la CI seulement : `tests/bout_en_bout`, le moteur neutre et une partie de `integration/pilotage`.
- Nombre total de tests de `main` non comparé à celui de la PR (2 078 collectés).

## Problèmes rencontrés

Limite d'usage atteinte avant la rédaction. À la reprise, commit, CI et absence de conflit revérifiés ; les essais n'ont pas été refaits.

## Procédure de mise à jour du poste

**Ne pas mettre le poste à jour avec cette PR** : garder `main`, ne pas exécuter la migration 0013. D'ici la correction, ne pas lancer de planification sur un accès proche de sa limite : `main` a le même défaut D1.

Une fois la PR validée et fusionnée :

1. Noter les sessions, escalades et workflows en cours.
2. Arrêter le worker, puis l'API et l'interface. Laisser PostgreSQL et Temporal démarrés.
3. Sauvegarder la base PostgreSQL de Cadence.
4. `git checkout main && git pull origin main`
5. `cd backend && uv sync --frozen`, puis revenir à la racine.
6. `make migrer` (révision 0013).
7. Reconstruire les deux images, depuis la racine :

   ```bash
   docker build -t cadence-passe-claude-code -f infra/images/passe-claude-code/Dockerfile infra/images
   docker build -t cadence-passe-vibe -f infra/images/passe-vibe/Dockerfile infra/images
   ```

8. `cd web && pnpm install --frozen-lockfile`
9. Relancer l'API, le worker, puis l'interface.
10. Vérifier dans Réglages les trois limites : 30 `usd_cli` par semaine, 50 millions de `jetons` et 15 € par mois. Le projet en attente repart seul, au plus 5 min après l'heure prévue la première fois.

## Prochaine étape

Correction n° 1 sur la même branche, dans une nouvelle session :

> Récupère la branche de la PR #43 (`git fetch origin && git checkout session/30-quotas-par-acces && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après le rapport de recette `rapports/30-quotas-par-acces.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

Puis une recette n° 2 par un agent distinct.

## Conclusion

Non fusionnable : la promesse centrale, « un accès à son seuil ne lance plus rien et reprend seul », n'est pas tenue pour la planification.

## Recette n° 2

| Champ | Valeur |
| --- | --- |
| Type | Recette n° 2 (après la correction n° 1) |
| PR | #43 |
| Commit recetté | `e0f5358` (`main` intégrée, PR #44 comprise) |
| Date | 2026-12-23 |
| Environnement | `CLOUD`, Docker ; aucun secret |
| Agent de recette | Claude Code, session distincte du développement et de la correction (elle a mené la recette n° 1) |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

### Commandes rejouées

```text
backend  ruff, format, mypy (321 fichiers), import-linter   verts
         tests unitaires                                    1 808 réussis
         intégration                                        388 réussis, 1 échec (instable, voir plus bas)
web      lint, typage, build                                verts
         tests unitaires / test:e2e / test:e2e:api          224 / 122 / tous réussis (68 puis 16, connexion comprise)
gitleaks commits de la PR                                   aucune fuite
CI       e0f5358                                            8 travaux sur 8 verts
```

### Défauts de la recette n° 1

| # | Résultat | Preuve |
| --- | --- | --- |
| D1 | ✅ | Clé à 15 € sur 15 € : aucune passe de planification en 26 h simulées. Abonnement à 85 % réglé à 80 % : aucune passe avant l'heure annoncée, puis reprise seule. |
| D2 | ✅ | La vérification finale attend, l'écran dit jusqu'à quand, puis elle part seule. Si un autre accès est libre, elle le prend sans attendre. |
| D3 | ✅ | L'écran dit que Vibe affiche ce chiffre avec `/usage`, que Cadence ne le lit pas, et pourquoi. Vu sur les captures. |
| R1 | ✅ | « Lu il y a 12 minutes, le… » sous chaque chiffre publié. |
| R2 | ✅ | Une unité différente de celle de l'outil est signalée. |
| R3 | ✅ | Lien vers le SDK Python. |
| R4 | accepté | Non corrigé, raison valable et écrite dans `docs/DEVELOPPEMENT.md`. Mesuré : 3 min 52 s de retard. |
| R5 | ✅ | Un refus identique n'est plus répété. |
| R6 | ✅ | Dit à l'écran des limites et dans l'ADR 0011. |

### Tous les chemins qui lancent une passe (liste refaite par la recette)

Un agent ne démarre que par l'activité `demarrer_passe`, appelée par le seul `PasseWorkflow`, ou par l'essai d'un accès. `PasseWorkflow` est lancé à trois endroits du code.

| Lanceur | Ce qui le déclenche | Garde |
| --- | --- | --- |
| `SessionWorkflow` | développement, recette, correction, mise à jour, réparation, relances | créneau du projet, puis nouvelle lecture juste avant le lancement |
| `PlanificationWorkflow` | critique, plan, plan différentiel (API, webhook ou itération) | attente dans `_choisir_modele` |
| `ClotureWorkflow` | vérification finale et ses relances | attente dans `_modele_disponible` |
| `EssaiAccesWorkflow` | bouton « Tester l'abonnement » | refus 409 avec l'heure de reprise |

Le test d'une clé d'API lit la liste des modèles, sans appel de modèle. Je n'ai trouvé aucun autre chemin : la liste du développeur est complète.

### Code fusionné avec la PR #44

- Aucun apport perdu : les lignes ajoutées par #44 sont toutes présentes, sauf deux lignes de `docs/DEVELOPPEMENT.md` remplacées à raison. Aucun test de `main` n'a disparu.
- Questions du planificateur, autorisation de fichiers, notifications immédiates, PR du plan ouverte par Cadence : tests de #44 rejoués, verts.
- Question due à un accès arrêté que rien ne libère seul : courriel envoyé aussitôt, pour la planification comme pour la livraison (essais de la recette).
- Attente qui se terminera seule : dite à l'écran et au Journal, sans notification (réserve 1).

### Reprises réelles

Vrai serveur Temporal, ancien worker, migration 0013, puis nouveau worker. Neuf projets par version de départ.

| Projet en attente | Depuis `e8e303a` | Depuis `3d4f9a0` (code de `main`) |
| --- | --- | --- |
| Livraison à valider | clôturée, tag conservé, aucune passe | idem |
| Livraison à itérer, accès du planificateur arrêté | attend, repart 0,24 s après le relèvement, plan proposé | 0,24 s, plan proposé |
| Projet clos | tous ses écrans répondent | idem |
| Vérification finale, question en attente, accès arrêté | attend, repart à 0,23 s | 0,25 s |
| Planification, question en attente, accès arrêté | attend, repart à 0,35 s | 0,32 s |
| 50 millions de `jetons` par mois | aucune passe, puis reprise 1,0 s après le relèvement | 0,4 s |
| 15 € par mois | aucune passe, puis reprise 1,1 s après le relèvement | 0,8 s |
| 30 `usd_cli` par semaine | reprise en 3 min 48 s (R4) | 3 min 48 s |
| Quota épuisé annoncé | reprise en 3 min 53 s (R4) | 3 min 53 s |

Quotas identiques en base avant et après. 19 historiques rejoués sans écart dans chaque cas. Limite de l'essai : le dépôt simulé de `e8e303a` n'a pas un champ ajouté par #44, donc la planification de l'avant-dernier cas n'a pas été suivie jusqu'au plan depuis cette version. Le cas « livraison à itérer » couvre ce parcours.

### Trois tests instables, jugés

- **`test_ci_rouge_sur_main_session_de_reparation`** : la raison donnée tient. En retardant la lecture du budget jusqu'à la fusion de la réparation, la session `R2` en trop apparaît 3 fois sur 3 sur la branche **et** 3 fois sur 3 sur `main`. C'est un vrai défaut de Cadence, antérieur à cette PR et sans perte : une réparation inutile (réserve 2).
- **`test_abandon_pendant_une_passe_et_transition_interdite`** : échoué une fois dans ma suite. Relancé sous charge, il échoue aussi sur `main` (2 fois sur 54). Le journal montre le refus du serveur Temporal de test déjà documenté dans `tests/aides/cloture.py` (« invalid history builder state for action »). Ce n'est pas une régression.
- **`test_livraison_iteration_puis_cloture`** (bout en bout) : échoué une fois en CI, sur le commit `5a2a607` qui n'ajoute que ce rapport. Le test répond à la question du tag et reçoit « La livraison n'attend pas de décision pour le moment ».
  - **Cause** : `ClotureWorkflow` lance `EscaladeWorkflow`, puis écrit l'état de la livraison sans attendre que l'escalade soit en base. L'écran peut donc montrer la question un instant trop tôt.
  - **Preuve** : en retardant la création de l'escalade de 1,5 s, le message apparaît à coup sûr, sur la branche comme sur `main` (`3d4f9a0`). Sans retard, la question est visible avant l'escalade 129 fois sur 180 sur la branche et 125 fois sur 180 sur `main`, avec un écart médian d'environ 10 ms et 216 ms au plus.
  - **Portée** : passager. La même réponse est acceptée dès que l'escalade existe, et la livraison continue. La PR a déplacé ce passage dans `_poser` sans en changer l'ordre : elle ne l'introduit pas et rien n'indique qu'elle l'élargisse (réserve 5).

### Checklist spécifique

| # | Vérification | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | Critères d'acceptation | ✅ | Les sept sont tenus, planification et livraison comprises. |
| 2 | Cinq exigences du porteur | ✅ | Mode par accès, seuil, fenêtres et reprise, heure du fournisseur, suivi par modèle. La limite de Vibe est un choix de Cadence, dit à l'écran. |
| 3 | Arrêt et reprise | ✅ | Reprises réelles et tests ; cas de fuseau vérifiés en recette n° 1, code inchangé. |
| 4 | Migration depuis 0012 | ✅ | Reprises réelles ; retour arrière testé. |
| 5 | Aucun chiffre trompeur | ✅ | D3, R1 et R2 corrigés. |
| 6 | Test d'un abonnement sans fuite | ✅ | Tests rejoués. |
| 7 | Rejeu, suite, CI, tests | ✅ | Aucun test ignoré ni retiré. `test_budget_epuise_puis_releve` garde ses vérifications. |
| 8 | Réglage sans aide, charte, accessibilité | ✅ | Captures claires et sombres, axe vert. |

La checklist commune est conforme : périmètre, secrets, journal, `organisation_id`, éléments « non vérifié » listés.

### Réserves (suites proposées, aucune bloquante)

1. Une planification ou une vérification finale qui attend un accès n'envoie aucune notification. Pour un plafond mensuel atteint, l'attente peut durer des semaines et ne se voit que dans l'interface. Prévenir une fois quand l'attente est longue.
2. Session de réparation en trop : relire la CI de `main` juste avant de la créer. Défaut déjà présent sur `main`.
3. Première reprise après la mise à jour : jusqu'à 5 min de retard. Enregistrer un réglage relance aussitôt.
4. Le test d'un abonnement est refusé dès qu'un seul de ses modèles est arrêté.
5. Livraison : une réponse envoyée dans la fraction de seconde où la question apparaît peut être refusée ; il suffit de recommencer. Défaut déjà présent sur `main`. Attendre que l'escalade soit créée avant de montrer la question (sous `workflow.patched`), et faire attendre l'escalade ouverte par le test de bout en bout, comme le fait déjà `attendre_question`.

### Non vérifié

- Vrais abonnements Claude et Vibe.
- Rejoués par la CI seulement : `tests/bout_en_bout`, moteur neutre, bac à sable et passerelle LiteLLM.

### Procédure de mise à jour du poste, de `e8e303a` à `main`

Elle remplace celle de la recette n° 1. Commandes depuis `backend/`, sauf mention contraire. Aucune variable d'environnement nouvelle.

1. Noter l'état : sessions, escalades ouvertes, workflows en cours (commandes de `docs/DEVELOPPEMENT.md`).
2. Si une passe tourne, mettre en pause (« Lancements actifs ») et attendre sa fin. Un projet clos ou en attente de validation peut rester tel quel.
3. Arrêter le worker, l'API et l'interface. Laisser PostgreSQL et Temporal démarrés.
4. Sauvegarder la base du projet, celle que désigne `CADENCE_DATABASE_URL` :

   ```bash
   docker compose -f ../infra/docker-compose.dev.yml exec -T postgres pg_dump -U cadence -Fc <base> > ~/cadence-avant-0013.dump
   ```

5. `git checkout main && git pull origin main`, puis `uv sync --frozen`.
6. `make migrer`, **avec le même fichier d'environnement que le worker**, sinon c'est une autre base qui est migrée. Vérifier avec `uv run alembic current` : `0013`.
7. Reconstruire les deux images, depuis la racine du dépôt :

   ```bash
   docker build -t cadence-passe-claude-code -f infra/images/passe-claude-code/Dockerfile infra/images
   docker build -t cadence-passe-vibe -f infra/images/passe-vibe/Dockerfile infra/images
   ```

8. Dans `web/` : `pnpm install --frozen-lockfile`.
9. Relancer l'API (`make api`), le worker (`make worker`), puis l'interface, avec le même fichier d'environnement.
10. Vérifier :
    - Réglages : 30 `usd_cli` par semaine, 50 millions de `jetons` par mois et 15 € par mois, inchangés ;
    - Coûts : une jauge par accès, chaque chiffre dit « Publié », « Mesuré », « Estimé » ou « Non mesuré » ;
    - Vue d'ensemble : la phrase sur les notifications nomme le canal prêt ;
    - Livraison : la question en attente est toujours là, et on peut y répondre ; un projet clos s'ouvre normalement.
11. Facultatif : « Tester l'abonnement » pour Claude puis Vibe, dans Réglages. Cela consomme un peu de forfait.
12. Reprendre le projet s'il était en pause.

En cas de problème : arrêter API et worker, restaurer la sauvegarde, revenir à `e8e303a`. Ne pas le faire si le nouveau worker a déjà fait avancer un projet : le signaler d'abord.

### Conclusion

Fusionnable : un accès à son seuil ne lance plus rien, où que ce soit, et reprend seul. Les réserves sont mineures ou antérieures à cette PR.
