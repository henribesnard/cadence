# Rapport de recette — [S-29] Clôture d'un projet : tag, guide de test, retours et itérations

| Champ | Valeur |
| --- | --- |
| Session | `sessions/29-cloture-projet.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-23 |
| Agent | Claude Code, session distincte de celle du développement |
| Environnement | `CLOUD` (Docker) |
| Secrets utilisés | aucun (variables `CADENCE_TEST_*` retirées des commandes lancées) |
| Branche | `session/29-cloture-projet` |
| PR | #41 |
| Commit recetté | `02abeeb` |
| **Verdict** | **REFUSÉE** |

## État à la fin de la session

Recette terminée, PR non fusionnée. **Un défaut bloquant (D1)** : quand la vérification finale refuse le produit, Cadence lance une itération sans demander au porteur. L'écran lui attribue des retours et des essais qu'il n'a pas faits, et ne propose pas de tag. C'est le cas le plus probable pour « Carnet de notes ». Le reste du parcours fonctionne : la correction est ciblée.

## Défauts

| # | Gravité | Description |
| --- | --- | --- |
| D1 | **bloquant** | Vérification finale refusée : itération lancée sans l'accord du porteur, écran trompeur |
| D2 | majeur | Refus motivé par un critère bloquant, sans défaut listé : la raison n'apparaît nulle part |
| D3 | majeur | Commentaire du porteur perdu sans avertissement quand il répond depuis « Escalades » |
| D4 | mineur | Vérification finale en échec : la vue d'ensemble dit « Vous n'avez rien à faire » alors qu'une réponse est attendue |
| D5 | mineur | Double clic sur « Poser le tag » : l'écran affiche « Décision non appliquée » alors que le tag est posé |
| D6 | mineur | `test_recette_finale_en_echec_demande_au_porteur` a échoué une fois |
| D7 | mineur | Procédure du porteur : seuil de fichiers trop haut, retour arrière incomplet |

### D1 — Vérification refusée : le porteur est contourné (bloquant)

**Reproduction** (projet terminé par le code de #39, puis code de la PR ; recette finale simulée `REFUSEE`) : « Livraison » → « Préparer la livraison », puis attendre.

**Obtenu**

- Titre « **Vos retours sont en préparation** », alors que le porteur n'a rien envoyé.
- Étapes cochées « Sans nom de version : fait » et « **Vos essais : fait** », alors qu'aucun nom ne lui a été proposé et qu'il n'a rien essayé.
- Rien dans la carte principale ne dit que la vérification a **refusé** le produit : il faut ouvrir l'onglet « Rapport ».
- Aucun tag proposé, essais et retours non modifiables. La seule issue est de rejeter le plan depuis « Escalades ». L'écran ne le dit pas, et l'option s'y lit « le plan en vigueur reste et les sessions mises en attente reprennent », sans parler de tag ni d'essais. L'écran du plan dit « La spécification a changé ».
- `spec/retours-01.md` est écrit sur `main` **avant tout accord**. Il déclare « primer » sur la spécification, alors qu'il ne contient que les constats d'un agent. Il y reste si le porteur rejette le plan puis valide.
- Une planification est payée, puis refaite si le porteur rejette pour ajouter ses retours.

**Pourquoi c'est bloquant** : l'ordre voulu (§ 2.3, étape 7 : plan exécuté → tag proposé → essais guidés → retours → itération) n'est pas respecté. L'étape 6 dit bien que les défauts deviennent des sessions de correction, mais pas sans choix du porteur ni en remplaçant l'étape 7. L'écran affirme en plus des choses fausses. Une personne qui découvre Cadence ne peut ni comprendre la situation, ni trouver l'issue.

**Attendu** : un arrêt avec un choix explicite, sans rien écrire ni planifier avant la réponse. Par exemple :

> **La vérification finale a trouvé N défauts** (liste visible)
> - **Corriger d'abord** : Cadence prépare un plan pour ces défauts, que vous approuverez. Aucun tag n'est posé.
> - **Poser le tag et essayer** : vous essayez cette version, ajoutez vos retours, puis envoyez le tout ensemble.

Les défauts relevés restent des retours modifiables dans les deux cas. Pendant une itération, les étapes et les titres ne doivent dire que ce qui a eu lieu : « défauts de la vérification » et non « vos retours », essais non cochés s'ils n'ont pas été faits. Le fichier de retours doit distinguer les constats de l'agent de ceux du porteur. Origine : `pilotage/cloture.py`, `_derouler` (appel direct à `_iterer`), `web/src/lib/livraison.ts` (`etapesLivraison`, `etapeCourante`) et `EtapeIteration`. Aucune capture ni aucun test de l'interface ne couvre ce cas : en ajouter.

### D2 — Refus sans raison affichée (majeur)

**Reproduction** : compte rendu accepté par le format, `REFUSÉE`, un critère bloquant non atteint avec sa preuve, `defauts` vide. **Obtenu** : « La vérification finale a relevé des défauts, qui ne sont pas corrigés », avec 0 retour et 0 réserve ; la preuve est absente de l'écran et de `livraisons/NN/rapport.md`. `vers_interface` ne garde que le nombre de critères bloquants en échec. **Attendu** : chaque critère bloquant en échec, avec sa preuve, figure au rapport et parmi les retours à traiter.

### D3 — Commentaire perdu (majeur)

**Reproduction** : livraison en essai avec un retour déjà noté ; répondre depuis « Escalades » : option « Envoyer mes retours », commentaire « Ajouter aussi une commande supprimer ». **Obtenu** : réponse acceptée (200), mais le commentaire est absent de `retours-01.md`. `envoyer_retours` ne le lit que si aucun autre retour n'existe ; or les réserves de la vérification finale comptent aussi. **Attendu** : le commentaire devient toujours un retour.

### D4 à D7 — Mineurs

- **D4** : quota épuisé, vue d'ensemble : « Vérification finale en cours… Vous n'avez rien à faire » et pastille active, juste au-dessus de la question à laquelle il faut répondre. L'écran « Livraison » est juste.
- **D5** : double clic très rapproché (Playwright `dblclick`) : deux requêtes, la seconde refusée (409), et seul ce refus s'affiche. Un seul tag est posé.
- **D6** : dépassement de 60 s à la première attente, avec l'erreur « invalid history builder state for action » du serveur Temporal de test, pendant que d'autres suites tournaient. Rejoué 14 fois (dont 8 sous charge) : toujours vert. **Cause non établie.** Le même scénario passe sur la pile réelle et la CI est verte.
- **D7** : voir « Procédure pour le poste du porteur ».

## Parcours sur la pile réelle

PostgreSQL, Temporal, worker, API et interface réels ; agents et GitHub simulés.

| Essai | Résultat |
| --- | --- |
| Projet mené à sa fin par le code de **#39** (base 0010, `EXECUTION`, `ProjetWorkflow` achevé), puis code de la PR sur la même base et le même Temporal | « Plan exécuté » affiché, « Préparer la livraison » disponible, projet non recréé |
| Parcours complet dans l'interface : préparation, tag, essai, un défaut et une amélioration, plan (06 et 07 ajoutées, 01 à 05 inchangées), worker redémarré, nouvelle livraison, nouveau tag, clôture | ✅ `v2.0.0` puis `v2.1.0`, chacun sur son commit livré |
| Projet **interrompu en plein plan** par la mise à jour (01 fusionnée) | ✅ se termine et ouvre seul sa livraison |
| « Préparer la livraison » : double clic dans deux onglets | ✅ une seule livraison |
| Tag : double clic dans deux onglets, avec deux noms différents | ✅ un seul tag ; l'autre onglet est refusé et se met à jour |
| Noms refusés : `finale`, `v1.0`, `v01.0.0`, vide, `v1.0.0-rc1`, `../x`, nombre démesuré | ✅ refus expliqué |
| Nom pris sur un autre commit ; même version avec ou sans `v` | ✅ refus, tag existant intact |
| CI rouge, CI en cours ; CI rouge ou nom pris sans passer par le contrôle de l'API | ✅ refus, question rouverte |
| Refus de GitHub, puis nouvel essai | ✅ motif affiché, tag posé ensuite |
| `main` avancée entre la proposition et l'accord | ✅ tag sur le commit livré |
| Texte libre (« oui vas-y », « je veux v1.1.0 ») | ✅ rien n'est fait, question reposée avec l'explication |
| Envoi des retours depuis deux onglets ; validation pendant qu'un retour est saisi ailleurs | ✅ un seul envoi ; la validation se retire |
| Vérification finale : échec technique, agent bloqué, quota épuisé, réponse libre, relance, « Continuer sans » | ✅ jamais d'impasse ; guide tiré des critères |
| Plan d'itération rejeté | ✅ retour au nom de version, retours conservés |
| Après la clôture | ✅ aucun workflow ni question en suspens |

## Migrations et rejeu

- Copie de la base peuplée issue de #39 : 0010 → 0012 d'un trait, retour à 0010 **identique à l'origine** (comparaison des exports), puis 0012, 0011, 0012 : identique à chaque fois. `alembic check` : aucun écart.
- Rejeu de **170 historiques** réels de cette recette, dont ceux du code de #39 : 0 écart. `test_rejeu_historiques.py` passe.

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| `ruff`, `mypy`, `lint-imports` | sans erreur |
| Tests unitaires et d'architecture | 1 536 passés |
| Intégration : clôture, projet déjà terminé, projet jouet, budgets, GitHub, migrations | 37 passés, 1 échec (D6) |
| Intégration : API et contrôles / base et schéma | 90 / 56 passés |
| Intégration : reste du pilotage | 123 passés |
| `tests/bout_en_bout` (clôture et scénarios) | 8 passés |
| Web : lint, typage, Vitest, client d'API | sans erreur, à jour |
| `test:e2e` / `test:e2e:api` / `test:e2e:bout-en-bout` | 98 passés / 82 passés, 1 échec (voir ci-dessous) / 3 passés |
| Suites qui construisent des images Docker (`bac_a_sable`, `cli_abonnement`, `moteur_neutre`, `test_succes.py`) | non rejouées : construction impossible dans ce conteneur ; vertes en CI |
| `gitleaks` : historique, arborescence, branche des captures, texte de la PR et des commentaires | aucune fuite |

L'échec de `test:e2e:api` est dans `3-coupure.spec.ts` (« rechargement API arrêtée »), que la PR ne modifie pas : l'API d'essai répondait encore 15 s après la demande d'arrêt, pendant que d'autres suites tournaient. Relancé seul : 4 passages sur 4 réussis. Cause non établie ; non retenu contre la PR.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | #33, #40 |
| Périmètre respecté ; ni `ROADMAP.md` ni bloc d'état modifiés | ✅ | |
| CI verte, tests rejoués | ✅ | 8 contrôles sur 8 sur `02abeeb` ; D6 en local |
| Aucun test désactivé ni affaibli | ✅ | Tests existants modifiés relus |
| Aucun secret | ✅ | 28 captures relues : données fictives |
| Aucune donnée réelle | ✅ | |
| « Non vérifié » listés | ✅ | |
| Journal complet | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` ; charte | ✅ | Tables `cloture` et `retour` ; textes faux dans le cas D1 |
| « Ne pas réinventer » | ✅ | Temporal, escalades, planification différentielle et client GitHub existants |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Critères d'acceptation sur la pile réelle | oui | ❌ | Atteints si la vérification est favorable ; D1 sinon |
| 2 | Projet terminé avant la PR | oui | ✅ | Code de #39, même base et même Temporal |
| 3 | Tag | oui | ✅ | Tableau ci-dessus |
| 4 | Itération complète, plan rejeté | oui | ✅ | Interface ; D3 à corriger |
| 5 | Silence, redémarrage du worker | oui | ✅ | Tests en temps simulé, worker redémarré pendant l'itération |
| 6 | Guide exact, suivi pas à pas | oui | partiel | Couverture garantie et vérifiée. Exactitude des commandes **non vérifiable** ici : l'agent simulé écrit des commandes factices |
| 7 | Rejeu, suite et CI | oui | ✅ | 170 historiques, CI verte ; D6 |
| 8 | Parcours compréhensible, charte, accessibilité | non | ❌ | D1, D4 ; axe-core sans violation sur les écrans testés |

