# Rapport d'étape du 24 décembre — recette du poste Cadence, session 31

> Remplacé par le [rapport final](31-recette-poste.md). Conservé pour ses preuves.

**Verdict provisoire : recette en cours, non validée.** Le porteur a corrigé et approuvé
le plan ; les sessions 01 à 04 sont fusionnées et 05 est en recette.

## Contexte et périmètre

- Version de Cadence recettée : `origin/main` à `c651d9c6b794f20524271ba8af1d88b302d10a17`,
  session 30 marquée « Fusionnée » dans la feuille de route.
- Projet d'essai : application de réservation de salles et de matériel « Atelier partagé ».
  Spécification et CI publiées ; première livraison globale non encore effectuée.
- Recette menée principalement dans l'interface, avec lectures GitHub et diagnostic local.
  Les constats ci-dessous distinguent observation, analyse et points non vérifiés.
- Aucun correctif de Cadence n'a été appliqué. Un projet créé par erreur lors d'un test
  reste intact à la demande du porteur.

## Défauts de Cadence

RP-1 à RP-12 sont suivis dans la liste unique
`origin/main:sessions/correction-recette-poste.md`.
Le porteur confirme RP-3 après approbation : aucun ruleset et `main` non protégée.

### RP-13 — Lien de branche cassé — mineur

- **Reproduction :** Sessions → 01 → Fichiers et liens → Branche.
- **Attendu :** accéder à la branche réelle. **Constaté :** lien utilisant
  `/blob/main/session/...`, HTTP 404. À 12:04, l'URL de branche `/tree/session/...`
  renvoyait HTTP 200.
- **Amélioration :** construire un lien d'arbre de branche et tester les noms contenant `/`.

### RP-14 — Explication de choix de modèle ambiguë — mineur

- **Reproduction :** Sessions → 01 → Modèle choisi, pendant la recette.
- **Attendu :** identifier clairement le candidat retenu et ceux écartés. **Constaté :**
  le texte retient `mistral-large-4-0`, puis dit « départagé [...] :
  mistral-small-2603 ». La passe affiche bien `mistral-large-4-0` ; aucun mauvais lancement
  n'est démontré. Le code `backend/src/cadence/domaine/selection.py:805-810` place à cet
  endroit les noms des candidats écartés en cas d'égalité.
- **Amélioration :** indiquer explicitement le gagnant et les candidats écartés.

### RP-15 — Liens des documents de session incorrects — majeur

- **Reproduction :** Sessions → 01 → Fichiers et liens, puis ouvrir le fichier de session,
  le fichier de recette ou le rapport de développement.
- **Attendu :** accéder aux vrais fichiers. **Constaté :** les liens affichent le suffixe
  `01-socle-applicatif-fastapi-sante-et-format`, absent du dépôt. À 12:05, GitHub retourne
  404 pour le fichier de session et le rapport indiqués ; l'arbre de `main` contient
  `sessions/01-socle-applicatif.md` et `sessions/01-socle-applicatif.recette.md`, tandis
  que la branche de PR contient `rapports/01-socle-applicatif.md`. La PR est encore ouverte.
- **Amélioration :** utiliser les chemins réels du plan et la branche qui contient le
  document, au lieu de déduire le nom du fichier du titre.

### RP-16 — Indicateurs périmés après fusion — mineur

- **Reproduction :** laisser la Vue d'ensemble ouverte pendant la fusion de la session 02.
- **Attendu :** compteurs et tableau de validation cohérents. **Constaté :** après la
  fusion à 12:29:19, Avancement affichait deux sessions fusionnées, mais Indicateurs en
  affichait encore une, y compris plus d'une minute après. Après rechargement complet,
  les indicateurs concordaient.
- **Amélioration :** actualiser les indicateurs aux événements de fusion et de recette.

### RP-17 — Résumé des coûts trompeur — mineur

- **Reproduction :** ouvrir Coûts après fusion des sessions 01 à 03, sans dépense en
  euros mais avec des passes sur abonnement.
- **Attendu :** indiquer trois sessions fusionnées et distinguer l'absence de dépense en
  euros des consommations d'abonnement. **Constaté :** « 0 sessions fusionnées » et
  « Aucune consommation pour l'instant », alors que les compteurs d'accès affichent
  7,43 $ indicatifs et 3 094 472 jetons. Observé deux fois à 12:58–12:59.
- Le total de 0 € n'est pas déclaré erroné : le graphique indique que les euros
  apparaissent dès la première passe avec une clé d'API. Les deux libellés cités ne
  précisent cependant pas qu'ils pourraient se limiter aux dépenses en euros.
- **Amélioration :** préciser le périmètre des compteurs et messages, et afficher le
  nombre réel de fusions indépendamment du mode de facturation.

## Défauts de l'application d'essai

