# Rapport de recette — [Correction transverse] Pilote réel, passe 4

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-pilote-passe-4.recette.md` |
| Type | Recette n° 1 |
| PR | #39 |
| Commit recetté | `625b80d` |
| Date | 2026-12-22 |
| Agent | Claude Code, session distincte de celle du développement |
| Environnement | `CLOUD` (Docker, Temporal et PostgreSQL réels) |
| Secrets utilisés | aucun |
| Branche | `session/correction-pilote-passe-4` |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la session

Validée avec réserves mineures. Aucun critère bloquant en échec. Le projet du porteur, reconstitué avec l'ancien code, reprend après la réponse B et ses cinq sessions sont fusionnées.

**La procédure de la passe 5 à suivre est celle qui termine ce rapport.** Elle remplace celle du rapport de développement, corrigée sur quatre points (section « Procédure : ce qui change »).

## Ce qui a été vérifié

### 1. Reprise du projet du porteur

Script de la recette, hors dépôt, sur le vrai Temporal et une base dédiée, avec les cinq modèles du pilote sous leurs vrais noms.

| Étape | Résultat |
| --- | --- |
| Code de `main` d'avant la PR (`6cda33f`) | État du rapport de S-26 obtenu : R1 abandonnée, 01 `BLOQUEE` après deux rejets RG-10, 02 à 05 `PLANIFIEE`, escalade « Aucun modèle disponible… » |
| Rejeu de 11 historiques de cette exécution avec le code de la PR | 11 sur 11 sans écart (projet, sessions 01 à 05, R1, trois passes, escalade) |
| Worker de `main` arrêté, worker de la PR démarré sur les mêmes workflows, réponse B | Session 01 développée, recettée et fusionnée ; puis 02 à 05 fusionnées, dont une recette refusée sur la 02. 15 passes, aucune erreur `TMPRL1100` |
| Prompt de la passe 3 de la 01 | Contient le motif RG-10 de la passe précédente et la décision du porteur |

Les agents et le dépôt GitHub sont simulés dans cet essai.

### 2. RG-10

- L'élément publié est relu sur GitHub et comparé à l'identique. Aucune comparaison approximative.
- Trois publications de suite d'éléments pénibles (retours à la ligne, commentaires HTML, doublons, séparateurs Unicode, 3 000 caractères) : un seul commentaire, contenu inchangé.
- Refus 403, 404, 410 ou 422 : liste vide, donc rejet avec son motif. Une puce effacée à la main et non republiable n'est pas comptée comme listée.
- Contre-épreuve : cinq cas de `test_agent_realiste.py` lancés sur l'ancien code échouent tous. Le cycle complet s'y arrête comme en passe 4. Les réglages de minuterie, inconnus de l'ancien code, ont été retirés de la copie d'essai.

### 3. Sorties réseau, par le vrai proxy de sortie

| Essai, depuis un conteneur de passe (runner, utilisateur et système de fichiers réels) | Résultat |
| --- | --- |
| Image Claude Code : `uv sync`, `uv run pytest`, `venv` puis `pip` | réussis, Python 3.12.16, uv 0.13.13 |
| Image Vibe : `venv` puis `pip` et pytest | réussis ; `uv` absent de l'image (R4) |
| `upload.pypi.org`, `test.pypi.org`, autre sous-domaine, `registry.npmjs.org`, site quelconque | refusés |
| En-tête `Host` falsifié vers l'hôte de publication | 403 du proxy |
| Écriture vers les deux hôtes ouverts | refusée par PyPI (404, 405, 410) |
| Secrets | posés seulement vers l'API du modèle et GitHub ; valeurs factices dans le conteneur |
| Planification | ne reçoit pas PyPI |

L'ouverture est limitée à deux noms exacts et justifiée dans l'ADR 0009 § 9. La recette lève donc le point « installation depuis PyPI à travers le proxy de Cadence », laissé non vérifié par le développement. Dans le cloud, le proxy a dû faire confiance à l'autorité de l'environnement.

### 4. Développement et recette par deux fournisseurs

**Le rapport de développement est inexact sur ce point.** Il annonce Vibe pour la recette. Ses essais nomment les modèles `abo-vibe` et `cle-studio`, et le départage à égalité est alphabétique. Avec les vrais noms :

| Catalogue | Développement | Recette |
| --- | --- | --- |
| Tel quel | Claude, par abonnement | `mistral-large-4` : clé **Studio**, facturée en euros |
| `mistral-large-4` exclu | Claude, par abonnement | `mistral-large-4-0` : **Vibe**, par abonnement |

Les deux lignes ont été jouées jusqu'à la fusion des cinq sessions. Le critère « deux fournisseurs » de S-26 est tenu dans les deux cas. L'exclusion ne sert qu'à choisir Vibe.

Une passe de recette par `AdaptateurVibe` a aussi été menée dans le bac à sable réel : vraie image et vrai proxy, CLI factice, vrai texte du prompt. Branche de la session récupérée, seul le rapport de recette poussé, verdict `VALIDÉE` lu, clé factice dans le conteneur.

### 5. Variation de l'essai réaliste

CI lente, « non vérifié » pénibles dans le développement comme dans la recette, et un agent de recette qui pousse aussi du code. La recette fautive est rejetée (« RG-03 : la recette a modifié un autre fichier que son rapport »), un autre modèle refait la recette, puis la session est fusionnée.

### 6. Gardes entre la fin d'une passe et la fusion

Relecture indépendante de `passe.py`, `session.py`, `regles.py`, `gardes.py`, `table.py`, `client.py` et des contrôles. La liste du rapport est exacte. Trois compléments, non bloquants pour la passe 5 :

- **PR en conflit avec `main`** : GitHub ne lance alors pas les workflows `pull_request`. La passe serait rejetée pour « aucun contrôle » et non pour un conflit. Peu probable ici, les sessions du porteur étant en série. `non vérifié` sur GitHub.
- **Code poussé par une recette rejetée** : il reste sur la branche. La recette suivante, par un autre modèle, le couvre. Comportement antérieur à la PR.
- **PR #3 du porteur** : elle contient deux rapports pour la session 01 (D-P4-5). Pas de blocage : un rapport conforme suffit, et les deux noms sont admis dans le périmètre.

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy`, `lint-imports` | sans erreur |
| `pytest tests/unitaires` | 1 430 réussis |
| `pytest tests/integration`, par lots | 315 réussis (141 pilotage, 76 API, 28 bac à sable et CLI, 9 moteur neutre et contrôles, 61 autres) |
| `pytest tests/bout_en_bout` | 8 réussis |
| `pnpm lint`, `typecheck`, `test` | sans erreur, 160 réussis |
| `pnpm test:e2e`, `test:e2e:bout-en-bout` | 67 et 2 réussis |
| `pnpm test:e2e:api` | passage complet interrompu par ma limite de temps au 74e essai sur 77, sans échec affiché ; le fichier concerné rejoué seul : 8 réussis. Passage complet vert en CI |
| `gitleaks` sur les commits de la PR | aucune fuite |
| CI de `625b80d` | 8 contrôles sur 8 verts |

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | #35, #37, #38 |
| Périmètre respecté | ✅ | ni `ROADMAP.md` ni `README.md` modifiés |
| CI verte, tests rejoués | ✅ | |
| Aucun test désactivé | ✅ | attentes changées : l'en-tête CSV, et l'état de la CI de `main`, devenu plus précis |
| Aucun secret | ✅ | |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal de `ROADMAP.md` complet | ✅ | |
| Rapport de développement fidèle | ⚠️ | inexact sur le choix de Vibe (point 4) |
| Aucun détail sensible d'infrastructure | ✅ | |
| Tables, écrans | ✅ | aucune table nouvelle ; écrans conformes, axe-core sans violation |
| « Ne pas réinventer » | ✅ | attentes par minuteries Temporal, versions par `workflow.patched`, GitHub par le client en place |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | D-P4-2 et contre-épreuve | oui | ✅ | point 2 |
| 2 | RG-10 non affaiblie | oui | ✅ | point 2 |
| 3 | Rejeu et reprise jusqu'à la fusion | oui | ✅ | point 1 |
| 4 | D-P4-4, ADR 0018 | oui | ✅ | réponse B appliquée ; cause exacte dans l'escalade ; ADR §§ 10 et 11, spécification inchangée |
| 5 | D-P4-3 | oui | ✅ | motif sur la fiche, au Journal et dans le prompt suivant |
| 6 | D-P4-1 | oui | ✅ | CI en cours : aucune réparation ; CI rouge : réparation créée (scénarios rejoués) |
| 7 | Essai réaliste et variation | oui | ✅ | points 1 et 5 |
| 8 | Liste des gardes | oui | ✅ | point 6 |
| 9 | Défauts confrontés à `rapports/26-pilote-reel.md` | oui | ✅ | D-P4-1 à D-P4-8, D-P3-2, I11, V3 à V6 corrigés ; D-P4-6 en partie, avec sa raison |
| 10 | Suites et CI | oui | ✅ | ci-dessus |
| 11 | Procédure de la passe 5 | oui | ✅ | complète ; corrigée et réécrite en fin de rapport |
| 12 | I11 et V4 | non | ✅ | captures relues, claires et sombres |

