#!/usr/bin/env bash
# Prépare un serveur Ubuntu LTS vierge pour Cadence (session 36, docs/EXPLOITATION.md).
#
#   sudo bash /opt/cadence/depot/infra/serveur/preparer.sh
#   sudo bash /opt/cadence/depot/infra/serveur/preparer.sh verrouiller-ssh
#
# Relançable à tout moment, même après une interruption : chaque étape regarde l'état présent et ne
# fait que ce qui manque. La première commande ne touche jamais à la façon de se connecter. La
# seconde coupe le mot de passe, et refuse tant qu'une connexion par clé n'a pas été constatée.
# shellcheck disable=SC2015  # « A && B || echec » : echec arrête le script
set -euo pipefail
umask 022

administrateur=cadence       # se connecte, passe par sudo
compte_service=cadence-service # fait tourner le worker de Cadence
compte_passes=cadence-passes # fait tourner le Docker des passes, sans aucun droit
etat=/var/lib/cadence
racine=/opt/cadence
reseau_passes_ip=10.213.7.2  # passerelle LLM vue des passes (docker-compose.prod.yml)
depot=$(cd "$(dirname "$0")/../.." && pwd)

echec() {
  echo >&2
  echo "ARRÊT : $*" >&2
  exit 1
}
etape() { echo && echo "— $*"; }
fait() { echo "  ok : $*"; }

# Écrit un fichier seulement s'il change. Vrai s'il a changé.
poser() {
  local chemin=$1 mode=${2:-644} nouveau
  nouveau=$(mktemp "$(dirname "$chemin")/.cadence.XXXXXX")
  cat >"$nouveau"
  chmod "$mode" "$nouveau"
  if cmp -s "$nouveau" "$chemin"; then
    rm -f "$nouveau"
    return 1
  fi
  mv -f "$nouveau" "$chemin"
}

# --- Contrôles ------------------------------------------------------------------------------------

controler_machine() {
  etape "Contrôle de la machine"
  [ "$(id -u)" = 0 ] || echec "à lancer avec sudo."
  local ID="" VERSION_ID="" VERSION="" libre memoire
  # shellcheck disable=SC1091
  . /etc/os-release
  [ "$ID" = ubuntu ] && [[ $VERSION == *LTS* ]] ||
    echec "ce serveur n'est pas une Ubuntu LTS. Le réinstaller avec Ubuntu 24.04 LTS depuis l'espace client de l'hébergeur."
  [ -d /run/systemd/system ] || echec "systemd ne tourne pas : ce n'est pas un serveur Ubuntu ordinaire."
  [ -e /sys/fs/cgroup/cgroup.controllers ] ||
    echo "  attention : cgroup v2 absent. La mémoire de chaque passe ne pourra pas être limitée."
  memoire=$(($(awk '/^MemTotal/ {print $2}' /proc/meminfo) / 1024 / 1024))
  libre=$(df --output=avail -BG / | tail -1 | tr -dc 0-9)
  [ "$memoire" -ge 14 ] || echo "  attention : $memoire Go de mémoire. Prévoir 24 Go pour deux passes à la fois."
  [ "$libre" -ge 40 ] || echec "$libre Go libres sur le disque : il en faut au moins 40, 150 conseillés."
  fait "Ubuntu $VERSION_ID, $memoire Go de mémoire, $libre Go libres"
}

# --- Paquets --------------------------------------------------------------------------------------

# Un serveur neuf se met à jour tout seul au démarrage, et une exécution coupée laisse apt finir :
# attendre son tour (dix minutes au plus) au lieu d'échouer.
paquets() {
  local dit essai
  for ((essai = 0; essai < 120; essai++)); do
    dit=$(LC_ALL=C "$@" 2>&1 >/dev/null) && return 0
    grep -qiE 'lock (was|is)|could not get lock|unable to lock' <<<"$dit" || break
    [ "$essai" -gt 0 ] || echo "  une autre installation est en cours sur ce serveur : attente…"
    sleep 5
  done
  tail -n 10 <<<"$dit" >&2
  echec "les paquets n'ont pas pu être installés. Vérifier la connexion du serveur, puis relancer la même commande."
}

