# Session 42 — Recette de bout en bout sur le serveur, menée par GitHub Copilot

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 38, 39, correction transverse « intitulés longs du plan » installée sur le serveur |
| Environnement | `POSTE` : VS Code, GitHub Copilot en mode agent avec les outils du navigateur intégré. Cadence tourne sur le serveur ; rien n'est lancé sur le poste |
| Secrets | aucun ; **aucune valeur n'est lue ni affichée par l'agent** |
| Branche | `session/42-recette-serveur` (relevé et rapport seulement) |
| Livrables | `rapports/42-releve.md` (au fil de l'eau), puis `rapports/42-recette-serveur.md` |

## Objectif

Tu es l'agent de recette. Tu conduis un **petit projet neuf** de la spécification à la clôture sur le Cadence du serveur, comme un porteur qui n'a **qu'un navigateur**. Tu notes chaque défaut au moment où tu le vois. **Tu ne corriges rien et tu ne contournes rien en silence.**

À lire d'abord : `docs/MODE-EMPLOI.md` en entier (c'est lui aussi que tu recettes), `docs/FORMAT-PLAN.md`, `docs/DESIGN.md`, la fin de `ROADMAP.md` (lot 7 : défauts déjà connus, à ne pas relever deux fois), `rapports/31-recette-poste.md` sur la branche `origin/session/31-recette-poste` si elle existe.

## Règles

1. **Navigateur seulement.** Pas de SSH, pas d'accès au serveur ni à sa base. S'il faut une preuve du serveur, donne au porteur une seule commande à lancer (`sudo cadence etat`, `sudo cadence journaux <service>`) et dis pourquoi. Chaque fois que c'est nécessaire, note-le : c'est un défaut ou un manque.
2. **Secrets.** Jamais de valeur lue, affichée, copiée ou capturée. Connexion GitHub, second facteur et clés sont saisis par le porteur ; ne lis pas la page pendant ce temps.
3. **Dépôt public.** Ni adresse du serveur, ni nom de domaine, ni compte, ni courriel dans le relevé, le rapport ou le projet d'essai. Captures hors du dépôt. Une faille de sécurité n'est **jamais** écrite dans le dépôt : dis-la au porteur, qui la transmet à la session pilote.
4. **« Sentinelle des mairies » est un vrai projet** : tu peux regarder ses écrans, jamais agir dessus (ni réponse, ni approbation, ni pause, ni réglage). Ne touche pas aux autres projets.
5. **Tu décides seul**, en notant la raison : questions produit, plan, choix de modèle, fichiers hors périmètre, nom de version, retours, livraison du projet d'essai.
6. **Le porteur décide** : toute dépense au-delà des limites fixées, quota relevé, alerte Sécurité, GitHub Apps, suppression, mise à jour du serveur.
7. **Ne détruis rien** : ni projet, ni branche, ni clé. Ne termine aucun workflow Temporal. Pas de push forcé.
8. **Ne rien inventer.** Chaque constat porte sa preuve : heure, écran, événement du Journal. Sinon « non vérifié ».

## Relevé au fil de l'eau

`rapports/42-releve.md`, un tableau : `RS-n`, heure, gravité (bloquant, majeur, mineur, idée), écran, ce que j'ai fait, attendu, constaté, preuve, état. **Commite et pousse après chaque défaut**, pour que la session pilote lance les corrections sans attendre la fin.

- **Bloquant** : pousse, préviens aussitôt le porteur avec un message prêt à transmettre à la session pilote, puis attends. Continue ce qui ne dépend pas du défaut.
- **Rien n'avance depuis 15 minutes** sans raison écrite à l'écran : c'est un défaut, même si cela repart ensuite.
- Après une correction installée, rejoue le cas et note le résultat.
- Après une interruption, relis le relevé, puis l'état réel de Cadence, avant d'agir.

Regarde l'écran toutes les 3 à 5 minutes, pas en continu.

## Étape 1 — Contrôler le départ

La correction des intitulés longs est installée. L'écran « Plan » de Sentinelle montre ses 34 sessions. Le mode d'emploi, § 3, suffit à se connecter. Aucune passe n'est bloquée. Sinon, arrête-toi.

## Étape 2 — Choisir le projet

