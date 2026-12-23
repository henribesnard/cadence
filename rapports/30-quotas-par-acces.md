# Rapport de fin de session — [S-30] Quotas et consommation par accès et par modèle

| Champ | Valeur |
| --- | --- |
| Session | `sessions/30-quotas-par-acces.md` |
| Type | Développement |
| Date | 2026-12-23 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker) |
| Secrets utilisés | aucun |
| Branche | `session/30-quotas-par-acces` |
| Commit de départ | `e7b035c` |
| Dernier commit | voir la PR |
| PR | #43 |

## État à la fin de la session

Terminé et prêt pour la recette. Rien n'a été essayé avec les vrais abonnements du porteur.

## Ce qui a été fait

- **Limites par accès** : pourcentage du forfait ou quantité pour un abonnement, euros pour une clé d'API ; seuil d'arrêt réglable ; fenêtres de 5 heures, d'une semaine ou d'un mois, ancrables sur le renouvellement ; limite propre à un modèle.
- **Arrêt et reprise** : l'accès s'arrête à son seuil, les autres continuent, et `ProjetWorkflow` se réveille à l'heure de reprise. Événements `acces.arrete` et `acces.repris` au journal, sous `workflow.patched`.
- **Heure du fournisseur d'abord** : lue dans les messages des CLI ; illisible ou passée, la fenêtre réglée sert de repli.
- **Pourcentage** : publié par Claude Code, sinon estimé sur un forfait déclaré ou étalonné, sinon « Non mesuré ».
- **Test d'un abonnement** : un appel minimal de la CLI officielle, à la demande, consommation annoncée avant et enregistrée après.
- **Interface** : jauge par accès dans la Vue d'ensemble et Coûts, formulaire des limites avec valeurs proposées, euros masqués s'ils ne servent pas. L'écran Coûts est maintenant branché sur l'API (il ne l'était pas).
- **P2-9 du pilote réel** (ajouté au périmètre en cours de passe, à la demande de la session qui pilote les travaux) : à l'ajout et au remplacement d'une clé d'API, le porteur déclare son origine. Une clé d'abonnement (Vibe, Claude Code) est refusée avant d'être enregistrée, et l'écran renvoie vers le type « Abonnement ». L'origine déclarée est au journal. Aucune migration : les accès existants gardent leur effet, leur origine n'est demandée qu'au prochain remplacement. Test : `test_cle_d_abonnement_refusee_comme_cle_d_api`.
- **Données** : migration 0013. Spécification, ADR 0011 § 10, 0017, 0018, `docs/DESIGN.md` et `docs/DEVELOPPEMENT.md` à jour.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| 1. Arrêt à 80 %, autres accès libres, reprise seule à l'heure affichée | ✅ | `test_quotas_par_acces.py` (temps simulé, et vrai Temporal avec worker redémarré pendant l'attente) |
| 2. L'heure de la CLI remplace la règle | ✅ | `test_forfait.py`, `test_quotas.py`, `test_fenetres.py` : messages documentés et constatés, fuseaux, changement d'heure |
| 3. Une limite sur un modèle n'arrête pas les autres | ✅ | `test_une_limite_sur_un_modele_laisse_les_autres_modeles` |
| 4. RG-07 inchangée pour les clés à l'usage | ✅ | `test_budgets.py` et `test_quotas.py` |
| 5. Quotas du poste : même effet après migration | ✅ | `test_migrations.py` (0012 → 0013 → 0012, avec les trois quotas du poste) |
| 6. Le test distingue valide, refusée, épuisé, injoignable, sans secret | ✅ | `test_forfait.py` (les quatre cas), `test_cli_abonnement.py` (images et proxy réels, CLI simulée), `test_quotas_par_acces.py` |
| 7. Réglages, Vue d'ensemble et Coûts sous Playwright, 1 280 px et mobile | ✅ | `web/e2e/acces.spec.ts`, `web/e2e-api/7-quotas-par-acces.spec.ts` |

**Projet en attente, ancien worker → nouveau worker.** Essai réel : code de `main`, base en 0012, vrai Temporal, deux projets en attente d'un abonnement (limite de 50 millions de jetons atteinte ; épuisement signalé). Worker arrêté, migration 0013, nouveau worker. Quotas inchangés en base ; le projet au quota signalé est reparti seul 0,5 s après l'heure annoncée ; l'autre a continué d'attendre, puis est reparti après le relèvement de sa limite. Les deux sont allés à leur terme. L'historique de `main` correspondant est aussi rejoué dans `test_rejeu_historiques.py`.

