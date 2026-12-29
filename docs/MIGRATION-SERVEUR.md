# Déplacer les applications d'un ancien serveur

Méthode générale, une application à la fois. **À faire avant d'installer Cadence** : il se posera ensuite à côté, sans toucher à ce qui est en place ([EXPLOITATION.md](EXPLOITATION.md), « Serveur partagé »). **L'ancien serveur reste allumé et intact jusqu'à votre validation.**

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

**Place** : additionner la mémoire et la comparer à celle du nouveau serveur. Cadence demande environ 7 Go avec une passe en cours ([EXPLOITATION.md](EXPLOITATION.md), « Mémoire et disque »). Commencer par l'application la moins importante.

## 2. Préparer le nouveau serveur

Ubuntu 24.04 LTS. Dans cet ordre, en gardant une fenêtre ouverte jusqu'à la fin :

1. **Un compte à vous, avec votre clé SSH** (remplacer `moi`) :

   ```bash
   sudo adduser moi && sudo usermod -aG sudo moi      # sur le serveur
   ssh-copy-id moi@<adresse du serveur>               # depuis votre poste
   ssh moi@<adresse du serveur>                       # doit entrer avec la clé
   ```

2. **Couper les mots de passe SSH**, seulement si la ligne précédente a marché sans mot de passe :

   ```bash
   printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\n' | sudo tee /etc/ssh/sshd_config.d/10-cle-seulement.conf
   sudo sshd -t && sudo systemctl reload ssh
   ```

   Vérifier dans une autre fenêtre avant de fermer celle-ci.

3. **Mises à jour, pare-feu, protection de SSH** :

   ```bash
   sudo apt update && sudo apt full-upgrade -y
   sudo apt install -y ufw fail2ban unattended-upgrades
   sudo ufw allow 22/tcp && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp && sudo ufw enable
   sudo ufw status                                    # 22, 80 et 443, rien d'autre
   ```

4. **Mémoire d'échange** (4 Go), si `swapon --show` n'affiche rien :

   ```bash
   sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   ```

