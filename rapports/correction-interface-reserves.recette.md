# Rapport de recette — Correction transverse : réserves de l'interface du pilote réel (S-26)

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-interface-reserves.recette.md` |
| Type | Recette n° 1 (passes 1 et 2 de la correction) |
| PR | #38 |
| Branche | `session/correction-interface-reserves` |
| Commit recetté | `4ceea8c` |
| Date | 2026-12-22 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker : PostgreSQL, Temporal, Mailpit) |
| Secrets utilisés | aucun |
| Agent de recette | Session distincte de celle du développement : oui |
| Durée approximative | 45 min |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la session

Recette VALIDÉE AVEC RÉSERVES. Tous les critères bloquants passent. Les réserves d'origine sont corrigées, ou reportées avec une raison fondée. Les réserves restantes sont mineures et ne gênent pas la passe 4 de S-26.

**La procédure de reprise de la passe 4 est à la fin de ce rapport.** Elle remplace toutes les versions précédentes.

## Points demandés

| # | Point | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | L'écran du plan suit la planification sans rechargement | ✅ | Parcours indépendant ci-dessous, sur la pile réelle. Le même parcours échoue avec l'interface d'avant la PR. |
| 2 | Adaptateur, modèle, accès et consommation de chaque passe | ✅ | Même parcours : trois passes du planificateur, affichage comparé à la réponse de l'API. Voir V1 et V2 pour deux nuances. |
| 3 | Aucun changement des workflows ni de leurs données | ✅ | `git diff origin/main HEAD` vide sur `pilotage/`, `persistance/` et `adaptateurs/`. `domaine/selection.py` change seulement la liste des modèles écartés, pas le modèle retenu. |
| 4 | Tests de planification stables | ✅ | Scénario complet : **30/30**, un processus par lancement. Les quatre autres : 10/10 chacun. Aucune assertion retirée (le diff n'a que des ajouts). Contre-épreuve ci-dessous. |
| 5 | Tests remplacés plus stricts | ✅ | R8 : `toBeNull()` devient une égalité complète de l'objet rendu. R9 : tous les champs sont vérifiés, et l'absence de déduction aussi. |
| 6 | Reports fondés | ✅ | Section « Reports ». |
| 7 | Échec de `test_redemarrage_du_worker_pendant_une_passe` | ✅ | Mécanisme reproduit ; défaut de reprise exclu. Section dédiée. |
| 8 | Procédure de reprise de la passe 4 | ✅ | Réécrite en une seule procédure, en fin de rapport. |

### Parcours indépendant sur la pile réelle (points 1 et 2)

Script écrit par la recette, hors dépôt. Sont réels : la base neuve, l'API, Temporal, le worker composé comme en production et le build de production de l'interface. Sont simulés : l'identité GitHub, le dépôt et le travail de l'agent, présenté sous l'adaptateur `claude_code` avec un accès par abonnement. Le test de la PR, lui, appelle les activités une à une, sans Temporal.

Le scénario est celui du pilote : la première critique échoue, l'escalade Technique s'ouvre, le porteur répond « Relancer la passe du planificateur » dans un autre onglet. L'écran du plan reste ouvert et une marque posée dans la page prouve qu'elle n'est jamais rechargée.

| Étape, vue sur l'écran resté ouvert | Avec la PR | Interface de `main` |
| --- | --- | --- |
| « En préparation » | 0,3 s après le lancement | jamais (45 s d'attente) |
| Première passe, puis son échec et son motif | en direct | jamais |
| Plan proposé après la réponse à l'escalade | 9 s après la réponse | jamais |

- Les trois passes affichent « Claude Code · claude-opus-5-5 », « Accès « claude-abonnement » » et « 0,36 $ indicatifs », conformes à l'API (`claude_code`, `0.3551`, `usd_cli`).
- Le catalogue contenait une seconde ligne de même modèle, sous l'adaptateur `vibe` : elle n'est jamais affichée. L'agent n'est donc plus déduit du nom du modèle.
- Le plan est ensuite approuvé dans l'interface et la session 01 démarre. Aucun « Événement « … » » brut dans le Journal (32 lignes).
- R8 apparaît avec un vrai `SessionWorkflow` : un seul modèle au catalogue, donc aucun candidat pour la recette (RG-02). La fiche affiche « Aucun modèle disponible » et sa raison.

### Contre-épreuves

| Essai | Résultat |
| --- | --- |
| Tests e2e de la PR sur l'interface de `6daf167` | R1 et R8 échouent ; R2 échoue aussi (« lien dans son cadre ») |
| Une seconde de retard avant la phase `PROPOSEE` dans `PlanificationWorkflow` | nouveaux tests 20/20 ; les 5 anciens échouent tous |
| Ancien `selection.py`, ancien `Makefile`, ancienne route `POST /projets` | les tests de R3 et R5 (#35) et de R7 échouent, chacun pour la raison attendue |

### Reports

- **R4 de #35** (`passe.agent_id` vide sur un catalogue ambigu) : fondé. `OuverturePasse` ne porte que le modèle et l'adaptateur. Il faudrait transmettre le fournisseur et le type d'accès depuis les workflows, ce qu'il vaut mieux éviter tant qu'un projet réel attend. Sans effet sur le pilote : ses cinq modèles ont des noms distincts.
- **R6 de #37** (adresse de courriel) : fondé. L'adresse n'existe que comme cible d'un abonnement. La garder sans abonnement demande une colonne, donc une migration. L'interface refuse désormais la saisie et explique pourquoi. L'API seule la perd toujours.

### Échec de `test_redemarrage_du_worker_pendant_une_passe`

**Verdict : explication plausible, mécanisme reproduit, défaut de reprise exclu pour cet échec.** Le rapport de développement situe mal l'échec, et la cause est plus simple que celle qu'il propose.

- **Où.** Le journal de CI montre l'échec à `test_scenarios.py:382`. C'est la lecture du journal faite **après** l'arrêt du worker et les 3 secondes d'attente, donc avant son redémarrage. Ce n'est pas la première attente du test, comme l'écrit le rapport.
- **Pourquoi.** L'arrêt gracieux du worker a pris de 0 à 2,0 s dans trois mesures. Avec les 3 s d'attente, la connexion peut rester inactive 5,0 s. C'est exactement le délai de fermeture d'uvicorn (5 s) et celui de `httpx` (5 s). Il n'est pas nécessaire que la boucle soit bloquée.
- **Reproduction.** Une API minimale et un client `httpx`, avec les délais par défaut et 100 essais espacés d'environ 5 s : 6 erreurs de connexion (`ReadError` ou `RemoteProtocolError`), toutes entre 4,988 et 4,994 s. Autre essai, boucle bloquée autour du délai : 19 `ReadError` sur 24 avec un délai de 1 s, aucune avec 60 s.
- **Reprise après redémarrage.** L'échec survient avant le redémarrage, sur une requête à l'API et non au worker : il ne dit rien de la reprise. Celle-ci est vérifiée ailleurs : 13 lancements réussis sur 13 du même test, plus `test_reprise.py` et `test_reprise_worker.py`, qui couvre aussi l'arrêt brutal du processus.
- **Limite.** Le délai exact dans le passage de CI en échec n'est pas connu : le journal ne le donne pas.
- **Suite.** Donner à uvicorn un `timeout_keep_alive` plus long dans `tests/bout_en_bout/pile.py`. La correction est maintenant justifiée, sans attendre une nouvelle occurrence.

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| `uv sync --frozen` (uv 0.13.13), `make infra-up`, `make migrer` | sans erreur |
| `ruff check`, `ruff format --check`, `mypy`, `lint-imports` | sans erreur |
| `pytest tests/unitaires` | 1 356 réussis |
| `pytest tests/integration`, en trois lots sur trois bases | 299 réussis (127 + 140 + 32) |
| Couverture réunie | 98 % ; pilotage 96 % ; machine à états 99 % |
| `pytest tests/bout_en_bout` | 8 scénarios réussis, dont le redémarrage 10 fois sur 10 |
| `pnpm lint`, `typecheck`, `api:generer` | sans erreur, aucun écart sur `src/api` |
| `pnpm test` | 152 réussis |
| `pnpm test:e2e`, `test:e2e:api`, `test:e2e:bout-en-bout` | 67, 76 et 2 réussis |
| `gitleaks git --log-opts=HEAD` (8.30.1) | aucune fuite |

gitleaks 8.30.1, osv-scanner 2.7.1 et promtool 3.13.7 : binaires officiels, sommes SHA-256 de la CI vérifiées.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | #35 et #37 |
| Périmètre respecté | ✅ | Ni `ROADMAP.md` ni `README.md` modifiés |
| CI verte, tests rejoués | ✅ | 8/8 sur `4ceea8c` |
| Aucun test désactivé | ✅ | Deux tests remplacés, plus stricts |
| Aucun secret | ✅ | gitleaks et relecture |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal de `ROADMAP.md` complet | ✅ | Passes 1 et 2 |
| Rapport fidèle | ⚠️ | Un point inexact : la position de l'échec du redémarrage (ci-dessus) |
| Aucun détail sensible d'infrastructure | ✅ | |
| Tables, écrans | ✅ | Aucune table ; composants existants réutilisés |
| « Ne pas réinventer » | ✅ | Flux SSE, invalidations TanStack Query et `Intl.NumberFormat` déjà en place ; aucun mécanisme maison ajouté |

## Checklist spécifique

| # | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | oui | ✅ | Parcours indépendant |
| 2 | oui | ✅ | Contre-épreuve sur `6daf167` |
| 3 | oui | ✅ | Journal du parcours, sans ligne brute ; chaque type écouté a une phrase (Vitest) |
| 4 | oui | ✅ | R2, R4, R5, R8 couverts chacun par un test ; R8 vu avec un vrai workflow |
| 5 | oui | ✅ | R7 corrigée sans migration ; R6 reportée ; refus 409 signalé dans la PR |
| 6 | oui | ✅ | axe-core sans violation dans les suites Playwright ; captures dans la PR |
| 7 | oui | ✅ | CI 8/8, gitleaks |
| 8 | oui | ✅ | Parcours indépendant et test de la PR |
| 9 | oui | ✅ | 30/30, contre-épreuves, report de R4 fondé |
| 10 | oui | ✅ | `pilotage/` identique à `main` |
| 11 | non | ✅ | Écrans sobres, hiérarchie claire, cohérents en clair et sombre, lisibles à 390 px. Les cartes de passe se lisent d'un coup d'œil. |

## Réserves et suites proposées

Aucune n'est bloquante.

| # | Réserve | Effet |
| --- | --- | --- |
| V1 | Pendant une passe, l'accès n'est pas affiché et la rubrique est « Coût : À mesurer », même pour un abonnement. L'API ne publie l'accès qu'à la clôture. | Complet dès la fin de la passe. L'accès retenu se lit déjà dans le Journal. |
| V2 | La carte affiche la consommation à la place du coût dès que l'API en publie une. Si une passe a les deux, son coût en euros disparaît, avec une infobulle disant qu'elle ne coûte rien. | Visible seulement dans le jeu de démonstration (« 460 000 jetons », « 1 requete »). En production, seules les CLI d'abonnement publient une consommation. |
| V3 | `conversion.ts` garde au-dessus de `versPasse` l'ancien commentaire (« L'agent n'est pas publié par passe : il est retrouvé par son modèle »), contredit par le suivant. | Commentaire à supprimer. |
| V4 | Le Journal affiche « 0,00 € » pour une passe par abonnement, sans sa consommation. Comportement antérieur. | Confort. |
| V5 | Le `Makefile` encode le mot de passe PostgreSQL, mais `infra/docker-compose.dev.yml` l'insère toujours tel quel dans l'adresse de la base de la passerelle. | Développement local, mot de passe avec caractères spéciaux seulement. |
| V6 | `timeout_keep_alive` de la pile de test (section ci-dessus). | Échec intermittent de la CI. |

S'y ajoutent les suites du rapport de développement : colonne `utilisateur.courriel`, contrainte unique sur le dépôt, dépôt d'un projet terminé, R4 de #35.

## Écarts par rapport au prompt de session

Aucun.

## Non vérifié / hypothèses

- L'historique Temporal réel du pilote et tout ce qui est propre au poste : Apps, TLS, passerelle, OAuth réel, agents réels.
- Dans la procédure ci-dessous, les commandes sur les fichiers hors dépôt viennent du rapport de S-26 (#33). Celles de Temporal, de l'API avec `--racine /api` et de l'interface ont été essayées ici, avec des valeurs fictives : `/api/sante` répond 200 et l'adresse de rappel OAuth reste `http://localhost:5173/api/auth/rappel`.

