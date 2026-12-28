# Rapport de fin de session — Correction « recette sur le poste », lot 3

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-recette-poste-lot3.md` |
| Type | Correction transverse, développement (passe 1) |
| Date | 2026-12-27 |
| Agent | Claude Code |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/correction-recette-poste-lot3` |
| Commit de départ | `0c36181` (même code que `aa0d2d9`, la version du poste) |
| Dernier commit | voir la PR |
| PR | #51, remplacée par celle de la branche `session/correction-recette-poste-lot3-v2` (voir « Correction n° 1 ») |

## État à la fin de la session

Terminé et prêt pour la recette. Tous les défauts du lot sont traités, aucun n'est reporté. L'état de la CI du dernier commit est dans la PR.

## Ce qui a été fait

| Défaut | Correction | Essai |
| --- | --- | --- |
| **RL-16** | Une réponse ou une approbation envoyée worker arrêté est écrite dans l'historique de Temporal par un signal : elle survit à son redémarrage et s'applique une fois. L'écran dit « Réponse enregistrée, en attente de l'exécuteur » ; un second envoi est refusé tant que le premier attend ; une réponse devenue impossible est écartée, avec la raison | `test_panne_temporal.py` (réponse et plan, vrai serveur ; perte constatée avant), `test_escalades.py`, `test_routes.py` |
| **RP-33** | Les échanges précédents sont transmis comme contexte, séparés de la question ; elle est seule et en dernier | `test_seule_la_derniere_question_est_posee`, `test_question_restee_sans_reponse_oubliee` ; défaut puis correction constatés avec un modèle local |
| **RP-47** | Défauts et réserves de l'agent enregistrés en entier, secrets masqués, et affichés sur la fiche. Une ancienne recette sans détail renvoie à la PR | `test_defauts_de_recette.py` (5 échecs avant), `fiche-session.test.tsx` |
| RP-34 | Passes, motifs de refus et modèles par session donnés à l'assistant | `test_passes_de_chaque_session` |
| RP-35 | « Le projet attend vos essais de la version X » | `test_livraison_a_essayer` |
| RL-22 | Hausse insuffisante annoncée avant confirmation ; reprise due au renouvellement dite comme telle, avec sa date | `test_hausse_…`, `test_reprise_due_au_renouvellement` |
| RL-23 | Plus rien d'affirmé que Cadence ne sache | `test_rien_d_affirme_quand_une_autre_session_travaille` |
| RP-29 | L'assistant nomme la condition qui manque et où la régler | `test_condition_manquante_nommee` |
| RP-30 | Exclure un modèle ne concerne que les agents ; Réglages dit quel modèle répond à l'assistant | `test_modele_exclu_reserve_a_l_assistant` |
| RP-44, RP-48 | La fiche, la Vue d'ensemble et l'assistant donnent la vraie raison : sessions qui occupent les fichiers (avec lien), dépendance, jalon, pause, créneau, limite. Une fusion retenue le dit, dans le Journal aussi | `test_attentes.py` (intégration et unitaire, dont l'accord avec l'ordonnanceur sur des plans tirés au hasard) |
| RP-46 | Comportement gardé et expliqué dans `domaine/ordonnancement.py` : une question peut attendre des jours, retenir ses fichiers arrêterait les autres. L'écran dit après qui la session passera | `test_bloquee_dit_qu_elle_passera_apres_l_autre` |
| RP-51 | À égalité, une session déjà commencée passe avant une neuve | `test_a_egalite_…` (unitaire et intégration, échoue sans la correction) |
| RL-8 | Déjà corrigé par #46 ; vérifié | `jalons.test.ts` |
| RP-5 | Consigne sur les points d'extension. À l'approbation : « Ce qui avancera ensemble », par étapes, et les fichiers partagés qui retiennent des sessions indépendantes | `test_parallelisme.py`, `test_planification.py`, `approbation-plan.test.tsx` |
| RP-20, suite | Consigne : chercher **tous** les essais existants que le changement contredit | `test_gabarits.py`, prompt réellement envoyé |
| RL-17 | Reproduit (2 cas), puis corrigé : toute réponse sans décision rouvre la question du plan différentiel | `test_plan_differentiel_reponse_sans_decision_question_rouverte` |
| RL-18 | Montant refusé annoncé pendant la saisie | `limite.test.ts` |
| RL-20 | Projet archivé : aucun réglage actif | `reglages.test.tsx` |
| RL-24 | Verrous pris dans le même ordre | `test_relever_une_limite_pendant_un_enregistrement_d_acces` (interblocage avant) |
| RL-25 | Dépense comptée au maximum après une coupure : expliquée | texte relu dans Réglages (capture `lot3-6-…`), sans essai propre |
| RL-26 | Cinq réponses à la fois ; la suivante est refusée aussitôt | `test_trop_de_questions_simultanees_refus_immediat` |
| RQ-3 | Le worker réveille les projets à son démarrage | `test_au_demarrage_du_worker_…` (échoue sans la correction) |
| RL-1 | Le contrôle compte les cas d'un `parametrize` par fichier | `test_cas_retire_d_un_parametrize_et_compense_ailleurs` |
| RL-3 | Dossiers usuels reconnus sans `/` final ni casse | `test_perimetre.py` |
| RL-5 | Cause : le flux attendait deux secondes dès qu'une transaction, même sans rapport, était ouverte dans PostgreSQL. Il relit maintenant sans tarder | `test_transaction_sans_rapport_…` (1,7 s de retard avant) |
| RL-14, RL-27 | Les essais attendent que l'agent simulé soit vraiment lancé | `test_fermeture_session.py`, `test_changement_specification.py` |
| RL-15 | Essai dédié au tour de garde | `test_tour_de_garde_sans_aucun_signal` : 3 échecs sur 3 sans le tour de garde |
| RL-21 | Annulation par `banc.annuler` | `test_moteur_neutre.py` (CI) |
| RL-19, poste | `make sauvegarder` et `make restaurer` (les deux bases ensemble), `make poste` (tout en une commande), remède du port 55432 | `test_sauvegarde.py` ; `make poste` lancé à la main jusqu'à la lecture de la configuration |

