# Rapport de recette — Correction « recette sur le poste », lot 3

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-recette-poste-lot3.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-28 |
| Agent | Claude Code ; session distincte de celle du développement : oui |
| Environnement | `CLOUD`, Docker, vrais serveurs PostgreSQL et Temporal |
| Secrets utilisés | aucun (valeurs factices) |
| PR et commit recetté | #51, `310db87` |
| Durée approximative | 1 h 10 |
| **Verdict** | **`REFUSÉE`** |

## État à la fin de la session

Recette **REFUSÉE** : trois points bloquants de la checklist (1, 3 et 4) ne tiennent pas, et la restauration ne marche pas dans un environnement neuf. Le reste du lot est solide. Rien n'a été corrigé ni fusionné.

## Défauts

| # | Gravité | Résumé |
| --- | --- | --- |
| D1 | **bloquant** (point 1) | Approbation du plan gardée, puis perdue si GitHub refuse la fusion ; planification en échec, projet « terminé » sans aucune session. Régression du lot |
| D2 | **bloquant** (point 3) | Le début d'un secret reste lisible dans le titre d'un défaut |
| D3 | **majeur** (RL-19) | `make restaurer` échoue dans un environnement neuf et peut laisser PostgreSQL et Temporal désaccordés |
| D4 | **bloquant** (point 4), effet passager | Le motif « Attend un accès aux modèles » réapparaît après le relèvement de la limite |
| D5 | mineur | `make poste` lancé pendant qu'un premier tourne : un second worker reste actif |
| D6 | mineur | Deux réponses différentes au même instant, worker arrêté : l'écran montre l'une, l'autre s'applique |

### D1 — Approbation gardée puis perdue, projet vide

**Étapes**

1. Plan proposé, sa PR ouverte. Arrêter le worker.
2. Approuver avec le bouton « Approuver le plan ». L'écran répond « enregistrée ».
3. Faire refuser la fusion de la PR par GitHub (conflit ou contrôle requis : 405 ou 409).
4. Relancer le worker, puis rendre la PR fusionnable et approuver de nouveau.

**Attendu** : la question du plan reste ouverte, l'écran dit pourquoi l'approbation est écartée, une nouvelle approbation fusionne le plan et lance les sessions. C'est ce que promet `docs/DEVELOPPEMENT.md` (« la question reste posée et dit pourquoi »).

**Constaté** : le workflow de planification passe à **FAILED**. La question est annulée. L'écran reste sur « approbation en attente », sans aucun refus. La nouvelle approbation répond 200, mais suit le chemin du plan importé à la main : plan approuvé, **PR jamais fusionnée, 0 session**, puis `projet.demarre` et `projet.termine`.

**Preuve** : scénario joué avec un vrai Temporal et un GitHub simulé. Le même scénario sur la version du poste (`aa0d2d9`) laisse le workflow en cours et la question ouverte ; la nouvelle approbation y crée les 5 sessions.

**Cause probable** : `backend/src/cadence/pilotage/planification.py:264`. `approbation_transmise` n'attrape que `ApplicationError`. Le refus de l'activité `fusionner` arrive sous forme d'`ActivityError`, qui sort du signal et fait échouer le workflow.

**Même famille, antérieur au lot** : répondre « j'approuve » à la question du plan (au lieu du bouton), worker arrêté ou non, avec une PR non fusionnable, donne le même échec. Vérifié aussi sur `aa0d2d9`, worker en marche. À corriger avec D1.

### D2 — Début d'un secret lisible dans le titre d'un défaut

**Étapes** : terminer une recette avec un critère bloquant non atteint, dont le constat contient une valeur en forme de secret placée vers les caractères 95 à 110. Ouvrir la fiche.

**Attendu** : valeur masquée partout, comme dans le détail.

**Constaté** : le titre garde le début de la valeur, en base et à l'écran. Pour une valeur connue de 25 caractères, jusqu'à 23 restent lisibles ; pour une clé de forme `sk-…`, son préfixe et ses premiers caractères.

