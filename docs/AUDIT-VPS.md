# Audit du VPS — résumé public

Audit en lecture seule réalisé le 06/12/2026 par un agent sur le poste du porteur de projet. Le rapport complet, qui contient des détails de configuration du serveur, est conservé **hors dépôt** (dépôt public).

## Verdict

**Suffisant après agrandissement.** Le VPS actuel ne peut pas héberger Cadence en l'état : la mémoire et le disque sont très en dessous du besoin, d'autant qu'il héberge déjà d'autres applications. Le choix de l'hébergement est reporté (jalon humain `H02` de `ROADMAP.md`) ; le développement se fait en sessions cloud et n'en dépend pas.

| Ressource | Besoin de Cadence | Disponible | Écart |
| --- | --- | --- | --- |
| vCPU | 4, plus 2 par passe simultanée | 4 | Suffisant pour une passe à la fois seulement |
| Mémoire | 16 Go, plus 4 Go par passe | moins de 4 Go | Très insuffisant |
| Disque libre | images Docker, clones, bases, sauvegardes (100 Go conseillés) | environ 20 Go | Insuffisant |
| Réseau sortant | GitHub, API Mistral, OpenRouter, registres de paquets | tous joignables | OK |

## Conséquences pour la conception

- Cadence doit pouvoir tourner en **mode réduit** (une passe à la fois, services allégés) et indiquer clairement ses besoins réels.
- Un reverse proxy et un PostgreSQL existent déjà sur le serveur : Cadence ne publie aucun port directement et préfixe tous ses conteneurs, réseaux et volumes (`COMPOSE_PROJECT_NAME=cadence`).
- Docker rootless n'est pas encore configuré : à prévoir dans la session de déploiement.
- Les points de sécurité relevés ont été transmis au porteur de projet hors dépôt.
