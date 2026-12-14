# Rapport de recette — [S-11] Écrans branchés : vue d'ensemble et plan

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/11-ecrans-vue-plan.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-14 |
| Agent | Claude Code, session distincte de celle du développement |
| Environnement | `CLOUD` (Docker lancé à la main : `dockerd` en arrière-plan) |
| Secrets utilisés | aucun |
| Branche | `session/11-ecrans-vue-plan` |
| PR | #20 |
| Commit recetté | `f6c472b` (dernier commit de code de la PR) |
| Durée approximative | 1 h 30 |
| **Verdict** | **`REFUSÉE`** |

## État à la fin de la session

Recette REFUSÉE : un défaut bloquant (D1). Quand l'API ne répond pas, l'interface n'affiche aucun bandeau de reconnexion. Au chargement, elle tombe sur la page d'erreur brute de TanStack Router, en anglais (« Something went wrong! »), et cette page ne se rétablit pas quand l'API revient. Le reste est conforme : critère clé du temps réel, axe-core, fidélité aux maquettes et CI.

## Commandes rejouées

Toutes les commandes partent d'une copie neuve de la branche (`f6c472b`), avec uv 0.13.13 installé dans un venv temporaire (l'image cloud fournit 0.11).

```bash
cd backend && uv sync --frozen && make infra-up && make migrer   # PostgreSQL, Temporal, Mailpit sains
uv run ruff check . && uv run ruff format --check .               # propre (249 fichiers)
uv run mypy                                                       # 188 fichiers, aucune erreur
uv run lint-imports                                               # 1 contrat tenu
uv run pytest --ignore=tests/integration/bac_a_sable              # voir « Suite backend » ci-dessous
cd ../web && pnpm install --frozen-lockfile
pnpm lint && pnpm typecheck                                       # propres
pnpm test                                                         # Vitest 81/81
pnpm build                                                        # OK
PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers pnpm test:e2e --trace off      # maquettes 59/59
PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers pnpm test:e2e:api --trace off  # API réelle 24/24 (1,5 min)
```

Essais à la main (script Playwright de la recette, hors dépôt). Ils tournent contre le backend de test de la PR (`aides.serveur_e2e preparer` puis `servir --port 8021`) et le build `VITE_API_URL=/api` servi par `vite preview` :

- captures clair et sombre à 1440 px : connexion, second facteur, vue d'ensemble, plan, panneau, écrans « à venir » ; vue d'ensemble et plan aussi à 390 px ;
- axe-core (WCAG 2.0, 2.1 et 2.2, niveaux A et AA) sur chacun de ces écrans : **0 violation sur 22 analyses** ;
- transitions côté serveur (`serveur_e2e transition|passe`) avec la vue d'ensemble et le plan ouverts dans deux onglets ;
- coupure de l'API (arrêt du processus), navigation, rechargement, puis redémarrage de l'API.

**Suite backend** (la PR n'y ajoute qu'un nouvel utilitaire de test, `tests/aides/serveur_e2e.py`, sans modifier de code applicatif) :

