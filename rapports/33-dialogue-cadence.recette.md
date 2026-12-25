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
