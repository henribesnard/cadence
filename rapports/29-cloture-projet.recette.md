# Rapport de recette — [S-29] Clôture d'un projet : tag, guide de test, retours et itérations

| Champ | Valeur |
| --- | --- |
| Session | `sessions/29-cloture-projet.recette.md` |
| Type | Recettes n° 1 et n° 2 |
| Date | 2026-12-23 |
| Agent | Claude Code, session distincte de celle du développement |
| Environnement | `CLOUD` (Docker) |
| Secrets utilisés | aucun (variables `CADENCE_TEST_*` retirées des commandes lancées) |
| Branche | `session/29-cloture-projet` |
| PR | #41 |
| Commit recetté | n° 1 : `02abeeb` ; n° 2 : `564d9e5` |
| **Verdict** | n° 1 : **REFUSÉE** ; n° 2 : **VALIDÉE AVEC RÉSERVES** |

> **Porteur : la procédure à suivre est à la fin de ce fichier**, « Procédure définitive pour le poste du porteur ». Elle remplace toutes les autres.

# Recette n° 1 — REFUSÉE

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

> **Remplacée par la « Procédure définitive » de la recette n° 2, à la fin de ce fichier.** Texte d'origine conservé :
>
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

# Recette n° 2 — VALIDÉE AVEC RÉSERVES

2026-12-23, `CLOUD` (Docker), agent distinct du développeur et du correcteur. Commit recetté : `564d9e5`. Aucun secret utilisé.

Les sept défauts de la recette n° 1 sont corrigés. Après un refus de la vérification finale, rien n'est écrit sur `main` du produit ni planifié avant la réponse du porteur. Cinq réserves, **aucune bloquante**.

## Défauts de la recette n° 1, rejoués

Pile réelle : PostgreSQL, Temporal, worker, API et interface ; agents et GitHub simulés. Cinq projets menés à leur fin par le code de #39 (`615aef8`), puis repris par le code de la PR sur la même base et le même Temporal.