## Problèmes rencontrés

- Images de l'infrastructure tirées de `mirror.gcr.io`, mêmes versions. Images de passe de test construites depuis une copie hors dépôt, selon `docs/DEVELOPPEMENT.md`.

---

## Procédure de reprise de la passe 4 de S-26 (poste du porteur)

À suivre du début à la fin. Elle remplace celles de `rapports/26-pilote-reel.md`, `rapports/correction-pilote-reel.md` et `rapports/correction-pilote-reel.recette.md`.

**Ce que #38 change** :

- l'écran du plan se met à jour seul : il n'est plus nécessaire de le recharger ;
- recréer un projet sur le même dépôt est désormais refusé (409) ;
- rien d'autre : ni migration, ni dépendance, ni image de passe, ni variable, ni workflow.

Aucune commande n'affiche de secret. Ne pas ajouter `set -x`, ni afficher l'environnement (`env`, `printenv`).

### 1. Mettre le code à jour

Arrêter d'abord (Ctrl+C) tout worker, toute API et toute interface restés ouverts depuis la passe 3. Puis, à la racine du dépôt :

```bash
git fetch origin
git checkout session/26-pilote-reel && git pull
git merge origin/main
(cd backend && uv sync --frozen)
(cd web && pnpm install --frozen-lockfile)
```