## Défauts

| # | Gravité | Description | Attendu | Obtenu |
| --- | --- | --- | --- | --- |
| R1 | mineur | Choix de Vibe annoncé à tort, essais faits avec des noms de modèles fictifs | essais avec les noms du pilote | Studio est retenu, à titre payant |
| R2 | mineur | Le prompt de **recette** contient aussi « Fichiers que cette session peut modifier, en plus de son rapport : `src/**`… » (`prompts/_session.md.j2`) | ligne absente en recette | contredit « le seul fichier que tu peux pousser est le rapport ». Trois autres phrases disent la bonne règle ; un agent trompé serait rejeté par RG-03, puis remplacé |
| R3 | mineur | Écran Sessions à 1 280 px : la colonne « Mise à jour » est coupée quand le coût est long ; « requete » sans accent | texte entier | texte coupé |

## Réserves et suites proposées

- R1 à R3 ci-dessus. R2 est à corriger en premier.
- R4 : ajouter `uv` à l'image Vibe, comme dans l'image Claude Code.
- PR en conflit : distinguer ce cas d'une CI absente.
- Suites du rapport de développement : niveau exigé pour les recettes avec un catalogue jamais évalué, erreur GitHub permanente en écriture.

## Écarts par rapport au prompt de session

Aucun.