**Preuve** : valeur factice déplacée caractère par caractère, puis recherche dans toutes les tables. Hors de cette coupure, tout est masqué.

**Cause probable** : `backend/src/cadence/domaine/cloture.py:509` coupe le titre à 119 caractères **avant** le masquage ; la valeur coupée n'est plus reconnue. Vérifier aussi la coupure de la ligne 428.

### D3 — Restauration impossible dans un environnement neuf

**Étapes** : `make sauvegarder` sur un poste, puis `make restaurer` du même dossier sur une pile neuve.

**Attendu** : les deux bases reviennent, ou rien ne change et le message dit quoi faire.

**Constaté**

1. Premier essai : le rôle PostgreSQL `cadence_assistant` n'existe pas. Rien n'est restauré. Le message conseille de relancer la même commande, ce qui échoue toujours.
2. Après `make migrer` : PostgreSQL est restauré, puis la base `litellm` n'existe pas. La commande s'arrête : **PostgreSQL restauré, Temporal non restauré et arrêté**. Relancer échoue de même.
3. Après création à la main de la base `litellm`, tout revient : sessions, événements, workflow, révision 0017, `evenement` toujours en ajout seul.

**Preuve** : trois essais sur une pile Compose neuve. Sur le poste d'origine, la restauration marche (`test_sauvegarde.py`, vert). Aucune documentation ne parle d'une machine neuve.

### D4 — Motif « limite » affiché après sa fin

**Étapes** : limite de budget qui retient une session, puis relever la limite à 10 € ; le projet repart. Lire la Vue d'ensemble entre deux passes de cette session.

**Attendu** : le motif disparaît avec sa cause.

**Constaté** : il disparaît au lancement, puis revient entre le développement et la recette : « Attend un accès aux modèles », alors qu'aucune limite ne bloque. Il s'efface au lancement suivant ; il durerait si celui-ci tardait (worker arrêté, par exemple).

**Preuve** : relevé de l'API à intervalles réguliers, session 03 en recette, six secondes après la reprise.

**Cause probable** : `backend/src/cadence/api/attente.py:380` lit le dernier événement `budget.lancements_refuses`, qui reste le dernier après le relèvement.

### D5 — Second worker avec `make poste`

**Étapes** : lancer `make poste` deux fois, sans arrêter le premier. **Attendu** : un refus clair. **Constaté** : l'API et l'interface du second échouent sur leur port, mais son worker reste actif (trois après un troisième lancement). La documentation dit « jamais deux workers de versions différentes à la fois » : le risque est réel si l'on oublie un ancien terminal pendant une mise à jour. Lancé, arrêté par Ctrl+C puis relancé, deux fois de suite : aucun doublon.

### D6 — Deux réponses simultanées

**Étapes** : worker arrêté, envoyer A et B exactement ensemble. **Attendu** : la seconde refusée (409). **Constaté** : les deux reçoivent « enregistrée », l'écran montre A, B s'applique. Une seule décision est prise. L'un après l'autre, le second envoi est bien refusé.

## Commandes rejouées

| Suite | Résultat |
| --- | --- |
| CI de `310db87` | 8 contrôles sur 8 verts |
| ruff (lint, format), mypy strict, import-linter | sans erreur |
| Essais unitaires, dont le rejeu des historiques | 2 025 réussis |
| Intégration | 560 réussis (280 + 280) |
| Bout en bout, serveur | 13 réussis, 1 non jouable ici : image de passe absente (vert en CI) |
| Web : lint, typage, Vitest, build | 288 réussis |
| Playwright, écrans et parcours | 189 réussis |
| Playwright, API réelle | 100 cas couverts, joués en plusieurs fois : 99 réussis du premier coup ou après une coupure de mon fait, 1 trop lent ici (R6) ; 100 sur 100 en CI |
| Playwright, bout en bout | 3 réussis |