Décisions : [ADR 0029](../docs/adr/0029-reponse-gardee-par-temporal.md) ; ADR 0027 précisé (points 2, 7 et 9), points 11 et 12 de l'ADR 0026 remplacés.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Rejeu des historiques | ✅ | 124 rejeux, dont 16 nouveaux |
| Reprise réelle ancien worker → nouveau | ✅ | `aides/historiques_poste_lot3.py`, vrai serveur Temporal, depuis le code du poste : projet en pause avec une fusion retenue et une session bloquée, livraison dont le nom de version est à choisir, deux plans différentiels. Réponses envoyées worker arrêté, Temporal arrêté puis relancé : chacune appliquée une fois, la session débloquée passe avant la neuve, aucune passe lancée deux fois |
| Compatibilité des workflows | ✅ | Deux `workflow.patched`, appelés seulement si la décision change ; tous deux présents dans les historiques repris |
| Aucun essai supprimé ni affaibli | ✅ | Trois attendus changent, car ils décrivaient un défaut : `limite.test.ts` (RL-18), `test_recette_finale_guide_et_defauts_traduits` (RP-47), `conversion.test.ts` (liste des écrans à relire) |
| Suites locales | ✅ | 2 025 essais unitaires et 560 d'intégration réussis (hors images de passe et passerelle, lancés par la CI) ; Vitest 288 ; Playwright : captures des lots 2 et 3 |
| Accessibilité, clavier, 1 280 et 390 px, clair et sombre | ✅ | axe-core et clavier dans `captures-lot3.spec.ts` |

## Écarts par rapport au prompt de session

- Captures : l'API GitHub ne permet pas de joindre une image à un commentaire. Elles sont dans l'artefact `captures-web` de la CI (`lot3-*`).
- RP-46 n'est pas corrigé mais expliqué, comme le demande la fiche.

## Non vérifié / hypothèses

- **Effet des consignes (RP-5, RP-20) sur un vrai modèle** : la clé Mistral de l'environnement est refusée (401). Seule leur présence dans les prompts envoyés est vérifiée. RP-33 n'a été essayé que sur un modèle local.
- `make poste` n'a pas été mené jusqu'à l'API démarrée : la configuration du porteur manque ici. Jamais essayé sous WSL.
- Port 55432 déjà pris au moment de le réserver : redémarrer avant d'ouvrir Docker est une hypothèse.
- Essais qui construisent les images de passe : non exécutables ici, ils tournent dans la CI.

## Problèmes rencontrés

