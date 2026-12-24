# Rapport de fin de session — Correction « recette sur le poste, lot 1 »

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-recette-poste-lot1.md` |
| Type | Correction transverse |
| Date | 2026-12-24 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker) |
| Secrets utilisés | aucun |
| Branche | `session/correction-recette-poste-lot1` |
| Commit de départ | `11e03b7` |
| Dernier commit | le dernier de la PR |
| PR | #45 |
| Durée approximative | voir le journal de `ROADMAP.md` |

## État à la fin de la session

Terminé et prêt pour la recette : tous les défauts du lot sont corrigés, aucun n'est reporté. La recette n° 1 a refusé la PR ; voir « Correction n° 1 » à la fin.

## Ce qui a été fait

| Défaut | Correction | Tests |
| --- | --- | --- |
| RP-3 | Règles posées au lancement de la planification, puis au premier tour du pilotage (projet déjà en cours) et après chaque fusion tant qu'il manque quelque chose. Cadence relit les règles actives sur GitHub. Règle existante jamais modifiée ; échec affiché, avec l'action, sans arrêter les sessions. Bouton « Vérifier de nouveau » (ADR 0024) | `unitaires/github/test_protection.py`, `integration/pilotage/test_protection_depot.py`, `integration/api/test_routes.py`, `composants.test.tsx` |
| RP-3, règles corrigées | `plan/*` était fermé à l'App Agents : ouvert. Le porteur n'avait aucun contournement : il fusionne ses PR. Checks obligatoires dans une règle à part, avec les noms vus sur une vraie CI | `test_protection.py` |
| RQ-2 | La CI de `main` est relue juste avant de créer la réparation | `test_scenarios.py::test_reparation_fusionnee_pendant_le_tour_pas_de_seconde` |
| RP-18 | Contexte complet à la réponse, résumé non coupé sur la carte, question non répétée, y compris pour les escalades déjà ouvertes | `contexte.test.ts`, `conversion.test.ts`, `composants.test.tsx` |
| RL-4 (part du lot) | Une option d'agent qui dit « autoriser » ou « élargir » est remplacée par celle que Cadence exécute, et citée dans le contexte. Cas réels 06 et 07 rejoués | `unitaires/domaine` (périmètre) |
| RP-4 | « Demander une révision » : motif obligatoire, consigné et transmis ; même PR ; cinq renvois au plus. Les fichiers retouchés par le porteur sont signalés au planificateur. Rien n'est présélectionné | `integration/pilotage/test_renvoi_plan.py`, `composants.test.tsx` |
| RP-1 | Les deux Apps sont contrôlées avant la création ; refus avec la marche à suivre ; panne de GitHub annoncée comme telle | `test_protection.py`, `test_routes.py` |
| RP-19 (ajouté le 2026-12-24, livrable 7) | Un jalon se lève depuis « Ce qui vous attend » et le Plan : objet, sessions retenues, ce qui démarrera, confirmation. Le porteur est prévenu une fois, dès que le jalon est la seule chose qui retient une session ; une panne de messagerie n'arrête pas le projet | `integration/pilotage/test_jalons.py`, `test_ordonnancement.py`, `jalons.test.ts`, `composants.test.tsx`, `e2e-api/8-jalons.spec.ts` |
| RP-15 | Chemins réels : plan contrôlé, sinon prompt déjà remis à l'agent (projet en cours). `main` ou branche avant la fusion, commit de fusion après | `test_routes.py::test_documents_d_une_session_avant_et_apres_la_fusion`, `liens-depot.test.ts` |
| RP-13 | Lien en `/tree/`, noms avec `/` et caractères réservés ; après la fusion, il vise le commit, car GitHub peut supprimer la branche | `liens-depot.test.ts` |

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Défaut reproduit avant correction | partiel | Échec constaté avant correction : RP-3 (la branche `plan/v1` était refusée à l'App Agents), RQ-2 (seconde réparation créée avec le code de `main`), RL-4 (6 tests). RP-19 : aucun écran n'appelait la levée et le pilotage n'annonçait rien, constaté à la lecture du code ; tests écrits avec le correctif. RP-15 et RP-13 : test écrit en même temps que le correctif ; le défaut a été constaté à la lecture du code (`/blob/main/` et nom déduit de la branche) |
| RP-19 : la session attend, puis part une fois le jalon levé | ✅ | Pilotage réel sur Temporal, un jour simulé d'attente : rien ne démarre, une seule annonce ; levée par l'API, projet mené au bout. Interface sur l'API réelle : la carte apparaît en direct, « Pas encore » ne lève rien. Les deux moitiés sont éprouvées séparément, pas en un seul parcours |
| RQ-2 stable | ✅ | `test_ci_rouge_sur_main_session_de_reparation` de bout en bout : 35 passages sur 35, cinq à la fois sur 4 cœurs. Version d'intégration et nouvel essai : 38 lancements sur 38, dont 33 à six en parallèle. Aucune attente allongée |
| Rejeu d'historiques de `main` | ✅ | `historiques/recette_poste/avant` : plan à approuver, session bloquée par son périmètre, passe en cours, attente de zone, livraison en attente, session retenue par un jalon. En retirant `patched` à titre d'essai, des rejeux échouent (6 pour la protection, 2 pour les jalons) : ils détectent bien l'oubli |
| Reprise réelle ancien → nouveau worker | ✅ | `tests/aides/historiques_recette_poste.py` : deux processus, le code de `11e03b7` puis celui de la branche, sur le vrai serveur Temporal et la même base. Les quatre projets vont à leur terme, aucune passe relancée ; leurs historiques finals sont rejoués aussi (`apres/`) |
| Suites | ✅ | En local, sur le code final : 1 875 tests unitaires ; 268 d'intégration (pilotage et routes de l'API) ; web : 243 tests, 146 essais de navigateur sur maquettes (axe-core compris), 90 essais sur l'API réelle, dont un corrigé puis relancé avec le fichier qui le gênait. La suite complète, avec les bacs à sable, tourne en CI |
| Aucun test affaibli | ✅ | aucun test retiré ni ignoré |

## Écarts par rapport au prompt de session

- La recommandation d'approuver est aussi retirée pour un **plan différentiel**. Ses options et leur effet ne changent pas.
- RP-19 : l'annonce d'un jalon n'est pas relancée à 24 h et 72 h comme une escalade, et ne crée pas de fichier de décision ; la levée est consignée au journal, au nom du porteur.
- RP-1 : le message donne le chemin complet dans GitHub, sans lien cliquable.

## Non vérifié / hypothèses

- GitHub est simulé : aucune règle n'a été posée sur un vrai dépôt. À confirmer sur le poste.
- L'identifiant `5` du rôle « admin » pour un contournement `RepositoryRole`.
- Le code rendu par GitHub pour deux rulesets du même nom, et le texte exact du refus quand l'offre ne suffit pas.
- Les liens de la fiche ont été vérifiés par leur adresse, pas ouverts sur github.com.

Vérifié dans la documentation de GitHub le 2026-12-24 : droits nécessaires, offres (dépôts publics avec Free, privés avec Pro, Team ou Enterprise Cloud).

## Risques à éprouver en recette

1. **Protection sur un projet en cours** : le porteur perd la poussée directe sur `main` au premier tour après la mise à jour.
2. `GITHUB_TOKEN` et Dependabot ne peuvent plus créer de branche hors `session/*` et `plan/*`.
3. « Vérifier de nouveau » réussi depuis les réglages ne fermait pas l'escalade de protection ouverte : **corrigé en correction n° 1**.
4. Une question d'approbation ouverte avant la mise à jour garde deux options ; « Laisser le plan en attente » la rouvre avec le renvoi. Si cette réponse a été donnée **avant** la mise à jour, il n'y a plus de renvoi possible : approuver à l'écran ou corriger la PR.
5. **Jalon levé pendant une panne de Temporal** : la levée est enregistrée mais le signal au pilotage se perd, et un second clic est refusé (« déjà levé »). Ce défaut existait dans l'API : **corrigé en correction n° 1** (B1).
6. Le motif d'un renvoi part dans le prompt du planificateur ; seul le vrai agent dira s'il en tient bien compte.

## Problèmes rencontrés

- `workflow.patched` mémorise sa réponse pour toute la vie du workflow : un identifiant unique aurait privé pour toujours un projet en cours de la protection. Les identifiants portent le numéro du tour ou de la question.
- L'essai web `1-ecrans.spec.ts` attendait le chemin `04-demo.md`, déduit de la branche : c'était le défaut RP-15 lui-même. Le jeu de démonstration porte maintenant un vrai plan, et l'essai vérifie le chemin de ce plan.
- Une réponse arrivée pendant l'ouverture de l'escalade était perdue ; elle est maintenant lue au tour suivant.

## Mise à jour du poste

À appliquer **après la livraison v1** du projet d'essai, et après la fusion. Aucune migration, aucune variable nouvelle, aucune image à reconstruire.

1. Vérifier sur GitHub que l'App Orchestrateur a « Administration : Read and write » et que l'installation l'a acceptée.
2. Pousser sur `main` ce qui doit encore l'être directement : ce ne sera plus possible ensuite.
3. Mettre le projet en pause, attendre la fin de la passe en cours, arrêter le worker et l'API.
4. `git checkout main && git pull origin main` ; dans `backend/`, `uv sync --frozen` et `make migrer` (sans effet attendu) ; dans `web/`, `pnpm install --frozen-lockfile`.
5. Relancer l'API et le worker avec le même fichier d'environnement, puis l'interface ; reprendre le projet.
6. Réglages → « Protection de main ». Si le plan est entièrement exécuté, le pilotage est terminé : cliquer sur « Vérifier de nouveau ». Attendu : « `main` est protégée ». Sinon, suivre l'action affichée.
7. Un jalon déjà attendu (H01 du projet d'essai, s'il l'est encore) est annoncé au premier tour : le lever dans « Ce qui vous attend » une fois l'action faite.
8. Ouvrir la fiche d'une session fusionnée et suivre ses liens.

Retour en arrière : une fois le nouveau worker lancé, ne pas revenir à l'ancien code tant que des projets sont en cours, leurs historiques portent les nouvelles commandes. Les règles GitHub se désactivent dans Settings → Rules → Rulesets.

## Suites proposées

- Relancer l'annonce d'un jalon à 24 h et 72 h, si le porteur le souhaite.
- Lien cliquable vers l'installation de l'App dans le refus de RP-1.
- Le lot 2 de `sessions/correction-recette-poste.md` reste entier.

## Prochaine étape

Recette, dans une nouvelle session `CLOUD` :

> Récupère la branche de la PR #45 (`git fetch origin && git checkout session/correction-recette-poste-lot1 && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/correction-recette-poste-lot1.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/correction-recette-poste-lot1.recette.md`, et fusionne la PR si tu la valides.

## Correction n° 1 — recette n° 1 refusée

| Champ | Valeur |
| --- | --- |
| Type | Correction n° 1 |
| Date | 2026-12-24 |
| Agent | Claude Code, même agent que la passe 1 |
| Environnement | `CLOUD` (Docker) |
| Secrets utilisés | aucun |
| Commit de départ | `62a10fe` |
| PR | #45 |

### État à la fin de la passe

B1, M1 et la réserve sur l'escalade de protection sont corrigés. Prêt pour la recette n° 2.

### Ce qui a été fait

| Point | Correction | Tests |
| --- | --- | --- |
| B1, pilotage | Tant qu'un jalon est la seule chose qui retient une session, le pilotage relit les jalons en base à chaque tour, donc au moins toutes les cinq minutes. La base fait foi, le signal ne fait qu'accélérer. Sous `workflow.patched`, un seul marqueur par projet | `bout_en_bout/test_panne_temporal.py`, `test_jalons.py::test_jalon_leve_sans_signal_relu_au_tour_de_garde` |
| B1, API | Si Temporal ne répond pas en dix secondes, la levée reste acquise et la réponse le dit (`moteur_joignable: false`). Lever un jalon déjà levé renvoie le signal, sans changer la date, l'auteur ni le journal | `test_routes.py::test_lever_un_jalon_moteur_injoignable_puis_rejouer` |
| B1, écran | « Jalon H01 levé. Le moteur de Cadence ne répond pas pour le moment… Vous n'avez rien à refaire. » Si la réponse elle-même se perd, l'écran dit « non confirmée », jamais « non levé », et se relit | `composants.test.tsx` |
| M1 | Import de SQLAlchemy remis dans `imports_passed_through()`. Aucun autre module de workflow n'a cet oubli ; un test le vérifie désormais pour tous | `unitaires/pilotage/test_imports_des_workflows.py` |
| Réserve | Une vérification réussie, demandée par le porteur ou faite par le pilotage, ferme la question de protection ouverte (« sans objet : la branche `main` est protégée »). Un nouveau refus la laisse ouverte | `test_protection_depot.py`, deux tests |

**Test modifié** : `test_lever_un_jalon` attendait un 409 à la seconde levée. C'était l'impasse signalée par B1 ; le nouveau test vérifie le comportement demandé.

### Comment c'est vérifié

- **B1 reproduit d'abord.** Le test arrête réellement le conteneur Temporal au moins douze secondes, lève deux fois le jalon, redémarre Temporal et n'agit plus. Avec l'ancien pilotage, le projet n'est toujours pas fini 120 s après ; avec la correction, il se termine (trois passages sur trois, puis dans la suite complète).
- **Réserve et M1** : les tests échouent aussi sur le code de `62a10fe`.
- **Reprise réelle ancien → nouveau worker**, depuis `11e03b7`, sur le vrai serveur Temporal : les quatre projets vont à leur terme. Le jalon y est maintenant levé **sans** signal. Cet historique est ajouté au rejeu (`apres/projet_jalon_sans_signal.json`), soit 73 historiques.
- **Suites locales** : 1 887 tests unitaires, 423 d'intégration, 10 scénarios de bout en bout, 245 tests web, 90 essais de navigateur sur l'API réelle. Les 35 tests d'intégration et le scénario de bout en bout qui restent exigent des images de passe que cette session cloud ne peut pas construire : ils sont vérifiés par la CI.

### Durée du job « integration »

| Mesure | Avant | Après |
| --- | --- | --- |
| Rejeu des historiques, en local | 63 s (72) | 10 s (73) |
| Job en CI | 38 min 26 (`d4b8ad0`) | dans la description de la PR, une fois la CI passée |

La valeur finale n'est pas écrite ici : une poussée de plus relancerait toute la CI.

### Écarts et limites

- Après une panne, la session part au plus tard cinq minutes après le retour de Temporal, pas aussitôt.
- Pause, reprise, arrêt d'urgence et réglages passent aussi par un signal envoyé après l'écriture en base. Je ne les ai ni modifiés ni essayés pendant une panne : hors du périmètre de cette passe.

### Suites proposées

- Vérifier ces autres actions pendant une panne de Temporal, avec la même règle : la base fait foi.
- Déjà à la liste unique : option « Laisser bloquée » en double, test instable du récapitulatif.

### Prochaine étape

Recette n° 2 par un autre agent, checklist complète, avec une attention particulière à B1.
