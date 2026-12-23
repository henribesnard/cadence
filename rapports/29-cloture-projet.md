# Rapport de fin de session — [S-29] Clôture d'un projet : tag, guide de test, retours et itérations

| Champ | Valeur |
| --- | --- |
| Session | `sessions/29-cloture-projet.md` |
| Type | Développement |
| Date | 2026-12-23 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker) |
| Secrets utilisés | aucun (voir « Problèmes rencontrés » : des valeurs d'essai présentes dans l'environnement ont été affichées) |
| Branche | `session/29-cloture-projet` |
| Commit de départ | `4bac571` |
| PR | #41 |

## État à la fin de la session

Correction n° 1 terminée après une recette refusée : voir « Correction n° 1 » ci-dessous. Les sections qui la précèdent décrivent la première passe. La procédure pour le poste du porteur est à la fin de ce rapport.

## Ce qui a été fait

- **Un projet dont le plan est exécuté n'est plus dit « en cours »**, dans l'en-tête, la vue d'ensemble et la liste des projets. L'interrupteur de pause disparaît quand il n'y a rien à lancer.
- **Écran « Livraison »** (`g` puis `l`) : étapes, action attendue, guide de test, retours, rapport.
- **`ClotureWorkflow`** : vérification finale sur `main`, nom de version, essais, validation ou itération. `ProjetWorkflow` le démarre à sa fin ; pour un projet déjà terminé, le bouton « Préparer la livraison » démarre le même.
- **Tag** : nom proposé, contrôlé, posé après accord, avec CI verte, sur le commit livré. Le client GitHub ne sait ni déplacer ni supprimer un tag.
- **Guide de test** écrit par l'agent de la vérification finale. Une session livrée qu'il oublie reçoit un point tiré mot pour mot de ses critères, et l'écran le dit.
- **Itération** : les retours sont écrits dans `retours-NN.md`, dans la spécification, puis la planification différentielle existante prend le relais.
- **Migration 0012** : tables `cloture` et `retour`, états de projet, type de passe `RECETTE_FINALE`.
- **Documentation** : ADR 0022, `docs/DESIGN.md`, `docs/GITHUB-APPS.md`, `docs/DEVELOPPEMENT.md`, `web/README.md`.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Un projet entièrement exécuté n'est plus « en cours » | ✅ | `web/e2e/livraison.spec.ts` (« nulle part »), `lib/livraison.test.ts`, parcours sur la pile réelle |
| Tag choisi posé sur le bon commit, une seule fois | ✅ | `test_tag_refuse_puis_pose_une_seule_fois`, `test_tag_cree_une_seule_fois_jamais_deplace`, `test_tag_reponse_perdue_apres_la_creation` |
| Guide couvrant chaque fonctionnalité livrée | ✅ | `test_guide_complete_par_les_criteres_du_plan`, `bout_en_bout/test_cloture.py` (sessions du guide = sessions fusionnées) |
| Un retour donne une itération approuvée, puis une nouvelle clôture | ✅ | `test_du_plan_execute_a_la_cloture_avec_une_iteration` (défauts P1 à P7), `bout_en_bout/test_cloture.py`, parcours Playwright sur la pile réelle |
| Un projet terminé avant cette session entre en clôture | ✅ | `test_projet_deja_termine.py` : base et historiques produits par le code de `main` d'avant, projet non recréé, sessions inchangées |
| CI verte et rapport poussé | voir la PR | |

Autres points de la recette :

| Point | Essai |
| --- | --- |
| Plan d'itération rejeté : retour à l'attente | `test_plan_d_iteration_rejete_puis_validation` |
| Silence du porteur | `test_le_silence_ne_decide_rien` |
| Worker redémarré pendant l'attente | `test_redemarrage_du_worker_pendant_l_attente`, `bout_en_bout/test_cloture.py` |
| Vérification finale refusée ou en échec | `test_recette_finale_refusee_devient_une_iteration`, `test_recette_finale_en_echec_demande_au_porteur` |
| `main` avance entre la proposition et l'accord | `test_ci_du_commit_livre_et_non_de_la_tete`, `test_repartir_du_code_actuel` |
| Rejeu des historiques d'avant la session | `test_rejeu_historiques.py`, dont un projet terminé |

## Commandes exécutées

| Commande | Résultat |
| --- | --- |
| `ruff`, `mypy` (294 fichiers) | sans erreur |
| Tests unitaires et d'architecture | 1 536 passés |
| Intégration (API, base, contrôles, pilotage), par lots | passés ; `test_base_de_donnees.py` attendait la migration 0011, corrigé en 0012 puis passé |
| Bout en bout : scénarios et clôture | 8 passés |
| Web : lint, typage, Vitest | sans erreur, 196 passés |
| `test:e2e` / `test:e2e:api` / `test:e2e:bout-en-bout` | 98 / 83 / 3 passés |
| Tests qui construisent des images Docker (`bac_a_sable`, `cli_abonnement`, `moteur_neutre`, `test_succes.py`) | non rejoués ici (construction impossible dans ce conteneur) : vérifiés par la CI |