| # | Résultat | Constat |
| --- | --- | --- |
| D1 | ✅ | « La vérification finale a trouvé 1 défaut », liste et deux choix expliqués. Avant la réponse : aucun tag, seul `spec/SPECIFICATION.md` sur `main`, aucun plan, aucune passe |
| D1, « Poser le tag et essayer » | ✅ | Tag sur le commit livré ; worker redémarré pendant l'attente ; défaut de la vérification et retours du porteur envoyés ensemble, avec leur origine ; plan approuvé, `v1.1.0` posé, `v1.0.0` inchangé, clôture |
| D1, « Corriger d'abord » | ✅ | Étapes dites « Sans nom de version » et « Sans essai noté » ; plan rejeté : retour au choix, retours conservés ; second envoi, plan approuvé, `v1.0.0`, clôture |
| D2 | ✅ | Refus par critère bloquant sans défaut listé : preuve à l'écran et dans les retours |
| D3 | ✅ | Commentaire joint à « Envoyer mes retours » ou à « Poser le tag » : présent parmi les retours (voir R4 pour une autre option) |
| D4 | ✅ | Échec technique répété : « La vérification finale n'a pas abouti… Cadence attend votre réponse » dans la vue d'ensemble ; relance réussie |
| D5 | ✅ | Double clic sur « Poser le tag » : un tag, aucune alerte |
| D6 | ✅ | 12 exécutions simultanées sur 12 réussies (charge moyenne jusqu'à 20), avec les scénarios de refus |
| D7 | ✅ | Procédure relue et essayée ; complétée ci-dessous (R5) |

`e2e-api/3-coupure`, instable en recette n° 1 : 6 passages sur 6 de chacun de ses deux tests sous charge, et un passage dans la suite complète. La cause de l'échec initial reste une hypothèse du correcteur ; l'arrêt de l'API est désormais fiable.

## Réserves

| # | Gravité | Description |
| --- | --- | --- |
| R1 | mineure à moyenne | Validation accompagnée d'un commentaire : mal expliquée hors de l'écran « Livraison » |
| R2 | mineure | `retours-NN.md` reste dans la spécification après un plan rejeté puis une validation |
| R3 | mineure | Un même défaut peut être compté deux fois ; attendu peu parlant pour un critère |
| R4 | mineure | Commentaire joint à « Repartir du code actuel » non repris |
| R5 | documentation | Procédure du rapport de développement incomplète sur les secrets ; corrigée ici |

- **R1.** « Merci, tout est bon » joint à une validation devient un retour et suspend la validation. L'écran « Livraison » le dit : « Vous avez 1 retour non envoyé : envoyez-les ou supprimez-les avant de valider la livraison. » **Le porteur n'est pas enfermé** : il supprime ce retour, valide, et la clôture aboutit (essayé). Mais la confirmation dans « Escalades » annonce que « ce qui attendait reprend automatiquement », la vue d'ensemble ne dit rien de la suspension, le message ne dit pas que ce retour est son commentaire, répéter la réponse ajoute un second retour, et l'alerte reste affichée après la suppression. À faire : demander « Est-ce une demande de changement ? » ou expliquer la suspension là où le porteur répond.
- **R2.** Jugé **acceptable** : le fichier n'est écrit qu'avec l'accord du porteur, et tout plan futur reste soumis à son approbation. Il faut quand même le traiter : constaté sur un projet clôturé, ce fichier garde une demande abandonnée qui déclare primer sur la spécification, et une planification ultérieure la lirait.
- **R3.** Si l'agent cite le critère non atteint et le défaut correspondant, l'écran annonce « 2 défauts » pour un seul. Pour un critère, « Attendu : Le critère C1 est atteint » ne donne pas son texte.
- **R4.** Le commentaire joint à cette option de la question « Livraison » n'apparaît pas dans la livraison suivante, sans avertissement hors de l'écran « Livraison ». Le rapport de développement annonce l'inverse (« quelle que soit l'option »).
- **R5.** Avec les fonctions d'origine, un jeton collé sur deux lignes était coupé sans avertissement, et sa fin s'affichait puis entrait dans l'historique du shell. Les noms absents n'étaient pas signalés, et le coffre de Cadence gardait les anciennes clés.

## Migrations et rejeu

- Copie d'une base peuplée par le code de #39 : 0010 → 0012 → 0010 → 0012 → 0011 → 0012, données identiques. `alembic check` : aucun écart.
- Rejeu de **179 historiques** de cette recette, dont ceux du code de #39 et 8 `ClotureWorkflow` : 0 écart.
- **Projet entré en livraison avec `02abeeb`** : d'après la lecture du code, son historique ne serait pas rejouable (ordre des activités changé, sans `workflow.patched`) ; **non essayé**. Sans conséquence : cette version n'a jamais été fusionnée ni installée chez le porteur.

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| `ruff`, `mypy`, `lint-imports` | sans erreur |
| Tests unitaires et d'architecture | 1 537 passés |
| Intégration : API et contrôles / base et schéma | 91 / 61 passés |
| Intégration : clôture, projet terminé, projet jouet, budgets, GitHub / reste du pilotage | 35 / 123 passés |
| `tests/bout_en_bout` (clôture et scénarios) | 8 passés |
| Web : client d'API, lint, typage, Vitest, build | à jour, sans erreur, 199 passés |
| `test:e2e` / `test:e2e:api` / `test:e2e:bout-en-bout` | 114 / 83 / 3 passés |
| `promtool test rules` | réussi |
| `gitleaks` : historique, branche des captures, texte de la PR et des commentaires | aucune fuite |
| Suites qui construisent des images Docker (`bac_a_sable`, `cli_abonnement`, `moteur_neutre`, `test_succes.py`) | **non rejouées** : construction impossible dans ce conteneur ; vertes en CI |

CI de `564d9e5` : 8 contrôles sur 8 verts, aucun conflit.