`pnpm install` est nécessaire : #37 a ajouté une dépendance.

### 2. Ouvrir la passe

Ajouter la ligne de la passe 4 de S-26 dans le journal de `ROADMAP.md`, sur `main`, résultat « en cours » (`docs/PROCESSUS.md` §5).

### 3. Charger et contrôler les variables

À faire **dans chaque terminal** utilisé ensuite, depuis `backend/` :

```bash
set -a; . ~/cadence-secrets/pilote.env; set +a
unset CADENCE_AGENT_SIMULE
```

Une seule fois, vérifier la base, la file et les outils :

```bash
case "$CADENCE_DATABASE_URL" in */cadence_pilote3) echo "base : ok";; *) echo "base : À CORRIGER";; esac
[ "$CADENCE_TEMPORAL_TASK_QUEUE" = pilote-s26-p3 ] && echo "file : ok" || echo "file : À CORRIGER"
command -v gitleaks osv-scanner docker
```

S'arrêter si l'une des deux premières lignes dit « À CORRIGER », ou si l'un des trois outils manque. `CADENCE_AGENT_SIMULE` doit rester absente : le worker refuse de démarrer si elle est active avec GitHub.

### 4. Démarrer l'infrastructure et la passerelle

Depuis `backend/`. Ne jamais lancer `docker compose down -v` : les volumes portent le projet en attente.

