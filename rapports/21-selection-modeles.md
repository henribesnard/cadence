# Rapport de fin de session — [S-21] Catalogue des modèles et sélection automatique

| Champ | Valeur |
| --- | --- |
| Session | `sessions/21-selection-modeles.md` |
| Type | Développement |
| Date | 2026-12-14 |
| Agent | Claude Code (cloud) |
| Environnement | `CLOUD` (Docker lancé à la main ; gitleaks 8.30.1 et osv-scanner 2.7.1 installés sur le `PATH`, sommes de contrôle de la CI vérifiées) |
| Secrets utilisés | aucun (H03 non levé : pas d'essai réel) |
| Branche | `session/21-selection-modeles` |
| Commit de départ | `caf6be7` (`main`, ouverture de la passe) |
| Dernier commit | voir la PR |
| PR | #25 |
| Durée approximative | 5 h |

## État à la fin de la session

La session est terminée et prête pour la recette. L'essai réel n'a pas été fait, car le jalon H03 n'est pas levé : il est marqué « non vérifié ».

## Ce qui a été fait

- **Règle de choix pure** (`domaine/selection.py`). Elle établit d'abord les candidats ; un modèle doit remplir toutes ces conditions :
  - ne pas être exclu ;
  - avoir le rôle demandé pour son adaptateur ;
  - avoir un niveau au moins égal à la complexité effective ;
  - avoir un contexte suffisant ;
  - savoir appeler des outils, s'il passe par le moteur neutre ;
  - être rattaché à un accès déclaré ;
  - ne pas avoir de quota épuisé (`acces_epuises`, S-20) ;
  - n'être bloqué par aucune enveloppe (`enveloppe_bloquante`, RG-07, S-08).

  Pour la recette (RG-02), le modèle choisi est autre que les développeurs, d'un niveau au moins égal, et d'un autre fournisseur si possible. Après deux échecs techniques, le modèle précédent est écarté (RG-06).

  Parmi les candidats, la règle retient le plus bas **coût attendu par session validée**, soit le coût estimé par `budgets.estimer` divisé par le taux de validation. La planification prend le meilleur niveau. Le choix est déterministe.
- **Montée en gamme.** La complexité gagne un cran par recette refusée et par série de deux échecs techniques, dans la limite de 3.
- **Niveau mesuré.** Le niveau évalué sur les sessions de référence est corrigé d'un cran par les résultats réels, à partir de 5 passes. Les critères sont le taux de validation en première recette, les échecs techniques et les comptes rendus invalides. Un modèle jamais évalué est au niveau 1.
- **Machine à états.** Le nouvel événement `AucunModele` fait passer la session de `PRETE`, `EN_DEVELOPPEMENT` (relance), `EN_RECETTE` ou `A_CORRIGER` à `BLOQUEE`, avec l'action `EscaladerAucunModele`. La reprise passe par les transitions existantes. Chaque nouvelle ligne de la table a son cas nommé, et les tests de propriétés couvrent l'événement.
- **Pilotage.**
  - L'activité `choisir_modele` (`pilotage/activites_selection.py`) lit le catalogue (table `agent`), la complexité et le modèle imposé de la session, puis l'état du budget. Ce dernier passe par `ActivitesBudget.lire`, extrait de `etat_budget` sans changer son comportement.
  - `SessionWorkflow` choisit le modèle **avant** d'appliquer un créneau qui lance une passe. Il journalise `modele.choisi` avec la justification, et l'adaptateur de la passe est celui du modèle choisi.
  - Le modèle **prévu** de chaque session, dont le projet tire l'estimation et l'accès, est calculé par `etat_budget` avec la même règle (`ActivitesSelection.prevoir`). La session n'envoie au projet que les entrées de la sélection (`ContexteChoix`), et le champ `agent_prevu` disparaît.
  - Après chaque verdict de recette, l'activité `actualiser_niveaux` relance le calcul des niveaux.
- **Budget épuisé.** Si tous les candidats ne sont écartés que par le budget ou un quota, la règle est rejouée sans enveloppes : la garde RG-07 du projet et son escalade Budget (S-08) retiennent alors la passe. Si un autre modèle a encore du budget, la sélection bascule sur lui.
- **Escalade « aucun candidat ».** Elle donne la raison et les modèles écartés avec leur motif. Elle propose, selon les cas : relever le budget, ajouter une clé ou un abonnement, accepter un niveau inférieur (modèles nommés), réintégrer un modèle exclu, rattacher un modèle à un accès, ou laisser la session bloquée.
- **Justification exposée.** `GET /sessions/{id}` renvoie `choix_modele` : dernier choix, justification, candidats, écartés, attente de budget. Le schéma OpenAPI et le client TypeScript sont régénérés.
- **Catalogue** (`catalogue/sources.py`, `construction.py`, `commande.py`).
  - Les réponses de `GET /v1/models` de Mistral et de `GET /api/v1/models` d'OpenRouter sont lues ; leurs champs ont été vérifiés à la source.
  - Une entrée correspond à un modèle **déclaré** par un accès **et** exposé par son fournisseur. Pour un abonnement, l'entrée est celle de la CLI officielle (Vibe, Claude Code).
  - La commande `cadence-catalogue construire` met à jour la table `agent`, sans toucher aux niveaux ni aux exclusions. Elle lit la clé dans la variable de la passerelle et ne la place que dans l'en-tête HTTP.
- **Évaluation** (`catalogue/evaluation.py`, `niveaux.py`).
  - L'interface `Evaluateur` est définie, avec `EvaluateurSimule` : il pose la solution de référence puis lance la vraie vérification de la référence (tests cachés, fichiers intouchables, compte rendu).
  - Les résultats réels sont calculés depuis les passes et les verdicts, puis rangés dans `agent.niveau_par_role` (le détail de l'évaluation sous la clé `evaluation`).
  - Commandes `cadence-catalogue evaluer` et `cadence-catalogue niveaux`.
- `pilotage.regles.choisir_agent` délègue maintenant à la règle de sélection (catalogue simulé). Ses tests sont inchangés et verts.
- ADR 0018 ; section « Catalogue et sélection des modèles » dans `docs/DEVELOPPEMENT.md`.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Tests de la règle de choix : complexité, exclusion, modèle imposé, budget épuisé, recette différente du développement, aucun candidat | ✅ | `tests/unitaires/domaine/test_selection.py` (30 tests, couverture du module 97 %) ; `tests/integration/pilotage/test_selection.py` (vrai Temporal et vraie base) |
| Un modèle jamais évalué n'obtient que des sessions de complexité 1 | ✅ | `test_un_modele_jamais_evalue_n_obtient_que_la_complexite_1[2]` et `[3]` ; `niveau_evalue([]) == 1` |
| Si H03 : évaluation réelle d'au moins deux modèles | ❌ (non applicable) | H03 non levé : pas d'identifiants ; **non vérifié** |
| CI verte ; rapport poussé ; aucun secret ni détail sensible d'infrastructure | ✅ (voir la PR) | CI GitHub sur la PR ; clés factices dans les tests (`valeur-factice`), aucune exception gitleaks |

Essai négatif de la recette : avec un seul modèle disponible et une recette à lancer, la session passe à `BLOQUEE`. L'escalade TECHNIQUE cite RG-02, et aucune recette n'est lancée par le même modèle. Après l'ajout d'un second modèle et la réponse du porteur, la recette reprend avec lui. Ce scénario est couvert par `test_un_seul_modele_pour_la_recette_escalade_puis_reprise`.

Exemple de justification (journal `modele.choisi`, test d'intégration) :

```
Modèle retenu : modele-recette (fournisseur-b, adaptateur simule).
Complexité 1 ; niveau du modèle en recette : 3.
Coût attendu par session validée : 0,20 € (passe estimée à 0,10 €, taux de validation 50 % (par défaut, pas encore mesuré)) ; le plus bas des 1 candidat(s).
Distinct des modèles qui ont développé la session : modele-unique (RG-02).
Écartés : modele-unique (a développé ou corrigé la session (RG-02)).
```

## Réserves des recettes précédentes traitées

- **R2 de la recette S-20** (un quota épuisé ne bloque rien si le modèle de l'agent n'est dans aucun accès) : la sélection **écarte** tout modèle réel rattaché à aucun accès du projet (motif `SANS_ACCES`). Une passe ne peut donc jamais partir sur un modèle dont le budget ou le quota serait invérifiable. Seuls les adaptateurs `simule` et `humain` s'en passent. L'escalade propose de rattacher le modèle. Tests : `test_modele_sans_acces_declare_n_est_jamais_choisi` (unitaire) et `test_activite_choisir_modele_catalogue_et_budget` (base réelle, avec bascule sur un autre accès quand le quota est épuisé).
- **R1 de S-17** (au plus un appel non mesuré par passe interrompue) : son impact sur l'estimation, la sélection et RG-07 est documenté dans l'ADR 0018 (« Impact de la réserve R1 »). La sous-estimation est bornée à un appel par passe interrompue, et la médiane la rend peu influente. La correction reste une suite de S-17, à traiter avant les vrais coûts.

## Écarts par rapport au prompt de session

- **Affichage sur la fiche de session (interface)** : la justification est enregistrée et exposée par l'API (`choix_modele`), mais l'écran n'est pas modifié. La fiche de session est l'objet de S-12, alors en recette (PR #24) : y toucher créerait un conflit. C'est une suite pour S-12, en correction, ou S-13.
- **Évaluation par un agent réel** : la chaîne « sessions de référence → vérification → niveau » est livrée et exécutée avec `EvaluateurSimule`. Faire passer une référence à un vrai agent demande un dépôt bac à sable où il pousse (H01) et des identifiants (H03). `cadence-catalogue evaluer` le dit explicitement pour un modèle réel.
- **Tarifs** : aucun tarif réel n'a été ajouté à la grille. Mistral publie ses prix en dollars sur la page lue, OpenRouter aussi (dollars par jeton), et la grille est en euros. Convertir sans taux vérifié serait deviner (§ 3.9).

## Non vérifié / hypothèses

- Évaluation réelle d'au moins deux modèles (H03 non levé) : **non vérifié**.
- Tarifs en euros des modèles Mistral et OpenRouter : **non vérifié**. Le porteur les relève sur la page officielle, avec la bascule EUR de Mistral.
- Réponses réelles de `GET /v1/models` (Mistral) et `GET /api/v1/models` (OpenRouter) : les champs viennent de la documentation officielle ; aucun appel n'a été fait faute de clé. **Non vérifié** sur une vraie réponse. La documentation de Mistral montre un tableau nu en exemple, mais un objet `data` dans son schéma ; les deux formes sont acceptées.
- Identifiants de modèles réels : aucun n'est écrit dans le code ni la configuration. Ils viennent des accès déclarés et des listes des fournisseurs.
- Écart réel dû à R1 de S-17 sur les coûts : **non vérifié** sans vrais appels.
- Seuils de la mise à jour continue (5 passes, 30 %, 40 %, 80 %) et taux par défaut (0,5) : réglages prudents de cette session, documentés dans l'ADR 0018, à ajuster avec les premières mesures réelles.

## Problèmes rencontrés

- Docker Hub a refusé les téléchargements (429). Les images PostgreSQL, Temporal et Mailpit ont été prises sur le miroir public `mirror.gcr.io`, puis réétiquetées. Rien n'a été modifié dans le dépôt.
- Sans `gitleaks` sur le `PATH`, le contrôle « secrets » échoue et les passes simulées comptent comme des échecs, sur `main` comme sur la branche. Les deux outils ont été installés aux versions et sommes de contrôle de la CI ; c'est noté dans `docs/DEVELOPPEMENT.md`.
- **Régression attrapée par la CI puis corrigée.** Dans une première version, chaque session appelait `choisir_modele` avant de prévenir le projet. L'ordre d'arrivée des sessions dans le premier tour en était changé, ce qui a fait échouer `test_rg07_estimation_par_defaut_superieure_a_la_marge_aucun_lancement` (1 échec sur 1401). Le modèle prévu est maintenant calculé par `etat_budget`, sans activité sur le chemin de notification. Le test est inchangé et repasse, 3 fois sur 3 isolément ainsi que dans la suite complète.
- `uv` 0.11 était présent alors que le projet exige `>=0.13.13,<0.14` : la version 0.13.15 a été installée localement.
- **Limite du jeu de référence (S-18)** : les sept références vont jusqu'à la complexité 2 en développement et 1 en recette. L'évaluation seule ne peut donc pas qualifier un modèle pour une session de complexité 3, ni pour une recette de complexité 2. Les résultats réels peuvent ajouter un cran ; sinon, l'escalade propose un niveau inférieur ou un modèle imposé.

## Suites proposées

1. **Références de complexité 2 et 3 pour chaque rôle** (développement, correction, recette, planification), avant H03 et la session 26. C'est la condition pour qu'une évaluation qualifie des modèles au-delà du niveau 2.
2. **Évaluateur par agent réel** (`Evaluateur` adossé aux adaptateurs et à un dépôt bac à sable), après H01 et H03, avec l'évaluation réelle d'au moins deux modèles.
3. **Affichage de `choix_modele` sur la fiche de session** et de la liste du catalogue dans Réglages (S-12 ou S-13).
4. **Relevé des tarifs en euros** dans `config/grille-tarifaire.yaml` pour les modèles retenus par le porteur.
5. **R1 de S-17** : mesurer l'appel en vol au moment du blocage, avant les vrais coûts.
6. Estimation de la taille de contexte requise par session : `contexte_requis` est prévu dans la règle, mais le planificateur ne le fournit pas encore (S-22).

## Prochaine étape

Lancer la recette dans une nouvelle session, dans le même environnement :

> Récupère la branche de la PR #25 (`git fetch origin && git checkout session/21-selection-modeles && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/21-selection-modeles.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/21-selection-modeles.recette.md`, et fusionne la PR si tu la valides.