## Non vérifié / hypothèses

- L'historique Temporal réel du porteur, et le comportement de vrais agents avec le nouveau prompt.
- La lecture de `check-runs` depuis un conteneur, avec le jeton de l'App « Agents ».
- PyPI à travers le proxy **sur le poste du porteur**, avec son fichier d'autorités.
- Les images de passe construites telles quelles : elles l'ont été ici depuis une copie adaptée au cloud (`docs/DEVELOPPEMENT.md`).
- Dans la procédure : `git merge`, OAuth réel, jetons des Apps et terminaison TLS réelle. Le reste a été essayé ici avec des valeurs fictives : contrôle des variables, reconnexion du réseau, passerelle (200), commandes Temporal, worker, API et interface (`/api/sante` 200).

## Problèmes rencontrés

Premier essai de reprise faussé par `gitleaks` absent du `PATH` de mon script ; refait entièrement.

## Prochaine étape

Fusion de #39 par la recette, puis passe 5 de S-26 par le porteur, sur son poste.

---

## Procédure : ce qui change

Par rapport à celle du rapport de développement :

1. étape 5 : un `RecapitulatifWorkflow` est aussi attendu ;
2. étape 8 : choix facultatif de Vibe pour les recettes ;
3. étape 9 : l'escalade « Aucun modèle disponible » survient aussi sur une **correction**, après une recette refusée ;
4. étape 9 : sans ce choix, les recettes passent par la clé Studio et coûtent des euros.

## Procédure de reprise de la passe 5 de S-26 (poste du porteur)