## Non vérifié

- Tag sur un dépôt GitHub réel ; guide écrit par un vrai agent ; données réelles du porteur.
- Construction des images Docker, passerelle, terminaison TLS et connexion GitHub de la procédure.

## Suites proposées

1. `retours-NN.md` reste dans la spécification après un rejet suivi d'une validation : à traiter avec D1, car ce texte déclare primer sur elle.
2. Réserve d'exploitation rappelée du rapport de développement : renouveler les cinq secrets d'essai qui y sont nommés, affichés dans une transcription.

## Procédure pour le poste du porteur

> **Ne pas la suivre maintenant.** Elle suppose la PR #41 corrigée, recettée et fusionnée. C'est la version unique et complète ; elle remplace celle de `rapports/29-cloture-projet.md`. L'étape 6 décrit le comportement attendu après correction de D1 : la correction y reportera les libellés réels.

Corrections apportées : seuil du contrôle de sauvegarde (une base saine en donnait 1 747, et non « plusieurs milliers »), choix explicite si la vérification refuse, retour arrière complet.

Essayé ici : sauvegarde, altération, restauration et relecture (volumes séparés), requêtes, migrations, démarrage des services. Commandes en Bash. N'afficher aucun secret : ni `set -x`, ni `env`, ni `printenv`. Ne pas recréer le projet, ne pas terminer un workflow dans Temporal, ne pas lancer `docker compose down -v`.

