# Rapport de recette — [S-40] Suivre Temporal depuis le navigateur

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/40-suivi-temporal.recette.md` |
| Type | Recette n° 1 |
| PR | #61 |
| Commit recetté | `6855e18` |
| Date | 2027-01-01 |
| Agent | Claude Code, session distincte de celle du développement |
| Environnement | `CLOUD`, Docker démarré dans la session |
| Secrets utilisés | aucun |
| **Verdict** | **VALIDÉE AVEC RÉSERVES** |

Tous les critères bloquants passent. Deux réserves mineures, sans effet sur la sécurité.

## Ce qui a été rejoué

La pile de `infra/docker-compose.prod.yml` a été lancée en entier, avec les images du service et de l'interface construites depuis la PR : 10 services sains (la passerelle LLM, facultative, n'a pas été lancée). Les deux façades étaient servies ensemble, la seconde derrière un autre Caddy en HTTPS, comme sur un serveur partagé.

| Essai | Résultat |
| --- | --- |
| `tests/integration/api/facade`, `test_suivi_technique.py`, `test_authentification.py`, `test_compose_prod.py` | 79 réussis |
| `tests/unitaires` | 2 479 réussis |
| `test_cloture.py` et `test_essai_livraison.py` (bout en bout, de la spécification à la clôture) | 2 réussis |
| `ruff`, `ruff format`, `mypy` ; `pnpm lint`, `pnpm typecheck` | propres |
| Interface : `vitest` | 395 réussis |
| `gitleaks` sur les commits de la PR | aucune fuite |
| CI de `6855e18` | verte, 16 jobs sur 16 |

Le reste des suites (pilotage, poste, serveur, bout en bout complet, Playwright) n'a pas été rejoué ici : il est vert en CI sur ce commit.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 36, 38, 39 |
| Périmètre respecté | ✅ | Ni `ROADMAP.md` ni `README.md` modifiés |
| CI verte, tests rejoués | ✅ | Voir ci-dessus |
| Aucun test désactivé | ✅ | Aucun test ni contrôle retiré ou affaibli |
| Aucun secret | ✅ | `gitleaks` et relecture |
| Aucune donnée réelle | ✅ | |
| Éléments « non vérifié » listés | ✅ | Dans la PR et le rapport |
| Journal complet sur `main` | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` ; `docs/DESIGN.md` | ✅ | Aucune table ni migration ; écrans conformes |

## Checklist spécifique

Tous les points sont bloquants.

| # | Vérification | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | Interface sur la pile réelle | ✅ | Navigateur réel, deux façades : liste, historique, workflow en cours, page profonde rechargée, planifications. Aucune réponse en erreur |
| 2 | Accès refusé partout | ✅ | 4 440 requêtes brutes écrites pour cette recette : 60 chemins, 9 situations (anonyme, relecteur, second facteur à faire, session expirée, révoquée, compte retiré, sessions mal formées…), deux façades. S'y ajoutent changements de protocole, HTTP/2 brut, adresses absolues, noms d'hôte, requêtes accolées, en-têtes de réécriture ou de saut. Rien de Temporal n'est sorti |
| 2 | Pannes | ✅ | API arrêtée ou figée, base arrêtée ou figée : rien ne passe, même avec une session d'administrateur, et la page le dit en français. Interface ou Temporal arrêté : même page |
| 2 | Révocation en direct | ✅ | Compte rétrogradé : 403 dès la requête suivante. Déconnexion : 401 |
| 3 | Écriture refusée | ✅ | Session d'administrateur : 4 524 requêtes par les façades, 2 552 directement à l'interface (58 adresses, 13 méthodes, route des « queries » comprise). Aucune acceptée ; workflows, planification et espaces de noms inchangés |
| 4 | Ports et réseaux | ✅ | Seuls 80 et 443 publiés. Essais depuis chaque conteneur : Caddy ne joint que l'interface, ni Temporal ni les bases ; un conteneur voisin ne joint rien ; l'interface intégrée n'écoute plus ; `temporal-ui` n'a pas Internet |
| 5 | Session qui expire, page ouverte | ✅ | Page laissée ouverte : 200 jusqu'à l'expiration, puis 401 à chaque rafraîchissement. Cookie jamais renouvelé. Recharger mène à la connexion |
| 6 | Aucun secret dans l'historique | ✅ | 90 exécutions et 8 824 événements de projets complets, puis 23 exécutions de la pile réelle, échecs compris : aucune des valeurs secrètes de la configuration, en clair ou encodées, ni aucune forme connue de jeton ou de clé |
| 7 | Mise à jour, retour arrière, mémoire | ✅ | Pile réelle, projet et workflows en cours : version d'avant, puis retour à la PR ; rien de perdu. `cadence mettre-a-jour` et `cadence revenir` : job de CI réussi sur ce commit. Mémoire : voir R1 |
| 8 | Liens et affichage | ✅ | Projet, session, session pas encore démarrée, au clavier : bon workflow, dernière exécution après renouvellement. 390 et 1 280 px, clair et sombre, sans débordement. Relecteur : aucun lien, page de refus |
| 9 | Suites, CI, documentation | ✅ | Voir R1 et R2 pour deux précisions |

Mémoire relevée : 20 à 55 Mo en usage ordinaire, 30 Mo avec six onglets, dont un historique de 2 588 événements (4 Mo).

## Réserves (mineures)

| # | Constat | Reproduire | Attendu |
| --- | --- | --- | --- |
| R1 | L'interface de Temporal dépasse sa limite de 128 Mo sous une forte rafale : elle est arrêtée puis repart seule en quelques secondes. Le reste de Cadence n'est pas touché. Le chiffre du rapport (39 Mo après 300 lectures simultanées) n'est pas retrouvé | Administrateur connecté, lectures de la liste vraiment simultanées : 101 Mo à 60, 127 Mo à 100, arrêt à partir de 150 | Limite relevée ou mémoire de l'interface bornée ; chiffre corrigé dans l'ADR 0034. Aucun usage ordinaire n'en approche |
| R2 | Session expirée sur une page ouverte : selon le lien suivi, l'interface de Temporal demande d'elle-même `/temporal/login`. On se reconnecte, puis on arrive sur une page « 404 » en anglais au lieu de la page quittée | Ouvrir un workflow, laisser expirer la session, suivre un lien, se reconnecter | Revenir à la page quittée, ou à la liste. Contournement : rouvrir « Suivi technique » |

## Non vérifié

- Vrai serveur, vrai nom de domaine et vraie connexion GitHub : comme pour le développement.
- `cadence mettre-a-jour` n'a pas été rejoué par cette recette sur une machine complète : la CI l'a fait, et la bascule des piles a été refaite ici.
- La PR #62 a été fusionnée sur `main` pendant la recette : la fusion ne donne aucun conflit, et la CI lancée par ce rapport essaie les deux ensemble.

## Prochaine étape

Fusion par la session pilote, avec l'accord du porteur. R1 et R2 : suites proposées pour un prochain lot de corrections.