```bash
make infra-up
docker start cadence-pilote-tls
```

Si ce conteneur n'existe plus, le recréer avec le `docker run` de la passe 2. Son volume `cadence-pilote-tls-donnees` garde la même autorité.

Relire ensuite le [taux de la BCE](https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml). S'il a changé depuis la grille du pilote, mettre à jour le fichier désigné par `CADENCE_GRILLE_TARIFAIRE`, puis régénérer la configuration dans le fichier que `CADENCE_PASSERELLE_CONFIG` désigne :

```bash
uv run cadence-passerelle configurer --sortie <fichier désigné par CADENCE_PASSERELLE_CONFIG>
```

Dans tous les cas :

```bash
make passerelle-up
```

### 5. Vérifier que le projet attend toujours, sans ancien worker

```bash
T="docker compose -f ../infra/docker-compose.dev.yml exec -T temporal temporal"
$T workflow list --query 'TaskQueue="pilote-s26-p3" AND ExecutionStatus="Running"'
$T task-queue describe --task-queue pilote-s26-p3
```

Attendu :

- un `PlanificationWorkflow` et un `EscaladeWorkflow` à l'état `Running` ;
- rien sous « Pollers ». Une ligne dont le dernier accès est récent signale un ancien worker : l'arrêter, attendre cinq minutes, relancer la commande.