installer_paquets() {
  etape "Mises à jour et outils (plusieurs minutes la première fois)"
  export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
  local attente=(-yq)
  # Une installation coupée laisse des paquets à moitié configurés.
  paquets dpkg --configure -a
  paquets apt-get "${attente[@]}" update
  # Garder les fichiers de réglage déjà en place : jamais de question, jamais de réglage SSH perdu.
  local garder=(-o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)
  paquets apt-get "${attente[@]}" "${garder[@]}" upgrade
  paquets apt-get "${attente[@]}" "${garder[@]}" install ca-certificates curl git jq openssh-server sudo \
    nftables iptables iproute2 uidmap slirp4netns dbus-user-session unattended-upgrades
  poser /etc/apt/apt.conf.d/52cadence-mises-a-jour <<'FIN' || true
// Correctifs de sécurité chaque jour. Pas de redémarrage tout seul : l'alerte
// « redémarrage attendu » prévient (docs/EXPLOITATION.md).
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
Unattended-Upgrade::Automatic-Reboot "false";
FIN
  fait "système à jour ; correctifs de sécurité installés chaque jour"

  # Dépôt officiel de Docker : https://docs.docker.com/engine/install/ubuntu/
  if ! command -v dockerd >/dev/null || ! command -v dockerd-rootless.sh >/dev/null ||
    ! docker compose version >/dev/null 2>&1; then
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
    local UBUNTU_CODENAME="" VERSION_CODENAME=""
    # shellcheck disable=SC1091
    . /etc/os-release
    poser /etc/apt/sources.list.d/docker.sources <<FIN || true
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: ${UBUNTU_CODENAME:-$VERSION_CODENAME}
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
FIN
    paquets apt-get "${attente[@]}" update
    paquets apt-get "${attente[@]}" "${garder[@]}" install docker-ce docker-ce-cli containerd.io \
      docker-buildx-plugin docker-compose-plugin docker-ce-rootless-extras
  fi
  fait "Docker $(docker --version | sed 's/^[^0-9]*\([0-9.]*\).*/\1/')"
}

# --- Comptes --------------------------------------------------------------------------------------

creer_administrateur() {
  etape "Compte « $administrateur », pour ne plus se connecter en root"
  id "$administrateur" >/dev/null 2>&1 ||
    adduser --quiet --disabled-password --gecos "" "$administrateur"
  usermod -aG sudo "$administrateur"
  local maison cles
  maison=$(getent passwd "$administrateur" | cut -d: -f6)
  cles=$maison/.ssh/authorized_keys
  install -d -m 700 -o "$administrateur" -g "$administrateur" "$maison/.ssh"
  # La clé donnée à l'hébergeur est chez root : la même doit ouvrir ce compte.
  if [ ! -s "$cles" ] && [ -s /root/.ssh/authorized_keys ]; then
    # Une clé de root peut porter une commande forcée (images cloud) : ne garder que la clé.
    grep -oE '(ssh-(ed25519|rsa)|ecdsa-sha2-[a-z0-9-]+|sk-[a-z0-9@.-]+) +[A-Za-z0-9+/=]+.*' \
      /root/.ssh/authorized_keys >"$cles" || true
    chown "$administrateur:$administrateur" "$cles"
    chmod 600 "$cles"
  fi
  if [ "$(passwd -S "$administrateur" | awk '{print $2}')" != P ]; then
    if [ -t 0 ]; then
      echo "  Choisir le mot de passe de « $administrateur ». Il servira à sudo, pas à se connecter."
      until passwd "$administrateur"; do echo "  Recommencer."; done
    else
      reste+=("donner un mot de passe à « $administrateur », pour sudo : sudo passwd $administrateur")
    fi
  fi
  if [ -s "$cles" ]; then
    fait "$(grep -c . "$cles") clé(s) SSH ouvre(nt) ce compte"
  else
    reste+=("ajouter votre clé SSH ; depuis votre poste : ssh-copy-id $administrateur@<adresse du serveur>")
    fait "compte prêt, sans clé SSH pour l'instant"
  fi
}

