# ADR 0032 — Cadence en production sur un seul serveur, et transfert du poste

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 36, en attente de recette) |
| Date | 2026-12-29 |
| Contexte | `sessions/36-preparation-deploiement.md` ; `spec/SPECIFICATION.md` § 3.12 ; ADR 0002, 0009, 0015, 0029, 0030 |

## Contexte

Le serveur est joignable d'Internet et exécute du code écrit par des agents. Le porteur n'est pas administrateur système. Son poste porte déjà des projets en cours, avec leur historique Temporal. Une seule machine, pas de haute disponibilité. Décision du porteur du 2026-12-29 : 12 Go de mémoire et 6 cœurs partagés d'abord, avec ses autres applications déjà en place ; il agrandira ou non d'après des mesures réelles.

## Décisions

1. **Une seule commande, `cadence`** (`infra/serveur/cadence.sh`), au-dessus de Docker Compose, `infra/sauvegarde.sh`, restic et systemd. Elle enchaîne et vérifie ; elle ne refait aucun de ces outils. La transformation des réglages est du Python essayé (`cadence.deploiement`).
2. **Temporal garde son serveur `start-dev` et sa base SQLite.** L'historique du poste est dans ce format et ne se convertit pas vers PostgreSQL : changer aujourd'hui obligerait à abandonner les projets en cours. Le code de la CLI 1.10.1 ouvre cette base en écriture synchrone complète ; un arrêt brutal est dans les essais. Un seul client, un seul worker : la charge ne justifie pas plus. **Limite** : l'éditeur ne destine pas ce mode à la production ; à revoir si Cadence sert plusieurs personnes.
3. **Un worker unique plutôt que le versionnement des workers.** La mise à jour arrête le worker quelques dizaines de secondes. Les passes, détachées, continuent ; la nouvelle version les retrouve. La compatibilité des historiques reste assurée par `workflow.patched`.
4. **Les passes tournent dans un second Docker, sans aucun droit**, sous le compte `cadence-passes`. Le worker a un autre compte, `cadence-service`, et n'atteint que le socket de ce Docker-là. Les deux partagent un groupe limité au dossier d'état du bac à sable. Une évasion du conteneur donne donc un compte qui ne lit ni les secrets, ni le Docker principal, ni la mémoire du worker.
5. **Un pare-feu à part, avant Docker.** Les ports publiés par Docker contournent les règles habituelles (`ufw`, chaîne `INPUT`). La table nftables `inet cadence` agit avant sa traduction d'adresses : seuls 22, 80 et 443 entrent, quoi que publie un conteneur (serveur vierge ; sinon, décision 14). Les passes n'atteignent ni le réseau privé ni la machine, sauf la passerelle LLM. Docker publie par défaut sur 127.0.0.1.
6. **Chaque service ne reçoit que ses secrets** : un fichier par service, produit depuis `/opt/cadence/.env`. L'API, exposée, n'a ni la clé GitHub ni les jetons d'abonnement.
7. **La passerelle LLM vue des passes ne montre que les routes de leurs clés**, en HTTPS, par un Caddy interne. Ses pages d'administration répondent 404.
8. **SSH par mot de passe coupé en deux temps.** Une commande distincte refuse tant qu'elle ne tourne pas dans une connexion ouverte par clé, relue dans le journal de SSH.
9. **Un seul Cadence actif.** Le transfert renomme la base du poste : même une version ancienne ne la trouve plus, et la version à jour dit pourquoi. Le serveur importe sans lancer le worker. `cadence activer` est le point de non-retour ; avant lui, `cadence abandonner` arrête le serveur pour de bon et donne le code qui rend la main au poste. **Limites** : Cadence ne voit pas un ancien serveur encore allumé après une récupération, ni une vieille copie restaurée à la main ailleurs. La commande le rappelle.
10. **Sauvegarde : l'existante, puis restic** (image officielle épinglée) vers S3 ou SFTP. Arrêt court pour que PostgreSQL et Temporal soient du même instant, chiffrement avant l'envoi, 7 jours, 4 semaines, 6 mois. Chaque dimanche, la dernière copie est restaurée dans une pile à part et comptée table par table. La clé est remise au porteur, qui prouve l'avoir gardée.
11. **Mise à jour réversible** : construction avant l'arrêt, copie, démarrage, contrôle. Si un service ne démarre pas, code et données d'avant reviennent seuls.
12. **Alertes par la pile de la session 25** (Prometheus, Alertmanager), plus un appel facultatif à une surveillance extérieure, seule à pouvoir dire que le serveur entier est éteint.
13. **Les essais recréent un serveur** : `backend/tests/serveur` prépare une machine vierge avec systemd (un conteneur) et déroule sa vie entière, en CI comme en local. Un second scénario joue un serveur déjà occupé par d'autres applications.
14. **Sur un serveur partagé, ajouter sans rien défaire.** La préparation constate une fois ce qui est en place. S'il y a déjà un service, elle ne met aucun paquet à jour, ne redémarre rien, ne touche ni à SSH, ni à ufw, ni au Docker présent, et signale ce qui manque. Elle ne pose alors que la partie du pare-feu qui enferme les passes ; `cadence surveiller` la remet si elle disparaît.
15. **Deux façades, mêmes routes.** Serveur vierge : le Caddy de la pile tient 80 et 443. Reverse proxy déjà là : la pile publie un seul port, sur 127.0.0.1, réglable. `cadence relier-caddy` ajoute un bloc à la fin du Caddyfile, après accord, validé avant d'être posé, sous le compte du service. Tout conflit de port est nommé avant de construire.
16. **Deux plafonds de mémoire par systemd** : `cadence.slice` pour les services et les constructions (4 Go sous 20 Go de mémoire, 8 Go au-delà), la tranche du compte `cadence-passes` pour les passes (5 ou 9 Go). Chacune n'a que 512 Mo d'échange : au-delà, un débordement ralentirait tout le serveur au lieu d'être arrêté. Un emballement est arrêté dans sa tranche, sans prendre la mémoire des autres applications.
17. **Une passe à la fois sous 20 Go, et jamais sans mémoire libre.** Le runner refuse par `CapaciteAtteinte` si la limite de la passe (4 Go) et 512 Mo ne sont pas disponibles ; Temporal la relance, comme pour le nombre maximal. Une alerte le dit au bout de 30 minutes si rien ne tourne. Sur le poste, aucun contrôle : le réglage est absent.
18. **Mesures par Prometheus**, déjà là. `cadence surveiller` ajoute chaque minute la mémoire (sans le cache que le noyau rend) et le processeur de chaque service et de chaque passe, lus dans les cgroups. `cadence mesures` n'est qu'une suite de requêtes, mises en clair. Limite : une pointe de quelques secondes peut échapper au relevé.
19. **La passerelle LLM a son propre compte PostgreSQL**, limité à sa base. Le moteur de base de LiteLLM (Prisma) reçoit l'adresse et son mot de passe en argument, lisibles un instant par tout compte du serveur : constaté par les essais, non réglable. Ce mot de passe n'ouvre plus la base de Cadence, qu'il ne permet pas non plus de déduire.
    **Pas sur le poste (S-39, L6-10).** La passerelle du poste garde le compte de la base principale. Le gain y est faible : un seul utilisateur, tous les ports sur `127.0.0.1`, un mot de passe par défaut déjà public dans le dépôt, et qui lit les arguments des processus lit aussi le fichier d'environnement. Le coût est réel : un second secret à créer et à garder sur chaque poste, dans la sauvegarde, la restauration et le transfert, et des droits retirés sur une base existante, au risque d'empêcher un poste en service de démarrer. À revoir si un poste devait être partagé ou ouvert au réseau.