5. **Caddy**, qui tiendra seul 80 et 443 : [installation officielle](https://caddyserver.com/docs/install#debian-ubuntu-raspbian). **Docker**, depuis son [dépôt officiel](https://docs.docker.com/engine/install/ubuntu/), et pas le paquet d'Ubuntu.

6. **Bases et langages**, aux **mêmes versions majeures** que sur l'ancien serveur. PostgreSQL et Redis n'écoutent que sur la machine : `sudo ss -tlnp` doit montrer `127.0.0.1` devant leurs ports, jamais `0.0.0.0` ni `*`.

## 3. Copier

1. **Baisser le TTL** du DNS à 300 secondes, au moins un jour avant.
2. **Essai à blanc**, application en marche : copier la base avec son propre outil, jamais les fichiers d'une base qui tourne.

   ```bash
   pg_dump --format=custom --no-owner --file=application.dump <base>      # ancien serveur
   createdb --owner=<compte> <base>                                       # nouveau serveur
   pg_restore --no-owner --role=<compte> --exit-on-error --dbname=<base> application.dump
   ```

   MySQL : `mysqldump --single-transaction`. Redis utilisé comme simple cache : ne rien copier. Sinon, `redis-cli SAVE`, puis copier son fichier `dump.rdb`, Redis arrêté des deux côtés.
3. Copier les fichiers avec `rsync -aH`, de serveur à serveur ou par votre poste. Le fichier d'environnement voyage de la même façon, sans être ouvert, puis `chmod 600`.

## 4. Installer

Règles communes : un compte sans droit par application, un port **sur 127.0.0.1 seulement**, une mémoire plafonnée, un redémarrage automatique. Noter les ports pris : Cadence n'en demandera qu'un (8480, réglable).

### Application lancée directement sur le serveur

Un service systemd, `/etc/systemd/system/application.service` :

```ini
[Unit]
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
User=application
WorkingDirectory=/srv/application
EnvironmentFile=/srv/application/.env
ExecStart=/usr/bin/node server.js
Restart=always
MemoryMax=512M
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now application
systemctl status application --no-pager        # « active (running) »
```

### Application dans Docker

Écrire **toujours** `127.0.0.1:` devant le port : un port publié sans adresse passe devant ufw et répond d'Internet.

```yaml
services:
  web:
    image: exemple/application:1.2.3
    env_file: .env
    restart: unless-stopped
    mem_limit: 512m
    ports: ["127.0.0.1:3000:3000"]
```

Version d'image exacte. Jamais `/var/run/docker.sock`, jamais `privileged`.

### L'adresse publique

Un bloc par site, à la fin de `/etc/caddy/Caddyfile` :

```caddyfile
application.example.org {
	reverse_proxy 127.0.0.1:3000
}
```

```bash
sudo -u caddy caddy validate --config /etc/caddy/Caddyfile && sudo systemctl reload caddy
```

Lancer la vérification avec `sudo -u caddy` : en root, elle crée des journaux que Caddy ne peut plus écrire. Avant la bascule du DNS, le certificat ne peut pas être obtenu : Caddy réessaie seul, mais l'autorité de certification limite les échecs. N'ajouter le bloc que le jour de l'essai.

## 5. Essayer avant de basculer

Couper d'abord, sur la **copie**, tout ce qui agit vers l'extérieur : tâches planifiées, courriels, paiements, webhooks.

Sur votre poste, faire croire à votre seul ordinateur que le DNS a changé, en ajoutant une ligne au fichier `hosts` (`<adresse du nouveau serveur> application.example.org`). Le navigateur signale un certificat inconnu : attendu, seulement pendant cet essai. Vérifier : connexion, lecture, écriture, envoi de fichier, recherche. Puis **retirer la ligne**.

## 6. Basculer

1. Prévenir les utilisateurs, choisir une heure creuse.
2. Ancien serveur : arrêter l'application (`sudo systemctl stop <service>` ou `docker compose stop`), **pas** la base. Rien ne doit plus s'écrire.
3. Recopier la base et les fichiers, restaurer sur le nouveau serveur par-dessus l'essai.
4. Comparer : nombre de lignes des tables principales, nombre et taille des fichiers.
5. Démarrer, réactiver tâches planifiées, courriels et webhooks **ici seulement**.
6. Changer l'enregistrement DNS A. S'il existe un AAAA vers l'ancien serveur, le retirer.
7. Vérifier depuis un téléphone, hors de votre réseau.

**Retour en arrière** : remettre l'ancien DNS et redémarrer l'ancienne application. Ce qui a été écrit depuis la bascule n'existe que sur le nouveau serveur : décider vite, ou reporter ces données à la main.

## 7. Terminer

- Sauvegarder l'application hors du serveur, et essayer une restauration : **la sauvegarde de Cadence ne copie que Cadence**.
- Vérifier de l'extérieur que seuls 22, 80 et 443 répondent : `nmap -Pn -p- <adresse>` depuis votre poste.
- Redémarrer une fois (`sudo reboot`) : tout doit revenir seul.
- Laisser l'ancien serveur allumé, applications arrêtées, au moins deux semaines et une facture complète.
- Avant de le rendre : une dernière copie chiffrée gardée ailleurs, l'inventaire relu ligne par ligne, les accès (clés SSH, jetons, webhooks) révoqués.
- Remettre le TTL du DNS à sa valeur d'avant.
- Tout tourne depuis quelques jours : relever `free -h`, puis installer Cadence ([EXPLOITATION.md](EXPLOITATION.md), « Serveur partagé »).

## Autre cas : Cadence installé en premier, sur un serveur vierge

Son propre Caddy tient alors 80 et 443, et sert aussi vos autres applications. À la place des règles de l'étape 4 :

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