À suivre du début à la fin, une fois #39 fusionnée. Elle remplace toutes les précédentes, y compris celle de `rapports/correction-pilote-passe-4.md`. Les commandes sont en Bash.

**Ce que #39 change pour la reprise** :

- l'image de passe Claude Code est à **reconstruire** (étape 1) ;
- aucune migration, aucune variable obligatoire nouvelle ; `CADENCE_PASSES_DOMAINES_PAQUETS` est facultative et sa valeur par défaut convient ;
- les workflows en attente reprennent là où ils sont : ne rien terminer dans Temporal, ne recréer aucun projet.

Aucune commande n'affiche de secret. Ne pas ajouter `set -x`, ni afficher l'environnement (`env`, `printenv`).

### 1. Mettre le code et l'image à jour

Arrêter d'abord (Ctrl+C) tout worker, toute API et toute interface restés ouverts depuis la passe 4. Puis, à la racine du dépôt :

```bash
git fetch origin
git checkout session/26-pilote-reel && git pull
git merge origin/main
(cd backend && uv sync --frozen)
(cd web && pnpm install --frozen-lockfile)
```

L'image se reconstruit sous le nom que `CADENCE_CLAUDE_CODE_IMAGE` désigne, sans quoi l'ancienne reste utilisée :

```bash
(set -a; . ~/cadence-secrets/pilote.env; set +a
 docker build -t "$CADENCE_CLAUDE_CODE_IMAGE" -f infra/images/passe-claude-code/Dockerfile infra/images
 docker run --rm --entrypoint sh "$CADENCE_CLAUDE_CODE_IMAGE" -c "python --version; uv --version; claude --version")
```

Attendu : Python 3.12.16, uv 0.13.13, Claude Code 2.1.346.

### 2. Ouvrir la passe

Ajouter la ligne de la passe 5 de S-26 dans le journal de `ROADMAP.md`, sur `main`, résultat « en cours » (`docs/PROCESSUS.md` §5).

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
for v in CADENCE_GITHUB_OAUTH_CLIENT_ID CADENCE_GITHUB_OAUTH_CLIENT_SECRET CADENCE_API_CLE_SESSION \
         CADENCE_CLAUDE_CODE_IMAGE CADENCE_VIBE_IMAGE CADENCE_MOTEUR_NEUTRE_IMAGE \
         CADENCE_GRILLE_TARIFAIRE CADENCE_PASSERELLE_CONFIG CADENCE_BAC_A_SABLE_CA_AMONT; do
  [ -n "${!v}" ] && echo "$v : présente" || echo "$v : ABSENTE"
done
```

S'arrêter si l'une des deux premières lignes dit « À CORRIGER », si l'un des trois outils manque ou si une variable est absente. Les deux variables `CADENCE_GITHUB_OAUTH_…` viennent de l'application OAuth : sans elles, `cadence-api` ne démarre pas. À ajouter dans `pilote.env`, jamais dans le dépôt. `CADENCE_AGENT_SIMULE` doit rester absente : le worker refuse de démarrer si elle est active avec GitHub.

### 4. Démarrer l'infrastructure et la passerelle

Depuis `backend/`. Ne jamais lancer `docker compose down -v` : les volumes portent le projet en attente.

```bash
make infra-up
docker start cadence-pilote-tls
```

Si le démarrage échoue avec « network … not found », c'est que `make infra-down` a recréé le réseau `cadence_default`. Reconnecter le conteneur, sans le recréer :

```bash
docker network disconnect -f cadence_default cadence-pilote-tls
docker network connect cadence_default cadence-pilote-tls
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

- à l'état `Running` : un `ProjetWorkflow`, cinq `SessionWorkflow` (01 à 05), un `EscaladeWorkflow` et un `RecapitulatifWorkflow` ;
- rien sous « Pollers ». Une ligne dont le dernier accès est récent signale un ancien worker : l'arrêter, attendre cinq minutes, relancer la commande.

S'il en manque un, s'arrêter et le consigner : ne rien recréer.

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

Le worker doit afficher « Worker de pilotage démarré (file de tâches pilote-s26-p3). », sans erreur `TMPRL1100`.