## Écarts par rapport au prompt de session

- **Pourcentage de Vibe non lu.** Vibe l'affiche avec `/usage`, mais la CLI appelle alors `console.mistral.ai` avec la clé. Cadence n'envoie le jeton qu'à `api.mistral.ai` ; ouvrir un second domaine est une décision du porteur.
- **Tests existants modifiés parce que l'exigence a changé** : `test_texte_escalade_quota_glissant` (texte de l'escalade), « un écran pas encore branché » (Coûts l'est désormais), « Sans test possible » (devenu « Non testé »), compte des jauges de la Vue d'ensemble limité aux budgets, révision de base attendue (0013).

## Non vérifié / hypothèses

- `non vérifié` : pourcentages et messages d'épuisement avec de vrais abonnements. Essais faits avec les vraies CLI face à un faux serveur local et un jeton factice.
- `unifiedWindows` (Claude Code 2.1.346) n'est pas documenté. C'est le seul champ qui donne le pourcentage quand tout va bien ; s'il disparaît, l'écran affiche une estimation ou « Non mesuré ».
- La consommation annoncée avant un test (≈ 0,02 $ indicatifs, ≈ 8 500 jetons) vient des mesures du porteur du 2026-12-23.
- L'origine d'une clé est déclarative : rien de documenté ne permet de la contrôler. Une clé Vibe déjà enregistrée comme clé d'API, ou déclarée à tort, n'est pas détectée.
- Une passe déjà lancée se termine : elle peut dépasser le seuil d'un abonnement. Un seuil à 80 % laisse cette marge.

## Problèmes rencontrés

- Dans ce conteneur, `pip` échoue pendant la construction des images (certificat du proxy). Images de passe des CLI construites avec une copie adaptée hors dépôt ; les 5 tests d'intégration du moteur neutre n'ont pas pu tourner ici et reposent sur la CI.
- Les tests qui ajoutent ou remplacent une clé d'API déclarent maintenant son origine (exigence nouvelle).
- La suite complète a montré qu'un accès pouvait repartir jusqu'à une minute avant l'heure affichée : fenêtre glissante libérée à la seconde, affichage arrondi à la minute. Corrigé, avec un test (`test_une_depense_compte_jusqu_a_l_heure_de_reprise_affichee`).

## Suites proposées

- Relevé publié pour Vibe, si le porteur accepte `console.mistral.ai` comme second domaine officiel.

## Correction n° 1 (passe 2, recette n° 1 refusée)

| Point | Réponse |
| --- | --- |
| **D1** (bloquant) | Corrigé. Reproduit d'abord : avec le code de `main`, deux passes de planification partent sur un accès à 15 € sur 15 € (`planification_proposee.json`). La planification attend maintenant la reprise, sans passe ni question. |
| **D2** (majeur) | Corrigé. Reproduit : `cloture_question.json`. La vérification finale attend, l'écran Livraison dit jusqu'à quand, puis elle part seule. |
| **D3** (bloquant) | Corrigé à l'écran et dans la documentation : Vibe affiche son usage avec `/usage`, Cadence ne le lit pas, parce que la clé serait envoyée à `console.mistral.ai`. Ce domaine reste fermé. |
| **R1** | Corrigé : un chiffre publié dit quand il a été lu. |
| **R2** | Corrigé : unité différente de celle de l'outil signalée, avec quoi changer. |
| **R3** | Corrigé : lien vers la documentation du SDK Python (lue le 2026-12-23). |
| **R4** | Non corrigé, raison : la minuterie est déjà posée par l'ancien code ; la raccourcir demanderait un signal à chaque projet au moment de la mise à jour. Retard de 5 min au plus, une seule fois ; enregistrer un réglage relance aussitôt. Dit dans `docs/DEVELOPPEMENT.md`. |
| **R5** | Corrigé : un refus identique au précédent n'est plus répété. |
| **R6** | Dit à l'écran des limites et dans l'ADR 0011. Le suivi reste par projet : additionner les projets demanderait un accès partagé entre eux, qui n'existe pas dans le modèle de données. |
| **R7** | Fait : `main` intégrée après la fusion de la PR #44, les deux apports conservés, contrat d'API régénéré. |

**Tous les chemins qui lancent une passe**

| Chemin | Garde sur un accès arrêté |
| --- | --- |
| Développement, recette, correction, mise à jour, réparation, relances | Déjà conforme : aucun créneau accordé par `ordonnancer`, nouvelle lecture juste avant le lancement (`_selection_avant_lancement`), réveil à la reprise |
| Critique, plan, plan différentiel | **Corrigé** : même code pour les trois, `_choisir_modele` de `planification.py` |
| Vérification finale | **Corrigé** : `_modele_disponible` de `cloture.py` |
| Test d'un abonnement | **Corrigé** : refusé (409) avec l'heure de reprise, avant tout appel. Il n'est pas relancé seul : c'est un geste du porteur |
| Test d'une clé d'API | Sans objet : une lecture, aucun appel de modèle |

Trouvé en vérifiant ces chemins, et corrigé : un quota épuisé **pendant** une passe hors session posait une question au lieu d'attendre ; déclarer un nouvel accès ne réveillait pas ce qui attendait.

**Tests** : `test_acces_arrete.py` (13 cas : les cas (a) et (b) de D1, D2, arrêt entre la critique et le plan, limite relevée, budget total épuisé, quota épuisé en cours de passe, et vrai Temporal avec worker redémarré pendant l'attente), `test_consommation.py`, `test_quotas.py`, `acces.spec.ts`. Trois historiques produits par le code de `main` sont rejoués dans `test_rejeu_historiques.py`.

**Reprise réelle sur le code fusionné** (vrai Temporal, migration 0013), depuis deux versions de départ : le code du poste du porteur (`e8e303a`, PR #41) et `main` après la PR #44 (`3d4f9a0`). Dans chaque cas, quatre workflows en attente :

| Cas | Depuis `e8e303a` | Depuis `3d4f9a0` |
| --- | --- | --- |
| Projet, quota signalé épuisé | reparti 0,43 s après l'heure annoncée, terminé | 0,50 s, terminé |
| Projet, limite atteinte | attend, puis repart après le relèvement, terminé | idem |
| Planification en attente d'une réponse, accès arrêté | attend, repart à 0,37 s | 0,62 s |
| Vérification finale en attente d'une réponse, accès arrêté | attend, repart à 0,25 s | 0,44 s |

Pour les deux derniers, le worker est de nouveau arrêté pendant l'attente. Quotas inchangés en base, aucune erreur de rejeu. Les historiques des deux PR sont rejoués ensemble dans `test_rejeu_historiques.py`. Limite de l'essai : le dépôt simulé est en mémoire et repart vide avec le nouveau worker, donc le plan écrit après la reprise y est refusé par les contrôles ; le parcours jusqu'au plan proposé est couvert par `test_acces_arrete.py`.

**PR du plan ouverte par Cadence** (nouvelle avec #44) : sur un accès arrêté par la passe de plan elle-même, la PR est ouverte aussitôt, sans nouvelle passe ni attente (`test_pr_du_plan_ouverte_par_cadence_sur_un_acces_arrete`).

**Test existant modifié** : `test_budget_epuise_puis_releve` (bout en bout) constatait un tour de plus par la répétition du refus, que R5 supprime. Il provoque ce tour en baissant le plafond à 0,49 € ; ses vérifications sont inchangées.

**Suite d'intégration locale, avant l'intégration de #44** : 377 tests réussis, 1 échec, 22 erreurs. Les 22 erreurs sont des images que ce conteneur ne peut pas construire (certificat du proxy) ; la CI les couvre. L'échec, `test_ci_rouge_sur_main_session_de_reparation` : une session de réparation `R2` créée en trop, une fois. Relancé 20 fois sur la branche et 16 fois sur `main` : aucun échec. Cause probable, à la lecture : `ProjetWorkflow._tour` lit l'état de la CI de `main` puis celui du budget ; si la réparation est fusionnée entre les deux, il décide sur une lecture périmée. Ce code est le même sur `main` et n'a pas été touché ici.

**Suite proposée** : relire l'état de la CI juste avant de créer une session de réparation.

## Prochaine étape

Lancer la recette :

> Récupère la branche de la PR #43 (`git fetch origin && git checkout session/30-quotas-par-acces && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/30-quotas-par-acces.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/30-quotas-par-acces.recette.md`, et fusionne la PR si tu la valides.

Sur le poste, après la fusion : arrêter le worker, `make migrer`, reconstruire les images `cadence-passe-claude-code` et `cadence-passe-vibe`, puis relancer l'API et le worker (`docs/DEVELOPPEMENT.md`).