## Checklists

| Checklist commune | Résultat |
| --- | --- |
| Dépendances fusionnées ; périmètre ; ni `ROADMAP.md` ni bloc d'état modifiés | ✅ |
| CI verte ; aucun test désactivé, ignoré ni affaibli | ✅ |
| Aucun secret, donnée réelle ni détail sensible d'infrastructure | ✅ |
| « Non vérifié » listés ; journal complet | ✅ |
| `organisation_id` ; charte | ✅ |
| « Ne pas réinventer » : Temporal, escalades, planification différentielle et client GitHub existants | ✅ |

| # | Critère spécifique | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Critères d'acceptation sur la pile réelle | oui | ✅ | Tableau des défauts |
| 2 | Projet terminé avant la PR | oui | ✅ | Cinq projets issus de `615aef8`, non recréés |
| 3 | Tag | oui | ✅ | Recette n° 1, tests de clôture rejoués ; D5 |
| 4 | Itération complète, plan rejeté | oui | ✅ | Les deux branches de D1 |
| 5 | Silence, redémarrage du worker | oui | ✅ | Tests en temps simulé ; worker redémarré pendant l'attente |
| 6 | Guide exact, suivi pas à pas | oui | ✅, avec limite | Guide produit et couverture des critères vérifiés. L'exactitude des commandes écrites par un **vrai** agent n'est pas vérifiable sans secret : l'essai du porteur (étape 8) en décidera |
| 7 | Rejeu, suite et CI | oui | ✅ | Ci-dessus |
| 8 | Parcours compréhensible, charte, accessibilité | non | ✅, réserves R1 et R3 | axe-core sans violation, clair et sombre |

## Non vérifié

- Tag sur un dépôt GitHub réel, guide écrit par un vrai agent, données réelles du porteur.
- Dans la procédure : construction des images, passerelle, terminaison TLS, connexion GitHub, pages des fournisseurs, emplacement de la révocation d'un jeton Claude.

## Suites proposées

1. R1, puis R3 et R4 : petite correction de l'écran et des textes.
2. R2 : retirer ou neutraliser `retours-NN.md` à la clôture.
3. Les suites du rapport de développement restent valables.

## Conclusion

Fusionnable. Le porteur garde la main à chaque étape, dans les deux branches. Prochaine étape pour lui : la procédure ci-dessous.

# Procédure définitive pour le poste du porteur

Version unique et complète, à suivre une fois la PR #41 fusionnée. Elle remplace celles de `rapports/29-cloture-projet.md` et de la recette n° 1.

Commandes en Bash (WSL). N'afficher aucun secret : ni `set -x`, ni `env`, ni `printenv`, ni `docker inspect`, ni `docker compose config`, ni `cat` d'un fichier de secrets. Ne pas recréer le projet, ne pas terminer un workflow dans Temporal, ne pas lancer `docker compose down -v`.

Essayé ici avec des valeurs factices : sauvegarde et restauration (recette n° 1), remplacement des secrets dans un vrai terminal (rien à l'écran ni dans l'historique, fichiers lisibles par vous seul), mise à jour du coffre, requêtes, migration, démarrage des services.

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

### 2. Remplacer les secrets d'essai à renouveler

Cinq valeurs ont été affichées dans la transcription d'une session de développement. Elles se trouvent aussi dans `~/cadence-secrets/pilote.env`, dans les autres fichiers de ce dossier et dans le fichier des clés de la passerelle, désigné par `CADENCE_PASSERELLE_FICHIER_CLES`. Le coffre de Cadence est mis à jour à l'étape 5.

**a.** Dans le terminal de l'étape 1, coller ces fonctions. La saisie est masquée ; seuls les noms des fichiers et des variables s'affichent.