Non rejoués ici, faute d'images de passe et de passerelle : `moteur_neutre`, `cli_abonnement`, `bac_a_sable`, `test_passerelle_litellm`. Ils sont verts en CI.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | Double migration 0017 avec S-32 : ordre de fusion prévu, non compté comme défaut |
| Périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | |
| Aucun test désactivé | ✅ | |
| Aucun secret, aucune donnée réelle | ✅ | gitleaks vert |
| Éléments « non vérifié » listés | ✅ | |
| Journal sur `main` ; la PR ne modifie pas `ROADMAP.md` | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` ; `docs/DESIGN.md` | ✅ | Aucune nouvelle table |

## Checklist spécifique

| # | Point | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | RL-16 | oui | ❌ | D1. Tiennent : Temporal arrêté (« pas prise en compte », rien d'enregistré), worker arrêté puis Temporal redémarré deux fois (une décision), second envoi refusé, question annulée avant ou après la réponse (jamais appliquée à une question annulée) |
| 2 | RP-33 | oui | ✅ avec réserve R1 | Dix questions de suite sur un modèle local, dont trois ambiguës et un rechargement ; aucun secret transmis. Quatre d'entre elles, reposées seules dans une conversation vide, donnent le même genre de réponse : l'historique ne contamine pas la question. Essais du dépôt verts |
| 3 | RP-47 | oui | ❌ | D2. Tiennent : défaut bloquant avec tous les critères atteints, réserves, anciennes recettes |
| 4 | RP-44, RP-48, RL-8 | oui | ❌ | D4. Fichiers occupés, pause, dépendance, jalon et créneau : exacts, et ils s'effacent |
| 5 | RP-46, RP-51 | oui | ✅ | 1 500 plans tirés au hasard avec des blocages : aucun conflit de fichiers, aucune session oubliée, aucune attente sans motif |
| 6 | RP-29, RP-30, RP-34, RP-35, RL-22, RL-23 | non | ✅ avec réserve R2 | Essais du dépôt |
| 7 | RP-5, RP-20 | non | ✅ | Consignes présentes dans les prompts envoyés ; écran d'approbation relu. Effet sur un vrai modèle non vérifié |
| 8 | RL-17, RL-18, RL-20, RL-24 à RL-26, RQ-3 | non | ✅ | Essais du dépôt ; RL-17 échoue si l'on retire la correction |
| 9 | Essais fiabilisés | oui | ✅ | Cinq fichiers ou cas sensibles joués 15 fois, trois séries en parallèle, pour éprouver leur stabilité : 0 échec. 12 mutations du code sur 12 détectées |
| 10 | Rejeu et reprise réelle | oui | ✅ | Depuis `aa0d2d9`, vrai Temporal redémarré : quatre projets repris (session bloquée, pause, livraison en attente), chaque réponse appliquée une fois |
| 11 | Suite et CI | oui | ✅ | Trois attendus changés, tous justifiés. S-32 n'est pas fusionnée |
| 12 | Écrans | non | ✅ | 1 280 et 390 px, clair et sombre, clavier, axe-core sans violation ; captures relues |

## Réserves

- **R1 (mineure)** : le petit modèle local (3 milliards de paramètres) répond souvent à côté : « Et l'autre ? », « Quelle est la capitale de la France ? » et « Quel est l'état de la session 12 ? » reçoivent toutes l'avancement du projet. Il fait la même chose sans aucun échange précédent : c'est sa limite, pas un défaut constaté du lot. À revoir avec un vrai modèle.
- **R2 (à confirmer par le porteur)** : après la mise à jour, l'assistant peut utiliser un modèle que le porteur a **exclu**. L'exclusion ne vise plus que les agents. Il prend le modèle tarifé le moins cher, sur une clé d'API, dans la limite de cette clé et de son plafond propre (2 € par mois par défaut, 0 le désactive). Réglages et la carte d'exclusion le disent.
- **R3 (mineure)** : la sauvegarde contient toutes les données du projet. Les secrets du coffre y sont chiffrés, et le dossier n'est lisible que par son propriétaire. La commande n'affiche aucun avertissement. Elle ne dit pas non plus que `.env` n'est pas inclus, alors que le coffre est illisible sans ses clés.
- **R4 (mineure, antérieure)** : une approbation refusée par GitHub, worker en marche, affiche « Activity task failed ».
- **R5 (mineure, antérieure)** : un jeton inconnu de forme `Bearer …`, ou « mot de passe : … » en français, n'est pas masqué.
- **R6 (mineure, antérieure)** : l'essai Playwright « Double la limite de Claude » (`e2e-api/9b-dialogue.spec.ts:102`) est trop près de son délai de 30 s : 22,5 s en CI, 33 s ici. Il a échoué quatre fois sur quatre, à des endroits différents, puis réussi avec un délai de 120 s passé en option pour le diagnostic. Le lot ne modifie pas ce fichier ; à surveiller, il pourrait rougir la CI un jour chargé.

## Écarts par rapport au prompt de session

Aucune fusion, même en cas de validation : S-32 (#50) doit passer avant.

## Non vérifié / hypothèses

- Vrai modèle : la clé Mistral de l'environnement est refusée (401). L'effet des consignes RP-5 et RP-20 n'est pas mesuré.
- WSL et le remède Windows du port 55432.
- `make poste` avec la configuration du porteur : essayé avec une configuration factice (API, worker et interface démarrés, Ctrl+C les arrête).
- Compatibilité avec S-32 et renumérotation de la migration.

## Procédure de mise à jour du poste, relue

`docs/DEVELOPPEMENT.md`, « Mettre à jour et exploiter un poste ». **À ne pas appliquer avant validation du lot.** Commandes depuis `backend/`.

1. Répondre aux alertes Sécurité, mettre le projet en pause, attendre la fin de la passe.
2. Arrêter l'interface, l'API et le worker ; vérifier qu'aucun ancien terminal ne garde un worker (D5). Laisser PostgreSQL et Temporal démarrés.
3. `git checkout main && git pull origin main`, puis `make sauvegarder` : la commande n'existe pas dans la version actuelle du poste. Copier `.env` à part, en lieu sûr.
4. `uv sync --frozen`, `make migrer`, puis `pnpm install --frozen-lockfile` dans `web/`.
5. `make poste`, contrôler l'état et « Protection de main », puis reprendre le projet.

Aucune variable nouvelle. La procédure est claire et suffisante sur le même poste ; il lui manque le cas d'une machine neuve (D3).

## Problèmes rencontrés

La première série Playwright sur l'API réelle a été coupée par mon propre délai, trop court ; j'ai rejoué les fichiers restants. Une API d'essai restée active a fait échouer quelques relances, sans rapport avec le code. L'essai trop lent est décrit en R6.

## Prochaine étape

Correction n° 1 par un agent de développement : D1 à D4, D5 et D6 si possible, chacun avec un essai qui échoue avant. Puis recette n° 2.

## Conclusion

Non fusionnable en l'état : l'approbation gardée, cœur du lot, peut encore être perdue, et un début de secret peut s'afficher.

---

# Recette n° 2

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-recette-poste-lot3.recette.md` |
| Type | Recette n° 2, après la correction n° 1 |
| Date | 2026-12-28 |
| Agent | Claude Code ; distinct du développement, de la correction et de la recette n° 1 : oui |
| Environnement | `CLOUD`, Docker, vrais serveurs PostgreSQL et Temporal |
| Secrets utilisés | aucun (valeurs factices) |
| PR et commit recetté | #53, `436bac7` |
| Durée approximative | 50 min, hors attente de la CI |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin

