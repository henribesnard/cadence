# ADR 0014 — API : FastAPI, connexion GitHub + TOTP, audit, flux SSE sans perte

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 09, en attente de recette) |
| Date | 2026-12-08 |
| Date de vérification | 2026-12-08 (PyPI : fastapi 0.165.2 du 2026-12-05, uvicorn 0.56.0 du 2026-12-07, authlib 1.9.11 du 2026-12-02, pyotp 2.12.4 du 2026-12-03, itsdangerous 2.2.0 ; npm : openapi-typescript 7.13.0 et openapi-fetch 0.17.0 du 2026-02-11 ; code source des paquets installés lu pour `fastapi.sse` et `authlib.integrations.starlette_client`) |
| Contexte | `spec/SPECIFICATION.md` § 2.1, 2.7, 2.10, 3.3, 3.10 ; ADR 0007 (workflows), 0008 (escalades), 0012 (webhooks) |
| Numérotation | ADR 0013 pris par la session 16 ; la migration 0006, réservée à la session 16, n'a pas été utilisée : migration **0007** chaînée sur la 0005 (une seule tête) |

## Contexte

La session 09 expose l'orchestrateur au porteur : routes de la spécification (§ 3.10), authentification forte (§ 2.10), journal d'audit des actions humaines, flux temps réel du tableau de bord et client TypeScript pour `web/`. La règle « Ne pas réinventer » impose FastAPI et Pydantic pour l'API, Temporal pour toute action durable, et des bibliothèques reconnues pour OAuth, TOTP, la signature des cookies et le SSE.

## Décisions

### 1. L'API consigne et transmet, le pilotage décide

Aucune route ne change l'état d'une session : elle **consigne** l'action humaine (ligne `audit` et événement `humain.<action>` du journal, dans la même transaction), la **valide**, puis la **transmet** au workflow concerné par l'interface `Pilote` (`api/pilote.py`) :

| Action | Transmission Temporal |
| --- | --- |
| Approuver le plan | démarrage de `ProjetWorkflow` (`id_projet`, refus du doublon) ; interrupteur si le projet est en pause |
| Pause, reprise, arrêt d'urgence | signal existant `interrupteur_arret` ; `projet.pause` en base, relue par le pilotage (ADR 0025) |
| Lever un jalon | nouveau signal `jalons_changes` : le projet relit les jalons (`charger_plan`) au tour suivant. Le signal ne fait qu'accélérer : la base fait foi, et le tour de garde relit les jalons tant que l'un d'eux retient une session. Si Temporal ne répond pas, la levée est acquise et la réponse porte `moteur_joignable: false` ; la rejouer renvoie le signal |
| Abandonner une session | signal existant `abandon` (le domaine arrête la passe en cours) |
| Répondre à une escalade | mise à jour existante `repondre` d'`EscaladeWorkflow` (RG-11 : la décision est consignée par le workflow avant d'être réinjectée) |
| Webhook GitHub | `recevoir_livraison` de la session 14 (signature HMAC, idempotence) |

Si Temporal ne répond pas, une demande consignée est acquise (`moteur_joignable: false`) et s'applique à son retour ; une demande que seul un workflow peut traiter est refusée (503). Détail par action : ADR 0025.

Un workflow absent (projet pas encore démarré) n'est pas une erreur : l'état est en base, la réponse le dit (`signal_transmis: false`), et il est appliqué au démarrage.