### 1. Arrêter Cadence et sauvegarder

Arrêter avec Ctrl+C le worker, l'API et l'interface. Puis, depuis `backend/` :

```bash
set -a; . ~/cadence-secrets/pilote.env; set +a
unset CADENCE_AGENT_SIMULE
docker compose -f ../infra/docker-compose.dev.yml --profile passerelle stop
mkdir -p ~/cadence-sauvegardes && chmod 700 ~/cadence-sauvegardes
for v in postgres temporal; do
  docker run --rm -v cadence_$v:/v:ro -v ~/cadence-sauvegardes:/s postgres:16.16 \
    tar -czf /s/avant-s29-$v.tgz -C /v .
  docker run --rm -v ~/cadence-sauvegardes:/s:ro postgres:16.16 \
    tar -tzf /s/avant-s29-$v.tgz | wc -l
done
```

Attendu : plus de 1 000 fichiers pour `postgres`, au moins 2 pour `temporal`, aucune erreur. Sinon, s'arrêter là.

### 2. Mettre le code et les images à jour

Dans le même terminal, à la racine du dépôt :

```bash
git fetch origin && git checkout main && git pull origin main
(cd backend && uv sync --frozen)
(cd web && pnpm install --frozen-lockfile)
docker build -t "$CADENCE_CLAUDE_CODE_IMAGE" -f infra/images/passe-claude-code/Dockerfile infra/images
docker build -t "$CADENCE_VIBE_IMAGE" -f infra/images/passe-vibe/Dockerfile infra/images
docker run --rm --entrypoint sh "$CADENCE_VIBE_IMAGE" -c "python --version; uv --version"
```