creer_comptes_de_service() {
  etape "Comptes de service, sans mot de passe ni connexion"
  local compte debut
  id "$compte_service" >/dev/null 2>&1 ||
    useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin "$compte_service"
  id "$compte_passes" >/dev/null 2>&1 ||
    useradd --system --user-group --create-home --home-dir "/var/lib/$compte_passes" --shell /usr/sbin/nologin "$compte_passes"
  install -d -m 700 -o "$compte_passes" -g "$compte_passes" "/var/lib/$compte_passes"
  # Identifiants réservés aux conteneurs des passes, après ceux déjà attribués.
  for compte in subuid subgid; do
    if ! grep -q "^$compte_passes:" "/etc/$compte"; then
      debut=$(awk -F: 'BEGIN {m = 100000} $2 + $3 > m {m = $2 + $3} END {print m}' "/etc/$compte")
      echo "$compte_passes:$debut:65536" >>"/etc/$compte"
    fi
  done
  fait "« $compte_service » et « $compte_passes » : ni l'un ni l'autre n'est dans le groupe docker"
}

# --- Mémoire d'échange ------------------------------------------------------------------------------

creer_echange() {
  etape "Mémoire d'échange"
  if [ -z "$(swapon --show --noheadings)" ]; then
    if [ ! -f /swapfile ] || [ "$(stat -c %s /swapfile)" != 4294967296 ]; then
      rm -f /swapfile
      fallocate -l 4G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=4096 status=none
    fi
    chmod 600 /swapfile
    mkswap /swapfile >/dev/null
    if ! swapon /swapfile 2>/dev/null; then
      rm -f /swapfile
      echo "  attention : ce serveur n'accepte pas de fichier d'échange ; on s'en passe."
      return 0
    fi
    grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >>/etc/fstab
  fi
  poser /etc/sysctl.d/90-cadence.conf <<<'vm.swappiness = 10' || true
  sysctl -q -p /etc/sysctl.d/90-cadence.conf || true
  fait "$(swapon --show=SIZE --noheadings | tr -s ' \n' ' ')"
}

# --- Docker principal : les services de Cadence -----------------------------------------------------

regler_docker() {
  etape "Docker des services"
  install -d -m 755 /etc/docker
  # Un port publié sans adresse n'est ouvert que sur la machine elle-même : `docker run -p` contourne
  # sinon tout pare-feu ordinaire. Journaux plafonnés ; les conteneurs survivent à une mise à jour.
  local voulu fusion
  voulu='{
    "live-restore": true,
    "ip": "127.0.0.1",
    "default-network-opts": {"bridge": {"com.docker.network.bridge.host_binding_ipv4": "127.0.0.1"}},
    "log-driver": "json-file",
    "log-opts": {"max-size": "10m", "max-file": "5"}
  }'
  if [ -s /etc/docker/daemon.json ]; then
    fusion=$(jq --argjson v "$voulu" '. * $v' /etc/docker/daemon.json) ||
      echec "/etc/docker/daemon.json est illisible. Le corriger ou le renommer, puis relancer."
  else
    fusion=$(jq . <<<"$voulu")
  fi
  systemctl enable --quiet docker
  if poser /etc/docker/daemon.json <<<"$fusion"; then
    systemctl restart docker
  else
    systemctl start docker
  fi
  docker info >/dev/null 2>&1 || echec "Docker ne démarre pas. Voir : sudo journalctl -u docker -n 50"
  fait "ports publiés sur la machine seulement, sauf 80 et 443 de Cadence ; journaux plafonnés"
}

