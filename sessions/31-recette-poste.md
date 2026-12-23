# Session 31 — Recette complète de Cadence sur le poste, menée par GitHub Copilot

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 30, correction transverse « essai de livraison » |
| Environnement | `POSTE` (Windows, WSL2 Ubuntu, Docker Desktop, VS Code ouvert dans un **dossier de travail vide**, GitHub Copilot en mode agent avec les outils du navigateur intégré) |
| Secrets | fichiers du poste ; **aucun n'est lu ni affiché par l'agent** |
| Branche | `session/31-recette-poste` (rapport seulement) |
| Rapport | `rapports/31-recette-poste.md` |

## Objectif

Tu es l'agent de recette. Tu conduis un **projet nouveau, plus complexe que « Carnet de notes »**, de la spécification à la clôture, comme le ferait le porteur : dans l'interface de Cadence, en suivant chaque étape et en répondant aux escalades. Tu vérifies tous les écrans et toutes les fonctions, puis tu commites un rapport complet : défauts remarqués et améliorations possibles.

**Tu ne corriges rien dans Cadence.** Un défaut se décrit, il ne se contourne pas en silence.

## À lire d'abord

`README.md`, `spec/SPECIFICATION.md` § 2, `docs/DEVELOPPEMENT.md` (« Reprendre un projet en attente », « Mettre à jour et exploiter un poste », « Quotas et consommation par accès »), `docs/GITHUB-APPS.md`, `docs/FORMAT-PLAN.md`, `docs/DESIGN.md`, `rapports/30-quotas-par-acces.recette.md` (recette n° 2 : procédure de mise à jour), `rapports/correction-essai-livraison.recette.md`, et `rapports/29-essai-poste.md` sur la branche `origin/session/29-essai-poste`.

## Où se trouve quoi

Ton dossier de travail est vide, et c'est voulu. Tout le reste existe déjà dans Ubuntu (WSL) :

| Élément | Emplacement | Ce que tu en fais |
| --- | --- | --- |
| Dépôt Cadence | `~/cadence` | Tu le mets à jour et tu lances Cadence depuis là. Pas de second clone : les services et les données y sont liés |
| Variables et clés | `~/cadence-secrets/` | Chargées par les commandes de l'étape 1, **jamais lues, copiées ni déplacées**, surtout pas vers Windows ou ton dossier de travail |
| Configuration du poste | `~/cadence-pilote/` | Utilisée telle quelle |
| Données de Cadence | volumes Docker `cadence_postgres` et `cadence_temporal` | Sauvegardées, jamais supprimées |
| Ton journal, tes captures, le projet d'essai | `~/cadence-recette/` | Tu le crées s'il manque |

**Toutes les commandes s'exécutent dans Ubuntu, en Bash.** Vérifie-le d'abord avec `uname -a`. Si ton terminal est PowerShell, ouvre Ubuntu dans le terminal (`wsl -d <nom donné par wsl -l -v>`) et restes-y ; n'exécute pas Cadence sous Windows. Les adresses `localhost` sont les mêmes des deux côtés. Un fichier `.env` trouvé dans un dossier Windows n'est pas celui de Cadence : ne l'ouvre pas.

## Règles