Attendu : Python 3.12.16 et uv 0.13.13.

### 3. Redémarrer l'infrastructure et lire l'état

Dans **chaque terminal** utilisé à partir d'ici, depuis `backend/` :

```bash
set -a; . ~/cadence-secrets/pilote.env; set +a
unset CADENCE_AGENT_SIMULE
```

Puis, une seule fois :

```bash
case "$CADENCE_DATABASE_URL" in */cadence_pilote3) echo "base : ok";; *) echo "base : À CORRIGER";; esac
[ "$CADENCE_TEMPORAL_TASK_QUEUE" = pilote-s26-p3 ] && echo "file : ok" || echo "file : À CORRIGER"
make infra-up
docker start cadence-pilote-tls
make passerelle-up
T="docker compose -f ../infra/docker-compose.dev.yml exec -T"
$T temporal temporal workflow list --query 'TaskQueue="pilote-s26-p3" AND ExecutionStatus="Running"'
$T postgres psql -U cadence -d cadence_pilote3 \
  -c "SELECT nom, etat FROM projet" \
  -c "SELECT numero, etat FROM session ORDER BY numero" \
  -c "SELECT count(*) AS escalades_ouvertes FROM escalade WHERE etat = 'OUVERTE'" \
  -c "SELECT nom, type_acces, quotas FROM acces ORDER BY nom"
```

