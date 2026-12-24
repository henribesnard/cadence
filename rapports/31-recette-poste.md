# Rapport provisoire — recette du poste Cadence, session 31

**Verdict provisoire : recette interrompue, non validée.** Le premier plan est proposé mais
n'a été ni approuvé ni rejeté. Le porteur prend lui-même en charge sa modification ; aucune
modification du plan ni approbation n'a été effectuée par l'agent de recette.

## Contexte et périmètre

- Version de Cadence recettée : `origin/main` à `c651d9c6b794f20524271ba8af1d88b302d10a17`,
  session 30 marquée « Fusionnée » dans la feuille de route.
- Projet d'essai : application de réservation de salles et de matériel « Atelier partagé ».
  Spécification et CI publiées ; pas encore de code applicatif livré.
- Recette menée principalement dans l'interface, avec lectures GitHub et diagnostic local.
  Les constats ci-dessous distinguent observation, analyse et points non vérifiés.
- Aucun correctif de Cadence n'a été appliqué. Un projet créé par erreur lors d'un test
  reste intact à la demande du porteur.

## Défauts RP

### RP-1 — Dépôt sans accès des Apps accepté

- **Gravité : majeure** selon le porteur ; évaluation de la revue technique : MEDIUM.
- **Preuve :** le formulaire a accepté un dépôt public hors des Apps et créé un projet ;
  l'interface a navigué vers son écran de plan. La création contrôle le doublon mais ne
  vérifie pas l'installation des Apps : [route de création](../backend/src/cadence/api/routes/projets.py)
  et [client GitHub](../backend/src/cadence/github/client.py).
- **Amélioration :** vérifier l'accès effectif des deux Apps au dépôt avant création,
  présenter une erreur exploitable et ne pas créer de projet si le contrôle échoue.

### RP-2 — Gestion d'un projet créé par erreur

- **Gravité : à qualifier ; constat non vérifié indépendamment.**
- **Preuve :** le porteur indique que l'interface ne permet ni suppression ni archivage
  d'un projet créé par erreur. Le projet issu de RP-1 a été conservé intact ; aucun essai
  de suppression ou d'archivage n'a été réalisé.
- **Amélioration :** vérifier l'ensemble des actions disponibles, puis prévoir au minimum
  un archivage explicite et réversible, avec garde-fous et confirmation.

### RP-3 — Mise en place des règles de protection non appelée

- **Gravité : majeure** selon le porteur ; évaluation de la revue technique : HIGH.
- **Preuve :** la recherche dans le code de production ne trouve pas d'appel à
  `creer_rulesets`, défini dans le [client GitHub](../backend/src/cadence/github/client.py).
  Sur le dépôt d'essai précédent, l'API GitHub des rulesets retourne une liste vide.
- **Limite :** une liste de rulesets vide ne prouve pas l'absence de protection classique
  de branche ; celle-ci n'a pas été vérifiée. Le contrôle demandé sur le nouveau dépôt après
  approbation du plan n'a pas encore eu lieu.
- **Amélioration :** installer ou vérifier explicitement les protections attendues au
  moment approprié, signaler un échec et tester aussi bien les rulesets que les protections
  classiques et leur effet réel sur les fusions.

### RP-4 — Premier plan impossible à rejeter et renvoyer au planificateur

- **Gravité : majeure**, bloquante pour l'étape de recette.
- **Preuve :** l'escalade de validation du premier plan propose uniquement
  « Approuver le plan » (présélectionné) ou « Je modifie la PR moi-même » ; aucune option
  de rejet avec motif ni de renvoi au planificateur. Le
  [domaine de planification](../backend/src/cadence/domaine/planification.py) réserve
  l'option de rejet au plan différentiel ; le
  [workflow](../backend/src/cadence/pilotage/planification.py) reconnaît l'option C pour
  le rejet, et non une réponse libre sans option. Aucune réponse n'a été envoyée.
- **Amélioration :** offrir explicitement le rejet motivé du premier plan, relancer le
  planificateur avec le motif et reproposer le résultat à validation, sans approuver ni
  fusionner automatiquement. Éviter la présélection d'une action irréversible.

## Autres observations et améliorations