```bash
remplacer() {  # remplacer NOM… : saisie masquée, dans chaque fichier qui définit ces noms
  local valeur="" ligne
  printf '%s' "Nouvelle valeur pour $* (coller, puis Entrée deux fois) : "
  while IFS= read -rs ligne && [ -n "$ligne" ]; do valeur+=$ligne; done
  valeur=${valeur//[[:space:]]/}; echo; echo "${#valeur} caractères reçus"
  printf '%s' "$valeur" | ecrire_secret "$@"
}
remplacer_cle() {  # remplacer_cle FICHIER.pem NOM… : clé privée, en base64 sur une ligne
  local pem=$1; shift
  grep -q "BEGIN.*PRIVATE KEY" "$pem" || { echo "ce fichier n'est pas une clé privée"; return 1; }
  base64 < "$pem" | tr -d '\n' | ecrire_secret "$@"
}
ecrire_secret() {
  python3 -c '
import os, pathlib, re, shlex, sys
valeur, noms = sys.stdin.read().strip(), sys.argv[1:]
if len(valeur) < 8: sys.exit("valeur vide ou trop courte : rien n a été changé")
fichiers = {p.resolve() for p in (pathlib.Path.home() / "cadence-secrets").rglob("*") if p.is_file()}
cles = os.environ.get("CADENCE_PASSERELLE_FICHIER_CLES")
if cles: fichiers.add(pathlib.Path(cles).expanduser().resolve())
absents = set(noms)
for p in sorted(fichiers):
    try: texte = p.read_text()
    except (UnicodeDecodeError, FileNotFoundError): continue
    motif = r"(?m)^((?:export )?(%s)=).*$" % "|".join(map(re.escape, noms))
    trouves = [m[2] for m in re.finditer(motif, texte)]
    if not trouves: continue
    neuf = re.sub(motif, lambda m: m[1] + shlex.quote(valeur), texte)
    tmp = p.with_name(p.name + ".nouveau")
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f: f.write(neuf)
    os.replace(tmp, p); absents -= set(trouves)
    print("remplacée dans", p.name, ":", ", ".join(trouves))
for nom in sorted(absents): print("absente des fichiers :", nom)
' "$@"
}
```

**b.** Créer chaque nouvelle valeur, puis la remplacer. Ne jamais écrire une valeur dans une commande : la coller seulement quand `remplacer` la demande, puis appuyer deux fois sur Entrée.

| Secret | Où le créer | Commande |
| --- | --- | --- |
| Jeton Claude Code | `claude setup-token`, dans **une autre fenêtre** : le jeton s'y affiche, la fermer après la copie | `remplacer CADENCE_TEST_CLAUDE_OAUTH_TOKEN CADENCE_CLAUDE_CODE_JETON` |
| Clé Mistral **Studio** (pas la clé Vibe) | Console Mistral, clés d'API | `remplacer CADENCE_TEST_MISTRAL_STUDIO_KEY CADENCE_PASSERELLE_CLE_MISTRAL_STUDIO` |
| Clé de l'App « Orchestrateur » | Page de l'App → **Generate a private key** (un `.pem` est téléchargé) | `remplacer_cle <fichier.pem> CADENCE_TEST_GH_ORCH_APP_PRIVATE_KEY CADENCE_GITHUB_ORCH_PRIVATE_KEY` |
| Clé de l'App « Agents » | Page de l'App → **Generate a private key** | `remplacer_cle <fichier.pem> CADENCE_TEST_GH_APP_PRIVATE_KEY CADENCE_GITHUB_AGENTS_PRIVATE_KEY` |
| Secret des webhooks, **webhook de l'App inactif** | Rien à créer | commande sous le tableau |
| Secret des webhooks, **webhook actif** | Une valeur longue au hasard (gestionnaire de mots de passe), saisie aussi sur la page de l'App | `remplacer CADENCE_TEST_GH_WEBHOOK_SECRET CADENCE_GITHUB_WEBHOOK_SECRET` |

Webhook inactif : la valeur est tirée au hasard et écrite sans jamais s'afficher.