Tests existants modifiés, sans en affaiblir : numéro de la dernière migration ; `test_projet_jouet.py` compte à part la question « Livraison », désormais ouverte en fin de projet, et vérifie toujours exactement les autres escalades.

## Permission GitHub pour un tag

Vérifié dans la documentation de GitHub le 2026-12-22 : `POST /repos/{owner}/{repo}/git/refs` demande « Contents » en écriture. L'App « Orchestrateur » l'a déjà. **Aucune permission à ajouter.**

## Écarts par rapport au prompt de session

- La recette finale porte sur le **commit** de `main` relevé à l'ouverture de la livraison, et non sur une tête qui bouge : c'est ce commit que le tag marque.
- Si aucun modèle étranger au développement n'est disponible, un modèle du catalogue fait la vérification finale et le rapport de livraison le dit. RG-02 porte sur une session, et chacune a déjà eu sa recette indépendante.

## Non vérifié / hypothèses

- Création d'un tag sur un dépôt GitHub réel, et cas où GitHub exigerait la permission « Workflows », que sa documentation cite aussi pour cette route.
- Qualité du guide écrit par un vrai agent : les essais utilisent des agents simulés.
- Base et historiques réels du porteur : l'état a été reproduit avec le code de `main`.
- Dans la procédure ci-dessous : connexion GitHub, terminaison TLS et passes réelles. La sauvegarde, sa restauration et les requêtes de lecture ont été essayées ici.

## Problèmes rencontrés

- **Valeurs secrètes affichées dans la session.** Une commande mal écrite a affiché l'environnement du conteneur dans la transcription de cette session. Rien n'est parti dans le dépôt ni sur GitHub. Par prudence, renouveler : `CADENCE_TEST_CLAUDE_OAUTH_TOKEN`, `CADENCE_TEST_GH_APP_PRIVATE_KEY`, `CADENCE_TEST_GH_ORCH_APP_PRIVATE_KEY`, `CADENCE_TEST_GH_WEBHOOK_SECRET`, `CADENCE_TEST_MISTRAL_STUDIO_KEY`.

## Suites proposées

1. Une fin de projet peut n'être remarquée qu'au contrôle périodique suivant (5 minutes au plus) si le signal arrive pendant un tour de `ProjetWorkflow`. Comportement antérieur, sans perte.
2. Rouvrir un projet clôturé depuis l'interface (aujourd'hui : modifier la spécification).
3. Régler les quotas d'un abonnement depuis l'interface : ils ne le sont que par l'API à la création, ou en base.
4. Retirer `retours-NN.md` de la spécification quand le porteur rejette le plan puis valide sans rien renvoyer.

## Prochaine étape

Recette de #41 dans une nouvelle session `CLOUD`, puis essai par le porteur avec la procédure ci-dessous.

---

## Correction n° 1

Après la recette n° 1 (`REFUSÉE`), le 2026-12-23. Environnement `CLOUD`, aucun secret utilisé : les variables `CADENCE_TEST_*` ont été retirées des commandes. Commit de départ : `ca3a9f5` ; commits `2b26f95`, `56c2ef6`, puis celui de ce rapport.

| # | Correction | Essai |
| --- | --- | --- |
| D1 | Un refus ne lance plus rien. La question propose « Poser le tag … et essayer » ou « Corriger d'abord », avec la liste des défauts et l'effet de chaque choix. Rapport, guide et retours ne sont écrits sur `main` qu'après la réponse. Les défauts trouvés partent avec les retours du porteur, chacun avec son origine ; seules les demandes du porteur priment sur la spécification. Une étape qui n'a pas eu lieu est dite telle, jamais « faite ». | `test_recette_finale_refusee_corriger_d_abord`, `test_recette_finale_refusee_poser_le_tag_et_essayer`, `test_le_silence_ne_decide_rien` (dix jours sans réponse après un refus), `lib/livraison.test.ts`, `e2e/livraison.spec.ts` ; le parcours complet sur la pile réelle commence désormais par un refus |
| D2 | Chaque critère bloquant non atteint devient un défaut, avec sa preuve, au rapport et parmi les retours. | `test_refus_motive_par_un_critere_bloquant_sans_defaut` |
| D3 | Le commentaire joint à une réponse devient toujours un retour, quelle que soit l'option. Joint à une validation, il la suspend jusqu'à ce qu'il soit envoyé ou supprimé. | `test_recette_finale_refusee_poser_le_tag_et_essayer` |
| D4 | La vue d'ensemble et l'en-tête disent qu'une réponse est attendue. L'API expose `cloture_question` et `cloture_refusee` sur le projet. | `test_projet_dit_ce_que_la_livraison_attend`, `e2e/livraison.spec.ts` |
| D5 | Une seule réponse part, même en double clic. | Double clic dans `e2e/livraison.spec.ts` et sur la pile réelle |
| D6 | Cause trouvée, voir ci-dessous. | 14 passages simultanés sur 14 |
| D7 | Procédure reprise ci-dessous. | Sauvegarde et restauration essayées en recette ; remplacement des secrets essayé ici avec des valeurs factices |

