# GitHub Apps de Cadence : permissions et création (jalon H01)

Cadence agit sur le dépôt d'un projet avec **deux GitHub Apps séparées** (`spec/SPECIFICATION.md` § 3.6) :

| App | Rôle | Ce qu'elle peut faire |
| --- | --- | --- |
| **Orchestrateur** | Cadence lui-même | Lire le dépôt, fusionner les PR, écrire sur `main` (journal `ROADMAP.md`, `decisions/`, état du `README.md`), poser labels et commentaires, créer les rulesets. Seule App autorisée sur `main`. |
| **Agents** | Les agents de développement et de recette, dans leur conteneur de passe | Pousser sur les branches `session/*`, ouvrir les PR, commenter, lire les checks. **Ne peut ni fusionner ni écrire sur `main`** (rulesets ci-dessous). |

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
   | Administration | Read and write | Créer les rulesets à l'initialisation d'un projet |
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
  - **action du porteur** : poser ou modifier lui-même le fichier de CI (commit direct ou PR de son compte), puis répondre à l'escalade pour relancer la passe. La CI doit publier les rapports JUnit de tous les tests dans un artefact nommé `junit` (`CADENCE_CONTROLES_ARTEFACT_JUNIT`) : sans lui, les contrôles RG-08 refusent chaque passe (voir `docs/FORMAT-PLAN.md` et le modèle `prompts/modeles/AGENTS.md.j2`).

  Donner la permission Workflows à l'App Agents lèverait ce jalon, mais un agent pourrait alors modifier la CI qui le contrôle : ce n'est pas retenu.
- Variables : `CADENCE_TEST_GH_APP_ID`, `CADENCE_TEST_GH_APP_PRIVATE_KEY`, `CADENCE_TEST_GH_INSTALLATION_ID`. Compte bot → `CADENCE_GITHUB_AGENTS_LOGIN` en production.
- Installer, elle aussi, **uniquement** sur `cadence-bac-a-sable`.

## 4. Règles du dépôt (rulesets)

Vous n'avez **rien à créer à la main** : à l'initialisation d'un projet, Cadence crée trois rulesets avec l'App Orchestrateur (`DepotGitHub.creer_rulesets`), sans toucher à ceux qui existent déjà sous le même nom :

| Ruleset | Branches | Règles | Contournement |
| --- | --- | --- | --- |
| `cadence-main` | branche par défaut | pas de suppression, pas de poussée forcée, historique linéaire, mises à jour restreintes, checks obligatoires | App Orchestrateur seule |
| `cadence-sessions` | `session/**` | pas de suppression, pas de poussée forcée | App Orchestrateur |
| `cadence-autres-branches` | toutes sauf la branche par défaut et `session/**` | création, mise à jour et suppression restreintes | App Orchestrateur |

Conséquence : l'App Agents ne peut pousser que sur `session/*` et ne peut ni fusionner ni toucher à `main`. **Vous-même** n'êtes pas dans la liste de contournement : pour intervenir à la main sur `main`, ajoutez votre rôle (Repository admin) dans **Settings → Rules → Rulesets → cadence-main → Bypass list**.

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

Vérifié le 2026-12-08 dans la documentation REST de GitHub : paramètres et codes de la fusion (`sha`, 405, 409), champs des rulesets (`bypass_actors` de type `Integration`, `~DEFAULT_BRANCH`, `~ALL`, types de règles), en-têtes et signature des webhooks, durée d'une heure des jetons d'installation, absence de relivraison automatique. **Non vérifié** (les pages consultées ne le précisent pas, essai réel requis, H01) :

- la permission exacte exigée par chaque route (en particulier Administration pour créer un ruleset, Contents ou Pull requests pour fusionner) ;
- que la règle `update` de `cadence-main` bloque aussi la fusion d'une PR par un acteur hors contournement ;
- les libellés exacts des écrans de création d'App (ils changent souvent) ;
- la création d'un tag sur un dépôt réel, et le cas où GitHub exigerait la permission « Workflows » ;
- le texte exact du refus de GitHub lorsqu'une App sans permission Workflows pousse un fichier sous `.github/workflows/` (constaté au pilote réel, non relu dans la documentation).