| Défaut | Gravité | Preuve et portée |
| --- | --- | --- |
| D-app-01 — Valeur privée potentielle dans la trace d'erreur | Risque latent | Une route ajoutée en mémoire pour l'essai lève une exception contenant une valeur fictive : la réponse 500 est générique, mais la trace contient la valeur. Le socle journalise l'exception complète ; aucune route métier livrée en 01 ne démontre une fuite de note réelle. La recette 01 avait testé un autre cas de journalisation. À retester sur les routes métier. |
| D-app-02 — Initialisation silencieuse d'une base étrangère existante | Majeur | Sur le commit fusionné 02, une base SQLite fictive contenant une table étrangère, une ligne témoin et `user_version=0` est acceptée par `init_db` : la migration 1 ajoute les tables de l'application et passe `user_version` à 1. La ligne étrangère reste intacte ; aucune perte de ligne n'est démontrée. La recette 02 n'avait testé qu'une base étrangère avec collision sur `user`. |
| D-app-03 — Entrée Unicode invalide produit une erreur interne | Mineur | Sur le commit fusionné 03, une connexion fictive dont l'identifiant JSON comporte le surrogate isolé `\ud800` retourne `500 internal_error` avec `UnicodeEncodeError`, au lieu d'une erreur client. Le même cas sur le nom d'une ressource créée au commit 04 renvoie aussi 500. Les recettes 03 et 04 ne mentionnent pas ce caractère. |
| D-app-04 — Noms de ressources sans caractère visible acceptés | Mineur | Sur le commit fusionné 04, une création administrateur avec nom `\u0000` ou `\u200b` renvoie 201 et crée une ressource ; les noms sont sans caractère visible. La recette avait vérifié les noms vides/blancs, mais pas ces valeurs. L'effet dans l'interface non encore livrée reste non vérifié. |

La recette 02 signale aussi des réserves propres : déclencheur anti-chevauchement sur
`UPDATE`, dates impossibles en SQL direct et schéma absent malgré `user_version=1`.
Elles sont attribuées à la recette de Cadence, pas présentées comme découvertes manquées.

## Vérifications accomplies

- Mise à jour depuis `main`, sauvegarde de la base vérifiée, installation des dépendances,
  migration `0012` vers `0013`, reconstruction des images Claude Code et Vibe. Services
  démarrés ; interface et API répondaient. Le projet précédent « Carnet de notes » était
  clôturé avec neuf sessions fusionnées et deux abandonnées, sans workflow actif au contrôle.
- Dépôt du projet d'essai et spécification préparés ; CI sur le commit initial de référence
  `62f8f872bc7976796b21685b078e0070125a51dc` verte, job `Tests Python 3.12` et artefact
  `junit` vérifiés. Les Apps ont été confirmées par le porteur ; leur installation n'a pas
  été vérifiée indépendamment par l'agent, faute d'autorisation de lecture GitHub.
- Formulaire : dépôt mal formé refusé ; dépôt déjà piloté refusé ; budget négatif refusé ;
  dépôt hors Apps accepté à tort (RP-1). Budget de projet enregistré : 15 €.
- Réglages enregistrés et relus : Claude 25 $ indicatifs/semaine, Vibe 30 millions de
  jetons/mois, Studio 5 €/mois, arrêt à 100 %, deux passes en parallèle. Tests d'accès
  Claude et Vibe acceptés ; consommation observée : 0,05 $ indicatifs et 8 491 jetons.
  La limite Claude a été abaissée temporairement pour E8 puis restaurée à 25 ; tout
  dépassement nécessite l'accord du porteur.
- Spécification déclarée depuis le commit de référence, dossier `spec/`. Passe 1 Claude
  Code `claude-opus-5-5` : 3 min, 0,55 $ indicatifs ; passe 2 même modèle : 8 min,
  2,01 $ indicatifs. La critique a détecté l'ambiguïté du créneau, la contradiction
  d'annulation et l'oubli de FastAPI/uvicorn dans l'installation de développement.
- Décisions transmises : réservation d'exactement 30 minutes alignée sur les demi-heures ;
  un membre annule sa propre réservation avant son début, un administrateur peut annuler
  toute réservation sans restriction horaire. Vérification réelle au clavier et à 390 px,
  et inclusion des dépendances applicatives dans celles de développement demandées.
- Le commit de décision sur `main`, écrit par l'App Orchestrateur et limité à `decisions/`,
  est attendu selon RG-11 : **ce n'est pas un défaut**. Après la passe 2, `main` était
  inchangé à `f9b1444703370c1e56d922ee4a65d7405a1c8f71`.
- Le plan v1 proposé contenait 11 sessions et le jalon humain H01. L'interface indiquait
  format conforme, dépendances sans cycle et critères vérifiables. Les sessions 06 et 07
  dépendent de 05 ; le porteur signale qu'elles déclarent toutes deux `app/main.py`,
  empêchant leur parallélisation. Le détail des fichiers n'a pas été vérifié dans l'écran
  consulté. Le porteur l'a ensuite corrigé et approuvé ; parallélisme effectif non vérifié.
