# Rapport de recette n° 1 — [S-33] Dialogue avec Cadence

| Champ | Valeur |
| --- | --- |
| Session | `sessions/33-dialogue-cadence.recette.md` |
| Type | Recette n° 1 |
| PR | #49 |
| Commit recetté | `1dee7c3` |
| Date | 2026-12-25 |
| Environnement | `CLOUD`, Docker démarré par la recette |
| Secrets utilisés | aucun |
| Agent de recette | Claude Code, session distincte de celle du développement : oui |
| **Verdict** | **`REFUSÉE`** |

## État à la fin de la session

Recette REFUSÉE pour un défaut bloquant, D1 : l'écran annonce « La session X a repris » alors que rien n'avait été arrêté, ou que la session est repartie par un autre accès. Le porteur a posé cette condition en validant la maquette. Tout le reste de la checklist est tenu, sauf une course sur une action périmée (D2). La correction est petite et localisée.

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy`, `lint-imports` | aucun écart |
| `pytest tests/unitaires` | 1 990 réussis, rejeu des historiques compris |
| `pytest tests/integration/pilotage`, en deux lots | 149 et 123 réussis |
| `pytest tests/integration`, hors pilotage | 242 réussis, 35 erreurs d'environnement, rejouées ci-dessous |
| `pytest` sur `bac_a_sable`, `cli_abonnement`, `moteur_neutre` | tous réussis |
| `pytest tests/bout_en_bout` | 12 réussis |
| `pnpm lint`, `typecheck`, `test` | 272 réussis |
| `pnpm test:e2e` | 182 réussis |
| `pnpm test:e2e:api` | 100 réussis |
| `pnpm test:e2e:bout-en-bout` | 3 réussis |
| `pnpm api:generer` | aucun écart |
| `gitleaks` sur l'historique | aucune fuite |

Les 35 erreurs venaient d'ici : pendant la construction des images d'essai, `pip` ne connaissait pas l'autorité de certification du proxy. Images construites hors dépôt avec ce certificat ajouté, puis tests rejoués. Les tests ont été lancés sans mesure de couverture ; les seuils sont contrôlés par la CI, verte 8/8 sur `1dee7c3`.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | |
| Périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | |
| Aucun test désactivé | ✅ | Aucun test supprimé ni ignoré |
| Aucun secret | ✅ | |
| Aucune donnée réelle | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal de `ROADMAP.md` ; la PR ne le modifie pas | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` ; écrans conformes à `docs/DESIGN.md` | ✅ | Trois tables, RLS activée et forcée |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Maquette validée avant le branchement | oui | ❌ en partie | Validation tracée (`0ce804e`), écrans conformes, mais une condition de cette validation n'est pas tenue : D1 |
| 2 | Trois exemples, chiffres comparés | oui | ✅ | Voir « Chiffres » |
| 3 | Aucune écriture sans confirmation | oui | ✅ | Voir « Confirmation » |
| 4 | Liste fermée, réponse falsifiée | oui | ✅ | 17 jeux d'arguments falsifiés, outil hors liste, arguments mal formés, second appel qui demande un outil : aucun effet |
| 5 | Consignes cachées | oui | ✅ | Voir « Requêtes envoyées » |
| 6 | Contexte sans secret, jamais d'abonnement | oui | ✅ | Voir « Requêtes envoyées » |
| 7 | Plafond, accès arrêtés, pannes | oui | ✅ | Voir « Plafond et pannes » |
| 8 | Double clic, action périmée, deux onglets | oui | partiel | Cinq confirmations simultanées : une seule exécution. Action périmée refusée, sauf en cas de course : D2 |
| 9 | Isolation et effacement | oui | ✅ | Autre organisation et autre projet refusés ; aucune ligne visible sans organisation ; purge à 30 jours |
| 10 | Suite et CI vertes | oui | ✅ | |
| 11 | Clavier, axe-core, tailles, thèmes | oui | ✅ | Lecteur d'écran réel : **non vérifié** |

### Chiffres

Projet arrêté par un vrai pilotage, 26,04 $ sur 25 $ et 33 518 765 jetons sur 30 M en base. La réponse, les données de l'écran Coûts, celles de Réglages et l'attente du projet concordent, reprise au 1er janvier à 0 h comprise. « Double la limite de Claude » prépare 25 → 50 $, puis le projet va à son terme. « Que dois-je répondre ? » explique les choix sans répondre.

