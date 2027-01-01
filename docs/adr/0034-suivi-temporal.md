# ADR 0034 — Suivre Temporal depuis le navigateur

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 40, en attente de recette) |
| Date | 2027-01-01 |
| Contexte | `sessions/40-suivi-temporal.md` ; ADR 0002, 0032 |

## Contexte

Temporal tient le déroulement de chaque projet. Son interface officielle le montre, mais elle n'a pas de mot de passe et permet d'agir : terminer, annuler, relancer. En production, il fallait un tunnel SSH pour la voir.

## Décision

1. **L'interface officielle, sans écran réécrit** : image `temporalio/ui` 2.61.0, figée par empreinte, dans un service à part (`temporal-ui`), sous le chemin `/temporal` de l'adresse de Cadence. Ni port, ni nom de domaine, ni réglage de plus.
2. **Caddy demande l'accord de l'API avant chaque requête** (`forward_auth` vers `GET /auth/suivi-technique`) : session valable, second facteur fait, rôle administrateur, relus en base. Une page demandée sans session mène à la connexion, puis revient à l'adresse demandée ; une donnée reçoit 401 ; un relecteur, une page de refus. L'API arrêtée, rien ne passe : une page fixe le dit.
3. **La session n'est jamais prolongée par ce chemin.** L'interface se rafraîchit seule : sans cette règle, un onglet oublié garderait la session ouverte.
4. **Lecture seule à deux endroits.** L'interface refuse les écritures côté serveur (`TEMPORAL_DISABLE_WRITE_ACTIONS`) ; sa version contient la comparaison stricte de la route des « queries » (`temporalio/ui#4290`, relue dans son code source). Caddy, lui, ne laisse passer que `GET`, sans cette exception.
5. **Réseaux séparés.** `suivi` relie Caddy à l'interface, `moteur` relie l'interface à Temporal. Caddy, exposé à Internet, ne joint ni Temporal, qui accepte les écritures, ni les bases.
6. **L'interface intégrée à `start-dev` est éteinte** (`--headless`, option officielle) : elle permet d'écrire. Le service gRPC reste joignable du réseau interne seulement, comme avant, parce que l'API et le worker en ont besoin. Le poste garde la sienne.
7. **Les liens passent par l'API** (`…/suivi-technique` d'un projet ou d'une session), qui demande à Temporal quel workflow montrer. L'adresse ne porte pas de numéro d'exécution : l'interface ouvre la dernière, même après un `continue_as_new`.
8. **Politique de contenu propre à ce chemin.** La page de Temporal a un script écrit dans la page : son empreinte est autorisée, pas `unsafe-inline`. Elle ne peut appeler que `/temporal/`, jamais l'API de Cadence. Les autres en-têtes de sécurité sont ceux de Cadence.

## Écarté

- **Écrire nos propres écrans** : ce serait refaire l'interface officielle.
- **Un sous-domaine** : un enregistrement DNS à créer, et un cookie de session à élargir.
- **La connexion OIDC de Temporal** : un second système de comptes à régler.
- **Cacher les boutons seulement** : un appel direct passerait.

## Conséquences

- **Monter de version** : l'empreinte du script de la page peut changer. L'essai de la façade le dit et donne l'endroit à corriger (`infra/serveur/caddy/cadence.routes`).
- Les onglets « Queries » et « Call Stack » de Temporal restent vides : ils interrogent par `POST`.
- Une page déjà ouverte quand la session expire affiche « Internal Error » en anglais, sans donnée nouvelle : la recharger mène à la connexion. Une lecture d'historique déjà acceptée peut se terminer après une révocation, le temps que Temporal réponde.
- Mémoire : limite de 128 Mo ; 39 Mo mesurés après 300 lectures simultanées d'une liste de 300 workflows. Le plafond commun des services ne change pas.
- Les historiques montrent les textes du projet. Des essais contrôlent qu'ils n'ont aucune valeur secrète de la configuration, ni clé de passe.

## Vérification

- `backend/tests/integration/api/facade` : vraies images, deux façades ; accès, chemins détournés, méthodes, écritures directes, isolation, arrêts, politique de contenu.
- `backend/tests/integration/api/test_suivi_technique.py` : règles d'accès, liens, vrai Temporal.
- `backend/tests/serveur/test_mise_a_jour.py` : serveur en service, mis à jour depuis la version publiée, puis ramené en arrière.
- `backend/tests/bout_en_bout` : historiques de chaque scénario, sans valeur secrète.

Sources : documentation de Temporal (variables de l'interface, `temporal server start-dev --help` de l'image 1.10.1), code de `temporalio/ui-server` 2.61.0, documentation de Caddy (`forward_auth`, `handle_errors`).