Une application utile et simple : base de données, règles métier, API et page web ; **5 ou 6 sessions**, dont deux parallélisables ; un jalon humain ; aucun service payant, aucune donnée réelle. Mets dans la spécification une question volontairement ouverte, une contradiction et **des textes longs** (jalon de plus de 300 caractères, titres longs, accents, guillemets, emoji). Note ces pièges dans ton relevé **après** la critique, pas avant.

**Une seule demande au porteur** : accord sur le projet ; dépôt public créé et ajouté aux deux GitHub Apps ; limite de dépense (propose un montant, estimation à l'appui) ; lancements de Sentinelle arrêtés ou non pendant l'essai, car le serveur fait une passe à la fois.

Modèles : clés DeepSeek et Mistral **déjà enregistrées**, sans les ressaisir. Pas d'abonnement Claude tant que son quota de la semaine n'est pas remis à zéro.

## Étape 3 — Créer, planifier, approuver

Suis le mode d'emploi à la lettre, §§ 4 à 7. Essaie d'abord des saisies fausses : dépôt mal écrit, déjà piloté, hors des Apps, budget négatif. Renvoie le plan une fois avec un motif réel, puis approuve. **Après l'approbation, mesure le temps jusqu'à l'apparition des sessions.** Approuve par l'écran ; recharge la page et double-clique pour voir si tout reste juste.

## Étape 4 — Exécuter

| # | Situation | À vérifier |
| --- | --- | --- |
| V1 | Deux projets actifs, une passe à la fois | L'attente est dite et expliquée ; aucun projet n'est oublié |
| V2 | Clé partagée entre deux projets | Consommation et plafond justes pour chacun |
| V3 | Escalade | Courriel reçu, lien correct, réponse par option, texte libre et commentaire |
| V4 | Session laissée bloquée, puis reprise | Reprise possible depuis l'écran seul |
| V5 | « Lancements actifs » arrêté puis remis ; pause du projet | Rien ne part ; rien n'est perdu |
| V6 | Accès arrêté à son seuil, puis remis | Raison et heure de reprise justes |
| V7 | Modèle exclu puis rétabli | Choix conforme et expliqué ; jamais le même modèle pour développer et recetter |
| V8 | Jalon humain | Les sessions attendent, puis partent une fois le jalon levé |
| V9 | Navigateur fermé, autre appareil, session expirée | On retrouve tout ; retour au même endroit |
| V10 | Redémarrage du serveur pendant une passe (par le porteur, une fois, d'accord avec lui) | La passe reprend sans doublon |
| V11 | Mise à jour du serveur pendant une passe (si une correction est à installer) | La passe survit ; le projet continue seul |
| V12 | « Demander à Cadence » : où en est le projet, pourquoi il attend, combien il a coûté | Réponses justes, comparées aux écrans |

Un cas non rencontré s'écrit « non rencontré ». Pour chaque session, lis la PR et les deux rapports, et cherche toi-même un défaut que la recette de Cadence aurait manqué.

## Étape 5 — Livrer, itérer, clore

Vérification finale, version, tag. Installe le produit depuis le tag dans un dossier neuf du poste et déroule le guide. Envoie les défauts réels trouvés et une amélioration ; suis l'itération jusqu'à la deuxième livraison ; clos.

## Étape 6 — Écrans et mode d'emploi

Chaque écran de `docs/MODE-EMPLOI.md`, § 20 : chiffres exacts, texte clair pour quelqu'un qui découvre, états vide, attente et erreur, mise à jour en direct, clair et sombre, 390 px, clavier. Pour chaque paragraphe du mode d'emploi : exact, faux ou manquant. Note aussi **tout ce que le navigateur ne permet pas de faire**.

## Rapport final

Synthèse en dix lignes (Cadence mène-t-il un vrai projet avec un navigateur seul ?) ; déroulé par session avec modèles, durée et coût ; V1 à V12 ; écrans ; défauts triés par gravité, liés au relevé ; gestes faits hors de Cadence (objectif : zéro) ; cinq améliorations les plus utiles ; non vérifié. Verdict `VALIDÉE`, `VALIDÉE AVEC RÉSERVES` ou `REFUSÉE` : un bloquant non corrigé, une perte de données ou un geste obligatoire hors du navigateur donne `REFUSÉE`. Pas de PR, pas de fusion.