```bash
python3 -c 'import secrets; print(secrets.token_hex(32), end="")' | ecrire_secret CADENCE_TEST_GH_WEBHOOK_SECRET CADENCE_GITHUB_WEBHOOK_SECRET
```

- Chaque commande doit répondre au moins une fois « remplacée dans … ». « absente des fichiers » est normal pour les noms en `CADENCE_TEST_`, **pas pour les autres** : dans ce cas, s'arrêter et chercher où ce nom est défini (contrôle ci-dessous).
- Sous WSL, un `.pem` téléchargé par Windows est dans `/mnt/c/Users/<vous>/Downloads/`. Supprimer les deux `.pem` ensuite, **corbeille comprise**.
- Jusqu'au 22 décembre, la clé Mistral de l'environnement cloud était une clé Vibe. En cas de doute sur celle qui a été affichée, renouveler les deux ; pour Vibe : `remplacer CADENCE_TEST_MISTRAL_VIBE_KEY CADENCE_VIBE_CLE`.

Contrôle, qui n'affiche que des noms de fichiers :

```bash
grep -rlE '^(export )?CADENCE_(CLAUDE_CODE_JETON|PASSERELLE_CLE_MISTRAL_STUDIO|GITHUB_(ORCH|AGENTS)_PRIVATE_KEY|GITHUB_WEBHOOK_SECRET|VIBE_CLE|TEST_[A-Z_]+)=' ~/cadence-secrets ~/cadence-pilote
```

Les fichiers de `~/cadence-secrets` listés ont été mis à jour par les commandes. Un fichier de `~/cadence-pilote` listé ne l'a **pas** été : l'ouvrir dans un éditeur et y supprimer ces lignes, ou les remplacer si un script les utilise.

**c.** Dans l'environnement cloud de Claude Code, **supprimer** les variables `CADENCE_TEST_*` : aucune session en cours ni à venir de S-29 n'en a besoin. Les remettre, avec les nouvelles valeurs, seulement le jour où une session les demande.

**d.** Recharger les variables, puis fermer tous les autres terminaux ouverts avant cette étape (ils gardent les anciennes valeurs) :

```bash
set -a; . ~/cadence-secrets/pilote.env; set +a
unset CADENCE_AGENT_SIMULE
```

**e.** Révoquer aussitôt les **anciennes** valeurs ; Cadence est arrêté, rien ne s'interrompt :

- GitHub : page de chaque App → « Private keys » → supprimer l'ancienne clé (la plus ancienne des deux) ;
- Mistral : console → supprimer l'ancienne clé ;
- Claude : révoquer l'ancien jeton depuis les réglages du compte claude.ai. L'emplacement exact n'a pas été trouvé dans la documentation (**non vérifié**) ; un jeton de `claude setup-token` reste valable un an s'il n'est pas révoqué.

### 3. Mettre le code et les images à jour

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

### 4. Redémarrer l'infrastructure et lire l'état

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

### 5. Migrer la base et mettre le coffre à jour

```bash
make migrer
$T postgres psql -U cadence -d cadence_pilote3 -Atc "SELECT version_num FROM alembic_version"
```

Attendu : `0012`.

Regarder la colonne `quotas` lue à l'étape 4 pour l'accès `mistral-vibe`. `[]` : rien à faire. Un quota en `usd_cli` ne compte plus les passes Vibe ; le remplacer par une limite mensuelle en jetons, à choisir :

```bash
$T postgres psql -U cadence -d cadence_pilote3 -c "UPDATE acces SET quotas = '[{\"unite\": \"jetons\", \"limite\": \"<nombre de jetons>\", \"fenetre\": \"MOIS\", \"nb\": 1}]' WHERE nom = 'mistral-vibe'"
```

**Coffre.** Les accès enregistrés dans Réglages gardent leur propre copie chiffrée des clés. Cette commande y reporte les nouvelles, lues dans les fichiers de l'étape 2, sans rien afficher d'autre que le nom des accès :

