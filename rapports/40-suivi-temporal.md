# Rapport de fin de session — [S-40] Suivre Temporal depuis le navigateur

| Champ | Valeur |
| --- | --- |
| Session | `sessions/40-suivi-temporal.md` |
| Type | Développement |
| Date | 2027-01-01 |
| Agent | Claude Code |
| Environnement | `CLOUD`, Docker démarré dans la session |
| Secrets utilisés | aucun |
| Branche | `session/40-suivi-temporal` |
| Commit de départ | `778db29` |
| Dernier commit | dernier commit de la PR |
| PR | #61 |
| Durée approximative | 1 h 15 |

## État à la fin de la session

Terminé et prêt pour la recette. Aucune migration, aucun port de plus, aucun réglage pour le porteur.

## Ce qui a été fait

- **Interface officielle** `temporalio/ui` 2.61.0, figée par empreinte, servie sous `/temporal` par les deux façades. Liens, page profonde rechargée et ressources essayés dans un navigateur : `TEMPORAL_UI_PUBLIC_PATH` fonctionne dans cette version.
- **Accès** : Caddy demande l'accord de l'API avant chaque requête. Sans session : connexion, puis retour à l'adresse demandée. Relecteur : page de refus. API, Temporal ou interface arrêtés : page claire, en français.
- **Lecture seule** : refusée par l'interface elle-même, et par Caddy qui ne transmet que `GET`.
- **Réseaux** : Caddy joint l'interface, pas Temporal ni les bases. L'interface intégrée à `start-dev`, qui permet d'écrire, est éteinte (`--headless`).
- **Dans Cadence** : « Suivi technique » dans la barre, le tiroir du téléphone et la palette ; bouton sur la vue d'ensemble et sur la fiche de session. Nouvel onglet, administrateurs seulement.
- **Session** : jamais prolongée par cette page.
- **Documentation** : mode d'emploi (§ 16 et 20), exploitation, ADR 0034.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| 1. Liste, historique, workflow en cours | ✅ | `test_un_administrateur_lit_tout` ; navigateur réel (`captures/temporal-*.png`) ; menu : `web/e2e-api/1b-suivi-technique.spec.ts` |
| 2. Rien sans administrateur connecté | ✅ | `test_rien_sans_un_administrateur_connecte` : 4 situations, 25 chemins (encodés, `..`, doubles barres, casse), 10 méthodes, en-têtes de réécriture, deux façades. Session expirée, révoquée, compte retiré : `test_suivi_technique.py` |
| 3. Écritures refusées par le serveur | ✅ | `test_aucune_ecriture_meme_avec_une_session_valide` : 18 écritures, par les façades puis directement à l'interface. Témoin : sans le réglage, la même requête arrête un workflow |
| 4. Liens vers le bon workflow | ✅ | `test_workflow_a_suivre`, vrai Temporal, deux renouvellements ; dernière exécution ouverte vérifiée dans le navigateur |
| 5. Mise à jour en service et retour arrière | ✅ | `tests/serveur/test_mise_a_jour.py` (nouveau job de CI, réussi en 11 min) : version publiée, puis ce code, puis `cadence revenir` ; projet et workflow intacts |
| 6. CI, captures, rapport | Par la CI (voir l'état de la PR) | `rapports/40-suivi-temporal/captures/` |

## Mémoire

Interface : 39 Mo après 300 lectures simultanées d'une liste de 300 workflows, limite 128 Mo. Le plafond commun de 4 Go ne change pas.

## Écarts par rapport au prompt de session

- Les onglets « Queries » et « Call Stack » de Temporal restent vides : ils interrogent par `POST`, que la façade refuse. Choisi pour n'avoir aucune exception à la lecture seule.
- L'essai des historiques (aucune valeur secrète de la configuration, ni clé de passe) s'ajoute aux scénarios de bout en bout et à un essai de passerelle. Ses limites sont transmises à la session pilote.

## Non vérifié / hypothèses

- Sur un vrai serveur et un vrai nom de domaine : essayé seulement sur des machines d'essai.
- Connexion GitHub réelle suivie du retour à `/temporal` : le retour est essayé avec l'identité factice des essais.
- Une page déjà ouverte quand la session expire affiche « Internal Error » en anglais, sans donnée nouvelle ; la recharger mène à la connexion. C'est l'interface officielle : non modifiée, décrite dans le mode d'emploi.

## Problèmes rencontrés

- `gitleaks` et `osv-scanner` absents du cloud : installés comme en CI, sinon les essais de pilotage attendent sans fin.
- L'essai de succès de bout en bout construit une image, ce que le mandataire du cloud refuse : joué en CI.
- `test_redemarrage_du_worker_pendant_une_passe` a échoué une fois en local (13 passes terminées pour 12 lancées au journal), machine chargée par d'autres essais, puis a réussi seul. Le code du pilotage n'est pas touché par cette session.
- Premier passage complet de la CI : deux essais en échec, parce que `docker compose start --wait` n'existe pas dans la version de Compose de la CI. Essai corrigé, sans changer ce qu'il contrôle.

## Prochaine étape

Recette, dans une nouvelle session `CLOUD` : « Récupère la branche de la PR #61, lis `CLAUDE.md`, puis exécute `sessions/40-suivi-temporal.recette.md` en suivant `docs/PROCESSUS.md`. »