Attendu : « Carnet de notes » en `EXECUTION`, sessions 01 à 05 `FUSIONNEE`, R1 et R2 `ABANDONNEE`, aucune escalade ouverte, aucun `ProjetWorkflow` en cours (un `RecapitulatifWorkflow` peut rester). **Si « À CORRIGER » s'affiche ou si l'état est différent, s'arrêter et le consigner.**

Si `docker start cadence-pilote-tls` répond « network … not found » :

```bash
docker network disconnect -f cadence_default cadence-pilote-tls
docker network connect cadence_default cadence-pilote-tls
docker start cadence-pilote-tls
```

### 4. Migrer la base

```bash
make migrer
$T postgres psql -U cadence -d cadence_pilote3 -Atc "SELECT version_num FROM alembic_version"
```

Attendu : `0012`.

Regarder la colonne `quotas` lue à l'étape 3 pour l'accès Vibe. `[]` : rien à faire. Un quota en `usd_cli` ne compte plus les passes Vibe ; le remplacer par une limite mensuelle en jetons, à choisir :

```bash
$T postgres psql -U cadence -d cadence_pilote3 -c "UPDATE acces SET quotas = '[{\"unite\": \"jetons\", \"limite\": \"<nombre de jetons>\", \"fenetre\": \"MOIS\", \"nb\": 1}]' WHERE nom = '<nom de l''accès Vibe>'"
```

### 5. Démarrer Cadence

Trois terminaux, variables chargées dans chacun :

```bash
uv run python -m cadence.pilotage.worker      # terminal 1, depuis backend/
uv run cadence-api --racine /api              # terminal 2, depuis backend/
VITE_API_URL=/api pnpm dev                    # terminal 3, depuis web/
```

Attendu : « Worker de pilotage démarré (file de tâches pilote-s26-p3). », sans erreur `TMPRL1100`. Ouvrir <http://localhost:5173> et se reconnecter une fois (GitHub, puis second facteur).

### 6. Ouvrir la livraison