**Arrêt d'urgence** : même interrupteur que la pause (plus aucun lancement), réservé aux administrateurs et tracé à part. Interrompre les passes **en cours** demande un événement du domaine qui n'existe pas (seuls l'abandon et le délai dépassé arrêtent une passe) : suite proposée, pas de transition écrite dans l'API.

Hors du livrable de la session et donc non exposés : `relancer` et `changer-agent` (§ 3.10), faute d'événement du domaine ; suites proposées.

### 2. Connexion : GitHub (OAuth 2.0 par Authlib) puis second facteur TOTP (pyotp)

- **GitHub** : application OAuth GitHub, portée vide (seul `GET /user` est lu). Le client Starlette d'Authlib gère l'état `state` (protection CSRF du parcours), l'échange du code et l'appel de l'API. GitHub ne délivre pas, à notre connaissance, de jeton d’identité OIDC aux applications OAuth (`non vérifié` à la source pendant la session) : la spécification dit « OIDC », la connexion est OAuth 2.0 + lecture du profil. Passer à un fournisseur OIDC (avec `server_metadata_url` d'Authlib) ne toucherait que `FournisseurGitHub`.
- **Liste blanche** : table `utilisateur` (login GitHub, rôle `ADMIN` ou `RELECTEUR`, catégories d'escalade du relecteur, `actif`). Un compte hors liste est refusé au rappel et tracé. Le compte est relu **à chaque requête** : le retirer coupe ses sessions ouvertes. Premier administrateur : `uv run cadence-utilisateur ajouter <login> --role ADMIN`.
- **Second facteur** : TOTP RFC 6238 (pyotp, 6 chiffres, 30 s, fenêtre ± 1 pas). Le secret est généré à la première connexion, **chiffré par Fernet** (`cryptography`, clé `CADENCE_API_CLE_CHIFFREMENT`) avant d'être écrit en base ; il n'est jamais renvoyé ensuite. Un secret déjà enregistré ne peut pas être remplacé par l'utilisateur (un administrateur le réinitialise). Cinq codes faux en quinze minutes bloquent le compte pendant ce délai ; le compteur est **lu dans le journal d'audit** (aucune table de verrouillage écrite à la main). L'étape « second facteur » expire au bout de cinq minutes.
- **Session courte** : cookie signé `cadence_session` (`SessionMiddleware` de Starlette, itsdangerous), `HttpOnly`, `SameSite=Lax` (le rappel de GitHub est une navigation de premier niveau), `Secure` par défaut, expiration après `CADENCE_API_DUREE_SESSION_MINUTES` d'inactivité (30 min) et `CADENCE_API_DUREE_SESSION_MAX_MINUTES` au plus après la connexion (12 h, § 9). L'heure d'expiration est aussi dans le contenu signé et vérifiée à chaque requête. `SameSite=Lax` suffit contre la falsification de requête : toutes les actions sont des `POST`, `PUT` ou `PATCH`.
- **Rôles** : `ADMIN` pour toute action de pilotage et d'administration ; `RELECTEUR` lit tout et ne répond qu'aux escalades de ses catégories (§ 2.1). Un refus de rôle est tracé (`REFUSEE`).

**Protégé par défaut** : `ROUTES_PUBLIQUES` (santé, webhook signé, étapes de connexion) est la seule exception ; un test paramétré parcourt **toutes** les routes de l'application assemblée et exige 401 sans session.

### 3. Journal d'audit

Table `audit` (organisation, login, action, résultat `ACCEPTEE`/`REFUSEE`, projet, cible, données), **en ajout seul** par déclencheur, comme `evenement`. Elle couvre aussi ce qui ne concerne aucun projet (connexions, comptes, agents) et les refus. Les actions sur un projet produisent en plus un événement `humain.<action>` d'acteur `humain:<login>`, visible dans le journal et le flux.

### 4. Flux SSE : FastAPI natif, curseur `(xact, rang)`, `LISTEN/NOTIFY`

- **SSE** : `fastapi.sse.EventSourceResponse` et `ServerSentEvent` (FastAPI 0.165, battement `: ping` toutes les 15 s fourni). Pas de sse-starlette.
- **Curseur sans perte** : deux colonnes ajoutées à `evenement` (migration 0007) : `xact` (`xid8`, `pg_current_xact_id()` par défaut) et `rang` (identité). L'ordre des identifiants ou des horodatages ne suffit pas : une transaction ouverte avant une autre peut être validée après elle. Le flux et le journal ne lisent que les événements dont la transaction est antérieure à l'horizon `pg_snapshot_xmin(pg_current_snapshot())` ; derrière cet horizon, rien ne peut plus apparaître, donc reprendre « après `(xact, rang)` » ne saute rien. C'est la lecture classique d'une table d'événements PostgreSQL en ordre de validation, sans file ni table d'état écrite à la main.
- **Reprise** : `id` de chaque événement SSE = son curseur ; le navigateur renvoie `Last-Event-ID` à la reconnexion. Sans curseur, le flux part de la position courante.
- **Latence** : un déclencheur `AFTER INSERT` appelle `pg_notify('cadence_evenement', projet_id)` ; chaque flux ouvert écoute ce canal sur sa propre connexion asyncpg et relit aussitôt. Une relecture toutes les 2 s rattrape un événement retenu derrière l'horizon. Mesuré en test local : bien moins d'une seconde (critère de la session).
- Les données des événements sont **masquées** (`notifications.masquage`) avant de sortir (journal, CSV, flux).

Limite assumée : une connexion PostgreSQL par flux ouvert (volumétrie § 2.10 : 10 projets, quelques tableaux de bord). Au-delà, un écouteur partagé par processus serait la suite.

### 5. Journal filtrable et export CSV

Filtres communs (types exacts ou préfixes `session.*`, session, acteur, période), pagination par curseur. CSV : séparateur `;`, BOM UTF-8 (tableurs), formules neutralisées (cellule préfixée par `'` si elle commence par `=`, `+`, `-`, `@`).

### 6. Aucun secret renvoyé

`SecretLu` = nom, domaine, en-tête : ni valeur, ni emplacement dans le coffre. `UtilisateurLu` dit si un second facteur est enregistré, sans le secret. Les clés de l'API (`CADENCE_API_CLE_SESSION`, `CADENCE_API_CLE_CHIFFREMENT`, `CADENCE_GITHUB_OAUTH_CLIENT_SECRET`) rejoignent `valeurs_secretes()` et sont masquées partout.

### 7. OpenAPI publié et client TypeScript

`uv run cadence-openapi` écrit `web/src/api/openapi.json` (clés triées, stable) ; un test unitaire échoue s'il n'est pas à jour. `pnpm api:generer` en tire `web/src/api/schema.d.ts` (openapi-typescript) ; `web/src/api/client.ts` l'utilise avec openapi-fetch (client `fetch` typé) et ouvre le flux avec `EventSource`. La CI régénère et exige un `git diff` vide, puis compile (`pnpm typecheck`).

### 8. Une organisation par instance (version 1)

`CADENCE_ORGANISATION_ID` fixe l'organisation servie ; toute lecture et écriture la filtre (dépôts existants). Le multi-organisation reste une suite (§ 3.3).

### 9. Durée de la session : inactivité et maximum absolu — I12 du pilote réel

Constat : la session expirait 30 minutes après la connexion, même en plein travail, et sans prévenir.

- **Deux bornes.** 30 minutes sans activité ; 12 heures au plus depuis la connexion, quelle que soit l'activité. Une session volée ou oubliée reste donc bornée. La révocation (déconnexion, compte retiré) reste vérifiée à chaque requête.
- **Référence.** NIST SP 800-63B révision 3, § 4.2.3 (niveau AAL2, atteint avec un second facteur) : nouvelle authentification au moins toutes les 12 heures et après 30 minutes d'inactivité. La révision 4, qui la remplace, est plus souple (§ 2.2.3 : 24 heures et 1 heure). On garde les valeurs les plus strictes. OWASP recommande aussi les deux délais ; ses valeurs exactes n'ont été lues que par résumé (`non vérifié`).
- **Ce qui compte comme activité.** Une action de la personne (clic, frappe, défilement), signalée par `POST /auth/prolonger`, au plus une fois par dixième du délai. Les lectures automatiques de la page (flux SSE, sonde, relectures) **ne prolongent rien** : sinon un écran laissé ouvert ne se fermerait jamais.
- **Annonce.** 2 minutes avant l'inactivité, avec un bouton « Rester connecté » (délai donné par le NIST, rév. 3 § 10.1) ; 10 minutes avant la durée maximale, pour finir une saisie. Les échéances sont comptées depuis l'heure du serveur.
- **Cookies antérieurs.** Un cookie sans heure de connexion reste valable jusqu'à son terme et n'est pas prolongé : sa durée maximale serait inconnue.
- **Ne pas réinventer.** `SessionMiddleware` (Starlette) signe et réémet le cookie dès que son contenu change : la prolongation s'appuie dessus, sans table ni magasin de sessions. Starlette ne connaît qu'un âge maximal du cookie, sans distinguer inactivité et durée absolue ; les quelques lignes qui bornent l'expiration restent donc à nous (`api/contexte.py`).

## Correction n° 1 (recette n° 1 refusée)

Changements apportés après la recette n° 1 (`rapports/09-api-authentification.recette.md`) :

- **Flux révoqué en direct (D1)** : avant chaque lecture du journal (au plus toutes les 2 s), le flux revérifie la session (expiration, génération) et la liste blanche (`verifier_session`, la même fonction que pour une requête) ; dès que l'une tombe, il se termine. Le navigateur se reconnecte et reçoit 401.
- **Blocage du second facteur sous concurrence (D2)** : la ligne `utilisateur` est verrouillée (`SELECT … FOR UPDATE`) **avant** de compter les échecs dans l'audit ; les essais d'un compte sont donc évalués un par un, et chacun voit les échecs validés des précédents. Au plus cinq codes faux sont évalués par fenêtre de quinze minutes, quel que soit le nombre de requêtes parallèles.
- **Code à usage unique (R1)** : `utilisateur.totp_dernier_pas` mémorise le pas accepté ; un pas inférieur ou égal est refusé (et compté comme échec).
- **Révocation côté serveur (R2)** : le cookie porte l'identifiant du compte et sa `generation_session` ; la déconnexion l'incrémente, ce qui révoque toutes les copies du cookie (toutes les sessions du compte, choix assumé pour un outil mono-porteur).
- **Masquage (R3)** : fiche de passe (prompt, compte rendu, motif, verdict) et escalades passent par le même masquage que le journal.
- **Webhook borné (R4)** : `Content-Length` contrôlé avant lecture ; sans lui, lecture par morceaux arrêtée à 25 Mo.
- **Flux plafonnés (R5)** : au plus 5 flux par compte et 50 par processus (compteur en mémoire du processus, libéré à la fin de la réponse par une dépendance FastAPI) ; au-delà, 429. L'écouteur `LISTEN` partagé reste une suite si le nombre de tableaux de bord grandit.
- **Identifiant numérique GitHub (R6)** : `utilisateur.github_id` est rattaché à la première connexion (login comparé sans la casse) ; ensuite seul l'identifiant numérique est reconnu, si bien qu'un login réattribué ne donne pas accès.
- **Falsification de requête (R7)** : une requête modifiante (`POST`, `PUT`, `PATCH`, `DELETE`) dont `Origin` ou `Referer` désigne une autre origine que le tableau de bord ou l'API est refusée (403), en plus de `SameSite=Lax` ; le webhook signé en est exempté. Starlette ne fournit pas de protection CSRF : la vérification d'origine tient en quelques lignes (`application.meme_origine`). Une connexion ratée ou abandonnée (`/auth/connexion`, rappel refusé) n'efface plus la session ouverte.

## Conséquences

- Nouvelles dépendances : fastapi, uvicorn, authlib, pyotp, itsdangerous (déjà présente), cryptography et httpx (déjà présentes par githubkit, déclarées car utilisées directement ; cryptography reste en 50.0.2, plafond imposé par mitmproxy 12.3.1).
- Authlib 1.9.11 émet à l'import « The httpx module is deprecated; please use httpx2 instead » (comme githubkit, ADR 0012) : à traiter avec le passage à httpx2 (suite).
- Réglages : les budgets s'appliquent au tour d'ordonnancement suivant (lus en base) ; parallélisme et nombre de recettes au prochain démarrage du pilotage (`EntreeProjet`).