```bash
uv run python - <<'PY'
import asyncio, os, pathlib, shlex
from sqlalchemy import select
from cadence.config import charger_configuration
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.coffre import Coffre
from cadence.persistance.modeles import Acces, Projet

NOMS = {"claude-abonnement": "CADENCE_CLAUDE_CODE_JETON",
        "mistral-studio": "CADENCE_PASSERELLE_CLE_MISTRAL_STUDIO",
        "mistral-vibe": "CADENCE_VIBE_CLE"}
valeurs = {}
for ligne in pathlib.Path(os.environ["CADENCE_PASSERELLE_FICHIER_CLES"]).expanduser().read_text().splitlines():
    nom, egal, valeur = ligne.strip().removeprefix("export ").partition("=")
    if egal and not nom.startswith("#"):
        valeurs[nom] = "".join(shlex.split(valeur))

async def main():
    coffre, moteur = Coffre(os.environ["CADENCE_COFFRE_CLE"]), creer_moteur(charger_configuration())
    async with fabrique_de_sessions(moteur)() as bd, bd.begin():
        lignes = await bd.scalars(select(Acces).join(Projet, Projet.id == Acces.projet_id)
                                  .where(Projet.nom == "Carnet de notes").order_by(Acces.nom))
        for a in lignes:
            nom = NOMS.get(a.nom, "")
            valeur = os.environ.get(nom) or valeurs.get(nom)
            if not valeur or a.secret_ref_id is None:
                print(a.nom, ": à remplacer dans Réglages"); continue
            avant = await coffre.lire(bd, a.organisation_id, a.secret_ref_id)
            if avant == valeur:
                print(a.nom, ": déjà à jour"); continue
            await coffre.ranger(bd, a.organisation_id, a.secret_ref_id, valeur)
            a.verification = a.verifie_le = None
            print(a.nom, ": mise à jour")
    await moteur.dispose()

asyncio.run(main())
PY
```

Attendu : `claude-abonnement` et `mistral-studio` « mise à jour » (« déjà à jour » si la commande est relancée), `mistral-vibe` « déjà à jour » s'il n'a pas été renouvelé. Pour un accès « à remplacer dans Réglages », le faire à l'étape 6 : **Réglages** → accès → **Gérer** → **Remplacer la clé**.

### 6. Démarrer Cadence

Trois terminaux, variables chargées dans chacun :

```bash
uv run python -m cadence.pilotage.worker      # terminal 1, depuis backend/
uv run cadence-api --racine /api              # terminal 2, depuis backend/
VITE_API_URL=/api pnpm dev                    # terminal 3, depuis web/
```

Attendu : « Worker de pilotage démarré (file de tâches pilote-s26-p3). », sans erreur `TMPRL1100`. Ouvrir <http://localhost:5173> et se reconnecter une fois (GitHub, puis second facteur).

Dans **Réglages**, pour `claude-abonnement` et `mistral-studio` : **Gérer** → **Tester la clé**. Si le test échoue, reprendre l'étape 2 pour ce secret avant d'aller plus loin.

### 7. Ouvrir la livraison