# --- Docker des passes : le code écrit par les agents ---------------------------------------------

installer_docker_des_passes() {
  etape "Docker des passes, séparé et sans droit"
  local uid gid uid_service maison memoire plafond change=non
  uid=$(id -u "$compte_passes")
  gid=$(id -g "$compte_passes")
  uid_service=$(id -u "$compte_service")
  maison=$(getent passwd "$compte_passes" | cut -d: -f6)

  install -d -m 755 "$etat" "$etat/autorites"
  install -d -m 2750 -o "$compte_passes" -g "$compte_passes" "$etat/docker-passes"
  # Laissez-passer des passes en cours : en mémoire, jamais sur le disque.
  mountpoint -q "$etat/bac-a-sable" || install -d -m 755 "$etat/bac-a-sable"
  local montage="cadence $etat/bac-a-sable tmpfs uid=$uid_service,gid=$gid,mode=2750,size=64m,nosuid,nodev,noexec 0 0"
  if ! grep -qxF "$montage" /etc/fstab; then
    sed -i "\|^cadence $etat/bac-a-sable |d" /etc/fstab
    echo "$montage" >>/etc/fstab
    systemctl daemon-reload
  fi
  mountpoint -q "$etat/bac-a-sable" || mount "$etat/bac-a-sable"

  install -d -m 700 -o "$compte_passes" -g "$compte_passes" "$maison/.config" \
    "$maison/.config/docker" "$maison/.config/systemd" "$maison/.config/systemd/user" \
    "$maison/.config/systemd/user/default.target.wants"
  # Groupe « 0 » vu de l'intérieur : c'est celui de cadence-passes sur la machine.
  poser "$maison/.config/docker/daemon.json" <<FIN && change=oui
{
  "hosts": ["unix://$etat/docker-passes/docker.sock"],
  "group": "0",
  "log-driver": "json-file",
  "log-opts": {"max-size": "10m", "max-file": "3"}
}
FIN
  # Unité de docs.docker.com/engine/security/rootless, avec le socket partagé ci-dessus.
  poser "$maison/.config/systemd/user/docker.service" <<'FIN' && change=oui
[Unit]
Description=Docker des passes de Cadence, sans droit
Requires=dbus.socket

[Service]
Environment=PATH=/usr/bin:/sbin:/usr/sbin:/bin
ExecStart=/usr/bin/dockerd-rootless.sh
ExecReload=/bin/kill -s HUP $MAINPID
TimeoutSec=0
RestartSec=2
Restart=always
StartLimitBurst=3
StartLimitInterval=60s
LimitNOFILE=infinity
LimitNPROC=infinity
LimitCORE=infinity
TasksMax=infinity
Delegate=yes
Type=notify
NotifyAccess=all
KillMode=mixed

[Install]
WantedBy=default.target
FIN
  ln -sfn ../docker.service "$maison/.config/systemd/user/default.target.wants/docker.service"
  chown -R "$compte_passes:$compte_passes" "$maison/.config"

  # Limites par passe (mémoire, processeur) : le compte doit pouvoir les poser.
  install -d -m 755 "/etc/systemd/system/user@$uid.service.d" "/etc/systemd/system/user-$uid.slice.d"
  poser "/etc/systemd/system/user@$uid.service.d/cadence.conf" <<'FIN' && change=oui
[Service]
Delegate=cpu cpuset io memory pids
FIN
  # Toutes les passes ensemble ne prennent jamais la mémoire des services.
  memoire=$(($(awk '/^MemTotal/ {print $2}' /proc/meminfo) / 1024 / 1024 + 1))
  plafond=$((memoire - 12 > 4 ? memoire - 12 : 4))
  poser "/etc/systemd/system/user-$uid.slice.d/cadence.conf" <<FIN && change=oui
[Slice]
MemoryMax=${plafond}G
CPUWeight=50
FIN
  # Ubuntu 23.10 et suivantes : l'autorisation de rootlesskit vient du paquet apparmor.
  if [ "$(sysctl -n kernel.apparmor_restrict_unprivileged_userns 2>/dev/null || echo 0)" = 1 ] &&
    [ ! -e /etc/apparmor.d/rootlesskit ]; then
    echec "le paquet apparmor de ce serveur ne connaît pas rootlesskit. Lancer « sudo apt install --reinstall apparmor », puis relancer."
  fi

  systemctl daemon-reload
  loginctl enable-linger "$compte_passes"
  systemctl start "user@$uid.service"
  if ! docker_passes info >/dev/null 2>&1; then
    # Première fois, ou script coupé avant ici : relire tous les réglages du compte.
    systemctl restart "user@$uid.service"
  elif [ "$change" = oui ]; then
    # Des passes tournent peut-être : ne pas les couper pour un réglage.
    if docker_passes ps --quiet | grep -q .; then
      reste+=("des passes tournent : relancer ce script quand elles seront finies, pour appliquer leurs réglages")
    else
      systemctl restart "user@$uid.service"
    fi
  fi
  local essai
  for essai in $(seq 45); do
    ! docker_passes info >/dev/null 2>&1 || break
    [ "$essai" -lt 45 ] ||
      echec "le Docker des passes ne démarre pas. Voir : sudo journalctl _UID=$uid -n 50"
    sleep 1
  done
  docker_passes info --format '{{.SecurityOptions}}' | grep -q rootless ||
    echec "le Docker des passes a des droits qu'il ne devrait pas avoir. Ne pas continuer."
  [ "$(docker_passes info --format '{{.CgroupDriver}}')" = systemd ] ||
    echo "  attention : la mémoire de chaque passe n'est pas limitée sur ce serveur (cgroup v2 absent)."
  fait "compte « $compte_passes » ; $plafond Go au plus pour toutes les passes"
}