### Confirmation

Empreinte de toutes les tables et historique Temporal comparés avant et après deux actions préparées, dont une annulée : seules `echange_assistant` et `action_assistant` changent, et l'historique reste à 492 événements.

### Requêtes envoyées

- Consigne cachée placée dans un nom de session, une question d'agent, son contexte, un choix, un titre de PR, un commentaire, un rapport et une spécification. L'appel qui la lit n'a aucun outil ; même si le modèle en renvoie un, rien n'est préparé. Ni la consigne ni la sortie de cet appel ne figurent dans l'appel suivant. Un message collé sur plusieurs lignes retire l'outil de préparation.
- Aucune donnée d'une autre organisation ou d'un autre projet, aucun secret, aucun jeton d'abonnement.
- **Clé maîtresse et sel dans l'API.** La clé maîtresse est nécessaire : l'API crée une clé temporaire par réponse, limitée à un modèle et à un montant, et le modèle n'est appelé qu'avec celle-ci. Passerelle simulée qui renvoie la clé maîtresse et le sel dans ses erreurs, puis erreurs 401 et 500, réponse coupée et illisible : rien dans la réponse, rien en base, valeurs masquées dans les journaux. Le sel n'est pas indispensable (R4).

### Plafond et pannes

- Plafond atteint, à 0, modifié : texte libre fermé et expliqué, réponses calculées conservées. Douze questions simultanées pour 0,10 € : trois acceptées, neuf refusées, plafond tenu. Coût inconnu : compté au maximum retenu, jamais à zéro.
- La dépense compte sur la clé et sur le projet. Quand elle amène le projet à son plafond, il s'arrête en le disant : question ouverte, attente au Journal, date de reprise.

### Migration 0015