| Constat | Preuve et portée | Amélioration proposée |
| --- | --- | --- |
| Mise à jour en direct bloquée, puis page blanche | La passe 2 est restée « En cours », 40 s, avant une page blanche après actualisation ; après réouverture et partage de l'onglet, le plan est apparu. Cause non déterminée. | Diagnostiquer chargement Vite, réseau et flux temps réel ; rendre visible une erreur récupérable et proposer une reprise. |
| État de lancement peu lisible sur écran étroit | L'interrupteur coché signifie « Lancements actifs » ; son libellé accessible décrit l'action « Mettre le projet en pause » et le texte d'état est masqué sous `xl` dans [la barre supérieure](../web/src/coquille/barre-superieure.tsx). | Afficher un état explicite même sur mobile et distinguer l'état de l'action. |
| Avancement ambigu | La Vue d'ensemble affichait « Pas encore de plan » alors que le plan v1 était proposé ; il peut s'agir de l'absence de plan approuvé. | Distinguer « proposé », « en attente d'approbation » et « aucun plan ». |
| Total en euros et abonnements | Un total projet à 0 € est affiché près de consommations d'abonnement. Ce total peut être exact : les abonnements ne sont pas facturés en euros. L'explication claire à l'écran reste à confirmer. | Expliquer la différence d'unités et le périmètre du total si ce n'est pas déjà fait. |
| Avertissement de dépendance | L'installation pnpm a signalé `@tanstack/react-router` en attente d'approbation sans bloquer ; l'interface a ensuite fonctionné. | Documenter si cet avertissement est attendu ; ne pas lancer `pnpm approve-builds` pour cette recette. |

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
- Le plan v1 proposé contient 11 sessions et le jalon humain H01. L'interface indique
  format conforme, dépendances sans cycle et critères vérifiables. Les sessions 06 et 07
  dépendent de 05 ; le porteur signale qu'elles déclarent toutes deux `app/main.py`,
  empêchant leur parallélisation. Le détail des fichiers n'a pas été vérifié dans l'écran
  consulté. Le plan n'a pas été approuvé.
- Diagnostic de disponibilité : Vite et `/api/sante` via son proxy répondent HTTP 200 ;
  API directe `/sante` et `/docs` répondent 200. Le 404 direct sur `/api/sante` ne
  démontre pas une panne : le proxy retire `/api`. Des connexions TCP Vite–API existent,
  mais leur nature SSE et leur ancienneté ne sont pas établies. Chrome isolé affiche l'écran
  de connexion ; comparaison en session authentifiée non vérifiée. Les journaux récents
  de l'API et de Vite n'ont pas été examinés de façon sûre.

## À reprendre et non vérifié

1. Attendre les instructions du porteur ; il prend en charge le plan. Ne pas l'approuver ni
   le modifier. Vérifier ensuite que deux sessions peuvent réellement avancer ensemble
   sans fichier commun, documentation comprise, avec au plus 11 sessions et sans perte
   des critères d'acceptation ; présenter le plan avant toute approbation.
2. Reprendre les scénarios d'exécution de la session 31, dont parallèle réel, escalades,
   notifications, quotas et arrêt/reprise. Surveiller notamment l'apparition injustifiée
   d'une deuxième session de réparation ; noter son numéro et son heure le cas échéant.
3. Vérifier la première livraison, puis proposer l'amélioration de réservation de plusieurs
   créneaux consécutifs ; exercer l'itération, la seconde livraison et la clôture.
4. Passer tous les écrans et états prévus en revue, dont accessibilité clavier, 390 px,
   grand écran, thèmes, captures hors saisie de secrets et explication des coûts.
5. Vérifier indépendamment les protections de branche après approbation du plan. Ne pas
   confondre absence de rulesets et absence de protection classique.
6. Vérifier les journaux API/Vite sans exposer de secrets, la nature des connexions SSE et
   le comportement dans Chrome authentifié si le porteur le permet. L'origine de la page
   blanche reste non déterminée.

Les services worker, API et interface sont laissés en marche à la demande du porteur.
Ce rapport est provisoire : aucune conclusion globale de recette ni clôture n'est acquise.