1. L'en-tête et la liste des projets disent « Plan exécuté ».
2. Menu **Livraison** → **Préparer la livraison**, puis attendre la fin de la vérification.
3. Selon le résultat :
   - **favorable** : passer à l'étape 7 ;
   - **refusé** (probable si l'agent trouve P1 ou P2) : l'écran liste les défauts et demande de choisir. Prendre **poser le tag et essayer**, pour suivre l'ordre voulu et ajouter vos retours ;
   - **sans résultat** : « Relancer la vérification » ou « Continuer sans vérification ».

### 7. Poser le tag et essayer

1. Garder `v1.0.0` ou écrire un autre nom, puis **Poser le tag**. La CI du commit livré doit être verte ; sinon, l'écran dit pourquoi rien n'est posé.
2. Contrôler sur GitHub que le tag est sur le commit affiché.
3. Dans un clone du dépôt bac à sable, lancer `git fetch --tags && git checkout v1.0.0`, suivre l'onglet **Guide de test** et noter chaque point.

### 8. Envoyer les retours

1. Onglet **Retours** → **Ajouter un retour**. Saisir les défauts ci-dessous que la vérification n'a pas déjà relevés. La reproduction de chacun est dans `rapports/26-pilote-reel.recette.md`.

| # | Nature | En une phrase | Ce que vous attendez |
| --- | --- | --- | --- |
| P1 | Défaut | Exporter vers le fichier du carnet détruit toutes les notes et annonce un succès | La commande refuse, code 1, et les notes restent intactes |
| P2 | Défaut | Des ajouts simultanés perdent des notes | 20 ajouts lancés ensemble donnent 20 notes |
| P3 | Défaut | Un carnet qui est un lien symbolique est remplacé par un fichier ordinaire | Le fichier visé est mis à jour |
| P4 | Défaut | Trace Python quand le lecteur ferme le tube ou que la sortie refuse un caractère | Arrêt propre ou message en français |
| P5 | Défaut | Certains carnets invalides échappent au message en français | Message en français, code 1 |
| P6 | Défaut | Un texte comme `-x` est refusé avec un message trompeur | Note ajoutée, ou aide claire ; `--` expliqué dans le guide |
| P7 | Amélioration | `ajouter` efface les champs inconnus d'une note | Champs conservés |

2. **Envoyer mes retours**, depuis cet écran, puis confirmer. `retours-01.md` apparaît dans le dossier `spec/` du dépôt.
3. **Voir le plan de l'itération** : seulement des sessions ajoutées, numérotées à la suite. L'approuver, ou le rejeter depuis « Escalades » pour revenir aux essais avec les retours conservés.
4. Les sessions se déroulent comme en passe 5. Si « Aucun modèle disponible » s'affiche, choisir l'accord pour tout le projet.

### 9. Nouveau tag et clôture

1. « Livraison 2 » propose `v1.1.0`, ou `v1.0.1` si tous les retours étaient des défauts. Poser ce tag.
2. Refaire les essais P1 à P7. Vérifier que `v1.0.0` n'a pas bougé.
3. **Valider la livraison** : l'en-tête dit « Clôturé ». Sans cette action, le projet attend, avec un rappel à 24 h et à 72 h.

### Si quelque chose bloque

| Constat | Que faire |
| --- | --- |
| `TMPRL1100` dans le journal du worker | Arrêter le worker, ne rien terminer dans Temporal, consigner l'erreur entière |
| « Préparer la livraison » est absent | L'écran dit pourquoi ; vérifier l'état lu à l'étape 3 |
| Tag refusé, réponse 403 | Vérifier « Contents : Read and write » sur l'App « Orchestrateur » et les règles du dépôt sur les tags. Si GitHub cite « workflows », le consigner |
| Tag refusé, CI | Attendre ou corriger la CI du commit livré, puis reposer le tag |

**Revenir à l'état de l'étape 1.** Tout ce qui a été fait depuis dans Cadence est perdu, mais pas ce qui est sur GitHub. Arrêter worker, API et interface, puis depuis `backend/`, variables chargées :

```bash
ls -l ~/cadence-sauvegardes/avant-s29-postgres.tgz ~/cadence-sauvegardes/avant-s29-temporal.tgz
```

Si les deux fichiers sont listés, et seulement dans ce cas :

```bash
docker compose -f ../infra/docker-compose.dev.yml --profile passerelle stop
for v in postgres temporal; do
  docker run --rm -v cadence_$v:/v -v ~/cadence-sauvegardes:/s:ro postgres:16.16 \
    sh -c "find /v -mindepth 1 -delete && tar -xzf /s/avant-s29-$v.tgz -C /v"
done
cd .. && git checkout 615aef8
(cd backend && uv sync --frozen)
(cd web && pnpm install --frozen-lockfile)
docker build -t "$CADENCE_VIBE_IMAGE" -f infra/images/passe-vibe/Dockerfile infra/images
cd backend && make infra-up && docker start cadence-pilote-tls && make passerelle-up
```

Ne **pas** lancer `make migrer`. Reprendre à l'étape 5. Pour revenir plus tard au code à jour : `git checkout main`, puis l'étape 2.

## Prochaine étape

Correction n° 1 de #41 (D1 à D3 obligatoires, D4 à D7 souhaités), puis nouvelle recette :

> Récupère la branche de la PR #41 (`git fetch origin && git checkout session/29-cloture-projet && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après le rapport de recette `rapports/29-cloture-projet.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

## Conclusion

Non fusionnable : la base est solide (tags, reprise des projets anciens, migrations, rejeu), mais le cas que le porteur rencontrera le plus probablement lui retire la main et lui affiche un état faux.