Les six défauts de la recette n° 1 sont corrigés et n'ont pas pu être reproduits. Aucun défaut bloquant ni majeur. Six réserves mineures, sans perte de données ni dépense, sont proposées pour la suite. Rien n'a été corrigé par la recette.

## Défauts de la recette n° 1, rejoués

| # | Résultat | Ce qui a été joué |
| --- | --- | --- |
| D1 | ✅ | 16 cas sur un vrai Temporal : bouton ou question, refus 405, 409 ou réseau coupé, worker arrêté ou en marche, PR absente, fusion faite mais réponse perdue, deux refus de suite, GitHub illisible après la fusion. La planification continue, la question reste ouverte avec le motif, la nouvelle approbation lance et mène à terme les 5 sessions. Aucun autre appel à GitHub ou à la base capable d'arrêter un workflow n'a été trouvé à la relecture |
| D2, R5 | ✅, réserve A4 | Secrets déplacés sur environ 6 000 positions de coupe (5 formes, 4 longueurs) : aucune fuite. Toutes les coupes de texte du code relues : le masquage passe avant. Environ 25 phrases ordinaires intactes |
| D3, R3 | ✅, réserve A1 | Pile neuve : tout revient en une commande, 29 tables identiques. Archive abîmée (base ou Temporal) : refus, rien ne change. Cadence en marche : refus. Ctrl+C ou terminal fermé en plein échange : état d'avant remis |
| D4 | ✅, réserve A3 | Limite atteinte puis relevée : le motif s'efface en 0,5 s et ne revient plus entre deux passes |
| D5 | ✅, réserve A2 | Second `make poste` refusé avant tout démarrage ; worker seul en double refusé ; Ctrl+C normal, immédiat ou pendant le démarrage : aucun worker restant |
| D6 | ✅ | Six essais de trois réponses simultanées : une acceptée, deux refusées (409), la réponse affichée est celle qui s'applique |
| R2 | ✅ | Modèle exclu : aucun appel, aucune dépense. Choisi : lui seul répond. Choisi puis retiré ou non servi : refus clair, jamais de remplaçant. Plafond à 0 : refus |