### Tests instables

- **`test_recette_finale_en_echec_demande_au_porteur`** : échec reproduit sous charge (5 sur 10, puis 6 sur 14). Le réglage d'essai armait un tour de garde d'une seconde. Quand un signal l'annule à l'instant où il expire, le serveur Temporal **de test** rejette la tâche (« invalid history builder state for action ») et le workflow ne repart plus : c'est l'état lu dans les historiques bloqués. Le tour de garde des essais passe à 15 s et l'attente qui couvre tout un plan est bornée à 120 s. Assertions inchangées. Ce rejet n'a jamais été vu sur un vrai serveur Temporal.
- **`e2e-api/3-coupure`** : l'échec de la recette **n'a pas été reproduit** en 9 passages sous charge ; sa cause reste une hypothèse (un processus de l'API en cours de démarrage échappe à un signal d'arrêt unique). L'arrêt est maintenant redemandé jusqu'à ce que l'API reste muette deux fois de suite, avec une borne de 30 s, sur une connexion neuve à chaque contrôle.

### Reporté

- **`retours-NN.md` reste dans la spécification** si le porteur rejette le plan puis valide sans rien renvoyer. Il n'est désormais écrit qu'avec son accord, et un constat d'agent n'y prime plus sur la spécification. Le retirer à la clôture créerait une nouvelle version de la spécification, donc une planification sur un projet clos : à traiter à part.

### Commandes exécutées

| Commande | Résultat |
| --- | --- |
| `ruff`, `mypy` (294 fichiers) | sans erreur |
| Tests unitaires et d'architecture | 1 537 passés |
| Intégration : API et contrôles / pilotage | 91 / 158 passés |
| `tests/bout_en_bout` (clôture et scénarios) | 8 passés |
| Web : lint, typage, Vitest | sans erreur, 199 passés |
| `test:e2e` / `test:e2e:api` / `test:e2e:bout-en-bout` | 114 / 83 / 3 passés |
| Suites qui construisent des images Docker | non rejouées ici : vérifiées par la CI |

### Non vérifié

Inchangé : tag sur un dépôt GitHub réel, guide écrit par un vrai agent, données réelles du porteur. Les pages de renouvellement des secrets chez les fournisseurs n'ont pas été ouvertes.

---

## Procédure pour le poste du porteur

À suivre du début à la fin, **une fois #41 recettée et fusionnée**. Version unique et complète : elle remplace celle du rapport de recette. Elle part du poste laissé à la fin de la passe 5 (code de #39) et comprend les étapes de #40.

Commandes en Bash. N'afficher aucun secret : ni `set -x`, ni `env`, ni `printenv`, ni `docker inspect`, ni `docker compose config`. Ne pas recréer le projet, ne pas terminer un workflow dans Temporal, ne pas lancer `docker compose down -v`.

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

Leurs valeurs ont été affichées dans une session de développement. Les fichiers visés sont `~/cadence-secrets/pilote.env`, les autres fichiers de ce dossier et le fichier des clés de la passerelle, désigné par `CADENCE_PASSERELLE_FICHIER_CLES`.

**a.** Dans le terminal de l'étape 1, coller ces fonctions. La saisie est masquée et aucune valeur n'est affichée ; seuls les noms des fichiers modifiés le sont.

```bash
remplacer() {  # remplacer NOM… : saisie masquée, dans chaque fichier qui définit ces noms
  local valeur; read -rsp "Nouvelle valeur pour $* : " valeur; echo
  printf '%s' "$valeur" | ecrire_secret "$@"
}
remplacer_cle() {  # remplacer_cle FICHIER.pem NOM… : clé privée, en base64 sur une ligne
  local pem=$1; shift
  base64 < "$pem" | tr -d '\n' | ecrire_secret "$@"
}
ecrire_secret() {
  python3 -c '
import os, pathlib, re, shlex, sys
valeur, noms = sys.stdin.read().strip(), sys.argv[1:]
if not valeur: sys.exit("valeur vide : rien n a été changé")
fichiers = {p.resolve() for p in (pathlib.Path.home() / "cadence-secrets").iterdir() if p.is_file()}
cles = os.environ.get("CADENCE_PASSERELLE_FICHIER_CLES")
if cles: fichiers.add(pathlib.Path(cles).expanduser().resolve())
total = 0
for p in sorted(fichiers):
    try: texte = p.read_text()
    except (UnicodeDecodeError, FileNotFoundError): continue
    motif = r"(?m)^((?:export )?(?:%s)=).*$" % "|".join(map(re.escape, noms))
    neuf, n = re.subn(motif, lambda m: m[1] + shlex.quote(valeur), texte)
    if n:
        tmp = p.with_name(p.name + ".nouveau")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f: f.write(neuf)
        os.replace(tmp, p); total += n; print("remplacée dans", p.name, ":", n)
if not total: sys.exit("nom introuvable : rien n a été changé")
' "$@"
}
```