docker_passes() { docker --host "unix://$etat/docker-passes/docker.sock" "$@"; }

# --- Pare-feu ---------------------------------------------------------------------------------------

# Table à part, chargée par sa propre unité : `nftables.service` efface toutes les règles, y compris
# celles de Docker. Le tri a lieu à l'arrivée, avant que Docker ne détourne le paquet vers un
# conteneur : c'est ce qui le rend valable aussi pour un port publié par Docker.
poser_pare_feu() {
  etape "Pare-feu"
  local ports uid plage dns noms=""
  ports=$({
    sshd_dit -T 2>/dev/null | awk '$1 == "port" {print $2}'
    port_de_la_session
  } | sort -un | paste -sd, -)
  [ -n "$ports" ] || echec "port SSH introuvable (sshd -T). Rien n'a été fermé."
  uid=$(id -u "$compte_passes")
  plage=$(awk -F: -v c="$compte_passes" '$1 == c {print $2 "-" $2 + $3 - 1; exit}' /etc/subuid)
  # Serveurs de noms de la machine, seule adresse interne utile aux passes.
  dns=$(awk '$1 == "nameserver" && $2 !~ /:/ {print $2}' /etc/resolv.conf | sort -u | paste -sd, -)
  [ -z "$dns" ] || noms="ip daddr { $dns } meta l4proto { tcp, udp } th dport 53 accept"
  poser /etc/cadence-pare-feu.nft <<FIN || true
#!/usr/sbin/nft -f
# Écrit par infra/serveur/preparer.sh. Ne pas modifier : relancer le script.
table inet cadence
delete table inet cadence
table inet cadence {
	# Avant Docker (dstnat = -100), après le suivi des connexions (-200).
	chain arrivee {
		type filter hook prerouting priority -150; policy accept;
		iifname { "lo", "docker0" } accept
		iifname "br-*" accept
		ct state established,related accept
		ct state invalid drop
		meta l4proto { icmp, ipv6-icmp } accept
		udp sport 67 udp dport 68 accept
		udp sport 547 udp dport 546 accept
		tcp dport { $ports, 80, 443 } accept
		drop
	}
	# Le Docker des passes joint Internet par son proxy de sortie, et rien de la machine, de ses
	# services ni de son réseau local ; seule exception, l'inférence de la passerelle LLM.
	chain depart {
		type filter hook output priority 0; policy accept;
		meta skuid { $uid, $plage } jump passes
	}
	chain passes {
		$noms
		ip daddr $reseau_passes_ip tcp dport 443 accept
		fib daddr type local reject
		ip daddr { 0.0.0.0/8, 10.0.0.0/8, 100.64.0.0/10, 127.0.0.0/8, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16, 224.0.0.0/3 } reject
		ip6 daddr { ::1, fc00::/7, fe80::/10, ff00::/8 } reject
	}
}
FIN
  nft --check --file /etc/cadence-pare-feu.nft ||
    echec "les règles du pare-feu sont refusées par ce noyau. Rien n'a été fermé."
  poser /etc/systemd/system/cadence-pare-feu.service <<'FIN' || true
[Unit]
Description=Pare-feu de Cadence : SSH, 80 et 443 seulement
DefaultDependencies=no
Before=network-pre.target docker.service
Wants=network-pre.target
After=local-fs.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f /etc/cadence-pare-feu.nft
ExecReload=/usr/sbin/nft -f /etc/cadence-pare-feu.nft

[Install]
WantedBy=sysinit.target
FIN
  systemctl daemon-reload
  systemctl enable --quiet cadence-pare-feu.service
  systemctl reload-or-restart cadence-pare-feu.service
  nft list table inet cadence >/dev/null || echec "le pare-feu n'est pas en place."
  fait "seuls répondent : SSH ($ports), 80 et 443"
}

