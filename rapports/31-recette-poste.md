# Rapport provisoire — recette du poste Cadence, session 31

**Verdict provisoire : recette en cours, non validée.** Le porteur indique avoir corrigé
et approuvé le plan ; la session 01 est en recette et les sessions 02 à 11 sont planifiées.

## Contexte et périmètre

- Version de Cadence recettée : `origin/main` à `c651d9c6b794f20524271ba8af1d88b302d10a17`,
  session 30 marquée « Fusionnée » dans la feuille de route.
- Projet d'essai : application de réservation de salles et de matériel « Atelier partagé ».
  Spécification et CI publiées ; pas encore de code applicatif livré.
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

## Défauts de l'application d'essai

Aucun défaut confirmé à ce stade ; revue de la session 01 en cours.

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
  La limite Claude doit être abaissée temporairement uniquement pour l'essai autorisé,
  puis restaurée ; tout dépassement nécessite l'accord du porteur.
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
- À la reprise, la session 01 est en recette : PR #2 ouverte, développement Claude
  `claude-opus-5-5` 5 min et 0,93 $ indicatifs, recette Vibe `mistral-large-4-0` en cours.
  Les sessions 02 à 11 sont planifiées. Le porteur a accepté un modèle de niveau inférieur
  pour le projet et indique que trois courriels d'escalade sur trois sont arrivés à Mailpit.
- Diagnostic de disponibilité : Vite et `/api/sante` via son proxy répondent HTTP 200 ;
  API directe `/sante` et `/docs` répondent 200. Le 404 direct sur `/api/sante` ne
  démontre pas une panne : le proxy retire `/api`. Des connexions TCP Vite–API existent,
  mais leur nature SSE et leur ancienneté ne sont pas établies. Chrome isolé affiche l'écran
  de connexion ; comparaison en session authentifiée non vérifiée. Les journaux récents
  de l'API et de Vite n'ont pas été examinés de façon sûre.

## À reprendre et non vérifié

1. Suivre la session 01 jusqu'à sa fusion, puis lire sa PR et les deux rapports ; chercher
   un défaut manqué par sa recette. Vérifier le parallélisme réel des sessions 06 et 07.
2. Reprendre les scénarios d'exécution de la session 31, dont parallèle réel, escalades,
   notifications, quotas et arrêt/reprise. Surveiller notamment l'apparition injustifiée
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