- Session 01 : PR #2 fusionnée à 12:13, développement Claude `claude-opus-5-5` 5 min et
  0,93 $ indicatifs ; recette Vibe, 25 tests annoncés, validée avec réserves. Les deux
  rapports et la PR ont été lus ; CI verte.
- Session 02 : PR #3 fusionnée à 12:29, recette validée avec réserves, 101 tests annoncés ;
  les deux rapports et la PR ont été lus, CI verte. Un essai indépendant a trouvé D-app-02.
  La recette 02 signale elle-même plusieurs réserves.
- Session 03 : PR #4 fusionnée à 12:53:27, développement Claude 9 min et 1,90 $ indicatifs,
  recette Vibe 14 min et 171 174 jetons ; les deux rapports et la PR ont été lus, CI verte,
  170 tests annoncés, validée avec réserves. L'absence de purge des sessions expirées et
  de limitation des tentatives est signalée par la recette ; D-app-03 est un cas manqué.
- Session 04 : PR #5 fusionnée à 13:18:33, développement Claude 9 min et 1,79 $ indicatifs,
  recette Vibe 15 min et 124 001 jetons ; PR et rapports lus, CI verte, 242 tests
  annoncés, recette validée sans réserve. Essais indépendants : D-app-03 et D-app-04.
- Session 05 : développement Claude terminé, 10 min et 2,33 $ indicatifs ; recette Vibe
  lancée après l'essai de pause E6.
- Le porteur a accepté un modèle de niveau inférieur pour le projet et indique que trois
  courriels d'escalade sur trois sont arrivés à Mailpit.
- E7 : passe 03 lancée à 12:29:26, worker arrêté à 12:29:31 puis aussitôt relancé ; nouveau
  poller Temporal observé. La fiche de 03 montre une seule passe de développement et une
  de recette, puis fusion ; 04 a démarré. Reprise réussie à cette granularité d'observation.
- E8 : plafond Claude temporairement réduit de 25 à 7,42 $ indicatifs alors que 7,43
  étaient consommés. Coûts affiche Claude « Arrêté », Vibe et Studio « Disponible » et
  deux alertes budget 80 % et 100 %. Plafond restauré à 25 et Claude de nouveau
  « Disponible » ; une passe effectivement lancée sur un autre accès pendant l'arrêt n'a
  pas été observée. Le choix de rétablir le plafond initial a été consigné dans les
  réponses aux deux alertes.
- E6 : pause pendant le développement 05 ; celui-ci finit, puis aucune passe de recette
  n'apparaît jusqu'à la reprise. Le Journal montre ensuite « Projet repris » et le
  lancement de la recette Vibe. L'absence définitive de perte ou doublon reste à vérifier
  à la fusion.
- Diagnostic de disponibilité : Vite et `/api/sante` via son proxy répondent HTTP 200 ;
  API directe `/sante` et `/docs` répondent 200. Le 404 direct sur `/api/sante` ne
  démontre pas une panne : le proxy retire `/api`. Des connexions TCP Vite–API existent,
  mais leur nature SSE et leur ancienneté ne sont pas établies. Chrome isolé affiche l'écran
  de connexion ; comparaison en session authentifiée non vérifiée. Les journaux récents
  de l'API et de Vite n'ont pas été examinés de façon sûre.

## À reprendre et non vérifié

1. Suivre la session 05 puis les suivantes ; lire chaque PR et ses deux rapports après
   fusion et chercher un défaut manqué. Vérifier le parallélisme réel des sessions 06 et 07.
2. Reprendre les scénarios d'exécution de la session 31, dont parallèle réel, escalades,
   notifications et quotas. Surveiller notamment l'apparition injustifiée
   d'une deuxième session de réparation ; noter son numéro et son heure le cas échéant.
3. Vérifier la première livraison, puis proposer l'amélioration de réservation de plusieurs
   créneaux consécutifs ; exercer l'itération, la seconde livraison et la clôture.
4. Passer tous les écrans et états prévus en revue, dont accessibilité clavier, 390 px,
   grand écran, thèmes, captures hors saisie de secrets et explication des coûts.
5. RP-3 est confirmé par le porteur après approbation ; sa vérification indépendante par
   l'agent au nouveau point d'étape reste à consigner séparément si elle est effectuée.
6. Vérifier les journaux API/Vite sans exposer de secrets, la nature des connexions SSE et
   le comportement dans Chrome authentifié si le porteur le permet. L'origine de la page
   blanche reste non déterminée.

Ce rapport est provisoire : aucune conclusion globale de recette ni clôture n'est acquise.