**b.** Créer chaque nouvelle valeur, puis la remplacer. Un nom absent des fichiers est ignoré.

| Secret | Où le créer | Commande |
| --- | --- | --- |
| Jeton Claude Code | `claude setup-token` | `remplacer CADENCE_TEST_CLAUDE_OAUTH_TOKEN CADENCE_CLAUDE_CODE_JETON` |
| Clé Mistral **Studio** (pas la clé Vibe) | Console Mistral | `remplacer CADENCE_TEST_MISTRAL_STUDIO_KEY CADENCE_PASSERELLE_CLE_MISTRAL_STUDIO` |
| Clé de l'App « Orchestrateur » | Page de l'App → **Generate a private key** | `remplacer_cle <fichier.pem> CADENCE_TEST_GH_ORCH_APP_PRIVATE_KEY CADENCE_GITHUB_ORCH_PRIVATE_KEY` |
| Clé de l'App « Agents » | Page de l'App → **Generate a private key** | `remplacer_cle <fichier.pem> CADENCE_TEST_GH_APP_PRIVATE_KEY CADENCE_GITHUB_AGENTS_PRIVATE_KEY` |
| Secret des webhooks | Valeur longue au hasard ; la même sur la page de l'App si son webhook est actif | `remplacer CADENCE_TEST_GH_WEBHOOK_SECRET CADENCE_GITHUB_WEBHOOK_SECRET` |

Supprimer ensuite les deux fichiers `.pem`. Remplacer aussi les variables `CADENCE_TEST_*` de l'environnement cloud qui les porte.

**c.** Recharger les variables dans ce terminal (`set -a; . ~/cadence-secrets/pilote.env; set +a; unset CADENCE_AGENT_SIMULE`).

**d.** Révoquer aussitôt les **anciennes** valeurs : supprimer les anciennes clés chez GitHub et Mistral, et l'ancien jeton Claude. Cadence est arrêté : rien ne s'interrompt.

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

### 5. Migrer la base

```bash
make migrer
$T postgres psql -U cadence -d cadence_pilote3 -Atc "SELECT version_num FROM alembic_version"
```

Attendu : `0012`.

Regarder la colonne `quotas` lue à l'étape 4 pour l'accès Vibe. `[]` : rien à faire. Un quota en `usd_cli` ne compte plus les passes Vibe ; le remplacer par une limite mensuelle en jetons, à choisir :

```bash
$T postgres psql -U cadence -d cadence_pilote3 -c "UPDATE acces SET quotas = '[{\"unite\": \"jetons\", \"limite\": \"<nombre de jetons>\", \"fenetre\": \"MOIS\", \"nb\": 1}]' WHERE nom = '<nom de l''accès Vibe>'"
```

### 6. Démarrer Cadence

Trois terminaux, variables chargées dans chacun :

```bash
uv run python -m cadence.pilotage.worker      # terminal 1, depuis backend/
uv run cadence-api --racine /api              # terminal 2, depuis backend/
VITE_API_URL=/api pnpm dev                    # terminal 3, depuis web/
```

Attendu : « Worker de pilotage démarré (file de tâches pilote-s26-p3). », sans erreur `TMPRL1100`. Ouvrir <http://localhost:5173> et se reconnecter une fois (GitHub, puis second facteur).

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
3. **Valider la livraison** : l'en-tête dit « Clôturé ». Sans cette action, le projet attend, avec un rappel à 24 h et à 72 h.

### Si quelque chose bloque

| Constat | Que faire |
| --- | --- |
| `TMPRL1100` dans le journal du worker | Arrêter le worker, ne rien terminer dans Temporal, consigner l'erreur entière |
| « Préparer la livraison » est absent | L'écran dit pourquoi ; vérifier l'état lu à l'étape 4 |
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

Ne **pas** lancer `make migrer`. Reprendre à l'étape 6 ; les secrets remplacés restent en place. Pour revenir plus tard au code à jour : `git checkout main`, puis l'étape 3.
