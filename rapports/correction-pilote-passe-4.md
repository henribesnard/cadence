# Rapport de fin de session — [Correction transverse] Pilote réel, passe 4

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-pilote-passe-4.md` |
| Type | Développement (correction transverse) |
| Date | 2026-12-22 |
| Agent | Claude Code |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/correction-pilote-passe-4` |
| Commit de départ | `fb81142` (`main`) |
| Dernier commit | dernier commit de #39 |
| PR | #39 |
| Durée approximative | plusieurs heures |

## État à la fin de la session

Terminé et prêt pour la recette. Les huit défauts D-P4-1 à D-P4-8, I11, D-P3-2 et V3 à V6 sont corrigés. Aucun n'est reporté en entier ; une partie de D-P4-6 (journaux et artefacts de CI) reste volontairement fermée.

**La procédure de reprise de la passe 5 est à la fin de ce rapport.** Elle remplace toutes les précédentes.

## Ce qui a été fait

| Réf. | Correction | Test principal |
| --- | --- | --- |
| D-P4-2 (bloquant) | L'Orchestrateur publie lui-même dans la PR la liste des « non vérifié » du compte rendu, dans un seul commentaire mis à jour. RG-10 vérifie ensuite que chaque élément y figure, à l'identique : aucune comparaison approximative. Si la publication est refusée, la passe est rejetée avec son motif. | `test_agent_realiste.py` : `test_cycle_complet_avec_un_agent_reel`, `test_non_verifie_impossible_a_publier_rejete_avec_son_motif` |
| D-P4-4 | L'option « Accepter un modèle de niveau inférieur » est appliquée, pour toute la session. L'escalade dit la vraie cause : complexité relevée et pourquoi, modèles jamais évalués, modèle écarté par RG-06, dernier rejet. ADR 0018 § 10. | `test_catalogue_jamais_evalue_ne_verrouille_pas_le_projet`, tests unitaires de sélection |
| D-P4-3 | `passe.terminee` porte `motifs_rejet`. La fiche (« Rejetée ») et le Journal les affichent, et la passe suivante les reçoit dans son prompt. | `test_motifs_de_rejet_d_une_passe_terminee`, essai Playwright « Passe 4 » |
| D-P4-1 | La CI de `main` a un état « en cours », distinct de « rouge ». Seule une CI rouge crée une réparation (RG-12). | `test_ci_de_main_en_cours_ne_cree_pas_de_reparation`, scénarios `test_ci_rouge_sur_main…` |
| D-P4-5 | L'ordre de passe cite le fichier de session réellement présent sur `main`. | `test_cycle_complet_avec_un_agent_reel` |
| I11, V4 | Consommation d'abonnement affichée par session, sur la fiche, dans Coûts et au Journal, au lieu de « 0,00 € » seul. L'export CSV gagne une colonne « Consommation (abonnement) ». | Vitest, essai Playwright « Passe 4 » |
| D-P3-2 | Une passe d'abonnement à 0 € n'est plus prise pour un coût mesuré. Les abonnements à égalité ne sont plus dits « plus chers ». ADR 0018 § 11. | tests unitaires de sélection |
| D-P4-6 | L'image Claude Code contient Python 3.12 et uv. PyPI est joignable par les passes de session (ADR 0009 § 9). Le prompt donne l'adresse où lire l'état de la CI. | `test_image_claude_code_lance_un_projet_python`, `test_registres_de_paquets_des_passes_de_session` |
| D-P4-7 | L'événement `PasseTerminee` porte les nombres de tests comptés par RG-08. | tests d'intégration du pilotage |
| V3, V5, V6 | Commentaire obsolète supprimé ; mot de passe PostgreSQL encodé dans l'adresse de la base de la passerelle ; `timeout_keep_alive` de 60 s dans la pile de test. | `tests/unitaires` (compose) pour V5 |
| D-P4-8 | Procédure unique, en fin de rapport. | reconnexion du réseau TLS essayée sur un conteneur d'essai |

### Reprise des workflows en attente

- Les changements de décision passent par `workflow.patched`. Sept historiques produits par le code de `main` (`tests/donnees/historiques/passe_4/`) se rejouent sans écart : projet avec réparation abandonnée, sessions 01 bloquée et 02 planifiée, réparation, deux passes, escalade.
- **Reprise jouée en entier, hors dépôt**, sur le vrai Temporal et la vraie base de développement. Un worker de `main` amène le projet dans l'état du porteur (01 bloquée après deux rejets RG-10, réparation abandonnée). Il est arrêté, puis un worker de cette branche prend la suite. Après la réponse B, les sessions 01, 02 et 03 sont fusionnées, sans erreur de non-déterminisme.
- **Contre-épreuve** : avec le code de `main`, quatre des nouveaux tests échouent. Le cycle réaliste s'y arrête sur « Aucun modèle disponible… », comme en passe 4.

