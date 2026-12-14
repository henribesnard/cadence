# Rapport de fin de session — [S-11] Écrans branchés : vue d'ensemble et plan

| Champ | Valeur |
| --- | --- |
| Session | `sessions/11-ecrans-vue-plan.md` |
| Type | Développement |
| Date | 2026-12-14 |
| Agent | Claude Code (Opus 5.5) |
| Environnement | `CLOUD` (Docker lancé à la main : `dockerd` en arrière-plan) |
| Secrets utilisés | aucun |
| Branche | `session/11-ecrans-vue-plan` |
| Commit de départ | `cca6aea` (`main`, après ouverture de la passe) |
| Dernier commit | voir la PR |
| PR | #20 |
| Durée approximative | 2 h 30 |

## État à la fin de la session

Terminé et prêt pour la recette.

## Ce qui a été fait

- **Source de données réelle** (`web/src/donnees/api-reelle.ts`) : mêmes opérations que l'API fictive, servies par le client TypeScript généré depuis l'OpenAPI de S-09 (`openapi-fetch`). Un point d'entrée unique (`api.ts`) choisit la source : API réelle si `VITE_API_URL` est défini, maquettes sinon. Interface commune typée (`source.ts`).
- **Conversion testée** (`conversion.ts`) des schémas de l'API vers les types des écrans validés à H05 : projet + réglages (budgets, seuils), sessions + détail (dépendances, jalons, passes, coût cumulé), passes (agent retrouvé par son modèle), défauts, escalades (catégories, contexte en trois lignes, options), événements résumés en français clair.
- **Connexion** (`ecrans/connexion.tsx`, `donnees/connexion.ts`) : GitHub (OAuth 2.0) puis second facteur TOTP, telle que S-09 l'a livrée ; création du secret à la première connexion, messages d'erreur en français, suite de navigation limitée aux chemins internes. **Garde des routes** (`beforeLoad` de TanStack Router) et retour à la connexion sur 401 (cache TanStack Query). Menu du compte : identifiant, rôle, déconnexion.
- **Temps réel** (`temps-reel.ts`) : flux SSE existant (`ouvrirFlux`, reprise native par `Last-Event-ID`), événement ajouté en tête de l'activité récente, invalidation ciblée des requêtes TanStack Query (règle pure testée), invalidations d'une rafale regroupées, tout le projet invalidé à l'ouverture et à chaque reconnexion. Données conservées pendant les relectures : ni squelette ni saut de mise en page.
- **Vue d'ensemble** : escalades ouvertes, avancement et chemin critique, passes en cours avec agent, modèle et durée recalculée en direct, budget, activité récente.
- **Plan** : graphe React Flow + dagre (existant), chemin critique, jalon H1 en losange, filtres, vue liste ; fiche résumée en panneau latéral sur les données réelles (sans les actions de S-12).
- **Écrans des sessions 12 et 13** : en mode API, un écran « arrive bientôt » remplace la maquette au lieu d'afficher des données fictives comme si elles étaient réelles.
- **Backend de test** (`backend/tests/aides/serveur_e2e.py`) : base `cadence_e2e` neuve, migrée, jeu `cadence-demo`, vraie API (identité GitHub et pilote Temporal remplacés par les aides déjà utilisées dans les tests d'intégration de S-09), servie sous la racine `/api`. Commandes `transition` et `passe` qui passent par les **activités du pilotage** (`enregistrer_transition`, `ouvrir_passe`).
- **Tests** : 14 tests Vitest ajoutés (81 au total) ; 24 tests Playwright sur l'API réelle (`pnpm test:e2e:api`, nouveau job CI `web-api`) ; les 59 tests Playwright des maquettes restent verts.
- **Corrections au passage** : clic souris sur un nœud du graphe intercepté par React Flow (nœud ni déplaçable ni sélectionnable → `pointer-events: none`), défaut présent depuis S-10 ; `ouvrirFlux` perdait le chemin de base (`new URL("/projets…", base)`).
- `docs/DESIGN.md` : « À fusionner » en cyan (`etat-info-cyan`) et libellés abrégés, comme décidé à H05 (décisions n° 1 et 2).

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Une transition déclenchée côté serveur apparaît sur la vue d'ensemble et le plan sans rechargement (test Playwright) | ✅ | `e2e-api/2-temps-reel.spec.ts` : transitions et passe écrites par les activités du pilotage ; vue d'ensemble (passe en cours, légende, activité) et plan (badge du nœud, panneau ouvert) mis à jour ; marque `window` conservée (pas de rechargement) ; position du nœud et cadre du graphe identiques au pixel |
| Écrans conformes aux maquettes validées ; écarts listés et justifiés dans la PR | ✅ | Composants et mise en page des maquettes réutilisés ; écarts listés dans la PR et ci-dessous |
| Aucune violation axe-core ; captures clair et sombre jointes | ✅ | `1-ecrans.spec.ts` et `connexion.setup.ts` : axe-core (WCAG 2.2 A/AA) vide sur connexion, second facteur, vue d'ensemble, plan, panneau, écran à venir, en clair et sombre, 1440 et 390 px ; captures en commentaire de la PR |
| CI verte ; rapport poussé ; aucun secret ni détail sensible d'infrastructure | ✅ (CI : voir la PR) | Rapport poussé ; aucun secret (le secret TOTP des tests est généré par une base jetable et masqué dans les captures) |

## Écarts par rapport au prompt de session

1. **Connexion par GitHub OAuth 2.0 puis TOTP, et non OIDC** : la fiche de session dit « OIDC » ; S-09 a livré GitHub OAuth + TOTP. L'écran est branché sur ce qui existe.
2. **Données que l'API ne publie pas encore** (écarts aux maquettes, faute de champ) :
   - consommation du **mois** : la jauge « Ce mois-ci » est masquée (seul le total du projet est publié) ;
   - **coût d'une passe en cours** : affiché « À mesurer » (la passerelle mesure à la clôture) ; la durée, elle, avance en direct ;
   - **phase** d'une session : absente du modèle de données, la vue liste du plan montre une seule liste « Sessions » ;
   - **modèle choisi et sa raison** : la fiche résumée montre le modèle de la dernière passe ;
   - **agent d'une passe** : retrouvé par son modèle dans le registre des agents ;
   - **activité récente** : le journal ne se lit que dans l'ordre croissant ; la page suit les pages jusqu'à la dernière (au plus 20 × 1 000 événements) puis ajoute le flux.
3. **Légende du plan** : elle liste toujours les neuf états (les maquettes ne montraient que les états présents) pour qu'une transition reçue en direct ne fasse pas changer sa hauteur et décaler le graphe (principe 5 de `docs/DESIGN.md`).
4. **Fiche résumée** : sans le bloc « Actions » (relancer, changer de modèle, abandonner), qui relève de S-12 ; le lien « Ouvrir la fiche complète » n'est pas proposé.
5. **Écrans hors périmètre en mode API** : écran « arrive bientôt » ; les boutons « Répondre » mènent à cet écran jusqu'à S-12.
6. **Cadrage du graphe** (réserve D1 de S-10) : marge de cadrage portée à 12 % ; l'amélioration pour les grands plans reste à faire.

## Non vérifié / hypothèses

- Parcours réel avec GitHub : non joué (pas d'application OAuth de test) ; la redirection vers GitHub est celle de S-09, l'écran ne fait que naviguer vers `/api/auth/connexion`.
- Production derrière Caddy (S-27) : l'interface suppose l'API servie sous `/api` (préfixe retiré par le relais, `root_path=/api` côté uvicorn), comme le fait `vite preview` ici ; la configuration de Caddy n'existe pas encore.
- `otpauth` 9.6.0 (dépendance de développement, tests seulement) : version et licence MIT vérifiées sur le registre npm.
- Tests instables connus de `main` (`test_budgets::test_plafond_total…`, `test_bac_a_sable::test_scenario_depassement_de_memoire`) : non touchés.

## Problèmes rencontrés

- uv 0.11 installé dans le conteneur : uv 0.13.13 installé dans un environnement virtuel temporaire.
- Le démon Docker ne tournait pas : `dockerd` lancé en arrière-plan.
- Starlette ne retire pas `root_path` du chemin : le relais de Vite retire le préfixe `/api`.

## Prochaine étape

Lancer la recette dans une nouvelle session :

> Récupère la branche de la PR #20 (`git fetch origin && git checkout session/11-ecrans-vue-plan && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/11-ecrans-vue-plan.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/11-ecrans-vue-plan.recette.md`, et fusionne la PR si tu la valides.

---

# Correction n° 1

| Champ | Valeur |
| --- | --- |
| Type | Correction n° 1 (recette n° 1 REFUSÉE, `rapports/11-ecrans-vue-plan.recette.md`) |
| Date | 2026-12-14 |
| Agent | Claude Code (Opus 5.5) |
| Environnement | `CLOUD` (Docker lancé à la main) |
| Secrets utilisés | aucun |
| Commit de départ | `33b514c` (rapport de recette n° 1) |
| PR | #20 |

## État à la fin de la passe

Terminé et prêt pour la recette n° 2 : D1 corrigé et couvert par des tests Playwright qui arrêtent puis relancent réellement l'API ; R1, R3 et R4 traitées ; R2, R5 et R6 justifiées en suites.

## D1 — API injoignable (bloquant)

Tout repose sur les mécanismes existants de TanStack Query et de TanStack Router, sans boucle de relance écrite à la main :

- **`onlineManager` de TanStack Query** (`web/src/donnees/serveur.ts`) : une requête, une action ou le flux SSE qui échoue faute de réponse (`estInjoignable` : coupure réseau, ou 502, 503, 504 d'un relais) passe l'application hors ligne. TanStack Query suspend alors les lectures ; au retour, il relit les requêtes affichées (`refetchOnReconnect`).
- **Sonde `GET /sante`**, une requête TanStack Query (`refetchInterval` : 10 s en ligne, 3 s hors ligne). Elle détecte l'arrêt de l'API même quand le relais garde ouvert un flux SSE devenu muet (constaté avec Vite), et elle remet l'application en ligne au retour de l'API.
- **Bandeau** (`web/src/coquille/etat-serveur.tsx`) : « Connexion au serveur perdue. Reconnexion en cours… Les informations affichées peuvent ne plus être à jour. », puis « Connexion rétablie » pendant 4 s. Il est discret (en bas de l'écran, jetons `etat-alerte` et `etat-succes`), annoncé par `role="status"`, ne prend pas le focus et ne repose pas sur la couleur seule (icône et texte).
- **Flux SSE** : il est rouvert à chaque retour en ligne. Le navigateur l'abandonne quand le relais répond 502, et un relais peut aussi le garder ouvert sans API derrière. La réouverture invalide tout le projet : rien n'est perdu entre-temps.
- **TanStack Router** : `errorComponent` à la racine et `defaultErrorComponent` pour chaque route (`web/src/ecrans/erreur-route.tsx`), en français. L'écran s'intitule « Cadence ne répond pas » (ou « Une erreur est survenue ») et propose un bouton « Réessayer » (`router.invalidate`). Il se rétablit seul quand la sonde retrouve l'API. `defaultPendingComponent` affiche « Chargement de Cadence… ». La garde (`exigerConnexion`) signale l'injoignabilité. Sa requête n'est jamais suspendue hors ligne (`networkMode: "always"`, sans relance) : sinon la garde attendrait sans fin.
- **Tests** : `web/e2e-api/3-coupure.spec.ts`, avec une vraie coupure de l'API par `pkill`, puis sa relance sur la même base :
  - page ouverte : bandeau, axe-core en clair et en sombre, retour, « Connexion rétablie », puis une transition côté serveur reçue en direct, sans rechargement ;
  - rechargement avec l'API arrêtée : écran en français, sans « Something went wrong », axe-core ; « Réessayer » sans plantage ; reprise d'elle-même au retour de l'API.
  
  Tests unitaires pour `estInjoignable`, l'`onlineManager` et le bandeau.

## Réserves

| Réserve | Suite donnée |
| --- | --- |
| R1 : le test « escalade créée côté serveur » ne crée pas d'escalade | **Traitée** : nouvelle commande `serveur_e2e escalade`, qui passe par l'activité `creer_escalade` du pilotage. Le test vérifie « Ce qui vous attend » et le badge « 2 en attente » |
| R2 : « Répondre » mène à l'écran à venir | **Suite** : l'écran de réponse est le périmètre de S-12. Masquer le bouton retirerait l'action principale validée à H05 |
| R3 : « session 12 » à l'écran | **Traitée** : « Il sera disponible dans une prochaine version de Cadence. » |
| R4 : l'agent affiché est le fournisseur (`fictif-a`) | **Traitée** : libellé tiré de l'adaptateur, celui que nomme `passe.lancee` (« Agent simulé », « Moteur neutre », « CLI sur abonnement ») |
| R5 : une requête par session | **Suite** : modification de l'API (sessions avec dépendances en un appel), hors périmètre |
| R6 : Temporal et GitHub remplacés dans la pile de test | **Suite** : accepté par la recette ; parcours réel en S-24 |

## Tests

- Vitest : 84/84.
- Playwright maquettes : 59/59.
- Playwright API réelle : 26/26, dont les 2 nouveaux tests de coupure, rejoués trois fois sans échec.
- lint, typage, ruff et mypy propres.

## Non vérifié / hypothèses

- Le comportement de Caddy (S-27) quand l'API est arrêtée est supposé être une réponse 502, comme Vite. La sonde couvre aussi le cas d'un flux laissé ouvert.
- La sonde ajoute une requête `GET /sante` toutes les 10 s par onglet ouvert : charge négligeable.
