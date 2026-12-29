# ADR 0032 — Cadence en production sur un seul serveur, et transfert du poste

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 36, en attente de recette) |
| Date | 2026-12-29 |
| Contexte | `sessions/36-preparation-deploiement.md` ; `spec/SPECIFICATION.md` § 3.12 ; ADR 0002, 0009, 0015, 0029, 0030 |

## Contexte

Le serveur est joignable d'Internet et exécute du code écrit par des agents. Le porteur n'est pas administrateur système. Son poste porte déjà des projets en cours, avec leur historique Temporal. Une seule machine, 24 Go de mémoire, pas de haute disponibilité.

## Décisions

1. **Une seule commande, `cadence`** (`infra/serveur/cadence.sh`), au-dessus de Docker Compose, `infra/sauvegarde.sh`, restic et systemd. Elle enchaîne et vérifie ; elle ne refait aucun de ces outils. La transformation des réglages est du Python essayé (`cadence.deploiement`).
2. **Temporal garde son serveur `start-dev` et sa base SQLite.** L'historique du poste est dans ce format et ne se convertit pas vers PostgreSQL : changer aujourd'hui obligerait à abandonner les projets en cours. Le code de la CLI 1.10.1 ouvre cette base en écriture synchrone complète ; un arrêt brutal est dans les essais. Un seul client, un seul worker : la charge ne justifie pas plus. **Limite** : l'éditeur ne destine pas ce mode à la production ; à revoir si Cadence sert plusieurs personnes.
3. **Un worker unique plutôt que le versionnement des workers.** La mise à jour arrête le worker quelques dizaines de secondes. Les passes, détachées, continuent ; la nouvelle version les retrouve. La compatibilité des historiques reste assurée par `workflow.patched`.
4. **Les passes tournent dans un second Docker, sans aucun droit**, sous le compte `cadence-passes`. Le worker a un autre compte, `cadence-service`, et n'atteint que le socket de ce Docker-là. Les deux partagent un groupe limité au dossier d'état du bac à sable. Une évasion du conteneur donne donc un compte qui ne lit ni les secrets, ni le Docker principal, ni la mémoire du worker.
5. **Un pare-feu à part, avant Docker.** Les ports publiés par Docker contournent les règles habituelles (`ufw`, chaîne `INPUT`). La table nftables `inet cadence` agit avant sa traduction d'adresses : seuls 22, 80 et 443 entrent, quoi que publie un conteneur. Les passes n'atteignent ni le réseau privé ni la machine, sauf la passerelle LLM. Docker publie par défaut sur 127.0.0.1.
6. **Chaque service ne reçoit que ses secrets** : un fichier par service, produit depuis `/opt/cadence/.env`. L'API, exposée, n'a ni la clé GitHub ni les jetons d'abonnement.
7. **La passerelle LLM vue des passes ne montre que les routes de leurs clés**, en HTTPS, par un Caddy interne. Ses pages d'administration répondent 404.
8. **SSH par mot de passe coupé en deux temps.** Une commande distincte refuse tant qu'elle ne tourne pas dans une connexion ouverte par clé, relue dans le journal de SSH.
9. **Un seul Cadence actif.** Le transfert renomme la base du poste : même une version ancienne ne la trouve plus, et la version à jour dit pourquoi. Le serveur importe sans lancer le worker. `cadence activer` est le point de non-retour ; avant lui, `cadence abandonner` arrête le serveur pour de bon et donne le code qui rend la main au poste. **Limites** : Cadence ne voit pas un ancien serveur encore allumé après une récupération, ni une vieille copie restaurée à la main ailleurs. La commande le rappelle.
10. **Sauvegarde : l'existante, puis restic** (image officielle épinglée) vers S3 ou SFTP. Arrêt court pour que PostgreSQL et Temporal soient du même instant, chiffrement avant l'envoi, 7 jours, 4 semaines, 6 mois. Chaque dimanche, la dernière copie est restaurée dans une pile à part et comptée table par table. La clé est remise au porteur, qui prouve l'avoir gardée.
11. **Mise à jour réversible** : construction avant l'arrêt, copie, démarrage, contrôle. Si un service ne démarre pas, code et données d'avant reviennent seuls.
12. **Alertes par la pile de la session 25** (Prometheus, Alertmanager), plus un appel facultatif à une surveillance extérieure, seule à pouvoir dire que le serveur entier est éteint.
13. **Les essais recréent un serveur** : `backend/tests/serveur` prépare une machine vierge avec systemd (un conteneur) et déroule sa vie entière, en CI comme en local.

## Écarté

- **Kubernetes, Swarm, Coolify et semblables** : une machine, un utilisateur ; une couche de plus à sécuriser et à comprendre.
- **Ansible** : demande une seconde machine ou un outil de plus pour une vingtaine de gestes, tous relançables ici.
- **`ufw` avec un correctif pour Docker** : deux jeux de règles à tenir d'accord.
- **Un seul compte pour le worker et les passes** : plus simple, mais une évasion lirait alors les secrets du worker.
- **`pg_basebackup` et archivage continu** : ils ne copient pas Temporal au même instant.

## Relevé à la source le 2026-12-29

Ouverture de la base par la CLI Temporal 1.10.1 (code), Docker rootless et `daemon.json` (documentation de Docker), nftables et priorités, restic 0.20.0, Caddy 2.11.9, images et empreintes de `docker-compose.prod.yml`.

**Non vérifié dans le cloud** (à vérifier par S-27) : certificat public réel, pare-feu de l'hébergeur, fichier d'échange, redémarrage d'une vraie machine, retour de connexion GitHub réel, abonnements depuis l'adresse du serveur.