## Gardes entre la fin d'une passe et la fusion

Recherche faite avec un agent simulé au comportement réel : il reformule, écrit un corps de PR libre, rend la main avant la fin de la CI, écrit ses rapports au nom attendu, consomme en `usd_cli`. Le cycle va du développement à la fusion, avec un refus et une correction.

### Supposaient un agent « parfait » : corrigées

| Garde | Ce qui bloquait | Maintenant |
| --- | --- | --- |
| RG-10 | Copie mot pour mot exigée dans la PR | Liste publiée par l'Orchestrateur |
| CI de la branche (RG-04, fin de passe) | Lue juste après la passe : une CI encore en cours comptait comme un échec | Attente bornée ; au-delà, rejet avec sa cause |
| Artefact `junit` (RG-08) | Absent pendant la CI, ou sur un commit de `main` qui ne fait que du suivi | Lu après la CI ; la base remonte au dernier commit qui en a un |
| Recette bloquée | Comptée comme un échec technique, question perdue | Question transmise au porteur |
| Verdict sans rapport poussé | Session arrêtée | Recette relancée avec le motif |
| Code poussé après le verdict | Attente de fusion sans fin | Nouvelle recette |
| Conditions de fusion non remplies, refus 405 de GitHub | Attente silencieuse | Escalade après une heure, une seule fois, avec la cause |
| Nom du rapport et de la session | Deux fichiers pour une session (D-P4-5) | Fichier du plan |
| Zones de fichiers déclarées, motifs de rejet | Vérifiés, mais jamais dits à l'agent | Écrits dans le prompt |
| Accès réseau de la passe | Aucun registre de paquets : l'agent ne pouvait installer aucune dépendance (**blocage non signalé par le pilote**) | PyPI joignable |

### Gardées : justifiées

| Garde | Pourquoi |
| --- | --- |
| Titres exacts du rapport, fichiers interdits (RG-09), zones, taille du diff | Règles de fond. Le prompt les donne, et un rejet transmet maintenant son motif. |
| PR ouverte par l'agent | Demandé dans le prompt. Si elle manque, la passe est rejetée avec ce motif. |
| Verdict incohérent (validé avec un critère bloquant en échec) | Refusé par le schéma du compte rendu ; la recette est relancée. |
| Relances après échec (RG-03, RG-06) | Bornées par l'exclusion des agents, puis escalade. |
| Dépôt sans CI | Une PR sans CI ne se fusionne jamais : c'est RG-04. Sur `main`, une CI absente n'est pas rouge. |
| `mergeable` encore inconnu chez GitHub | Relu ensuite ; couvert par l'escalade après une heure. |
| Commits de suivi sur `main` qui relancent la CI | Sans effet depuis D-P4-1 : une CI en cours n'est pas rouge. |
| Erreur GitHub permanente dans une activité d'écriture | Temporal relance sans limite. Visible dans le journal du worker, pas dans l'interface : voir « Suites proposées ». |

## Développement et recette par deux fournisseurs

**C'est automatique avec le catalogue du pilote.** Pour une recette, la sélection exclut les modèles qui ont touché la session (RG-02), garde ceux d'un niveau au moins égal à celui du développeur, puis préfère un autre fournisseur s'il en reste un. Dans l'essai de cycle et dans la reprise jouée, le développement va à Claude par abonnement et la recette à Vibe.

Pour que cela tienne en passe 5 :

- garder actif au moins un accès d'un autre fournisseur : `mistral-vibe` ou `mistral-studio` ;
- s'attendre à une escalade sur une **recette**, une fois une session validée. Le modèle développeur atteint alors le niveau 2 par ses résultats, et les autres, jamais évalués, restent au niveau 1. Répondre « Accepter un modèle de niveau inférieur ». La réponse vaut pour cette session seulement ; dans la reprise jouée, c'est arrivé à la session 03.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Session menée du développement à la fusion par un agent réaliste, avec refus et correction | ✅ | `tests/integration/pilotage/test_agent_realiste.py` |
| Historiques de `main` rejoués sans écart, reprise jusqu'à la fusion | ✅ | `test_rejeu_historiques.py`, reprise jouée hors dépôt |
| Liste des gardes | ✅ | section ci-dessus |
| ADR 0018 à jour, spécification inchangée | ✅ | §§ 10 et 11 |
| Aucun élargissement du proxy sans justification | ✅ | ADR 0009 § 9 |
| Suites complètes et CI vertes, aucun test affaibli | ✅ | CI de #39 (voir la PR) et commandes ci-dessous |

Tests rejoués ici :