1. **Secrets.** Ne lis, n'affiche et ne copie jamais une valeur : pas de `env`, `printenv`, `set`, `export -p`, `declare -p`, `set -x`, `docker inspect`, `docker compose config`, ni lecture d'un fichier de `~/cadence-secrets`. Charge les variables sans les montrer. Si une valeur apparaît, arrête-toi, ne la recopie pas et préviens le porteur.
2. **Saisies réservées au porteur** : connexion GitHub, second facteur, clés dans Réglages, mots de passe. Demande-lui de le faire dans le navigateur, sans capture d'écran pendant la saisie. Ne lis pas la page tant qu'un champ secret est rempli.
3. **Décisions que tu prends seul**, en les consignant avec leur raison : questions produit, choix techniques, plan, modèle de niveau inférieur, autorisation de fichiers hors périmètre, nom de version, retours, validation de la livraison du projet d'essai.
4. **Décisions du porteur** : toute dépense au-delà des limites fixées au départ, relèvement d'un quota, alerte Sécurité, réglage d'un compte ou d'une GitHub App, suppression, action sur un autre dépôt que ceux de cette session.
5. **Ne détruis rien** : ni `docker compose down -v`, ni `docker volume prune`, ni suppression de base, de branche ou de projet, ni workflow terminé à la main dans Temporal, ni `git reset --hard`, ni push forcé. « Carnet de notes » reste intact.
6. **Agis par l'interface.** Le terminal et la base servent à démarrer, à lire l'état et à prouver un constat, jamais à faire avancer le projet. Si l'interface ne permet pas de continuer, c'est un défaut bloquant : consigne-le, propose une issue au porteur et attends son accord avant toute intervention hors de Cadence.
7. **Seuls Claude Code et Vibe**, avec les accès du porteur, travaillent dans Cadence. Toi, tu recettes : tu n'écris pas le code du projet d'essai à la place des agents.
8. **Dépôts publics** : aucune donnée réelle, aucun détail personnel ou d'infrastructure, dans le projet comme dans le rapport. Les captures restent hors dépôt, dans `~/cadence-recette/captures/`.
9. **Ne rien inventer.** Un constat porte sa preuve (heure, écran, événement du Journal, requête en lecture). Ce que tu n'as pas pu vérifier est marqué « non vérifié ».

## Tenue du journal

Dès le début, tiens `~/cadence-recette/journal.md` : heure, action, attendu, constaté, preuve. Relis-le avant de reprendre après une interruption, puis relis l'état réel de Cadence. Pousse une première version du rapport dès la fin de l'étape 3, puis à la fin de chaque étape.

Une surveillance se fait par lecture espacée (toutes les 3 à 5 minutes), pas en continu. Une passe dure souvent 10 à 30 minutes.

## Étape 1 — Récupérer la dernière version, reconstruire, démarrer

Au départ, l'ancienne version de Cadence tourne encore et « Carnet de notes » est clôturé. Tu dois arriver à la dernière version de `main`, images Docker reconstruites. N'avance pas tant que le contrôle du point 4 n'est pas entièrement bon.

0. `git -C ~/cadence fetch origin`, puis vérifie dans `origin/main:ROADMAP.md` que la session 30 est « ✅ Fusionnée ». Sinon, arrête-toi : la version à recetter n'est pas prête.
1. `git status` dans `~/cadence` (la branche actuelle est `session/29-essai-poste`) : si un fichier est modifié ou un commit n'est pas poussé, arrête-toi et demande.
2. Lis l'état de « Carnet de notes » (sessions, escalades, workflows). Attendu : projet `CLOTURE`, aucune escalade ouverte, aucun workflow en cours. Sinon, arrête-toi et signale-le.
3. Suis la procédure de mise à jour de la recette n° 2 de la session 30, sauvegarde comprise, avec les particularités du poste :
   - variables, dans chaque terminal, depuis `backend/` : `set -a; . ~/cadence-secrets/pilote.env; set +a; unset CADENCE_AGENT_SIMULE` ;
   - base `cadence_pilote3` et file `pilote-s26-p3` ; vérifie-le sans afficher les variables, comme à l'étape 4 de la « Procédure définitive » de `rapports/29-cloture-projet.recette.md` ;
   - infrastructure : `make infra-up`, `docker start cadence-pilote-tls`, `make passerelle-up` ;
   - arrêt de l'ancienne version : worker, API et interface tournent dans des terminaux du porteur ; demande-lui de faire Ctrl+C dans chacun plutôt que de tuer des processus ;
   - code : `git checkout main && git pull origin main`, puis dépendances du backend et de `web/` ;
   - images Claude Code et Vibe **à reconstruire** : utilise les noms donnés par `"$CADENCE_CLAUDE_CODE_IMAGE"` et `"$CADENCE_VIBE_IMAGE"` ;
   - services : `uv run python -m cadence.pilotage.worker`, `uv run cadence-api --racine /api`, et dans `web/` `VITE_API_URL=/api pnpm dev`.