# --- SSH --------------------------------------------------------------------------------------------

# Variable SSH_CONNECTION de la session d'où vient cette commande : sudo la retire, les processus
# parents l'ont encore. « adresse port adresse port ».
connexion_ssh() {
  local pid=$$ valeur
  while [ "$pid" -gt 1 ]; do
    valeur=$(tr '\0' '\n' <"/proc/$pid/environ" 2>/dev/null | sed -n 's/^SSH_CONNECTION=//p' | head -1)
    [ -z "$valeur" ] || { echo "$valeur" && return 0; }
    pid=$(awk '{print $2}' < <(sed 's/^.*) //' "/proc/$pid/stat")) || return 0
  done
}

# Ubuntu ne crée ce dossier qu'à la première connexion ; sans lui, `sshd -T` ne répond pas.
sshd_dit() { install -d -m 755 /run/sshd && sshd "$@"; }

port_de_la_session() { connexion_ssh | awk '{print $4}'; }

journal_ssh() {
  journalctl --quiet --no-pager --output=cat -t sshd -t sshd-session 2>/dev/null || true
  cat /var/log/auth.log /var/log/auth.log.1 2>/dev/null || true
}

verrouiller_ssh() {
  [ "$(id -u)" = 0 ] || echec "à lancer avec sudo."
  etape "Connexion par clé seulement"
  local connexion adresse port reglage=/etc/ssh/sshd_config.d/10-cadence.conf effectif ancien=""
  connexion=$(connexion_ssh)
  read -r adresse port _ <<<"$connexion"
  [ "${SUDO_USER:-}" = "$administrateur" ] && [ -n "$connexion" ] ||
    echec "rien n'a changé. Ouvrir un NOUVEAU terminal, s'y connecter par « ssh $administrateur@<adresse du serveur> », puis y relancer cette commande : elle vérifiera que votre clé fonctionne avant de couper le mot de passe. Garder celui-ci ouvert."
  grep -qF "Accepted publickey for $administrateur from $adresse port $port " < <(journal_ssh) ||
    echec "rien n'a changé. Cette connexion a été ouverte par mot de passe, pas par clé. Depuis votre poste : « ssh-copy-id $administrateur@<adresse du serveur> », puis se reconnecter et relancer."
  [ "$(passwd -S "$administrateur" | awk '{print $2}')" = P ] ||
    echec "rien n'a changé. « $administrateur » n'a pas de mot de passe pour sudo : sudo passwd $administrateur"
  grep -qE '^\s*Include\s+/etc/ssh/sshd_config\.d/' /etc/ssh/sshd_config ||
    echec "rien n'a changé. /etc/ssh/sshd_config ne lit pas sshd_config.d : réglage de l'hébergeur à voir avec lui."
  [ ! -e "$reglage" ] || ancien=$(cat "$reglage")
  poser "$reglage" <<'FIN' || true
# Écrit par infra/serveur/preparer.sh.
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
FIN
  remettre() {
    if [ -n "$ancien" ]; then printf '%s\n' "$ancien" >"$reglage"; else rm -f "$reglage"; fi
  }
  sshd_dit -t || { remettre && echec "réglage refusé par SSH : rien n'a changé."; }
  effectif=$(sshd_dit -T -C "user=$administrateur,host=$adresse,addr=$adresse")
  if ! grep -qx 'passwordauthentication no' <<<"$effectif" ||
    ! grep -qx 'permitrootlogin no' <<<"$effectif" || ! grep -qx 'pubkeyauthentication yes' <<<"$effectif"; then
    remettre
    echec "un autre réglage de ce serveur l'emporte (dossier /etc/ssh/sshd_config.d). Rien n'a changé."
  fi
  systemctl try-reload-or-restart ssh.service
  fait "mot de passe et compte root refusés"
  cat <<FIN

GARDER CETTE FENÊTRE OUVERTE. Dans un autre terminal, vérifier :
  ssh $administrateur@<adresse du serveur>     doit ouvrir une session sans demander de mot de passe
En cas de problème, dans cette fenêtre : sudo rm $reglage && sudo systemctl restart ssh
FIN
}

