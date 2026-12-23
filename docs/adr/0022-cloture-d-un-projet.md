# ADR 0022 — Clôture d'un projet : tag, guide de test, retours et itérations

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 29, en attente de recette) |
| Date | 2026-12-23 |
| Date de vérification | 2026-12-23 : documentation REST de GitHub, « Git references » (`POST /git/refs`, `GET /git/ref/tags/<nom>`, `GET /git/matching-refs/tags/`) et « Permissions required for GitHub Apps » ; SDK Python Temporal 1.37.0 installé |
| Contexte | `spec/SPECIFICATION.md` § 2.3 (étapes 6 et 7), § 2.6 (« Livraison »), § 3.3 ; ADR 0007, 0008, 0012, 0019, 0021 |

## Contexte

À la fin du pilote réel, toutes les sessions étaient fusionnées et `projet.termine` journalisé, mais le projet restait en `EXECUTION` : l'interface disait « Projet en cours », sans rien demander au porteur. Les états `RECETTE_FINALE`, `EN_VALIDATION` et `CLOTURE` et la catégorie d'escalade « Livraison » existaient sans être utilisés.

## Parcours du porteur

Écrit avant le code. L'écran s'appelle « Livraison ».

| # | Ce qu'il voit | Ce qu'il fait | Ce que Cadence attend |
| --- | --- | --- | --- |
| 1 | « Plan exécuté » dans l'en-tête, la vue d'ensemble et la liste des projets. | Rien. Pour un projet terminé avant cette version : un clic sur « Préparer la livraison ». | Le clic, dans ce seul cas. |
| 2 | « Vérification finale en cours » : un agent essaie le produit complet. | Rien. | La fin de la passe. |
| 3 | « Choisissez le nom de la version » : le commit livré, le bilan, un nom proposé (`v1.0.0`). | Garde le nom ou en saisit un autre, puis « Poser le tag ». | Son accord. Rien n'est posé avant. |
| 3 bis | Si la vérification a refusé le produit : « La vérification finale a trouvé N défauts », leur liste et l'effet de chaque choix. | « Poser le tag et essayer », ou « Corriger d'abord ». | Ce choix. Avant lui, rien n'est écrit dans le dépôt ni planifié. |
| 4 | « À vous d'essayer » : le guide de test, un point par fonctionnalité, avec les commandes et ce qu'il faut constater. | Suit le guide et marque chaque point : conforme, défaut ou non testé. Ajoute ses idées d'amélioration. | Ses retours, sans limite de durée (rappels à 24 h et 72 h). |
| 5a | Aucun retour en attente, aucun point en défaut. | « Valider la livraison ». | Cette validation : le projet est clôturé. |
| 5b | La liste de ses défauts et améliorations. | « Envoyer mes retours ». | L'envoi : une itération commence. |
| 6 | « Vos retours sont en préparation » (ou « La correction des défauts trouvés… » s'il n'a rien ajouté), puis le plan proposé, avec les seules sessions ajoutées. | Approuve le plan, ou le rejette. | Sa décision. Un rejet le ramène à l'étape où il était. |
| 7 | Le projet repart « en cours », puis revient à l'étape 1. | — | Une nouvelle livraison, avec un nouveau tag (`v1.0.1` ou `v1.1.0`). |

**Sens du tag** : il marque le plan entièrement exécuté, et précède les essais du porteur. Il ne dit pas que le porteur a validé : c'est l'état `CLOTURE` qui le dit.

## Décisions

### 1. Un `ClotureWorkflow` par cycle

- Identifiant `cloture-<projet>` : une seule clôture à la fois. `ProjetWorkflow` le démarre à sa fin (enfant abandonné, derrière `workflow.patched`) ; l'API démarre **le même** pour un projet déjà terminé. Il n'y a donc pas deux chemins, et un projet ancien n'est ni recréé ni modifié à la main.
- Conditions, vérifiées par le code : toutes les sessions sont finales, et une au moins est fusionnée.
- Attentes, relances, reprise et annulation sont celles de Temporal. Une table `cloture` (une ligne par livraison) et une table `retour` gardent ce que l'écran montre ; elles ne pilotent rien.

### 2. Recette finale : un type de passe `RECETTE_FINALE`

- Même `PasseWorkflow`, même choix de modèle, même format de compte rendu qu'une recette. Elle porte sur le **commit livré**, sans branche ni PR : la passe part d'une branche locale créée sur ce commit, et rien n'est poussé.
- Elle est rattachée au plan en vigueur, comme une passe de planification (contrainte étendue par la migration 0012).
- RG-02 : on cherche d'abord un modèle qui n'a rien développé dans le projet. S'il n'y en a pas, un modèle du catalogue est pris et le rapport le dit : RG-02 porte sur une session, et chacune a déjà eu sa recette indépendante.
- **Un refus ne décide rien.** Ses défauts deviennent des retours, et le porteur choisit : poser le tag et essayer, puis envoyer le tout ensemble ; ou corriger d'abord, sans tag. La première version lançait l'itération d'office : elle retirait la main au porteur et lui prêtait des essais et des retours (recette n° 1, D1).
- Un critère bloquant non atteint est un défaut comme un autre, avec sa preuve : un refus a toujours une raison visible.
- Si elle ne peut pas aboutir, une escalade propose de la relancer ou de continuer sans elle ; le rapport l'indique alors.

