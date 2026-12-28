# Rapport de fin de session — Correction transverse, recette sur le poste, lot 5

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-recette-poste-lot5.md` |
| Type | Développement |
| Date | 2026-12-28 |
| Agent | Claude Code |
| Environnement | `CLOUD`, Docker |
| Secrets utilisés | aucun |
| Branche | `session/correction-recette-poste-lot5` |
| Commit de départ | `5a1744b` |
| Dernier commit | voir la PR |
| PR | #55 |

## État à la fin de la session

Terminé et prêt pour la recette. RL-28 à RL-41 sont corrigés, aucun n'est reporté.

## Ce qui a été fait

### Sauvegarde du poste (RL-36)

Défaut reproduit d'abord : avec l'ancien script, les 7 nouveaux essais échouent et les 11 anciens passent. Avec le nouveau, les 18 passent.

- `make sauvegarder`, `make restaurer` et le contrôle de `make poste` traitent la base de `CADENCE_DATABASE_URL`. L'adresse est lue comme Cadence la lit, par SQLAlchemy (`cadence.base_du_poste`) : caractères encodés et paramètres après « ? » compris. Elle n'est jamais affichée.
- La base doit être dans le PostgreSQL du compose. C'est l'identifiant du serveur qui est comparé, pas l'adresse. Sinon, refus clair, rien n'est touché.
- « Cadence tourne encore » : toute connexion à une base autre que celles de service fait refuser, et le message nomme la base.
- La commande annonce la base copiée, son nombre de projets, et les autres bases du serveur qui ne sont pas dans la copie.
- Le nom de la base est lu dans la copie. Une copie d'une autre base est refusée avant toute modification : c'est le cas des anciennes copies faites avec la mauvaise base.
- Une restauration coupée est signalée puis reprise sur cette base, y compris si elle a été lancée par l'ancienne version.

### Le reste

| N° | Ce qui change | Essai qui échoue sans la correction |
| --- | --- | --- |
| RL-28 | Dollars avant jetons partout | `test_depenses.py` |
| RL-29 | Rapport antérieur au lot 4 : les jetons d'un fournisseur facturé en euros sont dits à part, sans « (abonnement) » | `test_rendu_livraison.py` |
| RL-30 | Moyenne de jetons entière, dans le rapport et à l'écran | `test_depenses.py`, `format.test.ts` |
| RL-31 | « Budget du projet : 15 €. » | `couts.test.tsx` |
| RL-32 | Projet archivé : l'accueil dit que plus rien ne démarre | `vue-ensemble.test.tsx` |
| RL-33 | Modèles, fournisseurs, sessions et dépendances écrits en entier, sur deux lignes au besoin | `captures-lot5.spec.ts` |
| RL-34 | Minicarte et zoom dans une bande sous le graphe ; titres sur trois lignes au plus | `captures-lot5.spec.ts` |
| RL-35 | Réglages annonce la lecture des sessions et des modèles. L'écran demandé avant la connexion revient après GitHub, aussi en passant de `127.0.0.1` à `localhost` ; jamais l'adresse d'un autre site | `reglages-chargement.test.tsx`, `test_retour_a_l_ecran_demande`, `connexion.setup.ts` |
| RL-37 | `make poste` relie lui-même l'interface à l'API. Des données d'exemple sont annoncées par un bandeau sur tous les écrans | `test_makefile.py`, `captures-lot5.spec.ts` |
| RL-38 | Un service ajouté par son adresse reçoit les outils et le choix d'outil, quel que soit le nom du modèle (réglage officiel `allowed_openai_params`) | `test_nom_contenant_gpt_5_inconnu_de_litellm` |
| RL-39 | Voir ci-dessous | — |
| RL-40 | Demandes d'une clé de passe durcies (ADR 0030, décision 17) | `test_demandes_passerelle.py` |
| RL-41 | La règle « conversation seule » a son essai | `test_service_libre_servi_pour_la_seule_conversation` |

RL-38, RL-40 et RL-41 ont été vérifiés dans les deux sens : la correction ôtée, l'essai échoue.

**RL-39, sans affaiblir :**

- `test_aucune_route_ne_joint_une_adresse_devenue_interne` est découpé en trois essais, témoin compris. Mêmes routes et mêmes clés ; environ 90 s chacun ici, quatre à la fois, contre une limite de 300 s.
- `test_cle_de_passe_limitee_a_ses_routes` : une route sans réponse dans le délai est redemandée seule, avec 60 s. Si elle se tait encore, l'essai échoue au lieu de la compter ouverte.
- `test_cle_d_abonnement_refusee_comme_cle_d_api` et son voisin lisent les événements en base. Essayés avec une transaction étrangère ouverte : ils échouaient, ils passent. Trois essais du journal attendent, au plus 60 s, que l'API puisse tout rendre.

## Procédure du poste déroulée

Avec un fichier d'environnement hors du dépôt, une base « pilote-essai » à côté de `cadence` et un GitHub simulé : `make migrer`, `make poste` sans aucun réglage de l'interface, connexion depuis `127.0.0.1/plan` avec second facteur, retour sur le plan, vrai projet affiché. Puis : sauvegarde refusée pendant que Cadence tourne, faite à l'arrêt ; donnée modifiée ; restauration refusée avec le mauvais environnement, réussie avec le bon ; `make poste` de nouveau, projet retrouvé.

**Ordre changé dans `docs/DEVELOPPEMENT.md`** : récupérer la version **avant** de sauvegarder. L'ancienne version copierait encore la mauvaise base.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Base de `CADENCE_DATABASE_URL` copiée et restaurée, quel que soit son nom | ✅ | `test_sauvegarde.py`, procédure déroulée |
| Adresse hors du conteneur refusée clairement | ✅ | `test_refus_clairs_sans_montrer_l_adresse` |
| Ancienne copie d'une autre base jamais prise pour la bonne | ✅ | `test_copie_d_une_autre_base_jamais_restauree` |
| `make poste` montre les vrais projets | ✅ | procédure déroulée |
| Aucun essai affaibli | ✅ | les attentes changées suivent un changement voulu (ordre des unités, rapport ancien, adresse de connexion) |
| Suites et CI vertes | ✅ | PR #55 |

## Écarts par rapport au prompt de session

- Dollars et jetons d'un même fournisseur ayant servi à la fois par clé et par abonnement, dans un rapport antérieur au lot 4 : ce rapport ne permet pas de les départager. Les jetons sont donnés sans dire d'où ils viennent.
- La lecture des modèles avait le même défaut que celle des sessions dans Réglages (« Aucun modèle » pendant le chargement) : corrigée aussi.

## Non vérifié / hypothèses

- Vrai GitHub, vrais fournisseurs et vraie clé : simulés.
- Windows, WSL et Docker Desktop.
- La liste des champs acceptés par la passerelle vaut pour OpenHands 1.16.0. Une version future peut demander de l'étendre ; elle serait refusée avec un message qui nomme le champ.
- Restauration sur le vrai poste du porteur.

## Problèmes rencontrés

- Première CI complète : trois essais en échec, corrigés. L'essai de connexion attendait un titre masqué par le panneau rouvert. Un message de sauvegarde ne nommait plus `.env` : le mot est rétabli. `test_cles_deja_emises_restreintes` envoyait, avec une clé de passe, une demande portant tous les champs possibles, désormais refusée : il envoie une vraie conversation (servie) **et** vérifie ce refus.
- La part « reste » prenait 35 min 37 s sur 40 : tous les essais de `integration/pilotage` passent dans l'autre part. Rien n'est ôté : 393 + 2 745 = 3 138 essais, l'ensemble exact.

## Prochaine étape

Recette, dans une nouvelle session de même environnement :

> Récupère la branche de la PR #55 (`git fetch origin && git checkout session/correction-recette-poste-lot5 && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/correction-recette-poste-lot5.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/correction-recette-poste-lot5.recette.md`, et fusionne la PR si tu la valides.

Le détail de RL-40 est transmis en privé.

## Correction n° 1 (après la recette n° 1, REFUSÉE)

Terminée, prête pour une nouvelle recette. Même branche, aucune migration, aucune variable nouvelle.

| Point | Ce qui change | Essai |
| --- | --- | --- |
| Défaut 1 (bloquant), RL-40 | Demandes d'une clé de passe durcies : la clé et l'accès réellement choisi sont comparés à l'arrivée de la demande, puis juste avant l'envoi | `test_demandes_passerelle.py`, vraie image, avec témoins |
| Réserve 1, RL-36 | Sauvegarde et restauration refusées dès que l'API répond, même si elle n'a encore rien lu | `test_refus_quand_l_api_seule_vient_de_demarrer` |
| Réserve 2, RL-35 | L'essai existait dans `test_securite.py` (`test_connexion_par_un_autre_nom_du_poste`), hors du fichier regardé par la recette : il échoue bien si l'écran est ôté du renvoi. Complété par une adresse étrangère | le même |
| Réserve 3, RL-40 | Une demande en flux sans usage demandé est servie | `test_flux_sans_demander_l_usage` |
| Réserve 4, RL-40 | La partie sans essai a le sien | `test_metadonnees_du_client_otees` |

Six altérations de la garde ont été essayées. Cinq faisaient échouer un essai ; la sixième, couverte par un second contrôle, a maintenant son essai propre.

**Limite de la réserve 1** : l'API est reconnue par son port habituel (8000). Lancée à la main sur un autre port et sans aucune demande reçue, elle n'est pas vue. `make poste` et `make api` emploient ce port.

**Non vérifié** : inchangé. Détail de RL-40 transmis en privé.

Recette à relancer dans une nouvelle session, avec la même phrase que ci-dessus.

**CI de la correction** : `test_relever_depuis_le_dialogue_relance_le_projet` a échoué, sans lien avec ce lot. Son horloge simulée avance de plusieurs heures ; en soirée, la reprise tombe le lendemain et Cadence écrit à raison « a repris le 29 décembre à 0 h 04 », ce que l'essai n'acceptait pas. Reproduit ici, puis corrigé : il compare maintenant le message entier au moment exact de la passe.

**Durée de la CI** : l'exécution suivante a été coupée à la limite de 40 min, sans aucun échec, sur une machine environ 46 % plus lente (mêmes essais : 26 puis 38 min). La limite n'est pas allongée : `integration/pilotage` est coupé en deux, soit trois parts en tout. Aucun essai perdu ni en double, contrôlé par `test_ci.py` et par le job `integration`.