4. Contrôle : `alembic current` à `0013`, aucun `TMPRL1100`, interface sur <http://localhost:5173>, Mailpit sur <http://localhost:8025>, « Carnet de notes » inchangé, ses trois limites comprises.
5. Ouvre l'interface dans le navigateur intégré ; le porteur se connecte.

## Étape 2 — Choisir le projet

Choisis toi-même un projet utile et réaliste, puis présente-le au porteur en dix lignes. Il doit :

- avoir au moins quatre parties qui dépendent les unes des autres, par exemple base de données, logique métier, API et interface web ;
- donner **8 à 10 sessions**, dont au moins deux peuvent avancer en parallèle, et une de complexité 3 (droits d'accès, calcul délicat ou migration de données) ;
- demander au moins un **jalon humain** ;
- s'installer, se lancer et s'essayer entièrement sur le poste, sans service payant, sans clé et sans donnée réelle ;
- n'utiliser que des outils présents dans les images de passe et dans une CI GitHub ordinaire : vérifie-les dans `infra/images/` avant de choisir ;
- contenir, dans sa spécification, **une ambiguïté volontaire** qui doit provoquer une question bloquante, et une contradiction que la critique doit trouver. Note-les dans ton journal, pas dans la spécification.

Écris une spécification sérieuse de 3 à 6 pages : objectif, acteurs, règles de gestion numérotées, écrans, API, données, cas d'erreur, sécurité, critères d'acceptation, hors périmètre.

**Point d'arrêt 1, à regrouper en une seule demande au porteur :** accord sur le projet ; création du dépôt public (avec un `README`) ; ajout de ce dépôt aux **deux** GitHub Apps, « Orchestrateur » et « Agents » ; limites de dépense du projet, avec ta proposition et ton estimation. Rappel : une session du projet jouet a coûté 1 à 3 `usd_cli` chez Claude et 1,2 à 1,8 million de jetons chez Vibe.

Pose ensuite dans le dépôt, avec le compte du porteur et avant la planification, la spécification et `.github/workflows/ci.yml` : tests exécutés, artefact `junit` publié (`docs/GITHUB-APPS.md`). La CI de `main` doit être verte. Prévois dès maintenant tout ce dont elle aura besoin : les agents ne peuvent pas la modifier.

## Étape 3 — Créer et planifier

1. Crée le projet par **Nouveau projet**. Essaie d'abord des saisies fausses : dépôt mal écrit, dépôt déjà piloté, dépôt hors des Apps, budget négatif.
2. Le porteur saisit les accès (Claude par abonnement, Vibe par abonnement, Studio par clé). Teste chacun depuis Réglages. Règle les limites, le seuil d'arrêt et la fenêtre.
3. Déclare la spécification, lance la planification et suis-la. Réponds à ses questions.
4. Relis le plan comme un porteur exigeant : couverture de chaque exigence, dépendances, sessions trop grosses, fichiers déclarés, tests existants à adapter, jalons. **Rejette-le une fois** avec un motif réel, puis approuve la version corrigée.
5. La critique a-t-elle trouvé l'ambiguïté et la contradiction volontaires ?

## Étape 4 — Exécuter

Suis toutes les sessions jusqu'à la dernière fusion. Provoque chaque situation au moins une fois, à un moment où elle ne gâche pas le travail en cours :

| # | Situation | À vérifier |
| --- | --- | --- |
| E1 | Deux sessions en parallèle | Jamais deux sessions sur les mêmes fichiers ; plan à jour en direct |
| E2 | Escalade bloquante | Courriel dans Mailpit en moins d'une minute, lien correct, écran exact sur la notification |
| E3 | Récapitulatif quotidien | Heure changée dans Réglages, courriel reçu à l'heure s'il y a une question non bloquante |
| E4 | Réponse par option, par texte libre, par option avec commentaire | L'agent reçoit bien le texte ; décision consignée dans le dépôt |
| E5 | « Laisser la session bloquée », puis reprise | La session reste bloquée jusqu'à la reprise |
| E6 | Pause et reprise du projet | Rien de nouveau ne part ; rien n'est perdu |
| E7 | Arrêt puis relance du worker pendant une passe | Reprise sans doublon ni perte |
| E8 | Accès arrêté à son seuil (seuil abaissé juste sous la consommation du moment, puis remis) | Les autres accès continuent ; heure de reprise juste ; reprise seule ou dès le réglage remis |
| E9 | Modèle exclu, puis rétabli | Choix de modèle conforme et expliqué |
| E10 | Session bloquée par un fichier hors périmètre | « Autoriser ces fichiers » suffit. Si le cas n'arrive pas : « non rencontré » |
| E11 | Jalon humain | Les sessions qui en dépendent attendent, puis partent une fois le jalon levé |
| E12 | Changement de spécification en cours de projet | Plan différentiel limité aux sessions concernées |
| E13 | Déconnexion par inactivité, reconnexion | Annonce avant la fin ; retour au même endroit |

À chaque session : lis la PR, le rapport de développement et celui de recette. Les réserves sont-elles sérieuses ? Cherche toi-même au moins un défaut que la recette de Cadence aurait manqué, surtout perte de données, droits d'accès et entrées inattendues.

## Étape 5 — Livrer, itérer, clore

1. Suis la vérification finale, choisis le nom de version et contrôle le tag sur GitHub.
2. Installe le produit depuis ce tag dans un dossier neuf, déroule tout le guide de test, puis essaie librement.
3. Envoie au moins **deux défauts réels et une amélioration**. Si tu ne trouves qu'un défaut, dis-le : n'en invente pas.
4. Suis l'itération complète : plan différentiel, sessions, deuxième livraison, nouveau tag. Vérifie que les défauts ont disparu et que l'ancien tag n'a pas bougé.
5. Valide la livraison, une fois avec un commentaire pour vérifier l'explication donnée, puis sans. Le projet doit être clos.

## Étape 6 — Passer tous les écrans en revue

Connexion, second facteur, Nouveau projet, Vue d'ensemble, Plan, Approbation du plan, Sessions, Fiche de session, Livraison (guide, retours, rapport), Escalades, Escalade, Agents et modèles, Coûts, Journal (filtres, export CSV), Réglages, recherche `Ctrl K`, changement de projet, menu du compte, page introuvable.

Pour chacun, avec capture : exactitude des chiffres (comparés à la base et à GitHub), clarté pour une personne qui découvre Cadence, états vide, chargement et erreur, mise à jour en direct, thème clair et sombre, 1 280 px et mobile (390 px), usage au clavier, textes en français juste. Compare à `docs/DESIGN.md`. Les écrans se vérifient **pendant** le projet : beaucoup d'états ne reviennent plus ensuite.

## Livrable : `rapports/31-recette-poste.md`

1. **Synthèse** en dix lignes : Cadence peut-elle mener un vrai projet sans aide ? Ce qui l'empêche encore.
2. Projet choisi, dépôt, versions, dates, durée, dépense par accès.
3. Déroulé : une ligne par session (passes, modèles, durée, coût, issue, réserves).
4. Escalades : question, réponse donnée, raison, délai avant notification, utilité réelle de la question.
5. Situations E1 à E13 : ✅, ❌ ou « non rencontré », avec preuve.
6. Écrans : un verdict par écran.
7. **Défauts**, numérotés `RP-1`, `RP-2`… : gravité (bloquant, majeur, mineur), écran ou composant, étapes exactes pour reproduire, attendu, constaté, preuve, et cause si tu l'as vérifiée dans le code. Les défauts du projet d'essai vont dans un tableau à part.
8. **Interventions hors de Cadence** : chacune, avec sa raison. L'objectif est zéro.
9. **Améliorations possibles**, classées par valeur pour le porteur, avec l'effort estimé ; les cinq premières en détail.
10. Qualité des agents : ce que les recettes de Cadence ont manqué.
11. Non vérifié.

Verdict : `VALIDÉE`, `VALIDÉE AVEC RÉSERVES` ou `REFUSÉE`. Un défaut bloquant, une perte de données ou une intervention obligatoire hors de Cadence donne `REFUSÉE`.

Avant de commiter : aucun secret, aucune donnée personnelle. Commite le rapport sur `session/31-recette-poste` et pousse-le. Pas de PR, pas de fusion. Préviens le porteur avec la synthèse.