Si `PlanificationWorkflow` n'apparaît pas, s'arrêter et le consigner : ne rien recréer.

### 6. Démarrer Cadence

Trois terminaux, variables chargées (étape 3) dans chacun :

```bash
# Terminal 1, depuis backend/
uv run python -m cadence.pilotage.worker
```

```bash
# Terminal 2, depuis backend/
uv run cadence-api --racine /api
```

```bash
# Terminal 3, depuis web/
VITE_API_URL=/api pnpm dev
```

Le worker doit afficher « Worker de pilotage démarré (file de tâches pilote-s26-p3). ». Les scripts d'appoint `api_interface.py` et `api_service_8001.py` ne servent plus : tout se fait dans l'interface.

### 7. Vérifier avant de relancer

| Vérification | Comment | Attendu |
| --- | --- | --- |
| API | `curl -s -o /dev/null -w '%{http_code}\n' http://localhost:5173/api/sante` | 200 |
| Jetons des deux Apps, dépôts accessibles | même contrôle qu'en passe 2 (codes HTTP seulement) | 201 pour chaque App ; dépôt bac à sable seulement |
| Passerelle en HTTPS | même contrôle qu'en passe 2, `https://passerelle.cadence.test/health/readiness` depuis le réseau de sortie | 200 |
| Connexion | <http://localhost:5173>, GitHub puis second facteur | projet « Carnet de notes » affiché |
| Catalogue | menu « Agents et modèles » | 5 modèles, aucun agent simulé |
| Escalade | menu « Escalades » | « La passe critique du planificateur a échoué » |

### 8. Relancer la planification

1. **Ne pas recréer de projet et ne pas cliquer sur « Lancer la planification ».** Le projet existe et sa planification est en attente.
2. Garder un onglet ouvert sur l'écran « Plan ».
3. Dans un second onglet, ouvrir l'escalade et choisir l'option A, **« Relancer la passe du planificateur »**.
4. Suivre l'onglet « Plan » sans le recharger. Une nouvelle passe s'ouvre sous « Passes du planificateur », puis viennent la critique et le plan. La passe 1 reste affichée en échec : c'est normal.

L'accès et la consommation d'une passe s'affichent à sa fin, pas pendant.

`sessions/critique.yaml` peut rester sur `plan/v1` : la nouvelle passe le réécrit.

### 9. Continuer le parcours

- Répondre aux questions du planificateur, dans « Escalades ».
- Relire le plan, puis l'approuver dans l'interface une fois l'état « Proposé, à approuver » affiché et l'escalade « Validation du plan » ouverte.
- Suivre les sessions, les recettes et les fusions.
- Arrêter si la dépense totale dépasse 15 €, avec l'arrêt d'urgence des Réglages.

### Si quelque chose bloque

| Constat | Que faire |
| --- | --- |
| Nouvelle escalade Technique sur l'accès au dépôt | Vérifier l'installation de l'App « Agents » sur le dépôt bac à sable, puis choisir « Relancer ». |
| Erreur de non-déterminisme dans le journal du worker (`TMPRL1100`) | Arrêter le worker, ne rien terminer dans Temporal, consigner l'erreur. Elle n'est pas attendue : les workflows n'ont pas changé depuis le rejeu fait par la recette de #35. |
| « Aucun modèle disponible » sur une session | Répondre à l'escalade : ajouter un accès, réintégrer un modèle, relever le budget ou accepter un niveau inférieur. |

En fin de passe : compléter `rapports/26-pilote-reel.md`, le pousser, puis fermer la ligne du journal sur `main`.

## Prochaine étape

Fusion de #38 par l'agent de recette, puis passe 4 de S-26 par le porteur, avec la procédure ci-dessus.