- Le premier essai du tour de garde (RL-15) réussissait même sans lui. Il a été réécrit, puis éprouvé en cassant le code.
- **Régression trouvée par la CI** : les réglages d'un projet archivé une fois désactivés (RL-20), le tableau des notifications ne défilait plus au clavier à 390 px. Il prend maintenant lui-même le focus, hors des groupes désactivés ; l'essai est inchangé.
- **Essai instable, antérieur au lot** : `test_relances_a_24_puis_72_heures_puis_reste_ouverte` a échoué une fois en CI (`[1, 86400, 259200]`). Il arrondissait à la seconde le temps réel d'écriture de l'escalade. Reproduit en ralentissant cette écriture de 0,7 s. Il lit maintenant dans l'historique les instants décidés par le workflow ; un décalage de 2 s d'une relance ou du premier envoi le fait toujours échouer. La CI n'a pas été relancée sur le même commit.
- **S-32** (#50) n'est pas fusionnée. La migration de ce lot est la 0017 et suit la 0015 ; celle de S-32 est la 0016. **La seconde PR fusionnée doit reprendre `main` et rechaîner la sienne**, sinon Alembic voit deux têtes. L'assistant devra aussi écarter les modèles retirés par S-32 (`api/assistant/acces.py`).

## Mise à jour du poste

Procédure complète : `docs/DEVELOPPEMENT.md`, « Mettre à jour et exploiter un poste ». Depuis `backend/` :

1. Mettre le projet en pause, attendre la fin de la passe en cours, puis arrêter l'interface, l'API et le worker. Laisser PostgreSQL et Temporal démarrés.
2. `git checkout main && git pull origin main` : la version actuelle du poste n'a pas encore `make sauvegarder`.
3. `make sauvegarder`.
4. `uv sync --frozen`, `make migrer`, puis `pnpm install --frozen-lockfile` dans `web/`.
5. `make poste`, contrôler l'état, puis reprendre le projet.

Aucune variable nouvelle, aucune image de passe à reconstruire. Une question ouverte ou une réponse en attente est conservée.

## Prochaine étape

Recette dans une nouvelle session `CLOUD` : `sessions/correction-recette-poste-lot3.recette.md`, sur la PR #51. À éprouver en priorité : RL-16 avec Temporal redémarré, trois questions libres de suite, une recette refusée avec tous les critères atteints, les motifs d'attente qui apparaissent puis disparaissent, la reprise depuis la version du poste.

## Correction n° 1

| Champ | Valeur |
| --- | --- |
| Type | Correction n° 1 (passe 2), après la recette n° 1 (`rapports/correction-recette-poste-lot3.recette.md`) |
| Date | 2026-12-28 |
| Environnement | `CLOUD`, aucun secret |
| Branche | `session/correction-recette-poste-lot3-v2`, un seul commit depuis `main` |

D1 à D6 et R2 à R6 sont corrigés, aucun n'est reporté. R1 est une limite du petit modèle local de la recette : rien à changer. Ce qui suit remplace, plus haut, les lignes sur S-32, le numéro de migration et la procédure du poste.

| Point | Correction | Essai |
| --- | --- | --- |
| **D1** | Un refus de fusion (405, 409) ou une panne réseau de GitHub n'arrête plus la planification, par le bouton comme par la réponse à la question. Le motif est dit en clair et écrit au Journal, la question reste posée, une nouvelle approbation aboutit. Une approbation envoyée à une planification déjà arrêtée est refusée, avec « Relancer la planification ». Même erreur cherchée ailleurs : les signaux entre workflows, dans le projet, la livraison et la session, n'arrêtent plus celui qui les envoie | `test_fusion_du_plan_refusee_par_github_puis_nouvelle_approbation` (trois chemins, trois pannes), `test_plan_du_planificateur_jamais_approuve_sans_sa_planification`, `test_signaux_abrites.py` |
| **D2** | Les secrets sont masqués avant toute coupe, partout où un texte d'agent est raccourci (`domaine/masquage.py`, `couper`) | `test_notifications.py`, `test_cloture.py` |
| **D3** | La restauration prépare tout à côté, puis échange. Elle crée le rôle et la base qui manquent sur une machine neuve. En cas d'échec, l'état d'avant est remis et le message le dit. Refusée tant que Cadence tourne | `test_sauvegarde.py` : machine neuve, trois fichiers abîmés, panne en plein échange, Cadence en marche |
| **D4** | Une raison d'attente disparaît dès qu'une passe a démarré ou qu'une limite a été relevée | `test_attentes.py` |
| **D5** | `make poste` s'arrête avant tout démarrage si l'API ou l'interface répondent déjà. Le worker prend un verrou PostgreSQL : un second refuse de démarrer, même lancé seul ; un worker tué rend sa place | `test_un_second_worker_est_refuse`, `test_poste_refuse_de_doubler_un_cadence_en_marche` |
| **D6** | Deux réponses simultanées : la seconde reçoit 409, l'écran montre celle qui s'applique | `test_routes.py` (deux réponses gardées avant la correction) |
| **R2** | Choix de pilotage : un modèle exclu ne sert plus à l'assistant, sauf choix explicite dans Réglages. La carte d'exclusion dit l'effet, et l'assistant dit ce qui manque. Modèles retirés ou non servis par la passerelle écartés aussi (ADR 0027, point 7) | `test_assistant.py`, `reglages.test.tsx` |
| **R3** | La sauvegarde rappelle qu'elle est sensible et que `.env` n'y est pas | `test_sauvegarde.py` |
| **R4** | Message clair à la place de « Activity task failed » | essai de D1 |
| **R5** | « Bearer … » et « mot de passe : … » masqués, sans toucher aux phrases ordinaires | `test_notifications.py` |
| **R6** | L'essai du dialogue attendait des durées fixes et comptait ses captures dans son délai. Il attend maintenant le thème et la fin des animations, et chaque capture a son propre délai | Réussi à pleine vitesse, puis avec un navigateur ralenti quatre fois (53 s là où le délai était de 30 s) |

### Intégration de S-32

- La migration du lot est la **0018**, après `0017_modeles_a_l_essai`. De 0015 à 0018 avec des données : rien de saisi ne change, et le retour arrière garde tout (`test_poste_de_0015_a_la_derniere_revision_avec_ses_donnees`).
- Raisons d'attente : relues, elles concordent. Un modèle retiré, sans tarif ou non servi mène à une session bloquée avec sa question, que l'écran affiche.

### Compatibilité

- Un `workflow.patched` de plus, `planification-refus-de-fusion-<n>`, appelé seulement en cas de refus.
- Reprise réelle depuis `aa0d2d9` rejouée : aux cas de la passe 1 s'ajoutent deux plans proposés par l'ancien code, dont GitHub refuse la fusion une fois, par la question puis par le bouton. Leurs historiques sont rejoués en CI.

### Décision du pilote : nouvelle branche

J'ai poussé dans `f7083d4` un exemple factice que gitleaks prend pour un vrai en-tête d'autorisation. Aucun vrai secret, mais la CI relit tout l'historique. Ni le contrôle ni l'historique n'ont été touchés. Comme en S-07, le pilote a autorisé une branche `-v2` depuis `main`, au contenu identique, en un seul commit, et une PR qui remplace la #51. L'exemple y est écrit autrement ; l'essai vérifie la même chose.

### Essais modifiés

- `9-moteur-injoignable.spec.ts` approuvait un plan de planificateur sans planification, ce que D1 refuse désormais à raison. Ses données décrivent maintenant un plan sans planificateur ; ses vérifications sont inchangées, et le refus a son propre essai.
- `9b-dialogue.spec.ts` contrôle l'accessibilité à la position capturée. À une position due au hasard, le bouton « Demander à Cadence » pouvait recouvrir une case à 390 px.

- `reglages.test.tsx` : l'essai d'exclusion, trop long pour ses 5 s sur une machine chargée, est scindé en trois, avec les mêmes vérifications et un délai propre à cet écran.

### Trouvé en plus

Au démarrage du worker, le réveil des projets (passe 1) envoyait tous ses signaux à la fois et n'écoutait pas l'ordre d'arrêt : avec 1 455 projets dans une base d'essais, Ctrl+C prenait plus de 40 s. Il les envoie maintenant par groupes de vingt, et l'arrêt l'interrompt : moins de 2 s dans la même base (`test_l_arret_interrompt_le_reveil_des_projets`, `test_reveil_par_petits_groupes`).

### Limites

- Un mot de passe fait d'un seul mot en minuscules, sans guillemets (« mot de passe : bonjour »), n'est pas masqué : la règle effacerait des phrases ordinaires.
- Un titre de défaut déjà coupé en base avant ce lot ne peut pas être réparé.
- `make poste` n'a pas été mené jusqu'à l'API démarrée ici, et reste `non vérifié` sous WSL.
- Le verrou du worker ne protège pas d'un worker d'une version antérieure : il faut l'arrêter avant de mettre à jour.

### Mise à jour du poste

Depuis `backend/`, détail dans `docs/DEVELOPPEMENT.md` :

1. Mettre le projet en pause, attendre la fin de la passe, arrêter l'interface, l'API et le worker. Laisser PostgreSQL et Temporal démarrés.
2. **Vérifier qu'aucun ancien terminal ne garde un worker** : `pgrep -af cadence.pilotage.worker` n'affiche rien.
3. `git checkout main && git pull origin main`, puis `make sauvegarder`. **Copier `.env` à part**, en lieu sûr comme la sauvegarde.
4. `uv sync --frozen`, `make migrer` (révisions 0016 à 0018), puis `pnpm install --frozen-lockfile` dans `web/`.
5. Vérifier que le worker reçoit la même `CADENCE_COFFRE_CLE` que l'API (S-32), puis `make poste`.
6. Contrôler l'état, puis reprendre le projet.

### À rejouer en recette

1. Refus de fusion du plan (405, 409, réseau), par le bouton et par la question, puis nouvelle approbation.
2. Restauration sur une pile neuve, et avec un fichier abîmé.
3. `make poste` lancé deux fois ; worker lancé seul en double.
4. Exclure le modèle de l'assistant, puis le choisir explicitement.
5. Deux réponses au même instant ; raison d'attente entre deux passes.
