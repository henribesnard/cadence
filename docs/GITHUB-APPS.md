# GitHub Apps de Cadence : permissions et création (jalon H01)

Cadence agit sur le dépôt d'un projet avec **deux GitHub Apps séparées** (`spec/SPECIFICATION.md` § 3.6) :

| App | Rôle | Ce qu'elle peut faire |
| --- | --- | --- |
| **Orchestrateur** | Cadence lui-même | Lire le dépôt, fusionner les PR, écrire sur `main` (journal `ROADMAP.md`, `decisions/`, état du `README.md`), poser labels et commentaires, créer les rulesets. Seule App autorisée sur `main`. |
| **Agents** | Les agents de développement et de recette, dans leur conteneur de passe | Pousser sur les branches `session/*` et `plan/*`, ouvrir les PR, commenter, lire les checks. **Ne peut ni fusionner ni écrire sur `main`** (rulesets ci-dessous). |

Ce document permet au porteur de projet de créer les deux Apps et le dépôt bac à sable **sans aide**. Durée estimée : 20 minutes.

> Rien de secret n'est écrit dans le dépôt : les clés privées et le secret des webhooks se saisissent uniquement dans les paramètres de l'environnement (variables listées à la fin).

## 1. Créer le dépôt bac à sable

1. Sur GitHub : **New repository**.
2. Nom : par exemple `cadence-bac-a-sable`. Visibilité : **Public** (gratuit pour les rulesets). Cocher **Add a README file** (le dépôt doit avoir une branche `main`).
3. Créer. Noter le nom complet `propriétaire/cadence-bac-a-sable` : c'est la variable `CADENCE_TEST_DEPOT`.

## 2. Créer l'App « Orchestrateur »

1. Ouvrir **Settings** (de votre compte) → **Developer settings** → **GitHub Apps** → **New GitHub App**.
2. Renseigner :
   - **GitHub App name** : `cadence-orchestrateur-<votre-pseudo>` (le nom doit être unique sur GitHub).
   - **Homepage URL** : l'adresse du dépôt `cadence` (n'importe quelle URL valide convient).
   - **Webhook** : cocher **Active** seulement si Cadence est déjà joignable depuis Internet (session 27). Pour l'essai de la session 14, **décocher Active** : la réconciliation toutes les 10 minutes suffit. Si vous l'activez : **Webhook URL** = l'adresse de réception des webhooks de Cadence (route exposée par l'API, session 09, qui appelle `recevoir_livraison`) et **Webhook secret** = une longue valeur aléatoire (à garder pour `CADENCE_GITHUB_WEBHOOK_SECRET`).
3. **Repository permissions** (laisser tout le reste à **No access**) :

   | Permission | Accès | Pourquoi |
   | --- | --- | --- |
   | Administration | Read and write | Créer et relire les rulesets du projet (§ 4) |
   | Checks | Read-only | Lire l'état de la CI (check runs) |
   | Commit statuses | Read-only | Lire les statuts de commit (CI externes) |
   | Contents | Read and write | Créer les branches et les tags de version (session 29), écrire sur `main`, fusionner |
   | Issues | Read and write | Labels, commentaires, issues d'escalade |
   | Metadata | Read-only | Obligatoire (imposé par GitHub) |
   | Pull requests | Read and write | Lire et fusionner les PR, les sortir du brouillon |
   | Actions | Read-only | Lire les exécutions de workflow (`workflow_run`) et télécharger l'artefact JUnit `junit` (contrôle RG-08, session 16) |

4. **Subscribe to events** (visible seulement si le webhook est actif) : `Check run`, `Check suite`, `Issue comment`, `Issues`, `Pull request`, `Pull request review`, `Push`, `Workflow run`.
5. **Where can this GitHub App be installed?** : **Only on this account**.
6. **Create GitHub App**. Sur la page de l'App :
   - noter l'**App ID** (nombre) → `CADENCE_TEST_GH_ORCH_APP_ID` ;
   - section **Private keys** → **Generate a private key** : un fichier `.pem` est téléchargé ; son contenu complet (lignes `-----BEGIN…` et `-----END…` comprises) → `CADENCE_TEST_GH_ORCH_APP_PRIVATE_KEY`. Supprimez ensuite le fichier de votre disque.
