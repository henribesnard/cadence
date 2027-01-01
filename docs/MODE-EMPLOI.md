# Mode d'emploi de Cadence

Ce document explique à quoi sert Cadence et comment s'en servir pour développer un projet, de l'idée à la version livrée. Il ne suppose pas de connaître l'intérieur de Cadence.

À jour au 2027-01-01. Les captures montrent des projets fictifs. Dans les adresses, remplacer `cadence.example.org` par la vôtre.

**Aller droit au but**

| Je veux… | Lire |
| --- | --- |
| comprendre ce que fait Cadence | [1](#1-à-quoi-sert-cadence) et [2](#2-comment-ça-marche) |
| lancer mon premier projet | [3](#3-ce-quil-vous-faut) à [7](#7-relire-et-approuver-le-plan) |
| savoir quoi faire chaque jour | [8](#8-suivre-le-travail) et [9](#9-répondre-aux-escalades) |
| terminer et livrer | [10](#10-livrer) |
| maîtriser les dépenses | [12](#12-accès-aux-modèles) et [13](#13-budgets-limites-et-coûts) |
| comprendre pourquoi rien n'avance | [18](#18-rien-navance-) |
| retrouver une fonction | [20](#20-toutes-les-fonctions-par-écran) |

## 1. À quoi sert Cadence

**Vous écrivez ce que votre application doit faire. Cadence la fait développer par des agents d'IA, la fait vérifier, et vous demande de trancher ce qui vous revient.**

Cadence n'est pas une IA qui code. C'est un chef de chantier : il découpe le travail, confie chaque morceau à un agent, fait contrôler le résultat par un **autre** agent, assemble ce qui est validé, surveille les dépenses et tient le journal.

| Cadence fait | Cadence ne fait pas |
| --- | --- |
| Critiquer votre spécification et poser des questions | Inventer votre spécification |
| Proposer un plan découpé en petites sessions | Démarrer sans votre accord |
| Faire développer, tester, corriger et fusionner le code | Fusionner un travail refusé ou une CI en échec |
| Choisir le modèle d'IA de chaque tâche, dans vos limites | Dépasser un budget en lançant une nouvelle passe |
| Vérifier le produit fini, marquer une version, vous guider pour l'essayer | Mettre l'application en ligne ou l'héberger |
| Gérer plusieurs projets, chacun dans son dépôt | Gérer un projet réparti sur plusieurs dépôts |

**Ce que Cadence ne garantit pas** : un code sans défaut. Chaque fusion passe par des tests, des contrôles et une recette, mais c'est vous qui essayez et acceptez le résultat.

Tout le résultat (code, plan, rapports, décisions) est dans **votre** dépôt GitHub. Vous pouvez arrêter Cadence et continuer à la main.

## 2. Comment ça marche

```mermaid
flowchart LR
    A[Vous écrivez<br/>la spécification] --> B[Cadence la critique<br/>et pose ses questions]
    B --> C[Cadence propose<br/>un plan]
    C --> D{Vous<br/>approuvez}
    D -->|réviser| C
    D --> E[Sessions : développement,<br/>recette, correction, fusion]
    E --> F[Vérification finale<br/>du produit]
    F --> G{Vous essayez}
    G -->|retours| C
    G -->|tout va bien| H[Projet clôturé]
```

**Ce que vous faites, vous** : écrire la spécification, approuver le plan, répondre aux questions, essayer le produit, valider. Le reste avance seul, même Cadence fermé dans votre navigateur.

### Les mots à connaître

| Mot | Sens |
| --- | --- |
| **Porteur** | Vous : la personne qui décide |
| **Spécification** | Le document qui décrit votre application, rangé dans le dépôt, dossier `spec/` |
| **Plan** | La liste des sessions, avec leur ordre et leurs critères |
| **Session** | Un petit morceau de travail, livré en une seule fois |
| **Passe** | Une intervention d'un agent sur une session : développement, recette ou correction |
| **Recette** | La vérification, par un agent qui n'a pas développé la session |
| **Verdict** | Son résultat : validée, validée avec réserves, ou refusée |
| **Jalon humain** | Une action que vous seul pouvez faire, par exemple créer un compte chez un prestataire |
| **Escalade** | Une question que Cadence vous pose |
| **Accès** | Une clé d'API ou un abonnement qui donne droit à des modèles d'IA |
| **PR** (*pull request*) | Une proposition de modification sur GitHub |
| **CI** | Les tests lancés automatiquement par GitHub à chaque modification |
| **`main`** | La branche principale du dépôt : ce qui est accepté |

### La vie d'une session

1. Ses dépendances sont fusionnées et ses jalons levés : elle est **prête**.
2. Un agent la développe sur une branche à part, écrit les tests et ouvre une PR.
3. Cadence contrôle le travail par du code : CI verte, fichiers autorisés seulement, aucun test retiré, aucun secret, aucune nouvelle dépendance vulnérable, taille raisonnable, rapport présent.
4. Un **autre** agent, avec un autre modèle, fait la recette.
5. Refusée, elle est corrigée puis recettée de nouveau. Au troisième refus (réglable), Cadence vous demande quoi faire.
6. Validée, Cadence revérifie tout et la fusionne dans `main`. Les sessions qui en dépendent démarrent.

## 3. Ce qu'il vous faut

**Une fois pour toutes**

| Élément | Où le faire |
| --- | --- |
| Un serveur ou un poste où Cadence est installé | [EXPLOITATION.md](EXPLOITATION.md) pour un serveur, [DEVELOPPEMENT.md](DEVELOPPEMENT.md) pour un poste |
| Un compte GitHub | github.com |
| Deux « GitHub Apps » qui donnent à Cadence et à ses agents des droits séparés | [GITHUB-APPS.md](GITHUB-APPS.md), environ 20 minutes |
| Une application d'authentification sur votre téléphone | Au choix |
| Au moins un accès à un modèle d'IA, deux modèles différents au minimum | [Partie 12](#12-accès-aux-modèles) |

> **Pourquoi deux modèles ?** Celui qui vérifie n'est jamais celui qui a développé. Avec un seul modèle, aucune recette ne peut avoir lieu. Deux fournisseurs différents, c'est encore mieux.

**Pour chaque projet** : un dépôt GitHub, une spécification, une CI (partie 4).

### Se connecter

1. Ouvrir l'adresse de Cadence et cliquer sur **Se connecter avec GitHub**.
2. La première fois, associer votre application d'authentification : scanner le QR code, ou saisir le secret à la main.
3. Saisir le **code à 6 chiffres**. Cinq codes faux bloquent la connexion quinze minutes.

Sans activité, vous êtes déconnecté au bout de 30 minutes ; Cadence propose avant de **Rester connecté**. Les agents, eux, continuent.

Seuls les comptes autorisés entrent. Pour en ajouter un, sur le serveur :

```bash
sudo cadence utilisateur ajouter nom-du-compte-github
```

Avec `--role RELECTEUR`, le compte consulte sans rien modifier.

## 4. Préparer le dépôt

### Étape 1 — Créer le dépôt

Sur GitHub, créer un dépôt avec une branche `main` (cocher **Add a README file**). **Un dépôt = un projet.**

- Dépôt **public** : tout fonctionne avec l'offre gratuite de GitHub. N'y mettez rien de confidentiel.
- Dépôt **privé** : la protection de `main` demande une offre GitHub payante (Pro, Team ou Enterprise Cloud). Sans elle, Cadence travaille quand même et vous avertit.

### Étape 2 — Donner l'accès aux deux Apps

Sur GitHub, **Settings → Applications → Installed GitHub Apps**. Pour **chacune** des deux Apps, **Configure**, ajouter le dépôt dans **Only select repositories**, puis **Save**.

### Étape 3 — Écrire la spécification

La créer dans `spec/SPECIFICATION.md`, en plusieurs fichiers si besoin. **C'est l'étape qui compte le plus** : les agents font ce qui est écrit. Une bonne spécification répond à ces questions :

| Partie | Contenu |
| --- | --- |
| But | Pour qui, pour résoudre quoi |
| Ce que fait la version 1 | Les fonctions, une par une, vues de l'utilisateur |
| Ce qu'elle ne fait pas | Le hors-périmètre, écrit noir sur blanc |
| Règles | Calculs, droits, cas limites, messages d'erreur |
| Données | Ce qui est enregistré, d'où ça vient, combien de temps c'est gardé |
| Technique | Langage, base de données, contraintes ; ou « au choix, à justifier » |
| Qualité | Accessibilité, langue, vitesse, sécurité |
| Recette finale | Les parcours à essayer pour dire « c'est bon » |
| Services extérieurs | Comptes et clés nécessaires, et comment tester **sans** eux |

Trois conseils :

- Écrire des phrases vérifiables : « la liste affiche 20 résultats par page », pas « la liste est pratique ».
- Ne jamais y mettre de mot de passe ni de clé, seulement leur **nom**.
- Demander que les services extérieurs soient **simulés** dans les tests. Cadence ne transmet pas les clés de votre application aux agents (voir [Limites connues](#19-sécurité-et-limites-connues)).

Une question oubliée n'est pas grave : Cadence critique la spécification et vous interroge avant de planifier.

### Étape 4 — Poser la CI

Cadence juge le travail des agents d'après la CI de votre dépôt. **Les agents n'ont pas le droit d'écrire dans `.github/workflows/`** : ils ne peuvent pas modifier ce qui les contrôle. C'est donc à vous de poser ce fichier, une fois.

La CI doit :

1. se lancer sur chaque PR **et** sur `main` ;
2. publier les résultats des tests, au format JUnit, dans un artefact nommé **`junit`**.

Modèle à copier dans `.github/workflows/ci.yml`. Il appelle un script `ci/tests.sh` que les agents écriront, et fonctionne avant même le premier test :

```yaml
name: CI
on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read

jobs:
  tests:
    runs-on: ubuntu-24.04
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v7
      - name: Spécification présente
        run: |
          mkdir -p junit
          test -s spec/SPECIFICATION.md
          echo '<testsuite name="depot" tests="1"><testcase classname="depot" name="specification_presente"/></testsuite>' > junit/depot.xml
      - name: Tests du projet
        if: ${{ hashFiles('ci/tests.sh') != '' }}
        run: bash ci/tests.sh
      - name: Publier les résultats
        if: ${{ !cancelled() }}
        uses: actions/upload-artifact@v7
        with:
          name: junit
          path: junit/
          if-no-files-found: error
```

Ajouter au besoin les étapes qui installent vos outils (Python, Node…). Puis écrire dans la spécification : « Les agents tiennent `ci/tests.sh`, qui installe le projet, lance tous les tests et écrit leurs résultats JUnit dans `junit/`. Ils ne modifient pas `.github/workflows/`. »

### Étape 5 — Vérifier

Pousser le tout sur `main`, puis ouvrir l'onglet **Actions** du dépôt : la dernière exécution doit être verte et proposer un artefact `junit`. Si la CI est arrivée avant la spécification, une première exécution rouge est normale.

> **À faire maintenant** : dès la planification lancée, `main` est protégée et vos changements passent par une PR.

## 5. Créer le projet dans Cadence

Dans le sélecteur de projet, en haut à gauche, cliquer sur **Nouveau projet**.

| Champ | Que mettre |
| --- | --- |
| **Nom du projet** | Celui qui s'affichera partout |
| **Dépôt GitHub** | `propriétaire/nom`, ou l'adresse collée depuis GitHub |
| **Langue du projet** | Celle des documents, des PR et des rapports |
| **Accès aux modèles** | Cocher les clés et abonnements déjà enregistrés à utiliser ici. Rien à ressaisir, rien n'est coché d'office |
| **Budget total**, **Budget mensuel** | En euros. Vide : pas de plafond |
| **Plafond par passe** | Arrête une passe qui s'emballe |
| **Passes en parallèle** | 3 au départ. Le serveur peut en mener moins à la fois |
| **Recettes refusées avant escalade** | 3 au départ |

**Créer le projet**. Si une App n'a pas accès au dépôt, le projet n'est pas créé et le message dit laquelle corriger.

Tout se modifie ensuite dans **Réglages**, sauf le dépôt. Avant de lancer, y vérifier surtout :

- une **limite sur chaque accès** ([partie 13](#13-budgets-limites-et-coûts)) ;
- **Bibliothèques externes** : cocher **npm** si le projet a une interface web en JavaScript, en laissant **PyPI** s'il utilise Python ;
- **Notifications** : par où Cadence vous prévient ([partie 15](#15-notifications)).

## 6. Lancer la planification

Écran **Plan → Critique et approbation du plan**.

![Les trois étapes pour démarrer un projet : accès aux modèles, spécification, planification](captures/demarrage.webp)

1. **Accès aux modèles** : vérifier la liste. S'il n'y en a pas, en ajouter un.
2. **Déclarer la spécification** : cliquer sur **Utiliser la dernière version de main**. Cadence montre la version trouvée, avec son message et sa date. Si c'est la bonne, **Déclarer cette version**. Vous venez de pousser une correction ? **Chercher de nouveau**.
3. **Lancer la planification**. Un avertissement sur la CI n'empêche pas de lancer, mais mieux vaut la corriger d'abord.

Ensuite, sans vous :

- Cadence protège `main` ;
- un agent planificateur **critique** la spécification : manques, contradictions, hypothèses, questions ;
- les questions **bloquantes** deviennent des escalades : y répondre ;
- pour les autres, l'agent retient une hypothèse, et vous la montre ;
- il propose ensuite le plan, dans une PR nommée `[PLAN]`.

## 7. Relire et approuver le plan

**Aucune session ne démarre avant votre accord.** C'est le moment où corriger coûte le moins cher.

![Relecture d'un plan : critique de la spécification, réponses, contrôle et sessions](captures/approbation.webp)

L'écran montre la critique, les réponses retenues, le contrôle automatique du plan, les sessions proposées et « Ce qui avancera ensemble ». Vérifier :

- [ ] Toutes les fonctions attendues y sont, et rien de trop.
- [ ] Les **hypothèses** retenues vous conviennent.
- [ ] Les **critères** de chaque session décrivent bien ce que vous voulez constater.
- [ ] Les **jalons humains** sont réalistes : ce sont vos tâches.
- [ ] Plusieurs sessions peuvent avancer en même temps, si vous êtes pressé.

Puis :

| Décision | Comment |
| --- | --- |
| Accepter | **Approuver le plan**, puis **Approuver et lancer** |
| Faire revoir | **Demander une révision**, avec votre motif. L'agent le reçoit mot pour mot. Cinq renvois au plus |
| Retoucher vous-même | Modifier les fichiers dans la PR `[PLAN]` sur GitHub ([format](FORMAT-PLAN.md)), puis approuver |

Une question bloquante sans réponse empêche d'approuver. Si « Démarrer le projet » s'affiche après l'accord, c'est que Cadence redémarrait à cet instant : cliquer dessus, rien ne sera lancé deux fois.

## 8. Suivre le travail

![Vue d'ensemble : ce qui vous attend, avancement et budget](captures/vue-ensemble.webp)

**Vue d'ensemble** suffit au quotidien. En tête, « Ce qui vous attend » : s'il n'y a rien, vous n'avez rien à faire. Dessous : l'avancement, les passes en cours avec leur modèle et leur coût, l'activité récente, le budget.

**Plan** montre le graphe des sessions, ou une liste. Le **chemin critique** est surligné : un retard sur lui retarde tout le projet. Un clic ouvre la fiche de la session.

![Graphe des sessions colorées par état, avec un jalon en losange](captures/plan.webp)

| État | Ce qui se passe |
| --- | --- |
| **Planifiée** | Attend d'autres sessions ou un jalon |
| **Prête** | Partira dès qu'une place est libre |
| **En développement** | Un agent développe ou corrige |
| **En recette** | Un autre agent vérifie |
| **À corriger** | La recette l'a refusée |
| **À fusionner** | Validée, dernières vérifications |
| **Bloquée** | **Vous êtes attendu** |
| **Fusionnée** | Terminée |
| **Abandonnée** | Retirée par vous |

**La fiche d'une session** donne sa PR, sa complexité, son coût, le modèle choisi **et pourquoi**, chaque passe avec son verdict et ses défauts, et les liens vers les fichiers. Ses actions :

| Action | Effet |
| --- | --- |
| **Répondre à l'escalade** | Mène à la question qui la bloque |
| **Reprendre la session** | Relance une session que vous aviez laissée bloquée |
| **Abandonner la session** | La retire définitivement du plan. Confirmation demandée |

### Lever un jalon

Quand un jalon retient une session, il apparaît dans « Ce qui vous attend » et dans **Plan → Jalons à lever**. Faire l'action demandée, puis **Lever le jalon** et confirmer. Cadence ne vérifie pas, et un jalon levé ne se remet pas en attente.

### Mettre en pause

| Geste | Effet |
| --- | --- |
| Interrupteur **Lancements actifs**, en haut | Plus aucune nouvelle passe ni fusion. Les passes en cours se terminent. Un clic pour repartir. Une planification déjà lancée continue |
| **Réglages → Arrêt d'urgence → Tout arrêter** | Même effet, affiché « Arrêté » : à utiliser en cas de doute sur un agent ou d'emballement. Ne se lève jamais seul |

## 9. Répondre aux escalades

Une escalade est une question qu'aucun agent ne doit trancher. Elle donne le contexte, ce qui attend votre réponse, de 2 à 4 options avec leurs conséquences, et souvent une recommandation.

![Une escalade : contexte, options et option recommandée](captures/escalade.webp)

**Répondre** : choisir une option, ajouter une précision si besoin, puis **Envoyer la réponse**. Ou **Ne retenir aucune option** et écrire la vôtre. Votre réponse est enregistrée dans le dossier `decisions/` du dépôt, puis transmise aux agents concernés.

Cadence vous relance à 24 h et à 72 h. **Il ne décide jamais à votre place**, même sans réponse. Les autres sessions continuent quand elles le peuvent.

| Catégorie | Exemple | Quoi faire |
| --- | --- | --- |
| **Décision produit** | « Une séquence par année ou continue ? » | Choisir |
| **Secret ou accès** | « Il manque une clé », « la CI est à modifier » | Faire ce qui est demandé, puis répondre |
| **Jalon humain** | « Créer le compte de test » | Le faire, puis lever le jalon |
| **Validation du plan** | Plan à relire | Partie 7 |
| **Plafond de passes** | Trop de recettes refusées | Donner une consigne, ou abandonner la session |
| **Budget** | Seuil atteint | Attendre la reprise, ou **Relever la limite** : l'écran montre l'avant et l'après |
| **Sécurité** | Un secret a été poussé | Voir ci-dessous |
| **Choix technique structurant** | « PostgreSQL ou SQLite ? » | Choisir, ou suivre la recommandation |
| **Incident technique** | Une passe échoue plusieurs fois | Lire la raison, puis relancer |
| **Livraison** | Version à nommer, produit à valider | Partie 10 |

Cas particuliers :

- **Secret détecté.** « Secret réel » : révoquer d'abord la clé chez son fournisseur, car elle a été publiée. « Faux positif vérifié » : seulement si vous avez regardé la ligne.
- **« Autoriser ces fichiers pour cette session ».** Un agent doit toucher un fichier que le plan ne lui avait pas confié. L'accord ne vaut que pour cette session. La CI, le plan et la spécification ne sont jamais proposés.
- **Aucun modèle ne convient.** Ajouter un accès, relever un budget, réintégrer un modèle exclu, accepter un niveau inférieur (pour la session ou pour tout le projet), ou **Laisser la session bloquée** et la reprendre plus tard depuis sa fiche.

**Répondre depuis GitHub.** Si le canal « issue GitHub » est activé et les webhooks réglés sur le serveur, commenter l'issue avec une ligne comme :

```text
/choix B On garde le format le plus simple.
```

Seuls les comptes autorisés sur le serveur sont écoutés. Relever une limite ne se fait que dans Cadence.

L'onglet **Historique** garde toutes vos décisions.

## 10. Livrer

Quand toutes les sessions sont terminées, la livraison commence seule. Écran **Livraison**, quatre étapes.

![Livraison : étapes, version à récupérer et guide de test](captures/livraison.webp)

1. **Vérification finale.** Un agent essaie le produit complet et écrit votre guide de test. S'il trouve des défauts, vous choisissez : **Poser le tag et essayer**, ou **Corriger d'abord**.
2. **Nom de version.** Cadence en propose un, par exemple `v1.0.0`. Le garder ou en saisir un autre, puis confirmer. Cadence pose le *tag*, une étiquette définitive sur le code livré. La CI de ce code doit être verte.
3. **Vos essais.** Récupérer la version avec la commande affichée, suivre le **Guide de test** et noter chaque point : **Conforme**, **Défaut** ou **Non testé**. **Ajouter un retour** pour toute idée d'amélioration. Prenez votre temps, rien n'est limité.
4. **Validation.**
   - Tout va bien : **Valider la livraison**, puis **Valider et clôturer**. Cadence ne lance plus rien.
   - Sinon : **Envoyer mes retours**. Cadence prépare un plan avec les seules sessions nécessaires, vous l'approuvez, puis une nouvelle version vous est proposée (`v1.0.1`, `v1.1.0`…).

L'onglet **Rapport** résume ce qui est livré, les réserves, les points non vérifiés et la dépense.

- **Repartir du code actuel** : recommence la livraison si `main` a changé depuis.
- **La vérification finale n'a pas abouti** : la relancer, la confier à un modèle à l'essai, ou continuer sans elle. Le rapport le dira.

> Cadence s'arrête au code livré. **Mettre l'application en ligne reste à votre charge.** Vous pouvez en revanche demander dans la spécification les scripts et le guide d'installation.

## 11. Faire évoluer le projet

**Changer la spécification**, pendant ou après le développement : la modifier sur GitHub par une PR, puis fusionner cette PR. Cadence détecte le changement et relance la planification.

> **Il faut les webhooks GitHub** ([réglage, « Se connecter »](EXPLOITATION.md#4-se-connecter)) : c'est par eux que Cadence apprend le changement. Sans eux, il ne le voit pas, et l'interface ne permet pas encore de le déclarer une fois le premier plan proposé. Passer alors par un retour, à la livraison.

Cadence propose alors un plan qui montre seulement les **changements** : sessions ajoutées, modifiées, abandonnées. Les sessions fusionnées ne sont jamais réécrites. Les sessions en cours touchées attendent votre décision. Vous approuvez, ou rejetez et tout reprend comme avant.

**Petit défaut ou idée, pendant les essais** : un retour suffit ([partie 10](#10-livrer)).

**Modifier le code vous-même** : travailler sur votre propre branche, ouvrir une PR, la fusionner. `main` n'accepte plus les envois directs, même de vous.

**Ranger un projet** : **Réglages → Archivage → Archiver le projet**. Il quitte la liste, son travail s'arrête, rien n'est supprimé. Il se retrouve sous « Projets archivés » et se restaure à tout moment.

## 12. Accès aux modèles

Un **accès** est ce qui permet à Cadence d'utiliser une IA. Il y en a deux sortes :

| | Clé d'API | Abonnement |
| --- | --- | --- |
| Paiement | À l'usage, en euros | Forfait du fournisseur, limité en quotas |
| Fournisseurs | Mistral, OpenRouter, OpenAI, DeepSeek, Kimi, ou tout service compatible OpenAI par son adresse | Claude Code (Anthropic), Vibe (Mistral) |
| Outil | Moteur ouvert OpenHands, piloté par Cadence | L'outil officiel de l'éditeur, non modifié |
| Sert à l'assistant | Oui | Non |

> **Abonnements : lire les conditions de votre fournisseur.** Un abonnement est personnel, et son usage par un outil automatique peut être limité ou interprété différemment selon l'éditeur. Cadence passe toujours par l'outil officiel, mais la décision et le risque vous reviennent. La clé d'API est la voie prévue pour l'automatisation.

![Accès du projet, bibliothèques externes et assistant, dans Réglages](captures/acces.webp)

### Ajouter un accès

**Réglages → Accès → Ajouter un accès**.

- **Déjà enregistrés** : reprendre en un clic une clé ou un abonnement d'un autre projet.
- **Clé d'API** : choisir le fournisseur, lire où vont vos données, coller la clé, la tester (gratuit), choisir les modèles, confirmer les **prix** et une **limite mensuelle**.
- **Abonnement** : choisir l'outil officiel, coller son jeton, indiquer les modèles, **Enregistrer et tester**. Ce test consomme un peu de votre forfait. L'outil doit être configuré sur le serveur.

Une clé est chiffrée puis **jamais réaffichée**. Ne la collez nulle part ailleurs : ni dans le dépôt, ni dans une réponse, ni dans l'assistant.

Un modèle sans prix confirmé n'est pas utilisé, car sa dépense ne serait pas comptée.

### Gérer un accès

| Action, dans **Gérer** | Effet |
| --- | --- |
| **Tester la clé**, **Tester l'abonnement** | Dit s'il fonctionne |
| **Modifier les modèles** | En ajoute ou en retire, sans ressaisir la clé |
| **Voir et confirmer les tarifs** | Prix utilisés pour compter vos dépenses |
| **Remplacer la clé** | La nouvelle est testée avant que l'ancienne soit effacée. Vaut pour tous les projets |
| **Revenir au jeton du serveur** | Pour un abonnement, reprend le jeton installé sur le serveur |
| **Retirer de ce projet** | Ce projet ne s'en sert plus ; les autres continuent |
| **Révoquer la clé** | L'efface pour **tous** les projets. La révoquer aussi chez le fournisseur si elle a fuité |

### Comment Cadence choisit un modèle

Chaque session a une **complexité** de 1 à 3, estimée dans le plan. Chaque modèle a un **niveau** de 1 à 3, établi par ses résultats. Cadence prend, parmi les modèles assez forts et disponibles, celui dont le coût attendu par session validée est le plus bas. C'est un calcul, pas l'avis d'une IA, et la fiche de session l'explique.

Un modèle nouveau commence au niveau 1, **à l'essai** : il ne reçoit que des sessions simples.

Vous gardez la main dans **Réglages → Modèles** :

- **Autorisé** : décocher pour exclure un modèle ;
- **Modèle imposé par session** : pour les prochaines passes d'une session donnée ;
- **Niveau des modèles** : voir ou **Révoquer l'accord** donné à un niveau inférieur.

L'écran **Agents et modèles** montre le niveau de chaque modèle, son taux de validation et son coût moyen. En tête, **Nouveautés des fournisseurs** : modèles apparus, bientôt retirés ou dont le prix change, vérifiés chaque jour sans frais.

## 13. Budgets, limites et coûts

Deux protections se complètent :

| | Porte sur | Où |
| --- | --- | --- |
| **Budgets du projet** | Les euros dépensés par ce projet : total, mois, par passe | Réglages → Budgets et seuils |
| **Limites d'un accès** | La consommation d'une clé ou d'un forfait, **tous projets réunis** | Réglages → Accès → Limites |

À 100 % d'un budget, plus aucune passe n'est lancée. Les **seuils d'alerte** (50, 80, 90 %) préviennent avant.

Une limite d'accès porte sur un mois, une semaine ou des heures glissantes, pour tout l'accès ou un seul modèle, avec un seuil **Arrêter à**. Un accès arrêté **repart seul** à l'heure affichée et n'arrête pas les autres.

**Réglages conseillés pour commencer**

- Une clé d'API : un plafond mensuel, même petit. « Sans plafond » veut dire sans filet.
- Un abonnement que vous utilisez aussi vous-même : arrêter vers 80 %, pour en garder.
- Un **plafond par passe** : il évite aussi qu'une passe réserve toute la marge d'une clé partagée et fasse attendre les autres projets.

L'écran **Coûts** montre la consommation de chaque accès, les dépenses par jour, à quoi elles servent et les sessions les plus coûteuses. Chaque chiffre dit d'où il vient : **Publié** par le fournisseur, **Mesuré**, **Estimé** ou **Non mesuré**. Ce que vous consommez hors de Cadence n'y figure que si le fournisseur le publie.

## 14. Demander à Cadence

La bulle **Demander à Cadence**, en bas à droite, répond à vos questions sur le projet.

![L'assistant ouvert à côté de la vue d'ensemble](captures/assistant.webp)

- **Questions fréquentes**, gratuites et sans IA : « Où en est le projet ? », « Pourquoi c'est arrêté ? », « Combien ai-je dépensé ? », « Que dois-je faire ? ». Sur une escalade : « Que dois-je répondre à cette question ? ».
- **Questions libres**, rédigées par une IA à partir des données du projet. Elles demandent une clé d'API et comptent dans un plafond mensuel à part : 2 € au départ, 0 pour les désactiver.
- **Réglages préparés** : relever une limite, mettre en pause, reprendre, exclure ou réintégrer un modèle, changer l'heure du récapitulatif. L'assistant montre avant, après et effet ; **rien ne change tant que vous n'avez pas cliqué sur Confirmer**.

Il ne peut ni approuver un plan, ni accepter une livraison, ni fusionner, ni lever un jalon, ni répondre à une escalade à votre place, ni voir une clé. Chaque réponse cite ses sources. Les échanges sont gardés 30 jours et s'effacent quand vous voulez.

Plafond et modèle se règlent dans **Réglages → Assistant**.

## 15. Notifications

**Réglages → Notifications** : pour chaque catégorie d'escalade, cocher les canaux.

| Canal | Préparation |
| --- | --- |
| Courriel | Relais d'envoi réglé sur le serveur ([Alertes](EXPLOITATION.md#alertes)) |
| Mobile | Adresse de type ntfy, `CADENCE_NOTIF_MOBILE_URL` sur le serveur |
| Slack ou Teams | Adresse de webhook, `CADENCE_NOTIF_WEBHOOK_URL` sur le serveur |
| Issue GitHub | Rien de plus pour recevoir. Pour répondre par `/choix` : webhooks GitHub |

- **Tout de suite** : ce qui arrête le travail, la sécurité, le budget.
- **Une fois par jour**, à l'heure choisie : le reste, dans un récapitulatif.

Un message contient un lien vers la question, jamais de secret. Chaque escalade dit si vous avez vraiment été prévenu, et par quel canal.

## 16. Retrouver et prouver

- **Journal** : tout ce que Cadence, les agents et vous avez fait, avec date, auteur et coût. Rien ne s'y efface. Filtrer par type, session ou période ; **Exporter en CSV**.
- **Dans le dépôt** : `ROADMAP.md` (avancement), `sessions/` (plan), `rapports/` (compte rendu de chaque passe), `decisions/` (vos réponses), `AGENTS.md` (règles données aux agents).
- **Recherche** : `Ctrl K` (`⌘ K` sur Mac) pour aller à un écran, une session, une escalade ou une action.

### Suivi technique

Sur un serveur, **Suivi technique** ouvre dans un nouvel onglet l'interface de Temporal, le moteur qui fait avancer les projets. Elle est en anglais, **en lecture seule**, et réservée aux **administrateurs**. Rien à installer : votre connexion à Cadence suffit.

| Depuis | Ce qui s'ouvre |
| --- | --- |
| Le bas de la barre latérale, ou `Ctrl K` puis « suivi » | La liste des workflows |
| **Vue d'ensemble**, bouton **Suivi technique** | Le workflow du projet |
| **Fiche de session**, bouton **Suivi technique** | Le workflow de la session ; celui du projet si elle n'a pas encore démarré |

- « Running » : en cours. « Completed » : terminé. « Continued as New » : l'historique devenait long, la suite est dans l'exécution la plus récente. C'est normal.
- Les boutons d'action sont inactifs. Pour agir, passer par Cadence : pause, abandon, arrêt d'urgence.
- « Internal Error » sur une page restée ouverte : votre session a expiré. Recharger la page, se reconnecter.
- Les onglets « Queries » et « Call Stack » restent vides.

**Raccourcis** : `?` affiche la liste. `g` puis une lettre change d'écran : `o` vue d'ensemble, `p` plan, `s` sessions, `l` livraison, `e` escalades, `a` agents et modèles, `c` coûts, `j` journal, `r` réglages.

Le menu du compte, en haut à droite, donne le thème clair ou sombre et la déconnexion. Cadence s'utilise aussi sur téléphone.

## 17. Entretenir le serveur

Le détail est dans [EXPLOITATION.md](EXPLOITATION.md). L'essentiel :

### Depuis Cadence

L'entrée **Serveur**, en bas du menu, est réservée aux administrateurs.

| Vous voulez | Où |
| --- | --- |
| Savoir si tout va bien | **État du serveur**, **Sauvegardes**, **Alertes et mesures** |
| Installer la dernière version | **Mettre à jour**, puis votre code à 6 chiffres |
| Remettre la version d'avant | **Revenir à la version d'avant**, puis votre code. La fenêtre dit ce que Cadence oubliera |
| Copier les données maintenant | **Sauvegarder maintenant** |
| Vérifier qu'une copie se restaure | **Essayer une restauration** |
| Vérifier que les alertes arrivent | **M'envoyer un courriel d'essai** |
| Lire ce qu'écrit un service | **Journaux d'un service**. Mots de passe et clés y sont masqués |
| Autoriser, promouvoir ou désactiver quelqu'un | **Comptes**. Le vôtre ne s'y change pas |
| Savoir qui a fait quoi | **Dernières actions** |

**Pendant une mise à jour**, Cadence s'arrête environ une minute. L'écran le dit, se rétablit seul et donne le résultat. Vous pouvez fermer la page : l'action continue sur le serveur. Une version qui ne démarre pas est remplacée par celle d'avant, sans rien perdre.

**Une action a été coupée** (serveur redémarré, par exemple) ? L'écran propose **La finir** ou **L'annuler**. Il n'accepte rien d'autre avant.

Sur un poste (`make poste`), l'écran dit qu'il n'y a pas de serveur à gérer.

### Depuis le serveur

Restent sur le serveur : l'installation, les réglages, la clé des sauvegardes, la remise d'une ancienne copie et la reprise d'un serveur perdu. Le reste marche aussi, même quand Cadence ne répond plus :

| Besoin | Commande |
| --- | --- |
| Tout va bien ? | `sudo cadence etat` |
| Mettre à jour | `sudo cadence mettre-a-jour` |
| Revenir à la version d'avant, juste après | `sudo cadence revenir` |
| Finir une action coupée, ou annuler la mise à jour | `sudo cadence reprendre` ou `sudo cadence annuler` |
| Redémarrer | `sudo cadence arreter` puis `sudo cadence demarrer` |
| Changer un réglage du serveur | `sudo cadence regler` |
| Sauvegarder maintenant | `sudo cadence sauvegarder` |
| Vérifier qu'une copie se restaure | `sudo cadence essayer-restauration` |
| Mesurer mémoire et processeur | `sudo cadence mesures` |
| Lire les journaux techniques | `sudo cadence journaux worker` |
| Gérer les comptes | `sudo cadence utilisateur lister`, `ajouter` ou `retirer` |

`sudo cadence` seul affiche toutes les commandes.

**Votre connexion tombe pendant une mise à jour ?** Elle continue seule. Se reconnecter, puis `sudo cadence suivre` pour la voir, ou `sudo cadence etat` pour son résultat.

Les sauvegardes se font seules chaque nuit, **une fois configurées**.

## 18. Rien n'avance ?

Commencer par la bulle : « **Pourquoi c'est arrêté ?** ». Sinon, regarder la Vue d'ensemble, qui nomme la raison.

| Ce que vous voyez | Raison | Quoi faire |
| --- | --- | --- |
| Une question dans « Ce qui vous attend » | Votre réponse est nécessaire | Y répondre |
| **En pause** ou **Arrêté** | Les lancements sont coupés | Rallumer **Lancements actifs**, ou lever l'arrêt d'urgence |
| **Limite atteinte**, avec une heure | Un accès est à son seuil | Attendre l'heure, ou relever la limite |
| Session **Bloquée** sans question | Vous l'aviez laissée bloquée | **Reprendre la session** |
| « Attend la fin de la session… » | Deux sessions touchent les mêmes fichiers | Rien, elle partira ensuite |
| Une passe attend la marge d'une clé partagée | Un autre projet l'a réservée | Rien, ou régler un plafond par passe |
| Plus aucune session ne démarre, CI de `main` rouge | Cadence répare `main` d'abord | Le laisser faire ; vérifier la CI sur GitHub |
| Toutes les passes sont refusées aux contrôles | La CI ne publie pas l'artefact `junit` | [Partie 4, étape 4](#étape-4--poser-la-ci) |
| « `main` n'est pas protégée comme prévu » | Droit ou offre GitHub | **Voir quoi faire**, puis **Vérifier de nouveau** |
| L'agent ne peut pas installer une bibliothèque | Le site est fermé | Réglages → Bibliothèques externes |
| « Exécuteur arrêté », « Connexion au serveur perdue », page en erreur | Le serveur | `sudo cadence etat`, puis [Rien ne démarre](EXPLOITATION.md#rien-ne-démarre) |
| « Données d'exemple » en haut de l'écran | L'interface n'est pas reliée à Cadence | Rien n'est réel sur cette page : ouvrir la bonne adresse |

Redémarrer Cadence ne perd rien : chaque projet reprend où il en était.

## 19. Sécurité et limites connues

**Ce qui vous protège**

- Les agents travaillent dans un conteneur jetable, sans accès au serveur, aux bases ni aux clés des fournisseurs.
- Ils n'atteignent Internet que vers les sites permis : le modèle, GitHub et les bibliothèques ouvertes pour le projet.
- Ils ne peuvent ni fusionner, ni écrire sur `main` quand sa protection est en place, ni modifier la CI.
- Chaque modification est passée au détecteur de secrets et au détecteur de dépendances vulnérables.
- Connexion par GitHub **et** second facteur. Tout est au journal.

**Ce que Cadence ne fait pas aujourd'hui**

| Limite | En attendant |
| --- | --- |
| Transmettre aux agents les clés de **votre** application (paiement, courriel…) | Faire simuler ces services dans les tests ; essayer les vrais vous-même |
| Ouvrir un autre site aux agents depuis l'interface (seuls PyPI et npm se cochent) | Réglage du serveur `CADENCE_PASSES_DOMAINES_PAQUETS` |
| **Relancer** une session ou **Changer de modèle** depuis sa fiche : boutons présents, pas encore actifs | Répondre à l'escalade ; imposer un modèle dans Réglages |
| Choisir depuis l'interface les catégories d'escalades confiées à un relecteur | Le relecteur consulte seulement |
| Déclarer une nouvelle spécification depuis l'interface, une fois un plan proposé | Régler les webhooks GitHub |
| Publier ou héberger l'application | À faire vous-même |
| Plusieurs dépôts dans un projet | Un projet par dépôt |

**Vos données.** La spécification et le code sont lus par les fournisseurs des modèles que vous avez choisis. L'écran d'ajout dit où ils les traitent, quand Cadence le sait. Ne mettez pas de données réelles de clients dans le dépôt.

## 20. Toutes les fonctions, par écran

| Écran | Ce qu'on y fait |
| --- | --- |
| **Sélecteur de projet** | Changer de projet, en créer un, retrouver les projets archivés |
| **Barre du haut** | État du projet, interrupteur **Lancements actifs**, recherche, activité récente, compte, thème |
| **Vue d'ensemble** | Décisions et jalons en attente, avancement, chemin critique, passes en cours, raison d'un arrêt, activité, budget, indicateurs |
| **Plan** | Graphe ou liste, filtres, jalons à lever, fiche en panneau |
| **Critique et approbation du plan** | Accès, déclaration de la spécification, planification, critique, questions, contrôle, changements, approbation, révision |
| **Sessions** | Toutes les sessions, avec état, modèle, PR et coût |
| **Fiche de session** | Passes, verdicts, défauts, modèle choisi et pourquoi, dépendances, liens, reprise, abandon |
| **Livraison** | Vérification finale, nom de version, guide de test, retours, rapport, validation, livraisons précédentes |
| **Escalades** | Questions en attente, réponse, relèvement d'une limite, historique |
| **Agents et modèles** | Modèles disponibles, niveaux, taux de validation, nouveautés des fournisseurs |
| **Coûts** | Consommation par accès, dépenses par jour et par usage, sessions les plus coûteuses |
| **Journal** | Historique complet, filtres, export CSV |
| **Réglages** | Budgets et seuils, parallélisme, accès et limites, bibliothèques externes, assistant, modèles, protection de `main`, notifications, arrêt d'urgence, archivage |
| **Suivi technique** | Workflows et historiques de Temporal, en lecture seule (serveur, administrateurs) |
| **Demander à Cadence** | Questions et réglages préparés, sur les écrans d'un projet |
| **GitHub** | PR du plan et des sessions, réponse aux escalades par `/choix` |
| **Serveur** | État, mise à jour, retour, sauvegarde, essai de restauration, journaux, mesures, alertes, comptes (administrateurs) |
| **Commande `sudo cadence`** | La même chose, plus l'installation, les réglages et la remise d'une ancienne copie |

## Mémo : un projet en dix gestes

1. Créer le dépôt GitHub.
2. L'ajouter aux deux Apps.
3. Écrire `spec/SPECIFICATION.md`.
4. Poser la CI et vérifier l'artefact `junit`.
5. Dans Cadence, **Nouveau projet**, cocher les accès.
6. Régler une limite par accès, et npm si besoin.
7. Déclarer la spécification, puis **Lancer la planification**.
8. Répondre aux questions, relire, **Approuver le plan**.
9. Répondre aux escalades au fil de l'eau.
10. Essayer la version, envoyer des retours ou **Valider la livraison**.