### 3. Le tag

- **Commit livré** : la tête de `main` à l'ouverture de la clôture, fixée une fois pour toutes. Si `main` avance ensuite, le tag reste sur ce commit, que l'écran affiche ; « Repartir du code actuel » recommence la livraison sur la nouvelle tête (vérification, guide et essais compris). Le rapport et le guide sont écrits dans le dépôt après la réponse du porteur (tag posé ou retours envoyés), donc hors du tag.
- **Nom** : versionnage sémantique (`v1.2.3`, avec ou sans `v`). Premier tag : la version annoncée par le produit (`pyproject.toml`, `package.json` ou `Cargo.toml`, lus au commit livré ; DP-4), à défaut `v1.0.0`. Un nom choisi différent de la version annoncée est signalé dans la question, à l'écran et au rapport, sans être refusé. Ensuite, selon les retours traités : un correctif si ce ne sont que des défauts, une version mineure sinon. Un nom ou une version déjà pris sont refusés.
- **CI** : celle du commit livré, lue comme celle de `main` (les commits de suivi sans CI sont ignorés). Rouge, en cours ou absente : refus motivé, rien n'est posé.
- **Une seule fois** : `POST /git/refs` ne crée que si la référence n'existe pas. Une activité rejouée relit le tag : même commit, c'est un succès ; autre commit, un refus. Le client n'a aucune opération pour déplacer ou supprimer un tag.

### 4. Permissions GitHub : aucune nouvelle

`POST /repos/{owner}/{repo}/git/refs` figure sous « Contents », en écriture, pour les jetons d'installation. L'App « Orchestrateur » a déjà cette permission et utilise déjà cette route pour créer les branches de session. La documentation cite aussi la route sous « Workflows », sans dire dans quel cas : **non vérifié**. Si GitHub refuse la création (403), le refus est montré au porteur avec sa cause, et le tag reste à poser.

### 5. Guide de test

- L'agent de la recette finale l'écrit dans son compte rendu, à partir de ce qu'il a réellement exécuté.
- **Couverture garantie par le code** : chaque session fusionnée sans point de guide en reçoit un, tiré mot pour mot de ses critères d'acceptation, et présenté comme tel.

### 6. Retours et itération

- Les deux attentes (nom du tag, validation) sont des escalades « Livraison » : fichier de décision, notification et rappels existent déjà. L'écran « Livraison » y répond pour le porteur ; répondre depuis « Escalades » ou GitHub a le même effet. Un commentaire joint à la réponse devient toujours un retour du porteur ; joint à une validation, il la suspend jusqu'à ce qu'il soit envoyé ou supprimé.
- `retours-NN.md` donne l'origine de chaque retour. Seules les demandes du porteur priment sur la spécification ; un constat de la vérification finale signale un écart et ne la modifie pas.
- Les retours sont écrits dans `retours-NN.md`, **dans le dossier de la spécification** : c'est ce que lit le planificateur, et une nouvelle version de la spécification suffit à déclencher la planification différentielle (S-23), sans mécanisme nouveau. Le webhook `push` du même commit retrouve la même version : pas de seconde planification.
- `PlanificationWorkflow` prévient la clôture de son issue (signal, derrière `workflow.patched`). Plan approuvé : la clôture se termine, `ProjetWorkflow` repart, puis une nouvelle clôture s'ouvre. Plan rejeté ou abandonné : retour à l'attente, retours conservés et modifiables. `retours-NN.md` reste alors dans la spécification jusqu'au prochain envoi, qui le réécrit ; si le porteur valide sans rien renvoyer, le fichier y reste et une planification ultérieure le lira.
- Une spécification modifiée directement par le porteur pendant l'attente suit le même chemin.

- **Réserves de la recette S-29.** R1 : valider avec un commentaire est annoncé avant l'envoi, puis la suite est affichée là où le porteur a répondu et sur la Vue d'ensemble. R2 : « Repartir du code actuel » garde les retours non envoyés et un commentaire joint. R3 : `retours-NN.md` est retiré de la spécification si la livraison est validée ou remplacée sans que ses retours aient été traités. R4 : un critère en échec cité par un défaut n'est pas compté deux fois.

### 7. API et interface

- `GET /projets/{id}/cloture` rend la livraison courante, les précédentes et, s'il n'y en a pas, si on peut en ouvrir une et pourquoi non. `POST` sur la même route la démarre. Essais, retours et décision ont chacun leur route ; un refus du code est un 409 avec sa raison en français.
- Valider est refusé tant qu'un point du guide est en défaut ou qu'un retour du porteur n'est pas envoyé. Les réserves de la vérification finale ne bloquent pas : elles restent au rapport, ou partent avec les retours.
- L'état affiché dans l'en-tête, la liste des projets et la vue d'ensemble vient d'une seule fonction (`situationProjet`), à partir de `plan_execute` et de l'état de la livraison.

## Conséquences

- Aucune validation par silence : seule une réponse du porteur pose le tag ou clôt le projet.
- Un projet dont toutes les sessions sont abandonnées n'a rien à livrer : il est dit « Plan exécuté », sans clôture possible.
- Les projets actifs à la mise à jour ouvrent leur clôture à leur fin ; les historiques antérieurs se rejouent sans écart.
- GitHub Releases, publication d'un paquet et déploiement restent hors périmètre.
