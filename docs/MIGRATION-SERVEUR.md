# Déplacer les applications d'un ancien serveur

Méthode générale, une application à la fois, pour les installer à côté de Cadence. **L'ancien serveur reste allumé et intact jusqu'à votre validation.** À faire une fois Cadence installé, sauvegardé et stable depuis quelques jours.

Vos notes (adresses, noms, versions) restent chez vous : ce dépôt est public.

## 1. Inventorier, sans rien modifier

Sur l'ancien serveur. Ces commandes ne font que lire, et n'affichent aucun secret :

```bash
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Ports}}\t{{.Status}}'
docker compose ls --all
docker volume ls
sudo ss -tlnp
systemctl list-units --type=service --state=running --no-pager
sudo crontab -l; crontab -l; systemctl list-timers --no-pager
sudo du -xh --max-depth=2 /var/lib/docker/volumes /srv /opt /home 2>/dev/null | sort -h | tail -20
free -h; df -h /
```

Ne pas utiliser `docker inspect`, `docker compose config`, `env`, ni ouvrir un fichier `.env` devant quelqu'un ou dans une conversation : ils montrent les mots de passe.

Remplir une ligne par application :

| À noter | Pourquoi |
| --- | --- |
| Nom de domaine, et qui gère son DNS | Bascule |
| Image ou dépôt, **version exacte** | Repartir à l'identique, mettre à jour plus tard |
| Base de données, sa version, sa taille | Copie |
| Dossiers et volumes, leur taille | Copie |
| **Noms** des variables d'environnement | Ne rien oublier |
| Tâches planifiées, courriels, webhooks | Ils ne doivent tourner qu'à un seul endroit |
| Mémoire et processeur utilisés | Place sur le nouveau serveur |
| Encore utile ? | Une application abandonnée se copie, elle ne se déplace pas |

**Place** : additionner la mémoire et la comparer à ce qui reste à côté de Cadence ([EXPLOITATION.md](EXPLOITATION.md), « Mémoire et disque »). Commencer par l'application la moins importante.

## 2. Copier

1. **Baisser le TTL** du DNS à 300 secondes, au moins un jour avant.
2. **Essai à blanc**, application en marche : copier la base avec son propre outil (`pg_dump --format=custom`, `mysqldump --single-transaction`…), jamais les fichiers d'une base qui tourne. Copier les fichiers avec `rsync -aH`.
3. Transférer par `scp` ou `rsync`, de serveur à serveur ou par votre poste. Le fichier d'environnement voyage de la même façon, sans être ouvert, puis `chmod 600`.

## 3. Installer à côté de Cadence

Une application par dossier, hors de `/opt/cadence` : `/srv/<application>/compose.yaml`. Règles :

- **Aucun `ports:`.** Le reverse proxy de Cadence tient déjà 80 et 443, et le pare-feu bloque tout le reste.
- Le service web rejoint le réseau `applications`. **Sa base, elle, reste dans un réseau à part.** Ce réseau ne donne aucun accès à Cadence.
- `restart: unless-stopped`, `mem_limit`, version d'image exacte.
- Jamais `/var/run/docker.sock`, jamais `privileged`.

```yaml
services:
  web:
    image: exemple/application:1.2.3
    container_name: application-web
    env_file: .env
    restart: unless-stopped
    mem_limit: 512m
    networks: [applications, interne]
  base:
    image: postgres:16.16
    env_file: .env
    restart: unless-stopped
    mem_limit: 512m
    volumes: [base:/var/lib/postgresql/data]
    networks: [interne]
networks:
  applications: { external: true }
  interne: { internal: true }
volumes:
  base:
```

Puis un fichier par site, `/opt/cadence/sites/application.caddy` :

```caddyfile
application.example.org {
	reverse_proxy application-web:3000
}
```

```bash
sudo docker compose -f /srv/application/compose.yaml up -d
sudo cadence sites          # vérifie, puis recharge ; un fichier refusé ne coupe rien
```

Avant la bascule du DNS, le certificat ne peut pas être obtenu : Caddy réessaie seul. Trop d'échecs sont limités par l'autorité de certification ; ne poser ce fichier que le jour de l'essai.

## 4. Essayer avant de basculer

Couper d'abord, sur la **copie**, tout ce qui agit vers l'extérieur : tâches planifiées, courriels, paiements, webhooks.

Sur votre poste, faire croire à votre seul ordinateur que le DNS a changé, en ajoutant une ligne au fichier `hosts` (`<adresse du nouveau serveur> application.example.org`). Le navigateur signale un certificat inconnu : attendu, seulement pendant cet essai. Vérifier : connexion, lecture, écriture, envoi de fichier, recherche. Puis **retirer la ligne**.

## 5. Basculer

1. Prévenir les utilisateurs, choisir une heure creuse.
2. Ancien serveur : arrêter l'application (`docker compose stop`), **pas** la base. Rien ne doit plus s'écrire.
3. Recopier la base et les fichiers, restaurer sur le nouveau serveur par-dessus l'essai.
4. Comparer : nombre de lignes des tables principales, nombre et taille des fichiers.
5. Démarrer, réactiver tâches planifiées, courriels et webhooks **ici seulement**.
6. Changer l'enregistrement DNS A. S'il existe un AAAA vers l'ancien serveur, le retirer.
7. Vérifier depuis un téléphone, hors de votre réseau.

**Retour en arrière** : remettre l'ancien DNS et redémarrer l'ancienne application. Ce qui a été écrit depuis la bascule n'existe que sur le nouveau serveur : décider vite, ou reporter ces données à la main.

## 6. Terminer

- Ajouter l'application à une sauvegarde : **celle de Cadence ne copie que Cadence**.
- Laisser l'ancien serveur allumé, applications arrêtées, au moins deux semaines et une facture complète.
- Avant de le rendre : une dernière copie chiffrée gardée ailleurs, l'inventaire relu ligne par ligne, les accès (clés SSH, jetons, webhooks) révoqués.
- Remettre le TTL du DNS à sa valeur d'avant.