7. Menu **Install App** → **Install** sur votre compte → **Only select repositories** → choisir **uniquement** `cadence-bac-a-sable` → **Install**. L'adresse de la page affichée se termine par `/installations/<nombre>` : ce nombre → `CADENCE_TEST_GH_ORCH_INSTALLATION_ID`.
8. Le compte « bot » de l'App s'appelle `<nom-de-l-app>[bot]` (par exemple `cadence-orchestrateur-dupont[bot]`) → `CADENCE_GITHUB_ORCH_LOGIN` en production.

## 3. Créer l'App « Agents »

Même procédure, avec ces différences :

- **Nom** : `cadence-agents-<votre-pseudo>`.
- **Webhook** : **décocher Active** (Cadence ne reçoit les webhooks que par l'App Orchestrateur).
- **Repository permissions** (spécification § 3.6 ; tout le reste à **No access**) :

  | Permission | Accès |
  | --- | --- |
  | Contents | Read and write |
  | Pull requests | Read and write |
  | Issues | Read and write |
  | Checks | Read-only |
  | Actions | Read-only |
  | Metadata | Read-only (imposé) |

  Ne **pas** donner Administration ni Workflows : un agent ne doit pas modifier les règles du dépôt ni les fichiers `.github/workflows/`.

  **Conséquence : la CI du dépôt produit est posée par le porteur** (défaut P2-3 du pilote réel). GitHub refuse toute poussée d'un agent qui crée ou modifie un fichier sous `.github/workflows/`. Ce qui est prévu :

  - le plan du planificateur liste la CI comme un jalon du porteur, et le `AGENTS.md` qu'il écrit interdit aux agents d'écrire sous `.github/workflows/` ;
  - si une session exige quand même un changement de CI, l'agent ne contourne pas le refus : il déclare un besoin humain `SECRET_OU_ACCES` qui nomme le fichier à poser et la raison, et Cadence ouvre une escalade ;
  - **action du porteur** : poser ou modifier lui-même le fichier de CI (par une PR de son compte, qu'il fusionne : `main` est protégée, § 4), puis répondre à l'escalade pour relancer la passe. La CI doit publier les rapports JUnit de tous les tests dans un artefact nommé `junit` (`CADENCE_CONTROLES_ARTEFACT_JUNIT`) : sans lui, les contrôles RG-08 refusent chaque passe (voir `docs/FORMAT-PLAN.md` et le modèle `prompts/modeles/AGENTS.md.j2`).

  Donner la permission Workflows à l'App Agents lèverait ce jalon, mais un agent pourrait alors modifier la CI qui le contrôle : ce n'est pas retenu.
- Variables : `CADENCE_TEST_GH_APP_ID`, `CADENCE_TEST_GH_APP_PRIVATE_KEY`, `CADENCE_TEST_GH_INSTALLATION_ID`. Compte bot → `CADENCE_GITHUB_AGENTS_LOGIN` en production.
- Installer, elle aussi, **uniquement** sur `cadence-bac-a-sable`.

## 4. Règles du dépôt (rulesets)

Vous n'avez **rien à créer à la main**. Cadence pose les règles avec l'App Orchestrateur **au lancement de la planification**, avant le premier agent ; un projet déjà en cours est rattrapé au premier tour du pilotage après la mise à jour. Une règle qui existe déjà sous le même nom n'est jamais modifiée, et vos propres règles ne sont jamais touchées. Cadence relit ensuite ce que GitHub applique vraiment (ADR 0024).

| Ruleset | Branches | Règles | Contournement |
| --- | --- | --- | --- |
| `cadence-main` | branche par défaut | pas de suppression, pas de poussée forcée, historique linéaire, mises à jour restreintes | App Orchestrateur ; vous (rôle admin), **par pull request seulement** |
| `cadence-sessions` | `session/**` et `plan/**` | pas de suppression, pas de poussée forcée | App Orchestrateur ; vous |
| `cadence-autres-branches` | toutes les autres | création, mise à jour et suppression restreintes | App Orchestrateur ; vous |
| `cadence-checks` | branche par défaut | checks de la CI obligatoires, sous leurs noms réels ; créé quand une première CI les a fait connaître | App Orchestrateur ; vous, par pull request |

L'App Agents ne peut donc pousser que sur `session/*` et `plan/*` ; elle ne peut ni fusionner ni toucher à `main`.

### Ce qui change pour vous

**Vous ne pouvez plus pousser directement sur `main`.** Pour changer la CI ou la spécification, ouvrez une pull request depuis votre compte et fusionnez-la vous-même : votre rôle d'administrateur le permet. Vous pouvez toujours pousser dans la PR du plan (`plan/vN`) et sur vos propres branches. Pour garder la poussée directe, passez votre rôle à « Always » dans **Settings → Rules → Rulesets → cadence-main → Bypass list** : Cadence respecte ce réglage.

Les autres robots du dépôt (`GITHUB_TOKEN` d'un workflow, Dependabot…) ne peuvent plus créer de branche : ajoutez-les au contournement de `cadence-autres-branches` si vous vous en servez.

### Si la protection n'est pas en place

Le résultat est affiché dans **Réglages → Protection de main**, avec un rappel sur la vue d'ensemble. Une escalade dit quoi faire ; elle n'arrête aucune session.

| Constat | À faire |
| --- | --- |
| L'App Orchestrateur n'a pas le droit de poser des règles | Permission « Administration : Read and write », puis l'accepter dans l'installation de l'App |
| L'offre GitHub ne le permet pas | Les rulesets existent sur les dépôts publics avec GitHub Free, et sur les dépôts privés avec Pro, Team ou Enterprise Cloud : rendre le dépôt public ou changer d'offre |
| Une règle `cadence-…` est désactivée ou modifiée | La réactiver, ou la supprimer : Cadence la recrée |
| Une de vos règles gênerait Cadence ou les agents | Ajouter les deux Apps à sa liste de contournement |

Cliquez ensuite sur **Vérifier de nouveau**. Si une escalade est ouverte, répondez-y aussi : la vérification lancée depuis les réglages ne la ferme pas.

### Accès vérifié à la création du projet

La création d'un projet demande à GitHub, avec chacune des deux Apps, si elle est installée sur le dépôt. S'il en manque une, le projet n'est pas créé et le message nomme l'App et la marche à suivre. Si GitHub ne répond pas, Cadence le dit et demande de réessayer : ce n'est pas un accès manquant.

## 5. Transmettre les valeurs à Cadence

Dans les paramètres de l'environnement `CLOUD-SECRETS` (jamais dans le dépôt, jamais dans un message) :

| Variable | Valeur |
| --- | --- |
| `CADENCE_TEST_DEPOT` | `propriétaire/cadence-bac-a-sable` |
| `CADENCE_TEST_GH_ORCH_APP_ID`, `CADENCE_TEST_GH_ORCH_APP_PRIVATE_KEY`, `CADENCE_TEST_GH_ORCH_INSTALLATION_ID` | App Orchestrateur |
| `CADENCE_TEST_GH_APP_ID`, `CADENCE_TEST_GH_APP_PRIVATE_KEY`, `CADENCE_TEST_GH_INSTALLATION_ID` | App Agents |

En production (session 27), les mêmes valeurs vont dans `/opt/cadence/.env` sous les noms `CADENCE_GITHUB_ORCH_APP_ID`, `CADENCE_GITHUB_ORCH_PRIVATE_KEY`, `CADENCE_GITHUB_ORCH_INSTALLATION_ID`, `CADENCE_GITHUB_ORCH_LOGIN`, `CADENCE_GITHUB_AGENTS_LOGIN`, `CADENCE_GITHUB_WEBHOOK_SECRET` et `CADENCE_GITHUB_AUTEURS_AUTORISES` (vos comptes GitHub autorisés à répondre par `/choix X`, séparés par des virgules). Liste commentée : `.env.example`.

### Format des clés privées : PEM brut ou base64 sur une ligne

Le fichier `.pem` téléchargé à la création d'une App tient sur plusieurs lignes. L'interface des environnements cloud refuse les valeurs multilignes : saisissez alors la clé **encodée en base64 sur une seule ligne**. Cadence accepte les deux formes pour `CADENCE_GITHUB_ORCH_PRIVATE_KEY` et `CADENCE_GITHUB_AGENTS_PRIVATE_KEY` : une valeur qui contient `-----BEGIN` est lue telle quelle ; sinon elle est décodée depuis le base64 et doit alors donner une clé PEM. Une valeur qui n'est ni l'une ni l'autre arrête le démarrage avec un message qui nomme la variable, sans jamais afficher la valeur. Les variables `CADENCE_TEST_GH_ORCH_APP_PRIVATE_KEY` et `CADENCE_TEST_GH_APP_PRIVATE_KEY` de `CLOUD-SECRETS` sont saisies **en base64**.

Encodage, résultat copié dans le presse-papiers (Windows, PowerShell) :

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\chemin\vers\cle.pem")) | Set-Clipboard
```

Équivalent sous Linux (GNU coreutils ; `-w0` supprime les retours à la ligne) :

```sh
base64 -w0 chemin/vers/cle.pem
```

Collez le résultat directement dans le champ de la variable, sans le coller dans un message ni dans un fichier du dépôt. Dans `/opt/cadence/.env`, le PEM brut sur plusieurs lignes reste possible, mais la forme base64 évite les soucis de guillemets.

### Renouveler la clé de l'App « Orchestrateur »

Répondez d'abord à **toutes les alertes Sécurité ouvertes**, dans l'écran « Escalades ». Cadence reconnaît une alerte par une empreinte calculée avec cette clé (ADR 0013 § 8) : après un changement, les réponses déjà données ne s'appliquent plus. Un « Faux positif vérifié » est redemandé, et un « Secret réel » n'empêche plus d'écarter le même secret. Ensuite :

1. mettez le projet en pause et laissez finir la passe en cours ;
2. générez la nouvelle clé dans les paramètres de l'App, enregistrez-la dans l'environnement de l'API et du worker, puis redémarrez les deux ;
3. reprenez le projet, vérifiez qu'il lit le dépôt, puis supprimez l'ancienne clé sur GitHub.

Puis, dans `ROADMAP.md`, passez le jalon H01 à « ✅ Levé » (ou signalez-le à la prochaine session).

## 6. Fonctionnement, pour mémoire

- **Jetons** : Cadence signe un JWT avec la clé privée de l'App, obtient un jeton d'installation limité au dépôt du projet (une heure) et le renouvelle une minute avant son expiration (bibliothèque githubkit, ADR 0012).
- **Webhooks** : signature `X-Hub-Signature-256` vérifiée (HMAC-SHA256, comparaison à temps constant) ; une livraison (`X-GitHub-Delivery`) n'a qu'un effet, même relivrée ; elle devient un signal Temporal vers la session concernée.
- **Réconciliation** : toutes les 10 minutes, Cadence relit les PR ouvertes et leurs checks (GitHub ne relivre pas tout seul un webhook perdu).
- **Fusion** : par squash, en transmettant la tête vérifiée (`sha`) : si un commit arrive entre la vérification et la fusion, GitHub refuse (409) et rien n'est fusionné.
- **Escalades par issue** : Cadence ouvre une issue `orchestrateur:escalade` ; répondez par un commentaire `/choix B` (suivi, si vous voulez, d'une explication). Seuls les comptes de `CADENCE_GITHUB_AUTEURS_AUTORISES` sont écoutés ; les autres commandes sont ignorées et journalisées.

- **Tags** : créés par `POST /repos/{owner}/{repo}/git/refs`, après accord du porteur ; Cadence ne déplace ni ne supprime jamais un tag. Aucune permission à ajouter : « Contents » en écriture suffit selon la documentation (relue le 2026-12-22), qui cite aussi « Workflows » pour cette route sans dire quand.

## Non vérifié

Vérifié le 2026-12-24 dans la même documentation : créer ou modifier un ruleset exige « Administration » en écriture ; lire les règles actives d'une branche, « Metadata » ; les offres qui donnent accès aux rulesets (§ 4) ; au plus 75 rulesets par dépôt.

Vérifié le 2026-12-08 dans la documentation REST de GitHub : paramètres et codes de la fusion (`sha`, 405, 409), champs des rulesets (`bypass_actors` de type `Integration`, `~DEFAULT_BRANCH`, `~ALL`, types de règles), en-têtes et signature des webhooks, durée d'une heure des jetons d'installation, absence de relivraison automatique. **Non vérifié** (les pages consultées ne le précisent pas, essai réel requis, H01) :

- la permission exacte exigée pour fusionner (Contents ou Pull requests) ;
- que l'identifiant `5` désigne le rôle « admin » d'un dépôt pour un contournement `RepositoryRole` ;
- le code que rend GitHub pour deux rulesets du même nom, et le texte exact de son refus quand l'offre ne permet pas les rulesets ;
- que la règle `update` de `cadence-main` bloque aussi la fusion d'une PR par un acteur hors contournement ;
- les libellés exacts des écrans de création d'App (ils changent souvent) ;
- la création d'un tag sur un dépôt réel, et le cas où GitHub exigerait la permission « Workflows » ;
- le texte exact du refus de GitHub lorsqu'une App sans permission Workflows pousse un fichier sous `.github/workflows/` (constaté au pilote réel, non relu dans la documentation).