# --- Commande cadence -------------------------------------------------------------------------------

poser_commande() {
  etape "Commande « cadence »"
  install -d -m 755 "$racine"
  # Lancé en root : ce dossier ne doit appartenir qu'à lui.
  chown root:root "$racine"
  [ "$depot" = "$racine/depot" ] ||
    echec "le dépôt doit être dans $racine/depot (docs/EXPLOITATION.md, « Installer »)."
  chown -R root:root "$depot"
  ln -sfn "$depot/infra/serveur/cadence.sh" /usr/local/sbin/cadence
  fait "sudo cadence etat"
}

preparer() {
  reste=()
  controler_machine
  installer_paquets
  creer_administrateur
  creer_comptes_de_service
  creer_echange
  regler_docker
  installer_docker_des_passes
  poser_pare_feu
  poser_commande
  echo
  echo "SERVEUR PRÊT."
  if grep -qx 'passwordauthentication yes' < <(sshd_dit -T -C "user=$administrateur,host=x,addr=192.0.2.1" 2>/dev/null); then
    reste+=("garder cette fenêtre ouverte, se connecter dans une AUTRE par « ssh $administrateur@<adresse du serveur> », et y lancer : sudo bash $depot/infra/serveur/preparer.sh verrouiller-ssh")
  fi
  [ ! -e /var/run/reboot-required ] ||
    reste+=("redémarrer une fois, pour finir les mises à jour : sudo reboot")
  if [ "${#reste[@]}" -gt 0 ]; then
    echo "Reste à faire :"
    printf -- '- %s\n' "${reste[@]}"
  fi
}

case ${1:-preparer} in
preparer) preparer ;;
verrouiller-ssh) verrouiller_ssh ;;
*) echec "commande inconnue. Lancer sans argument, ou avec : verrouiller-ssh" ;;
esac