## Réserves

| # | Gravité | Constat | Contournement |
| --- | --- | --- | --- |
| A1 | mineure | Restauration tuée net (`kill -9`, coupure de courant) pendant les 2 s environ entre l'échange de PostgreSQL et celui de Temporal : les deux ne correspondent plus et `make poste` ne le signale pas | Relancer la même commande répare tout (vérifié). À écrire dans la documentation |
| A2 | mineure | Si PostgreSQL redémarre pendant que le worker tourne, son verrou est perdu : un second worker, lancé seul, peut démarrer | Arrêter le worker avant de redémarrer PostgreSQL |
| A3 | mineure | Limite relevée worker arrêté : l'écran dit encore « Relevez la limite » jusqu'au retour du worker | S'efface en moins d'une seconde à son retour |
| A4 | mineure | Masquage : un mot de passe d'un seul mot ordinaire en minuscules, sans guillemets, reste lisible (limite annoncée) ; « password is … » et « passphrase : … » aussi. À l'inverse, un nom de variable entre accents graves après « La clé d'API est » est masqué à tort | Les secrets connus de Cadence sont masqués dans tous les cas. Limite jugée acceptable : l'élargir masquerait des phrases ordinaires |
| A5 | mineure | Une approbation faite worker arrêté, puis refusée par GitHub, donne deux tentatives, donc deux refus au Journal | Aucun effet sur le plan |
| A6 | mineure | Le job d'intégration de la CI dure environ 49 min pour une limite de 50 | Scission déjà prévue ailleurs |

## Suites rejouées

| Suite | Résultat |
| --- | --- |
| CI de `436bac7` | 8 contrôles sur 8 verts |
| ruff (lint, format), mypy strict, import-linter | sans erreur |
| Essais unitaires, dont le rejeu des historiques | 2 133 réussis |
| Intégration | 665 réussis, dont `test_passerelle_litellm` avec la vraie image |
| Bout en bout, serveur | 13 réussis, 1 non jouable ici : l'image de passe ne se construit pas dans cet environnement (14 sur 14 en CI) |
| Web : lint, typage, Vitest, build | 309 réussis |
| Playwright, maquettes et accessibilité | 206 réussis |
| Playwright, API réelle | 102 réussis |
| Playwright, bout en bout | 3 réussis |

Non rejoués ici, faute d'images de passe : `moteur_neutre`, `cli_abonnement`, `bac_a_sable`. Ils sont verts en CI.

**Aucun essai affaibli.** Les essais modifiés ont été relus, puis le code a été cassé volontairement : 34 mutations sur 34 détectées. Elles couvrent D1, D2, D4, D5, D6, R2, RL-16, RL-20, RP-30, RP-33, RP-44, RP-47, RP-51, les relances, les trois marqueurs de version des workflows, `9-moteur-injoignable` et `9b-dialogue` (défaut de contraste).