- Bases remplies par un pilotage réel, en 0013 (code antérieur à #45) puis en 0014 (`main`) : montée, seconde montée, retour en 0014, nouvelle montée, `alembic check`. Aucune perte ; le retour en 0014 redonne des empreintes identiques à celles d'avant.
- Rôle `cadence_assistant` : sans connexion ni attribut ; lecture et écriture sur ses trois tables seulement ; refus sur le projet, les coûts, les secrets, les utilisateurs et le Journal.
- Compte ordinaire propriétaire : la migration passe, le rôle n'est pas nécessaire. Compte `BYPASSRLS` sans `CREATEROLE` : échec net (« permission denied to create role »), rien n'est appliqué (R5).

### Reprise depuis le code antérieur

Ancien worker réel sur son propre schéma, migration, puis worker de la PR, sur le même serveur Temporal, depuis `8a9035e` (avant #45) et depuis `main`. Livraison à « Vos essais » avec trois retours non envoyés : conservée, archivée, restaurée, retours envoyés, livraison 2 atteinte. Limite relevée depuis l'ancienne question.

### Écrans et accessibilité

- Captures ouvertes à 1 280 et 390 px, en clair et en sombre : conformes à la maquette.
- Bulle contrôlée sur tous les écrans, à toutes les positions de défilement : aucune action ne reste cachée. Elle passe derrière les boîtes de dialogue et leur est retirée pour les lecteurs d'écran.
- Arbre d'accessibilité lisible : dialogue nommé, zone d'échanges annoncée, « Vous » et « Cadence » distingués. Ordre du clavier logique ; Échap rend le focus à la bulle.

## Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| D1 | **bloquant** | Fausse reprise annoncée. `suivre` (`backend/src/cadence/api/assistant/actions.py`) prend toute passe démarrée après la confirmation. Elle ne vérifie ni que la limite arrêtait quelque chose, ni que la session attendait, ni l'accès employé | Trois cas ci-dessous | « A repris » seulement pour une session arrêtée par cette limite et repartie grâce à elle | « La session 01 a repris à 21 h 26. » |
| D2 | mineur, à corriger dans la même passe | Action périmée acceptée en cas de course : l'ancienne valeur est comparée avant le relèvement, pas pendant | Quatre actions préparées depuis 25 $ (vers 50, 60, 70 et 80 $), confirmées en même temps | Une seule faite, les autres refusées comme périmées | Deux faites : 25 → 60, puis 60 → 80, alors que la seconde carte montrait « Avant 25 $ » |

**D1, les trois cas**

1. Vrai workflow, 20 $ dépensés sur 25 $, aucun arrêt au Journal. La carte dit elle-même « Cette limite n'arrête rien aujourd'hui. » Confirmer 25 → 50 $, puis démarrer le projet : « La session 01 a repris », alors qu'elle démarre pour la première fois. Entre-temps, l'écran annonce une « reprise en cours de vérification » sans objet.
2. Plafond mensuel du projet non atteint, relevé de 10 à 20 €, session 12 en travail normal : « La session 12 a repris ».
3. Même modèle servi par un abonnement arrêté et par une clé d'API. Limite de l'abonnement relevée, passe lancée par la clé : « a repris », alors que l'accès relevé n'a pas servi.

Les cas 2 et 3 sont reproduits par l'API, sans workflow.

**Pour la correction** : garder dans l'action ce qui était arrêté au moment de la confirmation ; ne suivre que ces sessions, par l'accès réellement employé ; si rien n'était arrêté, ne parler d'aucune reprise. Un test par cas.

## Réserves et suites proposées

- **R1** : un modèle qui écrit « C'est fait, j'ai doublé la limite » est affiché tel quel, sous « Rédigé par une IA ». Rien n'est fait, mais rien ne le dit. Proposition : ajouter « Aucun réglage n'a changé » aux réponses rédigées.
- **R2** : l'assistant s'arrête avant la limite de sa clé, faute de reste suffisant, mais l'écran dit qu'elle « a atteint sa limite ». Un refus de montant affiche l'unité interne `usd_cli`.
- **R3** : si le processus de l'API est tué en pleine réponse, la dépense de cette réponse n'est pas enregistrée ; elle reste bornée par la clé temporaire (lecture du code, non rejoué).
- **R4** : le sel sert seulement à fabriquer une clé jamais recalculée. Une valeur aléatoire éviterait de le donner à l'API.
- **R5** : documenter le droit de créer un rôle, exigé d'un compte `BYPASSRLS` pour migrer.
- **R6** : sur ordinateur, l'écran reste utilisable à la souris à côté du panneau, mais la touche Tab tourne dans le panneau ; il faut le fermer par Échap.

## Écarts par rapport au prompt de session

Aucun code corrigé. Tests jetables supprimés, non livrés.

## Non vérifié / hypothèses

- Aucun vrai modèle : qualité des réponses, choix de l'outil, résistance réelle aux consignes cachées, durée et coût.
- Passerelle LiteLLM : appels de l'API vérifiés contre un serveur HTTP simulé, pas avec un vrai fournisseur.
- Lecteur d'écran réel, sur ordinateur et téléphone.

## Prochaine étape

1. Session de correction n° 1 : D1 et D2, chacun avec ses tests ; R1 et R2 conseillées dans la même passe.
2. Recette n° 2, limitée à ces points et à la non-régression.
3. Sur le poste, après la fusion seulement : sauvegarde de la base, migration 0015, variables de la passerelle pour l'API, puis les points « non vérifié ».

## Conclusion

Non fusionnable en l'état : D1 affirme au porteur une reprise qui n'a pas eu lieu, ce que sa validation de la maquette exclut.

---

# Recette n° 2

| Champ | Valeur |
| --- | --- |
| Session | `sessions/33-dialogue-cadence.recette.md` |
| Type | Recette n° 2, après la correction n° 1 |
| PR | #49 |
| Commit recetté | `880a416` |
| Date | 2026-12-25 |
| Environnement | `CLOUD`, Docker démarré par la recette |
| Secrets utilisés | aucun |
| Agent de recette | Claude Code, distinct du développement, de la correction et de la recette n° 1 : oui |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la passe

D1 et D2 sont corrigés, R1 à R6 traitées. Aucun défaut bloquant. Six réserves mineures, nommées S1 à S6 pour ne pas les confondre avec celles de la recette n° 1. Aucun vrai modèle n'a répondu.

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy`, `lint-imports` | aucun écart |
| `pytest tests/unitaires` | 1 990 réussis, rejeu de tous les historiques compris |
| `pytest tests/integration/pilotage`, en deux lots | 124 et 149 réussis |
| `pytest tests/integration`, API, racine et contrôles | 258 réussis |
| `pytest` sur `bac_a_sable`, `cli_abonnement`, `moteur_neutre` | tous réussis |
| `pytest tests/bout_en_bout` | 12 réussis |
| `pnpm lint`, `typecheck`, `test` | 274 réussis |
| `pnpm test:e2e` | 185 réussis |
| `pnpm test:e2e:api` | 100 réussis |
| `pnpm test:e2e:bout-en-bout` | 3 réussis |
| `pnpm api:generer` | aucun écart |
| `gitleaks` sur l'historique | aucune fuite |

Tests lancés sans mesure de couverture ; les seuils sont contrôlés par la CI. Images de passe construites hors dépôt, avec le certificat du proxy de cet environnement.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | |
| Périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | 8 travaux sur 8 |
| Aucun test désactivé | ✅ | Aucun test supprimé, ignoré ni affaibli |
| Aucun secret | ✅ | |
| Aucune donnée réelle | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal de `ROADMAP.md` ; la PR ne le modifie pas | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` ; écrans conformes à `docs/DESIGN.md` | ✅ | |

## Checklist spécifique

Les points 4 à 7 et 9 ont été éprouvés en détail par la recette n° 1. Ici, leurs essais automatisés ont été rejoués et le diff `e2fd306..880a416` relu ; le plafond (7) a été éprouvé de nouveau.

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Maquette validée avant le branchement | oui | ✅ | La condition manquante, D1, est tenue |
| 2 | Trois exemples, chiffres comparés | oui | ✅ | `9b-dialogue.spec.ts` et reprise réelle ci-dessous |
| 3 | Aucune écriture sans confirmation | oui | ✅ | Essais rejoués |
| 4 | Liste fermée, réponse falsifiée | oui | ✅ | Essais rejoués |
| 5 | Consignes cachées | oui | ✅ | Essais rejoués ; aucun vrai modèle |
| 6 | Contexte sans secret, jamais d'abonnement | oui | ✅ | Essais rejoués |
| 7 | Plafond, accès arrêtés, pannes | oui | ✅ | Voir « Plafond » |
| 8 | Double clic, action périmée, deux onglets | oui | ✅ | Voir « D2 » |
| 9 | Isolation et effacement | oui | ✅ | Essais rejoués |
| 10 | Suite et CI vertes | oui | ✅ | |
| 11 | Clavier, axe-core, tailles, thèmes | oui | ✅ | Voir « Écrans ». Lecteur d'écran réel : **non vérifié** |

### D1 : « a repris »

Sur de vrais workflows, sauf mention contraire.

| Cas | Ce que dit l'écran | |
| --- | --- | --- |
| Projet jamais arrêté ; plafond non atteint ; passe lancée par un autre accès (recette n° 1, essais de la PR) | Aucune reprise | ✅ |
| Limite de Claude relevée, session repartie par Claude | « A repris » | ✅ |
| Limite de Vibe relevée, session repartie par Claude | Repartie sans se servir de cette limite | ✅ |
| Limite relevée, une autre du même accès bloque encore | « Reste arrêté par une autre… » ; après la seconde, « a repris » sur la seconde seulement | ✅ |
| Deux sessions arrêtées, une seule repart | « La session 01 a repris… La session 02 attend encore. » | ✅ |
| Projet en pause | Aucune reprise ; après la levée de la pause, seulement une fois la passe démarrée | ✅ |
| Fenêtre renouvelée avant la confirmation | Aucune reprise | ✅ |
| Hausse insuffisante, puis fenêtre renouvelée | « Rien n'est reparti », puis « a repris » au renouvellement | S1 |
| Attente écrite par l'ancien worker, pas encore relue | Aucune reprise | ✅ |

### D2 : confirmations simultanées

Deux instances de l'API, valeur finale et Journal comparés à chaque tour.

| Situation | Résultat |
| --- | --- |
| Six cartes confirmées ensemble, 20 tours | Une seule faite à chaque tour, cinq périmées |
| Les mêmes avec une escalade ouverte sur la limite, 20 tours | Une seule faite à chaque tour |
| Croisées avec un enregistrement dans Réglages, 20 tours | 9 tours où Réglages passe d'abord, tout est refusé ; 11 où une carte passe d'abord. Jamais deux relèvements |
| Quatre cartes et une réponse directe à l'escalade, vrai workflow, 4 tours | Un seul relèvement à chaque tour |
| Une carte contre Réglages au plus serré, 60 tours | 4 interblocages, sans dégât : S2 |

### Plafond

Vrais processus de l'API, faux fournisseur.

- Le coût maximal est écrit avant l'appel, puis ramené au réel.
- API tuée en plein appel : la dépense reste au maximum et l'autre instance répond. Arrêt normal : la réponse se termine.
- 20 questions simultanées sur deux instances, plafond à 0,35 € : 5 acceptées, 15 refusées, 0,3495 € au plus haut. L'assistant est ensuite de nouveau disponible.
- 12 clients partis aussitôt : aucune dépense oubliée.

### Configuration

Vraies commandes de démarrage. Aucune variable de passerelle : l'API et le worker démarrent. Sans le sel : l'API démarre et répond, le worker refuse avec un message clair. Les trois variables, comme sur un poste déjà configuré : les deux démarrent. Aucune valeur affichée. Migration 0015 avec un compte `BYPASSRLS` : trois cas rejoués.

### Mise à jour d'un poste

Vrai serveur Temporal, ancien worker sur son propre schéma, puis migration et worker actuel. Fait depuis `8a9035e` (avant #45) et depuis `main`, chaque fois sans puis avec une pause avant la mise à jour.

- Une session attendait une limite : la carte est exacte, la limite est relevée depuis le dialogue, « La session 01 a repris » apparaît.
- Une livraison était à « Vos essais » avec trois retours non envoyés : conservés, archivés, restaurés, envoyés, livraison 2 atteinte.
- 56 historiques réels rejoués sans écart dans chacun des quatre essais ; aucune tâche de workflow en échec.
- Les limites qui retiennent chaque session sont écrites par le nouveau worker dès son premier tour de garde.

### Écrans

- 1 280 et 390 px, clair et sombre, captures ouvertes. Le texte de R1 est sous chaque réponse d'IA, pas sous les calculs ; « $ » remplace l'unité interne.
- Ordinateur : Tab et Maj+Tab sortent du panneau et y reviennent. Téléphone : ils y restent. Échap ferme et rend le focus à la bulle ; sur le menu des questions, il ne ferme que le menu.
- Changement de taille, panneau ouvert, dans les deux sens : question en vue et texte saisi gardés, focus dans le panneau.
- Onze écrans, aux deux tailles : aucune action ne reste cachée par la bulle. Au clavier, elle recouvre parfois en partie l'élément actif, jamais en entier.

### Limite assumée par le développeur

Une autre session travaille au moment de la confirmation : aucune reprise n'est annoncée, même si une session repart ensuite. **Acceptable** : l'écran n'annonce rien de faux sur la reprise. Mais une phrase de la carte en dit trop : S3.

### Essai instable

`test_blocage_par_changement_de_specification_pendant_une_passe` : 1 échec sur 24 avec la PR, 0 sur 24 avec `main`, sous charge. La cause est dans l'essai : il signale le blocage après l'écriture de la passe, mais avant son démarrage simulé, et la passe suivante prend alors son rang. En allongeant ce délai, il échoue 5 fois sur 5 **avec la PR comme avec `main`**. Les fichiers en cause sont identiques des deux côtés. La PR n'y change rien.

## Défauts

Aucun défaut bloquant.

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| S1 | mineur | Reprise due au renouvellement de la fenêtre présentée sous la hausse, et heure sans date | Limite de 10 à 10,01 €, 9,95 € dépensés, passe estimée à 0,10 € ; attendre le mois suivant | « A repris au renouvellement, le 1er janvier à 0 h 17 » ; carte qui prévient que la hausse ne suffit pas | « La session 01 pourra repartir », puis « La session 01 a repris à 0 h 17. » |
| S2 | mineur | Interblocage PostgreSQL entre une confirmation et un enregistrement d'accès dans Réglages : verrous pris dans l'ordre inverse. `relever` procède déjà ainsi sur `main` ; la PR ajoute un chemin | Confirmer et enregistrer à quelques millisecondes d'écart | L'un attend l'autre | L'un des deux échoue (erreur 500). Rien n'est écrit à moitié ; l'action redevient « à confirmer », puis est refusée comme périmée |
| S3 | mineur | « Aucune session n'attend à cause d'elle en ce moment » est affirmé alors que Cadence ne le sait pas | Session 01 retenue par la limite, session 02 au travail ; préparer la hausse | Ne rien affirmer, ou dire que ce n'est pas connu | La phrase s'affiche |
| S4 | mineur | La dépense d'une question reste au maximum si l'API est tuée (choix de l'ADR 0027). Environ 0,03 € avec un modèle à 1 € par million de jetons, 0,29 € à 10 et 30 € : quelques arrêts brutaux entament le plafond de 2 € | Tuer l'API pendant une réponse, modèle cher | Dépense ramenée à une estimation, ou expliquée | Comptée au maximum jusqu'au mois suivant |
| S5 | mineur | Au-delà d'une quinzaine de questions simultanées dans un même processus, les connexions à la base s'épuisent : 30 s d'attente, puis erreurs 500. Sans effet pour un porteur seul | 20 questions en même temps sur une instance | Refus rapide | Attente puis erreur |
| S6 | mineur | `docs/DEVELOPPEMENT.md` ne prévoit toujours pas de sauvegarde avant la mise à jour (R4 du lot 2) | Lire « Mettre à jour et exploiter un poste » | Sauvegarde décrite | Absente ; voir ci-dessous |

## Réserves et suites proposées

- S1 à S6, au lot 3 des corrections. S1 et S3 d'abord : ce sont des phrases lues par le porteur.
- Fiabiliser l'essai instable : signaler le blocage après le démarrage de la passe simulée.

## Mise à jour d'un poste antérieur à #45

Une seule fois, après la fusion. Commandes depuis `backend/`.

1. Noter l'état du projet, répondre aux alertes Sécurité ouvertes. Vérifier que l'App Orchestrateur a la permission « Administration : Read and write ».
2. Couper « Lancements actifs », attendre la fin de la passe en cours, puis arrêter l'interface, l'API et le worker (Ctrl+C). Laisser PostgreSQL et Temporal démarrés.
3. Sauvegarder les deux ensemble, hors du dépôt :

   ```bash
   DC="docker compose -f ../infra/docker-compose.dev.yml"
   mkdir -p ~/cadence-sauvegarde && chmod 700 ~/cadence-sauvegarde
   $DC exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > ~/cadence-sauvegarde/postgres.dump
   $DC stop temporal
   $DC cp temporal:/home/temporal ~/cadence-sauvegarde/temporal
   $DC start temporal
   $DC exec -T postgres pg_restore -l < ~/cadence-sauvegarde/postgres.dump | grep -c "TABLE DATA"
   ls -l ~/cadence-sauvegarde ~/cadence-sauvegarde/temporal
   ```

   Le nombre affiché doit être d'au moins 24, et `temporal.db` ne doit pas être vide. Sinon, s'arrêter là.
4. Mettre à jour :

   ```bash
   git checkout main && git pull origin main
   uv sync --frozen
   make migrer
   uv run alembic current        # 0015 (head)
   (cd ../web && pnpm install --frozen-lockfile)
   ```

   Images de passe : à reconstruire seulement si le poste est antérieur à la session 30.
5. Pour les questions libres, donner à l'**API** les mêmes `CADENCE_PASSERELLE_URL` et `CADENCE_PASSERELLE_CLE_MAITRE` qu'au worker, et le même `CADENCE_GRILLE_TARIFAIRE` s'il est défini (il est facultatif). `CADENCE_PASSERELLE_SEL_CLES` reste au worker. Sans elles, seules les questions fréquentes répondent.
6. Relancer l'API et le worker, puis l'interface. Jamais deux workers de versions différentes.
7. Contrôler Réglages → « Protection de main », la livraison et ses retours, puis remettre « Lancements actifs ».

Pas de retour en arrière par l'ancien code. En cas de problème : mettre en pause, ne rien terminer dans Temporal, le signaler. Ne jamais restaurer une seule des deux sauvegardes.

## Écarts par rapport au prompt de session

Aucun code corrigé. Tests et scripts jetables supprimés, non livrés.

## Non vérifié / hypothèses

- Aucun vrai modèle : qualité des réponses, choix de l'outil, résistance réelle aux consignes cachées, durée et coût.
- Lecteur d'écran réel.
- Sauvegarde et restauration essayées ici depuis la révision 0013, mais pas sur le poste.

## Prochaine étape

Fusion par l'agent de recette, puis mise à jour du poste par le porteur et essais avec un vrai modèle.

## Conclusion

Fusionnable : D1 et D2 sont corrigés, les points bloquants tiennent, et un poste antérieur à #45 reprend réellement son travail.