| Commande | Résultat |
| --- | --- |
| `ruff`, `mypy`, `lint-imports` | sans erreur |
| `pytest tests/unitaires` | 1 430 réussis |
| `pytest tests/integration` | par lots : pilotage, API et passerelle, bac à sable et moteur neutre, CLI d'abonnement ; tous réussis, un test relancé (« Problèmes rencontrés ») |
| `pytest tests/bout_en_bout` | 8 scénarios réussis |
| `pnpm typecheck`, `lint`, `test` | sans erreur |
| `pnpm test:e2e`, `test:e2e:bout-en-bout` | 67 et 2 réussis |
| `pnpm test:e2e:api` | 76 réussis sur 77 au passage complet ; le 77e, nouveau, visait une session absente du jeu de démonstration. Corrigé, il réussit seul ; le passage complet est rejoué par la CI. |
| `gitleaks` | aucune fuite |

## Écarts par rapport au prompt de session

- **D-P4-6, partiel** : les journaux des jobs et les artefacts de CI restent refusés aux agents. Ils sont servis par un hôte de stockage partagé, où un tiers peut aussi écrire : l'ouvrir créerait une voie de sortie. L'état des contrôles se lit par `api.github.com`.
- `registry.npmjs.org` n'est pas ouvert par défaut, parce que la publication passe par le même hôte. Un projet JavaScript l'ajoute dans `CADENCE_PASSES_DOMAINES_PAQUETS`.
- Un test existant a changé d'attente : l'en-tête de l'export CSV, qui a une colonne de plus.
- L'attente de la fin de la CI allonge une passe rejetée pour CI trop lente, dans une limite fixée par les réglages du worker.

## Non vérifié / hypothèses

- L'historique Temporal réel du porteur : seuls des historiques produits ici, avec le même code et le même enchaînement, ont été rejoués.
- Le comportement de vrais agents (Claude Code, Vibe) avec le nouveau prompt.
- L'installation de paquets depuis PyPI **à travers le proxy de sortie de Cadence**. L'image a installé un projet et lancé pytest avec les limites d'une passe, mais par le proxy de l'environnement cloud.
- La lecture de `check-runs` depuis un vrai conteneur de passe, avec le jeton de l'App « Agents ».
- Le contenu exact du réseau et du conteneur TLS sur le poste du porteur.

## Problèmes rencontrés

- Images de passe de test construites depuis une copie hors dépôt, selon `docs/DEVELOPPEMENT.md`. La CI les construit telles quelles.
- Un test de flux (`test_flux.py::test_transition_recue_en_moins_d_une_seconde`) a échoué une fois sous charge parallèle, puis a réussi. Il mesure une durée ; il n'a pas été modifié.

## Suites proposées

- **Niveau du développeur et recettes** : avec un catalogue jamais évalué, chaque recette après la première session validée peut demander une réponse au porteur. Plafonner automatiquement cette exigence changerait la spécification (§ 3.5) : au porteur de décider. Évaluer les modèles règle aussi la question.
- Escalader une erreur GitHub permanente dans une activité d'écriture, au lieu de la relancer sans limite.

---

## Procédure de reprise de la passe 5 de S-26 (poste du porteur)

À suivre du début à la fin, une fois #39 fusionnée. Elle remplace toutes les précédentes. Les commandes sont en Bash.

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

- à l'état `Running` : un `ProjetWorkflow`, cinq `SessionWorkflow` (01 à 05) et un `EscaladeWorkflow` ;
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
2. Ouvrir l'escalade de la session 01 et choisir l'option **B, « Accepter un modèle de niveau inférieur pour cette session »**. Le texte affiché date de la passe 4 : il ne dit pas encore la vraie cause, c'est normal. Si la lettre diffère, se fier au texte de l'option.
3. Une nouvelle passe de développement s'ouvre sur la même branche, puis la recette, puis la fusion.

### 9. Suivre le parcours

- **Fin d'une passe** : elle attend la fin de la CI. Un commentaire « non vérifié » de l'Orchestrateur apparaît dans la PR. Une passe rejetée porte « Rejetée » et son motif sur la fiche.
- **Escalade « Aucun modèle disponible » sur une recette** : attendue après une première session validée. Répondre « Accepter un modèle de niveau inférieur ».
- **Deux fournisseurs** : relever dans Sessions l'agent du développement et celui de la recette (critère de S-26).
- **Dépense** : arrêter au-delà de 15 €, avec l'arrêt d'urgence des Réglages. Les abonnements s'affichent en consommation indicative, pas en euros.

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

## Prochaine étape

Recette de #39 dans une nouvelle session `CLOUD`, puis passe 5 de S-26 par le porteur, avec la procédure ci-dessus. Phrase de lancement de la recette :

> Récupère la branche de la PR #39 (`git fetch origin && git checkout session/correction-pilote-passe-4 && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/correction-pilote-passe-4.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/correction-pilote-passe-4.recette.md`, et fusionne la PR si tu la valides.