- tests unitaires (hors `tests/integration`) : **1031 réussis**, 0 échec ;
- `tests/integration/api` (vraie base) : **51 réussis**, 0 échec ;
- `tests/integration/pilotage`, `controles` et `bac_a_sable` n'ont pas pu être rejoués de façon concluante dans ce conteneur. Il manque gitleaks et osv-scanner, et les workflows Temporal échouent (« No completion event found ») après un redémarrage du worker de la session qui a relancé l'infrastructure. Ces tests ne portent pas sur le code de la PR et sont verts dans le job CI `integration` sur `f6c472b`.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 09 (#18) et 10 (#5) fusionnées ; H05 levé le 2026-12-07 |
| Périmètre respecté | ✅ | interface, backend de test (`tests/aides`), CI, docs ; pas de code applicatif backend modifié |
| CI verte, tests rejoués | ✅ | CI 7/7 verte sur `f6c472b` (dont le nouveau job `web-api`) ; tests rejoués en local (voir plus haut) |
| Aucun test désactivé | ✅ | aucun `skip`, `only` ni suppression dans le diff |
| Aucun secret | ✅ | gitleaks vert ; recherche manuelle (`KEY`, `SECRET`, `TOKEN`, `PASSWORD`, `BEGIN PRIVATE`) : rien. Le secret TOTP des tests est masqué sur les captures |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | jeu `cadence-demo` fictif ; `otpauth` 9.6.0 sous licence MIT |
| Éléments « non vérifié » listés | ✅ | vrai GitHub, Caddy `/api` (S-27), tests instables de `main` |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie pas `ROADMAP.md` | ✅ | passe 1 de développement consignée ; ni `ROADMAP.md` ni le bloc d'état du `README.md` touchés |
| Aucun détail sensible d'infrastructure | ✅ | seulement `127.0.0.1` et des ports locaux |
| Écrans conformes à `docs/DESIGN.md` | ❌ | conformes sur le cas nominal ; état d'erreur et de reconnexion non conçu (D1) |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Lancer la pile et le projet jouet simulé ; observer la vue d'ensemble et le plan en direct | oui | ✅ (avec réserve R6) | Vraie API, vrai PostgreSQL, `LISTEN/NOTIFY` réel ; écritures faites par les activités du pilotage (`enregistrer_transition`, `ouvrir_passe`). Session 07 Planifiée → En développement → En recette, session 06 → En développement, passe lancée : la vue d'ensemble se met à jour **27 à 28 ms** après la fin de la commande serveur, le plan en **111 à 198 ms**. Marque `window` conservée, donc pas de rechargement. Les compteurs d'avancement suivent chaque transition (relevés 3 s après chacune) |
| 2 | Comparer aux maquettes validées | oui | ✅ | Mêmes captures que les maquettes (`web/captures/*`) en clair et en sombre : disposition, composants, couleurs d'état, chemin critique et panneau sont identiques. Les écarts annoncés sont jugés plus bas |
| 3 | Chaque critère d'acceptation de `sessions/11-ecrans-vue-plan.md`, vérifié par la recette | oui | ✅ | Voir le tableau suivant |
| E | Essai négatif : couper l'API → bandeau de reconnexion, puis reprise automatique | oui (fichier de recette) | ❌ | **D1** |

### Critères d'acceptation de la session

| Critère | Résultat | Preuve |
| --- | --- | --- |
| Une transition côté serveur apparaît sur la vue d'ensemble et le plan sans rechargement (test Playwright) | ✅ | `e2e-api/2-temps-reel.spec.ts` rejoué en vert. Essai à la main avec deux onglets (mesures plus haut). Nœud et cadre du graphe identiques au pixel, aucun squelette |
| Écrans conformes aux maquettes ; écarts listés et justifiés | ✅ | Écarts 1 à 7 de la PR, jugés ci-dessous |
| Aucune violation axe-core ; captures clair et sombre | ✅ | 16 analyses du test et 22 de la recette (dont les écrans « à venir » Sessions, Réglages et Coûts, non couverts par le test) : 0 violation. Captures jointes à la PR |
| CI verte ; rapport poussé ; aucun secret ni détail d'infrastructure | ✅ | CI 7/7 ; `rapports/11-ecrans-vue-plan.md` présent |

### Jugement des écarts annoncés

| Écart | Jugement |
| --- | --- |
| Connexion GitHub puis TOTP au lieu d'OIDC | **Accepté.** C'est ce que S-09 a livré et ce que l'API sait faire. La garde des routes conserve la page demandée (`/connexion?suite=%2Fplan`). Les refus (GitHub, compte hors liste) sont expliqués en français |
| Champs absents de l'API : coût du mois, coût d'une passe en cours, phase, modèle choisi | **Accepté : l'interface reste honnête.** Rien n'est inventé. La jauge « Ce mois-ci » est retirée et seul « Total du projet » est affiché. Le coût d'une passe en cours s'affiche « À mesurer » ; sa durée avance toutes les 15 s, sans appel à l'API. La fiche indique « Choisi automatiquement au lancement de la première passe » tant qu'aucun modèle n'est connu. Une seule liste « Sessions » remplace les phases. Suggestion de confort : une infobulle sur « À mesurer » (« mesuré à la fin de la passe ») |
| Légende du plan fixe (9 états) | **Accepté.** Une transition reçue en direct ne décale donc pas le graphe (principe 5 de `DESIGN.md`). À 390 px, la légende passe sur 4 lignes sans débordement |
| Écrans de S-12 et S-13 affichés « à venir » | **Accepté.** C'est plus honnête que des données fictives présentées comme réelles. L'état vide est propre, avec deux boutons de sortie. Réserves R2 et R3 |

## Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| D1 | **bloquant** | Aucun état « API injoignable » : pas de bandeau de reconnexion, et une page d'erreur brute en anglais, sans reprise, si l'API ne répond pas au chargement. Cause : `exigerConnexion` (`web/src/routeur.tsx`) appelle `etatConnexion()`, qui lève `ErreurApi("Le serveur de Cadence ne répond pas.")`. Aucune route ne déclare d'`errorComponent`, donc TanStack Router affiche son composant par défaut. Le flux SSE (`temps-reel.ts`) ne remonte pas non plus son état (erreur ou reconnexion) | (a) Ouvrir la vue d'ensemble, arrêter le processus de l'API, attendre 8 s. (b) Recharger la page (F5) avec l'API arrêtée. (c) Redémarrer l'API et attendre 15 s | (a) Un bandeau en français (« Connexion perdue, reconnexion… »), comme le demande l'essai négatif du fichier de recette. (b) Un écran d'erreur conçu selon `DESIGN.md`, comme l'état « erreur : message et bouton Réessayer » des maquettes. (c) Reprise automatique | (a) Aucun bandeau : la page reste figée sur « Projet en cours », sans signe que les données ne sont plus à jour. Le flux SSE reprend bien seul au retour de l'API (événement suivant reçu, page non rechargée), mais rien ne le signale. (b) « Something went wrong! [Show Error] » en anglais, sans la coquille de l'application. (c) Cette page reste affichée : pas de reprise. Le même cas se produit en naviguant, une fois passée la minute de cache de l'état de connexion (`staleTime: 60_000`) |

## Réserves et suites proposées

Ce sont des défauts mineurs. Seuls, ils n'auraient pas empêché la fusion.

- **R1** : le test `2-temps-reel.spec.ts` « l'escalade créée côté serveur et la pause suivent le flux » ne crée pas d'escalade : il teste seulement la pause. Il faut le renommer ou ajouter un `escalade.creee` côté serveur.
- **R2** : les boutons « Répondre » et « Répondre à la plus urgente » mènent à l'écran « à venir ». Acceptable jusqu'à S-12, mais c'est une impasse pour le porteur.
- **R3** : le texte de l'écran « à venir » parle de la « session 12 », un vocabulaire interne au développement de Cadence. Préférer « Cet écran sera disponible dans une prochaine version ».
- **R4** : la ligne d'une passe en cours affiche `fictif-a` comme agent, alors que la passe a été ouverte avec l'agent `simule`. `fictif-a` est le fournisseur du modèle dans le jeu de démonstration, retrouvé à partir du modèle (écart 2 de la PR). Il faudra afficher le vrai agent quand l'API le publiera.
- **R5** : une requête par session pour le détail (`details-sessions`). L'API devrait publier les sessions avec leurs dépendances en un appel (suite déjà proposée dans la PR).
- **R6** : « pile complète » jouée avec la vraie API, la vraie base et les activités réelles du pilotage. Temporal (`FauxPilote`) et GitHub (`FausseIdentite`) sont remplacés, comme dans les tests d'intégration de S-09 : sans application OAuth de test, le vrai parcours de connexion est impossible. Accepté pour cette session ; le parcours avec le projet jouet sous Temporal réel relève de S-24.
- Suites de la PR reprises : champs d'API manquants, coût en direct, cadrage des grands plans, Caddy `/api` (S-27), suppression de la branche `captures/11-ecrans-vue-plan` après fusion.

## Problèmes rencontrés

- L'image cloud fournit uv 0.11.32 alors que le projet exige `>=0.13.13,<0.14` : installation de uv 0.13.13 dans un venv temporaire.
- Lancée sur une base non migrée, la suite backend échoue (`relation "utilisateur" does not exist`). Il faut d'abord `make migrer`, comme le dit la procédure du dépôt ; ce n'est pas un défaut de la PR.
- La suite complète a dépassé le temps alloué. Les tests d'intégration du pilotage, des contrôles et du bac à sable échouent ici pour des raisons d'environnement (outils absents, Temporal après redémarrage du conteneur). Le code concerné n'est pas modifié par la PR, et ces tests sont verts en CI.

## Conclusion

Non fusionnable en l'état. Le temps réel, l'accessibilité et la fidélité aux maquettes sont au niveau demandé. En revanche, l'essai négatif imposé par le fichier de recette échoue : sans bandeau de reconnexion, et avec une page d'erreur brute en anglais qui ne se rétablit pas, l'interface n'est ni honnête sur l'état des données ni professionnelle dès que l'API ne répond plus. La correction attendue est limitée : un `errorComponent` en français avec reprise automatique (ou « Réessayer »), un bandeau d'état du flux SSE, et un test Playwright qui coupe l'API.

## Prochaine étape

Session de correction sur la même branche (`docs/PROCESSUS.md` §6) pour D1, et R1 si possible, puis recette n° 2 par un autre agent.