## Écarté

- **Kubernetes, Swarm, Coolify et semblables** : une machine, un utilisateur ; une couche de plus à sécuriser et à comprendre.
- **Ansible** : demande une seconde machine ou un outil de plus pour une vingtaine de gestes, tous relançables ici.
- **`ufw` avec un correctif pour Docker** : deux jeux de règles à tenir d'accord.
- **cAdvisor** pour les mesures : il demande le socket du Docker principal et tout le système de fichiers, et ne nomme pas les conteneurs du Docker sans droit.
- **Réécrire ou faire gérer le Caddyfile de l'hôte par Cadence** : il porte les autres applications.
- **Un seul compte pour le worker et les passes** : plus simple, mais une évasion lirait alors les secrets du worker.
- **`pg_basebackup` et archivage continu** : ils ne copient pas Temporal au même instant.

## Relevé à la source le 2026-12-29

Ouverture de la base par la CLI Temporal 1.10.1 (code), Docker rootless et `daemon.json` (documentation de Docker), nftables et priorités, restic 0.20.0, Caddy 2.11.9, images et empreintes de `docker-compose.prod.yml`.

**Non vérifié dans le cloud** (à vérifier par S-27) : certificat public réel, pare-feu de l'hébergeur, fichier d'échange, redémarrage d'une vraie machine, retour de connexion GitHub réel, abonnements depuis l'adresse du serveur.