## Checklist spécifique

| # | Point | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | RL-16 | oui | ✅ | D1, D6 et reprise réelle : chaque réponse appliquée une fois |
| 2 | RP-33 | oui | ✅ | Essais du dépôt ; remettre les anciennes questions parmi les messages fait échouer l'essai. Vrai modèle : non vérifié |
| 3 | RP-47 | oui | ✅ | D2 ; défauts, réserves et anciennes recettes affichés |
| 4 | RP-44, RP-48, RL-8 | oui | ✅ | D4 ; essais du dépôt ; réserve A3 |
| 5 | RP-46, RP-51 | oui | ✅ | Essais du dépôt ; mutation détectée |
| 6 | RP-29, RP-30, RP-34, RP-35, RL-22, RL-23 | non | ✅ | R2 ; essais du dépôt |
| 7 | RP-5, RP-20 | non | ✅ | Essais du dépôt ; écran d'approbation relu |
| 8 | RL-17, RL-18, RL-20, RL-24 à RL-26, RQ-3 | non | ✅ | Essais du dépôt ; mutations de RL-20 et RQ-3 détectées |
| 9 | Essais fiabilisés | oui | ✅ | Fermeture de session, changement de spécification, flux, escalades et relances : cinq séries de 26, pour éprouver leur stabilité pendant que d'autres suites tournaient, 0 échec |
| 10 | Rejeu et reprise réelle | oui | ✅ | Base créée en 0015 par `aa0d2d9`, migrée en 0018 avec ses données, Temporal redémarré : session bloquée, pause, livraison en attente et plans repris |
| 11 | Suite, CI, S-32 | oui | ✅ | Modèles retirés ou non servis pris en compte par l'assistant et par les raisons d'attente |
| 12 | Écrans | non | ✅ | 1 280 et 390 px, clair et sombre, axe-core sans violation ; captures relues |

## Checklist commune

| Point | Résultat |
| --- | --- |
| Périmètre respecté, dépendances fusionnées | ✅ |
| Aucun essai désactivé ni supprimé | ✅ |
| Aucun secret (gitleaks sur tout l'historique de la branche) | ✅ |
| Journal tenu sur `main` ; la PR ne modifie ni `ROADMAP.md` ni `README.md` | ✅ |
| Aucun détail sensible d'infrastructure ; `organisation_id` ; `docs/DESIGN.md` | ✅ |

## Non vérifié

- Réponses de l'assistant avec un vrai modèle (RP-33) : le fournisseur refuse l'accès ici (401).
- `make poste` sous WSL ; lecteur d'écran.
- Images de passe : construction impossible ici, vérifiée par la CI seulement.

## Procédure de mise à jour du poste, relue

`docs/DEVELOPPEMENT.md`, « Mettre à jour et exploiter un poste », étapes 1 à 7. Elle est claire et complète. En résumé :

1. Répondre aux alertes Sécurité, noter l'état du projet, vérifier la permission « Administration » de l'App Orchestrateur.
2. Mettre en pause, attendre la fin de la passe, puis arrêter l'interface, l'API et le worker. Laisser PostgreSQL et Temporal démarrés. **`pgrep -af cadence.pilotage.worker` ne doit rien afficher** : un worker d'une version antérieure ne connaît pas le nouveau verrou et ne serait pas refusé. La procédure le dit.
3. `make sauvegarder`, et copier `.env` à part. Si la commande n'existe pas encore dans la version du poste : faire d'abord `git pull`, sauvegarder, puis continuer.
4. `git checkout main && git pull origin main`, `uv sync --frozen`, `make migrer` (0016 à 0018), `pnpm install --frozen-lockfile` dans `web/`, et reconstruire les images de passe indiquées.
5. Vérifier que le worker reçoit la même `CADENCE_COFFRE_CLE` que l'API, sans afficher sa valeur.
6. `make poste`.
7. Comparer l'état, vérifier « Protection de main », puis reprendre le projet.