1. L'en-tête et la liste des projets disent « Plan exécuté ».
2. Menu **Livraison** → **Préparer la livraison**, puis attendre la fin de la vérification.
3. Selon le résultat :
   - **favorable** : passer à l'étape 8 ;
   - **refusé** (probable si l'agent trouve P1 ou P2) : l'en-tête dit « Défauts trouvés, à vous de choisir » et l'écran « La vérification finale a trouvé N défauts », avec leur liste. Rien n'est encore écrit dans le dépôt ni planifié. Passer à l'étape 8 : **Poser le tag v1.0.0 et essayer** suit l'ordre voulu et garde ces défauts parmi vos retours. (**Corriger d'abord** prépare tout de suite un plan pour ces seuls défauts, sans tag.)
   - **sans résultat** (« Vérification finale interrompue ») : « Relancer la vérification » ou « Continuer sans vérification ».

### 8. Poser le tag et essayer

1. Garder `v1.0.0` ou écrire un autre nom, puis **Poser le tag** (« … et essayer » après un refus). La CI du commit livré doit être verte ; sinon, l'écran dit pourquoi rien n'est posé.
2. Contrôler sur GitHub que le tag est sur le commit affiché.
3. Dans un clone du dépôt bac à sable, lancer `git fetch --tags && git checkout v1.0.0`, suivre l'onglet **Guide de test** et noter chaque point.

### 9. Envoyer les retours

1. Onglet **Retours** → **Ajouter un retour**. Les défauts de la vérification y sont déjà, marqués « Relevé par la vérification finale » ; ils sont modifiables. Saisir ceux de ce tableau qui manquent. La reproduction de chacun est dans `rapports/26-pilote-reel.recette.md`.

| # | Nature | En une phrase | Ce que vous attendez |
| --- | --- | --- | --- |
| P1 | Défaut | Exporter vers le fichier du carnet détruit toutes les notes et annonce un succès | La commande refuse, code 1, et les notes restent intactes |
| P2 | Défaut | Des ajouts simultanés perdent des notes | 20 ajouts lancés ensemble donnent 20 notes |
| P3 | Défaut | Un carnet qui est un lien symbolique est remplacé par un fichier ordinaire | Le fichier visé est mis à jour |
| P4 | Défaut | Trace Python quand le lecteur ferme le tube ou que la sortie refuse un caractère | Arrêt propre ou message en français |
| P5 | Défaut | Certains carnets invalides échappent au message en français | Message en français, code 1 |
| P6 | Défaut | Un texte comme `-x` est refusé avec un message trompeur | Note ajoutée, ou aide claire ; `--` expliqué dans le guide |
| P7 | Amélioration | `ajouter` efface les champs inconnus d'une note | Champs conservés |

2. **Envoyer mes retours**, puis confirmer. `retours-01.md` apparaît dans le dossier `spec/` du dépôt, avec l'origine de chaque retour.
3. **Voir le plan de l'itération** : seulement des sessions ajoutées, numérotées à la suite. L'approuver, ou le rejeter depuis « Escalades » pour revenir à vos essais, avec les mêmes retours, de nouveau modifiables.
4. Les sessions se déroulent comme en passe 5. Si « Aucun modèle disponible » s'affiche, choisir l'accord pour tout le projet.

### 10. Nouveau tag et clôture

1. « Livraison 2 » propose `v1.1.0`, ou `v1.0.1` si tous les retours étaient des défauts. Poser ce tag.
2. Refaire les essais P1 à P7. Vérifier que `v1.0.0` n'a pas bougé.
3. **Valider la livraison**, sans commentaire : l'en-tête dit « Clôturé ». Sans cette action, le projet attend, avec un rappel à 24 h et à 72 h.

### Si quelque chose bloque

| Constat | Que faire |
| --- | --- |
| `TMPRL1100` dans le journal du worker | Arrêter le worker, ne rien terminer dans Temporal, consigner l'erreur entière |
| « Préparer la livraison » est absent | L'écran dit pourquoi ; vérifier l'état lu à l'étape 4 |
| Tag refusé, réponse 403 | Vérifier « Contents : Read and write » sur l'App « Orchestrateur » et les règles du dépôt sur les tags. Si GitHub cite « workflows », le consigner |
| « Vous avez N retours non envoyés », la validation n'aboutit pas | Un commentaire joint à une réponse devient un retour. Onglet **Retours** : le supprimer, puis **Valider la livraison** ; ou l'envoyer, s'il demande un changement |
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

Ne **pas** lancer `make migrer`. Relancer la commande **Coffre** de l'étape 5 (la base restaurée contient les anciennes clés), puis reprendre à l'étape 6. Les secrets remplacés dans les fichiers restent en place. Pour revenir plus tard au code à jour : `git checkout main`, puis l'étape 3.