### 7. Vérifier avant de répondre

| Vérification | Comment | Attendu |
| --- | --- | --- |
| API | `curl -s -o /dev/null -w '%{http_code}\n' http://localhost:5173/api/sante` | 200 |
| Jetons des deux Apps, dépôts accessibles | même contrôle qu'en passe 4 (codes HTTP seulement) | 201 pour chaque App ; dépôt bac à sable seulement |
| Passerelle en HTTPS | même contrôle qu'en passe 4, `https://passerelle.cadence.test/health/readiness` depuis le réseau de sortie | 200 |
| Connexion | <http://localhost:5173>, GitHub puis second facteur | projet « Carnet de notes » affiché |
| Catalogue | menu « Agents et modèles » | 5 modèles, aucun agent simulé, un accès Mistral actif |
| Escalade | menu « Escalades » | « Aucun modèle disponible pour la passe de développement de la session 01 » |

### 8. Débloquer la session 01

1. Dans GitHub, **fermer la PR #2 du bac à sable** (réparation R1, abandonnée) sans la fusionner. **Garder la PR #3** ouverte : c'est le travail de la session 01.
2. **Facultatif, à faire avant de répondre : choisir qui fait les recettes.** Sans rien changer, c'est `mistral-large-4` par la clé Studio, facturé en euros. Pour que ce soit Vibe, par abonnement : Réglages, bloc « Modèles », exclure **`mistral-large-4`** et lui seul. Les deux choix donnent deux fournisseurs différents. H04 (usage automatisé de Vibe) reste ouvert : ce choix revient au porteur.
3. Ouvrir l'escalade de la session 01 et choisir l'option **B, « Accepter un modèle de niveau inférieur pour cette session »**. Le texte affiché date de la passe 4 : il ne dit pas encore la vraie cause, c'est normal. Si la lettre diffère, se fier au texte de l'option.
4. Une nouvelle passe de développement s'ouvre sur la même branche, puis la recette, puis la fusion.

### 9. Suivre le parcours

- **Fin d'une passe** : elle attend la fin de la CI. Un commentaire « non vérifié » de l'Orchestrateur apparaît dans la PR. Une passe rejetée porte « Rejetée » et son motif sur la fiche.
- **Escalade « Aucun modèle disponible »** : attendue dans deux cas, après une recette refusée (pour la correction) et sur une recette, une fois une première session validée. Répondre « Accepter un modèle de niveau inférieur ». La réponse vaut pour cette session seulement.
- **Deux fournisseurs** : relever dans Sessions l'agent du développement et celui de la recette (critère de S-26).
- **Dépense** : arrêter au-delà de 15 €, avec l'arrêt d'urgence des Réglages. Les abonnements s'affichent en consommation indicative, pas en euros ; seules les passes par la clé Studio comptent dans les 15 €.

### Si quelque chose bloque

| Constat | Que faire |
| --- | --- |
| Erreur de non-déterminisme dans le journal du worker (`TMPRL1100`) | Arrêter le worker, ne rien terminer dans Temporal, consigner l'erreur complète et le workflow touché. |
| `cadence-api` refuse de démarrer | Lire le nom de la variable manquante dans le message et l'ajouter à `pilote.env`. |
| Passe rejetée | Lire le motif sur la fiche. La passe suivante le reçoit ; ne rien faire avant une escalade. |
| Escalade « La session … est validée mais sa PR ne peut pas être fusionnée » | Elle liste les conditions non réunies : les lever dans GitHub (CI, conflit, protection de branche). La fusion se fait ensuite seule. |
| Nouvelle escalade Technique sur l'accès au dépôt | Vérifier l'installation de l'App « Agents » sur le bac à sable, puis choisir « Relancer ». |
| L'agent dit ne pas joindre PyPI | Vérifier que `CADENCE_PASSES_DOMAINES_PAQUETS` n'est pas définie à vide, puis relancer le worker. |

En fin de passe : compléter `rapports/26-pilote-reel.md`, le pousser, puis fermer la ligne du journal sur `main`.
