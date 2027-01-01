#!/usr/bin/env bash
# Cadence sur un serveur : installer, migrer, mettre à jour, sauvegarder (session 36).
#
#   sudo cadence aide
#
# Mode d'emploi : docs/EXPLOITATION.md. Choix : docs/adr/0032-production-sur-un-serveur.md.
# `preparer.sh` doit être passé avant. Aucune valeur de secret n'est affichée ni passée en argument :
# un argument se lit dans `ps`.
# shellcheck disable=SC2015,SC2317  # « A && B || echec » : echec arrête ; fonctions des `trap`
set -euo pipefail
umask 077
export HOME=${HOME:-/root}

racine=${CADENCE_RACINE:-/opt/cadence}
etat=${CADENCE_ETAT:-/var/lib/cadence}
projet=${CADENCE_PROJET:-cadence}
depot=$racine/depot
installation=$racine/installation.env
# Gestion du serveur depuis le navigateur (ADR 0035) : `prive` pour root, `public` lu par l'API.
prive=$racine/gestion/prive
public=$racine/gestion/public
groupe_api=10001 # infra/images/service/Dockerfile
unite_action=cadence-action
socket_passes=$etat/docker-passes/docker.sock
unites=${CADENCE_UNITES:-/etc/systemd/system}
ip_passerelle=${CADENCE_IP_PASSERELLE:-10.213.7.2}
branche=${CADENCE_BRANCHE:-main}
restic_image=restic/restic:0.20.0@sha256:93999df80d4ac6cb148e82d2ef1fe6a81996f17ff535e772723538211b31555a
# Options de construction propres à un réseau particulier (mandataire, autorité) : rien d'habituel.
export COMPOSE_PROGRESS=quiet
read -ra construire_options <<<"${CADENCE_CONSTRUIRE_OPTIONS:-}"

echec() {
  echo >&2
  echo "ARRÊT : $*" >&2
  exit 1
}
etape() {
  echo "— $*"
  avancer "$*" || true # un disque plein n'arrête pas l'action pour autant
}

# --- Ce que voit l'écran « Serveur » ------------------------------------------------------------------

# Remplace un fichier d'un coup, depuis l'entrée ; lisible par l'API, jamais modifiable par elle.
publier() {
  local nouveau
  nouveau=$(mktemp "$public/.nouveau.XXXXXX")
  cat >"$nouveau"
  chgrp "$groupe_api" "$nouveau"
  chmod 640 "$nouveau"
  mv -f "$nouveau" "$public/$1"
}

# champ <fichier> <nom> : vide si le fichier manque (sed sortirait en erreur, et la commande avec lui)
champ() { { sed -n "s/^$2=//p" "$1" 2>/dev/null || true; } | tail -1; }

une_ligne() { tr -s '\t\r\n' ' ' | cut -c1-600; }

# Où en est l'action en cours : une étape, puis son détail. Sans action suivie : rien.
avancer() {
  [ -n "${CADENCE_ACTION:-}" ] && [ "$(champ "$public/action" id)" = "$CADENCE_ACTION" ] || return 0
  {
    grep -vE '^(etape|etape_le|detail)=' "$public/action"
    printf 'etape=%s\netape_le=%s\ndetail=%s\n' "$1" "$(date +%s)" "${2:-}"
  } | publier action
}

# --- Réglages de l'installation ---------------------------------------------------------------------

reglage() { [ ! -f "$installation" ] || sed -n "s/^$1=//p" "$installation" | tail -1; }

regler_installation() {
  local nom=$1 valeur=$2 nouveau
  nouveau=$(mktemp "$racine/.installation.XXXXXX")
  { [ ! -f "$installation" ] || grep -v "^$nom=" "$installation" || true; } >"$nouveau"
  echo "$nom=$valeur" >>"$nouveau"
  mv -f "$nouveau" "$installation"
}

# neuf | importation (coupée, à relancer) | en-attente (importé, rien ne travaille) | actif | abandonne
situation() { cat "$racine/situation" 2>/dev/null || echo neuf; }
passer_a() { echo "$1" >"$racine/situation"; }

version_du_depot() { git -C "$depot" rev-parse --short=12 HEAD; }

# Les services lisent ces fichiers sous d'autres comptes : jamais avec le masque strict d'ici.
poser_version() {
  (umask 022 && git -C "$depot" checkout --quiet --detach "$1")
  chmod -R go+rX "$depot"
}

passerelle_reglee() { grep -q '^CADENCE_PASSERELLE_CLE_MAITRE=.' "$racine/.env" 2>/dev/null; }

# « fournie » : le Caddy de la pile tient 80 et 443. « locale » : ce serveur a déjà le sien, et
# Cadence n'écoute que sur 127.0.0.1.
facade_locale() { [ "$(reglage FACADE)" = locale ]; }

fichiers_de_pile() {
  echo "$depot/infra/docker-compose.prod.yml$(! facade_locale || echo ":$depot/infra/docker-compose.facade-locale.yml")"
}

pile() {
  local profils=""
  ! passerelle_reglee || profils=passerelle
  COMPOSE_PROFILES=$profils COMPOSE_FILE=$(fichiers_de_pile) \
    COMPOSE_ENV_FILES=$installation COMPOSE_PROJECT_NAME=$projet docker compose "$@"
}

total() { awk '{n += $2} END {print NR " tables, " n " lignes"}' "$1"; }

copies() {
  COMPOSE_FILE=$(fichiers_de_pile) COMPOSE_ENV_FILES=$installation \
    COMPOSE_PROJECT_NAME=$projet CADENCE_SERVEUR=oui \
    CADENCE_SAUVEGARDES=$racine/sauvegardes "$depot/infra/sauvegarde.sh" "$@"
}

docker_passes() { docker --host "unix://$socket_passes" "$@"; }

# Module Python de Cadence, avec accès aux seuls fichiers de l'installation, sans réseau.
module() {
  docker run --rm --network none --cgroup-parent cadence.slice --user 0:0 --volume "$racine:$racine" \
    --volume "$racine/reglages:/etc/cadence:ro" \
    "cadence-service:$(reglage CADENCE_VERSION)" python -m cadence.deploiement "$@"
}

exiger_prepare() {
  [ "$(id -u)" = 0 ] || echec "à lancer avec sudo."
  docker info >/dev/null 2>&1 || echec "Docker ne répond pas. Voir : sudo systemctl status docker"
  docker_passes info >/dev/null 2>&1 ||
    echec "le Docker des passes ne répond pas. Lancer d'abord : sudo bash $depot/infra/serveur/preparer.sh"
  mkdir -p "$racine/reglages" "$racine/sites" "$racine/etat" "$racine/sauvegardes" "$racine/secrets/sauvegarde" \
    "$prive/journaux" "$public"
  chmod 755 "$racine" "$racine/reglages" "$racine/sites" "$racine/etat"
  # Seule l'API monte ce dossier, en lecture ; aucun autre compte de la machine n'y entre.
  chgrp "$groupe_api" "$public"
  chmod 750 "$public"
}

verrouiller() {
  exec 9>"$racine/.verrou"
  flock --timeout "${1:-0}" 9 || echec "une autre commande cadence est en cours (sauvegarde, mise à jour…). Réessayer dans quelques minutes."
}

exiger_installe() {
  [ -f "$racine/.env" ] && [ "$(situation)" != neuf ] ||
    echec "Cadence n'est pas encore installé ici : sudo cadence installer https://cadence.example.org"
}

confirmer() {
  local reponse=""
  [ "${oui:-}" != oui ] || return 0
  printf '%s\nTaper « oui » pour continuer : ' "$1"
  read -r reponse || true
  [ "$reponse" = oui ] || echec "rien n'a changé."
}

# --- Façade et ports ----------------------------------------------------------------------------------

memoire_go() { echo $(($(awk '/^MemTotal/ {print $2}' /proc/meminfo) / 1024 / 1024 + 1)); }

# Sous 20 Go, une seule passe à la fois (ADR 0032). « CADENCE_BAC_A_SABLE_PASSES_SIMULTANEES_MAX »
# dans .env l'emporte.
passes_conseillees() { [ "$(memoire_go)" -lt 20 ] && echo 1 || echo 2; }

# Nom du programme, ou du conteneur, qui écoute déjà sur ce port. Vide : libre, ou à Cadence.
occupant() {
  local conteneur programme
  conteneur=$(docker ps --filter "publish=$1" --format '{{.Label "com.docker.compose.project"}} {{.Names}}' | head -1)
  [ "${conteneur%% *}" != "$projet" ] || return 0
  programme=$(ss -Hltnp "sport = :$1" | sed -n 's/.*users:(("\([^"]*\)".*/\1/p' | head -1)
  if [ -n "${conteneur#* }" ]; then
    echo "le conteneur ${conteneur#* }"
  elif [ -n "$programme" ]; then
    echo "$programme"
  fi
}

port_local() {
  local port
  port=$(reglage CADENCE_PORT_LOCAL)
  echo "${port:-8480}"
}

exiger_port_libre() {
  local qui
  [[ $1 =~ ^[0-9]{4,5}$ ]] && [ "$1" -ge 1024 ] && [ "$1" -le 65535 ] ||
    echec "« $1 » n'est pas un port utilisable : choisir un nombre entre 1024 et 65535."
  qui=$(occupant "$1")
  [ -z "$qui" ] ||
    echec "le port $1 est déjà pris par $qui. Rien n'a changé. En choisir un autre : sudo cadence port 8481 ; puis relancer la même commande."
}

# Avant toute construction : jamais deux programmes sur 80 et 443, et tout conflit est nommé.
choisir_facade() {
  local qui=""
  if [ -z "$(reglage FACADE)" ]; then
    qui=$(occupant 80)
    qui=${qui:-$(occupant 443)}
    regler_installation FACADE "$([ -n "$qui" ] && echo locale || echo fournie)"
    [ -z "$qui" ] || etape "80 et 443 sont tenus par $qui : Cadence écoutera sur un port de la machine seulement"
  fi
  if facade_locale; then
    regler_installation CADENCE_PORT_LOCAL "$(port_local)"
    exiger_port_libre "$(port_local)"
  else
    for port in 80 443; do
      qui=$(occupant "$port")
      [ -z "$qui" ] || echec "le port $port est pris par $qui, alors que Cadence a été installé avec son propre reverse proxy. Rien n'a changé."
    done
  fi
}

changer_port() {
  exiger_port_libre "${1:-}"
  [ "$(reglage FACADE)" != fournie ] || echec "ici, Cadence tient lui-même 80 et 443 : aucun autre port à régler."
  regler_installation CADENCE_PORT_LOCAL "$1"
  echo "Port $1 retenu."
  [ -f "$racine/.env" ] && [ "$(situation)" != neuf ] || return 0
  demarrer_services || echec "un service ne démarre pas. Voir : sudo cadence etat"
  echo "Donner ce port au Caddy de ce serveur : sudo cadence relier-caddy"
}

bloc_caddy() {
  local adresse
  adresse=$(reglage ADRESSE)
  printf '%s\n' "# >>> cadence (écrit par « sudo cadence relier-caddy »)" \
    "${adresse#https://} {" "	reverse_proxy 127.0.0.1:$(port_local)" "}" "# <<< cadence"
}

# Valide sous le compte du service et avec ses variables : en root, Caddy créerait des journaux que
# le service ne pourrait plus écrire.
valider_caddy() {
  local options=() fichier compte
  compte=$(systemctl show caddy --property User --value)
  while read -r fichier _; do
    [ -z "$fichier" ] || options+=(--property "EnvironmentFile=$fichier")
  done < <(systemctl show caddy --property EnvironmentFiles --value)
  dit=$(systemd-run --quiet --wait --pipe --collect --property "User=${compte:-root}" "${options[@]}" \
    caddy validate --config "$1" --adapter caddyfile 2>&1)
}

# Ajoute un seul bloc à la fin du Caddyfile de l'hôte, ou remplace ce bloc-là. Le reste n'est jamais
# réécrit ; un résultat refusé par Caddy n'est pas posé.
relier_caddy() {
  local fichier essai domaine
  facade_locale || echec "ici, Cadence a son propre reverse proxy : rien à relier."
  domaine=$(reglage ADRESSE)
  domaine=${domaine#https://}
  a_la_main() {
    echo "À ajouter vous-même au reverse proxy de ce serveur :" >&2
    bloc_caddy >&2
    echec "$1"
  }
  systemctl is-active --quiet caddy ||
    a_la_main "pas de service « caddy » en marche sur ce serveur. Rien n'a changé."
  fichier=$(systemctl show caddy --property ExecStart --value | sed -nE 's/.*--config[ =]([^ ;]+).*/\1/p')
  fichier=${fichier:-/etc/caddy/Caddyfile}
  [ -f "$fichier" ] && [[ $fichier != *.json ]] || a_la_main "le réglage de Caddy ($fichier) n'est pas un Caddyfile. Rien n'a changé."
  valider_caddy "$fichier" || { tail -n 3 <<<"$dit" >&2 && a_la_main "le Caddyfile présent est déjà refusé par Caddy : le corriger d'abord. Rien n'a changé."; }

  essai=$(mktemp "$(dirname "$fichier")/.cadence.XXXXXX")
  sed '/^# >>> cadence /,/^# <<< cadence$/d' "$fichier" >"$essai"
  if grep -qwF "$domaine" <<<"$(grep -v '^[[:space:]]*#' "$essai")"; then
    rm -f "$essai"
    echec "$domaine est déjà dans $fichier, hors du bloc de Cadence. Rien n'a changé : le retirer, ou y mettre « reverse_proxy 127.0.0.1:$(port_local) »."
  fi
  bloc_caddy >>"$essai"
  chmod --reference="$fichier" "$essai" && chown --reference="$fichier" "$essai"
  if cmp -s "$essai" "$fichier"; then
    rm -f "$essai"
    echo "Caddy est déjà relié."
    return 0
  fi
  if ! valider_caddy "$essai"; then
    rm -f "$essai"
    tail -n 3 <<<"$dit" >&2
    a_la_main "Caddy refuse l'ajout. Rien n'a changé."
  fi
  bloc_caddy
  oui_ou_nettoyer=$essai
  trap 'rm -f "$oui_ou_nettoyer"' EXIT
  confirmer "Ce bloc va être ajouté à la fin de $fichier, déjà validé par Caddy ; le reste ne change pas."
  cp -p "$fichier" "$fichier.avant-cadence"
  cat "$essai" >"$fichier" # même fichier, même propriétaire, lien symbolique gardé
  if ! systemctl reload caddy; then
    cat "$fichier.avant-cadence" >"$fichier"
    systemctl reload caddy || true
    echec "Caddy n'a pas rechargé : l'ancien réglage est remis."
  fi
  echo "CADDY RELIÉ. L'ancien fichier est gardé : $fichier.avant-cadence"
  verifier_de_l_exterieur
}

# Un refus n'arrête rien : Cadence marche sans courriel, mais ne prévient alors personne.
essayer_courriel() {
  if ! grep -q '^CADENCE_SMTP_HOST=.' "$racine/.env" || ! grep -q '^CADENCE_EMAIL_TO=.' "$racine/.env"; then
    echo "Courriel : pas réglé, aucune alerte ne vous parviendra (sudo cadence regler)."
    return 1
  fi
  pile run --rm --no-deps -T courriel 2>&1
}

# --- Images -----------------------------------------------------------------------------------------

# Garde le journal d'une construction et montre son avancement (« #8 [service 3/7] RUN … »).
suivre_construction() {
  local ligne
  while IFS= read -r ligne || [ -n "$ligne" ]; do
    printf '%s\n' "$ligne" >>"$racine/construction.log"
    if [[ $ligne =~ ^#[0-9]+\ \[([^]]*\ )?([0-9]+)/([0-9]+)\] ]]; then
      avancer "${titre_construction:-Construction}" "étape ${BASH_REMATCH[2]} sur ${BASH_REMATCH[3]}" || true
    fi
  done
}

batir() {
  "$@" 2>&1 | suivre_construction || {
    tail -n 15 "$racine/construction.log" >&2
    echec "la construction a échoué ; Cadence n'a pas été touché. Journal complet : $racine/construction.log"
  }
}

construire() {
  chmod -R go+rX "$depot" # lus dans les images par d'autres comptes
  local version=$1 images=$depot/infra/images
  etape "Construction de la version $version (jusqu'à 20 minutes la première fois)"
  : >"$racine/construction.log"
  titre_construction="Construction du service (1 sur 2)"
  batir docker build --cgroup-parent cadence.slice "${construire_options[@]}" -t "cadence-service:$version" \
    -f "$images/service/Dockerfile" "$depot"
  titre_construction="Construction de l'interface (2 sur 2)"
  batir docker build --cgroup-parent cadence.slice "${construire_options[@]}" -t "cadence-web:$version" \
    -f "$images/web/Dockerfile" "$depot"
}

construire_passes() {
  local images=$depot/infra/images nom contexte proxy
  etape "Images des agents (dans le Docker des passes)"
  titre_construction="Images des agents"
  # Le proxy de sortie, à l'image demandée par le code installé.
  proxy=$(docker run --rm --network none "cadence-service:$(reglage CADENCE_VERSION)" \
    python -c 'from cadence.bac_a_sable.configuration import IMAGE_PROXY; print(IMAGE_PROXY)')
  docker_passes image inspect "$proxy" >/dev/null 2>&1 || batir docker_passes pull "$proxy"
  while read -r nom; do
    [ -n "$nom" ] || continue
    [ -f "$images/${nom#cadence-}/Dockerfile" ] || continue
    contexte=$images
    [ "$nom" != cadence-passe-openhands ] || contexte=$images/passe-openhands
    batir docker_passes build "${construire_options[@]}" -t "$nom" \
      -f "$images/${nom#cadence-}/Dockerfile" "$contexte"
  done < <(sed -nE 's/^CADENCE_(VIBE|CLAUDE_CODE|MOTEUR_NEUTRE)_IMAGE=([a-z0-9-]+)$/\2/p' "$racine/.env" | sort -u)
}

nettoyer_images() {
  local garder nom
  garder="$(reglage CADENCE_VERSION)|$(cut -d' ' -f1 "$racine/precedente" 2>/dev/null || echo aucune)"
  docker images --format '{{.Repository}}:{{.Tag}}' | grep -E '^cadence-(service|web):' |
    { grep -vE ":($garder)\$" || true; } | while read -r nom; do docker rmi "$nom" >/dev/null 2>&1 || true; done
  for nom in docker docker_passes; do
    "$nom" image prune --force >/dev/null 2>&1 || true
    "$nom" builder prune --force --filter until=336h >/dev/null 2>&1 || true
  done
}

# --- Démarrage --------------------------------------------------------------------------------------

# Réécrit tout ce qui se déduit de .env et du dépôt : relançable, sans effet si rien n'a changé.
preparer_services() {
  local gid adresse
  gid=$(stat -c %g "$etat/docker-passes")
  adresse=$(reglage ADRESSE)
  regler_installation CADENCE_RACINE "$racine"
  regler_installation CADENCE_ETAT "$etat"
  regler_installation CADENCE_DOMAINE "${adresse#https://}"
  regler_installation CADENCE_UID_WORKER "$(stat -c %u "$etat/bac-a-sable")"
  regler_installation CADENCE_GID_PASSES "$gid"
  regler_installation CADENCE_IP_PASSERELLE "$ip_passerelle"
  module completer "$racine"
  module distribuer "$racine" "$etat" "$gid" "$ip_passerelle" "$(passes_conseillees)"
  # Compose ne voit pas qu'un fichier monté a changé : leur empreinte entre dans la définition.
  regler_installation CADENCE_EMPREINTE "$(cat "$racine"/reglages/* "$racine"/secrets/alertes/* \
    "$racine"/secrets/metriques/* "$depot"/infra/passerelle/* "$depot"/infra/prometheus/* \
    "$depot"/infra/serveur/caddy*/* "$depot/backend/src/cadence/passerelle/sortie_sure.py" |
    sha256sum | cut -c1-16)"
}

# Autorités acceptées par le proxy des passes : les publiques, plus celle de la passerelle interne.
preparer_autorites() {
  passerelle_reglee || return 0
  local nouveau
  nouveau=$(mktemp "$etat/autorites/.ca.XXXXXX")
  { cat /etc/ssl/certs/ca-certificates.crt &&
    pile exec -T passerelle-tls cat /data/caddy/pki/authorities/local/root.crt; } >"$nouveau" ||
    { rm -f "$nouveau" && return 1; }
  chmod 644 "$nouveau"
  if cmp -s "$nouveau" "$etat/autorites/ca-amont.pem"; then
    rm -f "$nouveau"
  else
    mv -f "$nouveau" "$etat/autorites/ca-amont.pem"
  fi
}

lancer() {
  "$@" >"$racine/demarrage.log" 2>&1 || {
    tail -n 15 "$racine/demarrage.log" >&2
    return 1
  }
}

base_prete() { lancer pile up --detach --wait postgres temporal; }

mettre_base_a_jour() { lancer pile run --rm --no-deps -T outils alembic upgrade head; }

demarrer_services() {
  local sans=()
  etape "Démarrage"
  ! facade_locale || exiger_port_libre "$(port_local)"
  # Données importées mais pas encore activées : tout se consulte, rien ne travaille.
  [ "$(situation)" = actif ] || sans=(--scale worker=0)
  base_prete || return 1
  copies controler || return 1
  if ! pile run --rm --no-deps -T outils alembic current --check-heads >/dev/null 2>&1; then
    echo "La base n'est pas à jour pour cette version de Cadence." >&2
    return 1
  fi
  if passerelle_reglee; then
    lancer pile up --detach --wait passerelle-tls || return 1
    preparer_autorites || return 1
  fi
  lancer pile up --detach --wait --remove-orphans "${sans[@]}" || return 1
  verifier_de_l_exterieur
}

arreter_cadence() { pile stop worker api >/dev/null 2>&1; }

verifier_de_l_exterieur() {
  local adresse domaine port essai
  adresse=$(reglage ADRESSE)
  domaine=${adresse#https://}
  port=$(reglage CADENCE_PORT_HTTPS)
  if facade_locale; then
    curl -fsS --noproxy '*' --max-time 10 -H "Host: $domaine" -o /dev/null \
      "http://127.0.0.1:$(port_local)/api/sante" 2>/dev/null ||
      { echo "Cadence ne répond pas sur son port $(port_local)." >&2 && return 1; }
  fi
  for essai in 1 2 3 4; do
    if curl -fsS --noproxy '*' --max-time 10 --resolve "$domaine:${port:-443}:127.0.0.1" -o /dev/null \
      "$adresse${port:+:$port}/api/sante" 2>/dev/null; then
      echo "  Cadence répond à $adresse"
      return 0
    fi
    sleep "$essai"
  done
  if facade_locale; then
    cat <<FIN
  Cadence tourne sur le port $(port_local) de ce serveur, mais $adresse ne répond pas encore en HTTPS :
  - relier le Caddy de ce serveur : sudo cadence relier-caddy
  - puis vérifier que l'enregistrement DNS de $domaine (type A) porte bien l'adresse de ce serveur.
FIN
    return 0
  fi
  cat <<FIN
  Cadence tourne, mais $adresse ne répond pas encore en HTTPS. Vérifier que :
  - l'enregistrement DNS de $domaine (type A) porte bien l'adresse de ce serveur ;
  - l'hébergeur laisse entrer les ports 80 et 443.
  Le certificat est redemandé tout seul. Détail : sudo cadence journaux caddy
FIN
}

poser_unites() {
  [ -d /run/systemd/system ] || return 0
  garder_ce_script
  cp "$depot"/infra/serveur/systemd/cadence-*.{service,timer,socket} "$unites/"
  chmod 644 "$unites"/cadence-*.{service,timer,socket}
  systemctl daemon-reload
  systemctl enable --quiet --now cadence-surveillance.timer cadence-sauvegarde.timer \
    cadence-essai-restauration.timer cadence-gestion.socket
  systemctl enable --quiet cadence-reprise.service
}

# Une version d'avant l'écran « Serveur » revient : ses unités s'en vont avec lui.
ranger_unites() {
  [ -d /run/systemd/system ] && [ ! -e "$depot/infra/serveur/systemd/cadence-gestion.socket" ] || return 0
  systemctl disable --quiet --now cadence-gestion.socket cadence-reprise.service 2>/dev/null || true
  rm -f "$unites"/cadence-gestion.socket "$unites"/cadence-gestion@.service "$unites"/cadence-reprise.service
  systemctl daemon-reload
}

# Copie de ce script hors du dépôt : elle finit une action coupée même si le dépôt est déjà revenu
# à une version qui ne sait pas le faire.
garder_ce_script() {
  cp "${BASH_SOURCE[0]}" "$prive/.cadence.sh.nouveau"
  chmod 700 "$prive/.cadence.sh.nouveau"
  mv -f "$prive/.cadence.sh.nouveau" "$prive/cadence.sh"
}

# --- Installer, migrer ------------------------------------------------------------------------------

installer() {
  local adresse=${1:-$(reglage ADRESSE)}
  [ -n "$adresse" ] || echec "indiquer l'adresse : sudo cadence installer https://cadence.example.org"
  case $(situation) in
  neuf) ;;
  actif) echec "Cadence est déjà installé. Pour changer de version : sudo cadence mettre-a-jour" ;;
  *) echec "des données ont été importées ici. Terminer par « sudo cadence activer », ou les écarter par « sudo cadence abandonner »." ;;
  esac
  choisir_facade
  construire "$(version_du_depot)"
  regler_installation CADENCE_VERSION "$(version_du_depot)"
  adresse=$(module adresse "$adresse") || exit 1
  regler_installation ADRESSE "$adresse"
  module initialiser "$racine" "$adresse"
  module verifier "$racine" "$adresse" || {
    echo "Remplir ces variables : sudo cadence regler ; puis : sudo cadence installer" >&2
    exit 1
  }
  preparer_services
  construire_passes
  base_prete || echec "PostgreSQL ou Temporal ne démarre pas."
  mettre_base_a_jour || echec "la base n'a pas pu être créée."
  passer_a actif
  demarrer_services || echec "un service ne démarre pas. Voir : sudo cadence etat"
  poser_unites
  etape "Essai d'envoi d'un courriel"
  essayer_courriel || true
  cat <<FIN
CADENCE EST INSTALLÉ. Reste à faire :$(! facade_locale || printf '\n0. Relier le Caddy de ce serveur : sudo cadence relier-caddy')
1. Dans l'App GitHub « Orchestrateur », adresse de retour : $adresse/api/auth/rappel
2. Autoriser votre compte GitHub : sudo cadence utilisateur ajouter <votre compte>
3. sudo cadence configurer-sauvegarde
FIN
}

importer() {
  local source=${1:-} adresse nom copie
  [ -d "$source" ] || echec "indiquer le dossier préparé sur le poste : sudo cadence importer <dossier>"
  [ "$(situation)" != actif ] ||
    echec "Cadence est déjà actif ici : importer remplacerait ses projets. Rien n'a changé."
  adresse=$(sed -n 's/^ADRESSE=//p' "$source/migration.env" 2>/dev/null || true)
  [ -n "$adresse" ] || echec "$source n'est pas un transfert : le préparer par « make migrer-vers-serveur »."
  nom=$(basename "$(cd "$source" && pwd)")
  copie=$racine/sauvegardes/$nom
  if [ "$(cd "$source" && pwd -P)" != "$copie" ]; then
    rm -rf "$copie.partiel" && cp -R "$source" "$copie.partiel"
    chown -R root:root "$copie.partiel" && chmod -R go= "$copie.partiel"
    rm -rf "$copie" && mv "$copie.partiel" "$copie"
  fi
  choisir_facade
  construire "$(version_du_depot)"
  regler_installation CADENCE_VERSION "$(version_du_depot)"
  adresse=$(module adresse "$adresse") || exit 1
  regler_installation ADRESSE "$adresse"
  etape "Configuration"
  module reprendre "$copie" "$racine"
  module initialiser "$racine" "$adresse"
  module verifier "$racine" "$adresse" || {
    echo "Compléter : sudo cadence regler ; puis relancer la même commande." >&2
    exit 1
  }
  # Dès ici, rien ne peut démarrer de travail avant « activer ».
  passer_a importation
  cp "$copie/migration.env" "$racine/migration.env"
  preparer_services
  construire_passes
  etape "Données"
  arreter_cadence || true
  base_prete || echec "PostgreSQL ou Temporal ne démarre pas."
  copies restaurer "$copie" >"$racine/demarrage.log" 2>&1 ||
    { tail -n 5 "$racine/demarrage.log" >&2 && echec "les données n'ont pas été reprises. Corriger, puis relancer la même commande."; }
  if [ -f "$copie/comptes.txt" ]; then
    copies compter | diff "$copie/comptes.txt" - >/dev/null ||
      echec "les données reprises ne sont pas identiques à celles de la copie. Ne pas activer, et le signaler."
    echo "  identiques à la copie : $(total "$copie/comptes.txt")"
  fi
  mettre_base_a_jour || echec "la base n'a pas pu être mise à jour."
  passer_a en-attente
  demarrer_services || echec "un service ne démarre pas. Voir : sudo cadence etat"
  poser_unites
  etape "Essai d'envoi d'un courriel"
  essayer_courriel || true
  cat <<FIN

DONNÉES IMPORTÉES. Aucun travail n'a commencé.$(! facade_locale || printf '\n0. Relier le Caddy de ce serveur : sudo cadence relier-caddy')
1. Dans l'App GitHub « Orchestrateur » : adresse de retour  $adresse/api/auth/rappel
2. Ouvrir $adresse, se connecter, vérifier vos projets. Ne rien décider ni lancer pour l'instant.
3. Tout y est : sudo cadence activer          (à partir de là, plus de retour au poste)
   Un problème : sudo cadence abandonner      (donne le code qui rend la main au poste)
FIN
  [ "$(cd "$source" && pwd -P)" = "$copie" ] ||
    echo "Après activation, effacer la copie envoyée, qui contient vos clés : rm -r $source"
}

activer() {
  [ "$(situation)" = en-attente ] || echec "rien à activer ici (situation : $(situation))."
  confirmer "Ce serveur va reprendre vos projets là où ils en étaient. Ensuite, le retour au poste n'est plus possible."
  passer_a actif
  demarrer_services || echec "un service ne démarre pas. Voir : sudo cadence etat"
  echo "CADENCE EST ACTIF ICI. Reste à faire : sudo cadence configurer-sauvegarde"
}

abandonner() {
  local code
  case $(situation) in
  importation | en-attente | abandonne) ;;
  actif) echec "ce serveur a été activé : il a pu avancer sur vos projets, et le poste referait ce travail. Le retour n'est plus possible." ;;
  *) echec "rien n'a été importé ici." ;;
  esac
  code=$(sed -n 's/^CODE=//p' "$racine/migration.env" 2>/dev/null || true)
  # Dans cet ordre : une fois le code donné, plus rien ne doit pouvoir démarrer.
  passer_a abandonne
  pile down >/dev/null 2>&1 || true
  echo "Cadence est arrêté ici, et ne démarrera plus avec ces données."
  [ -z "$code" ] || echo "Sur le poste, depuis backend/ : make revenir-au-poste CODE=$code"
}

# --- Mise à jour et retour ----------------------------------------------------------------------------

# Une opération qui arrête Cadence note ici où elle en est. Coupée (connexion, programme tué,
# redémarrage), elle se reprend ou s'annule d'après ces seules lignes.
operation() { champ "$prive/operation" "$1"; }

noter_operation() { # noter_operation <nom> <valeur>
  {
    [ ! -f "$prive/operation" ] || grep -v "^$1=" "$prive/operation" || true
    echo "$1=$2"
  } >"$prive/.operation.nouveau"
  sync "$prive/.operation.nouveau"
  mv -f "$prive/.operation.nouveau" "$prive/operation"
}

commencer_operation() { # commencer_operation <type>
  rm -f "$prive/operation"
  noter_operation type "$1"
}

finir_operation() { rm -f "$prive/operation"; }

cadence_tourne() {
  [ "$(pile ps --status running --services | grep -cxE 'api|worker')" = 2 ]
}

exiger_sans_coupure() {
  case $(operation type) in
  "") ;;
  mise-a-jour) echec "une mise à jour a été coupée. La finir : sudo cadence reprendre ; ou revenir à la version d'avant : sudo cadence annuler" ;;
  *) echec "une opération a été coupée. La finir : sudo cadence reprendre" ;;
  esac
}

mettre_a_jour() {
  [ "$(situation)" = actif ] || echec "Cadence n'est pas actif ici (situation : $(situation))."
  local ancienne cible libres
  case $(operation type) in
  mise-a-jour)
    etape "Une mise à jour avait été coupée : elle reprend"
    reprendre
    return
    ;;
  sauvegarde) finir_operation ;; # la suite relance Cadence
  esac
  ancienne=$(git -C "$depot" rev-parse HEAD)
  etape "Recherche de la dernière version"
  timeout 300 git -C "$depot" fetch --quiet origin "$branche" || echec "GitHub ne répond pas. Rien n'a changé."
  cible=$(git -C "$depot" rev-parse FETCH_HEAD)
  if [ "$ancienne" = "$cible" ] && [ "$(reglage CADENCE_VERSION)" = "$(version_du_depot)" ]; then
    finir_operation # un retour coupé, puis terminé autrement
    noter_disponible "$cible"
    echo "Cadence est déjà à jour."
    return 0
  fi
  libres=$(($(df --output=avail -BM "$racine" | tail -1 | tr -dc 0-9) / 1024))
  [ "$libres" -ge 3 ] || echec "il ne reste que $libres Go sur le disque, il en faut 3 pour construire la nouvelle version. Rien n'a changé."
  commencer_operation mise-a-jour
  noter_operation ancienne "$ancienne"
  noter_operation ancienne_version "$(reglage CADENCE_VERSION)"
  noter_operation cible "$cible"
  poser_version "$cible"
  # La suite appartient à la nouvelle version, ce fichier compris. Le verrou suit (descripteur 9).
  exec "$depot/infra/serveur/cadence.sh" _mettre-a-jour "$ancienne"
}

# Une version d'avant l'écran « Serveur » appelle cette suite depuis la connexion du porteur, verrou
# tenu. Le descripteur du verrou passe à l'unité détachée : il n'est libre à aucun moment.
suite_de_mise_a_jour() {
  local id
  if [ -z "${CADENCE_ACTION:-}" ] && [ -d /run/systemd/system ]; then
    poser_unites
    id=$(nouvel_identifiant)
    detacher --pipe _continuer "$id" "$(demandeur)" "$1" <&9 >/dev/null 2>&1 &
    exec 9>&-
    suivre "$id"
    return
  fi
  finir_mise_a_jour "$1"
}

# Remet code, réglages et données d'avant. Relançable : ne s'appuie que sur l'opération notée.
defaire_mise_a_jour() {
  local ancienne ancienne_version copie_faite base_changee
  ancienne=$(operation ancienne) ancienne_version=$(operation ancienne_version)
  copie_faite=$(operation copie) base_changee=$(operation base_changee)
  noter_operation sens annulation
  # Les conteneurs de cette version vont disparaître, leurs journaux avec.
  if [ "$base_changee" = oui ]; then
    pile logs --tail 20 api worker >"$racine/echec-mise-a-jour.log" 2>&1
    echo "Dernières lignes de cette version : $racine/echec-mise-a-jour.log" >&2
  fi
  avancer "Retour à la version d'avant" || true
  poser_version "$ancienne"
  regler_installation CADENCE_VERSION "$ancienne_version"
  if [ -n "$copie_faite" ] || [ "$base_changee" = oui ] || ! cadence_tourne; then
    # Le script d'avant, avec sa pile à lui.
    if [ "$base_changee" = oui ]; then
      arreter_cadence
      base_prete
      # Remises une seule fois : une annulation coupée ensuite n'oublie rien de plus en reprenant.
      copies restaurer "$copie_faite" >/dev/null 2>&1 && noter_operation base_changee non
      ecarter_passes_inconnues "$copie_faite" >&2
    fi
    pile down >/dev/null 2>&1
    "$depot/infra/serveur/cadence.sh" _relancer
  fi
  ranger_unites
  if cadence_tourne; then
    finir_operation
    echo "Cadence tourne de nouveau dans sa version d'avant ($ancienne_version). Rien n'est perdu." >&2
  else
    echo "Cadence n'a pas pu redémarrer. Réessayer : sudo cadence reprendre. Sinon, docs/EXPLOITATION.md, « Rien ne démarre »." >&2
    return 1
  fi
}

serveur_s_arrete() { [ "$(systemctl is-system-running 2>/dev/null)" = stopping ]; }

finir_mise_a_jour() {
  local version
  version=$(version_du_depot)
  if [ "$(operation type)" != mise-a-jour ]; then
    # Commencée par une version qui ne notait rien : celle des services dit d'où l'on part, même si
    # un premier essai coupé avait déjà changé le code.
    commencer_operation mise-a-jour
    noter_operation ancienne_version "$(reglage CADENCE_VERSION)"
    noter_operation ancienne "$(git -C "$depot" rev-parse --verify --quiet "$(reglage CADENCE_VERSION)^{commit}" || echo "$1")"
    noter_operation cible "$(git -C "$depot" rev-parse HEAD)"
  fi
  garder_ce_script
  annuler_sur_echec() {
    trap - EXIT
    set +e
    # Serveur qui s'éteint : l'annulation serait coupée elle aussi. Elle se fera au démarrage.
    ! serveur_s_arrete || exit 1
    echo "La mise à jour a échoué, pour la raison écrite ci-dessus. Retour à la version d'avant…" >&2
    defaire_mise_a_jour
    exit 1
  }
  trap annuler_sur_echec EXIT
  # Coupée alors que tout était fait, ou presque : ni reconstruction, ni second arrêt.
  if ! nouvelle_version_en_marche; then
    # Tout ce qui est long se fait pendant que Cadence tourne.
    construire "$version"
    regler_installation CADENCE_VERSION "$version"
    module verifier "$racine" "$(reglage ADRESSE)" || exit 1
    construire_passes
    etape "Arrêt court : les passes en cours continuent, la nouvelle version les reprendra"
    preparer_services
    arreter_cadence
    # Reprise d'une mise à jour coupée : la copie d'avant la migration est la seule bonne.
    if [ ! -d "$(operation copie)" ]; then
      faire_copie
      noter_operation copie "$copie"
    fi
    noter_operation base_changee oui
    etape "Mise à jour des données"
    mettre_base_a_jour || exit 1
    # Conteneurs et réseaux refaits à neuf : Compose rebranche mal un conteneur gardé sur un réseau
    # dont la définition a changé.
    pile down >/dev/null 2>&1
  fi
  demarrer_services || exit 1
  etape "Dernier contrôle"
  worker_tient || exit 1
  trap - EXIT
  echo "$(operation ancienne_version) $(operation ancienne) $(operation copie)" >"$racine/precedente"
  finir_operation
  poser_unites
  noter_disponible "$(git -C "$depot" rev-parse HEAD)"
  nettoyer_images
  echo "CADENCE EST À JOUR : version $version. Retour possible juste après : sudo cadence revenir"
}

# Finit ce qui a été coupé, dans le sens où c'était parti.
reprendre() {
  case $(operation type) in
  mise-a-jour)
    if [ "$(operation sens)" = annulation ]; then
      annuler
      return
    fi
    poser_version "$(operation cible)"
    exec "$depot/infra/serveur/cadence.sh" _mettre-a-jour "$(operation ancienne)"
    ;;
  retour) finir_retour ;;
  sauvegarde)
    demarrer_services || echec "un service ne démarre pas. Voir : sudo cadence etat"
    finir_operation
    echo "CADENCE EST RELANCÉ. La sauvegarde coupée reste à refaire : sudo cadence sauvegarder"
    ;;
  *) echec "rien n'a été coupé : rien à reprendre." ;;
  esac
}

# Mise à jour coupée alors que la nouvelle version tournait déjà : il s'y fait du travail, que
# remettre la copie d'avant oublierait.
nouvelle_version_en_marche() {
  [ "$(operation type)" = mise-a-jour ] && [ "$(operation base_changee)" = oui ] &&
    [ "$(operation sens)" != annulation ] && cadence_tourne
}

annuler() {
  [ "$(operation type)" = mise-a-jour ] || echec "aucune mise à jour coupée à annuler."
  ! nouvelle_version_en_marche ||
    echec "la nouvelle version tourne déjà : annuler oublierait ce qui s'y est fait. Finir la mise à jour (sudo cadence reprendre), puis, au besoin, revenir à la version d'avant (sudo cadence revenir)."
  etape "Retour à la version d'avant"
  if ! defaire_mise_a_jour; then exit 1; fi
  echo "MISE À JOUR ANNULÉE."
}

# Un worker qui s'arrête au bout de quelques secondes a pu paraître en bonne santé.
worker_tient() {
  local avant apres
  avant=$(docker inspect --format '{{.State.StartedAt}}' "$(pile ps --quiet worker)")
  sleep "${CADENCE_ATTENTE_WORKER:-15}"
  apres=$(docker inspect --format '{{.State.StartedAt}}' "$(pile ps --quiet worker)")
  [ "$avant" = "$apres" ] || { echo "Le worker redémarre sans cesse : sudo cadence journaux worker" >&2 && return 1; }
}

annoncer_retour() {
  local version commit copie
  exiger_sans_coupure
  [ -s "$racine/precedente" ] || echec "aucune version précédente connue."
  # shellcheck disable=SC2034 # lu pour sa place dans la ligne
  read -r version commit copie <"$racine/precedente"
  [ -d "$copie" ] || echec "la copie d'avant la mise à jour n'est plus là. Choisir une copie dans « sudo cadence etat », puis : sudo cadence restaurer <dossier>"
  confirmer "Retour à la version $version, avec les données d'avant la mise à jour ($(basename "$copie")). Le travail fait depuis sera oublié par Cadence. L'état présent est d'abord copié."
}

revenir() {
  local version commit copie
  oui=oui annoncer_retour
  read -r version commit copie <"$racine/precedente"
  commencer_operation retour
  noter_operation version "$version"
  noter_operation commit "$commit"
  noter_operation copie "$copie"
  finir_retour
}

finir_retour() {
  etape "Retour à la version d'avant"
  arreter_cadence || true
  poser_version "$(operation commit)"
  regler_installation CADENCE_VERSION "$(operation version)"
  rm -f "$racine/precedente"
  exec "$depot/infra/serveur/cadence.sh" _restaurer "$(operation copie)"
}

# --- Actions suivies : détachées de la connexion, visibles à l'écran ---------------------------------------

nouvel_identifiant() { od -An -N16 -tx1 /dev/urandom | tr -d ' \n'; }

demandeur() { [ "${CADENCE_SUR_PLACE:-}" = oui ] && echo automatique || echo "${SUDO_USER:-root} (SSH)"; }

# Lance l'action dans une unité systemd à elle : la fin d'une connexion ne l'arrête pas. Une seule
# unité de ce nom peut exister. À sa fin, même brutale, `_solder` écrit ce qu'il en est.
detacher() { # detacher [option de systemd-run] <commande interne> <identifiant> <demandeur> [suite]
  local options=() nom valeur
  while [[ ${1:-} = --* ]]; do options+=("$1") && shift; done
  garder_ce_script
  # Réglages d'un serveur particulier : transmis par un fichier, jamais en argument.
  for nom in HOME SUDO_USER HTTPS_PROXY HTTP_PROXY NO_PROXY https_proxy http_proxy no_proxy \
    $(compgen -A export CADENCE_ | grep -vxE 'CADENCE_(ACTION|SUR_PLACE)' || true); do
    valeur=${!nom:-}
    valeur=${valeur//\\/\\\\}
    [ -z "$valeur" ] || printf '%s="%s"\n' "$nom" "${valeur//\"/\\\"}"
  done >"$prive/environnement"
  systemd-run --quiet --collect --unit "$unite_action" --description "Cadence : action suivie" \
    --property "EnvironmentFile=$prive/environnement" --property "ExecStopPost=$prive/cadence.sh _solder" --property TimeoutStopSec=20min \
    "${options[@]}" "$prive/cadence.sh" "$@"
}

# Ligne de l'action terminée : identifiant, action, demandeur, début, fin, résultat, message.
# Rien tant qu'aucune action n'est finie : le fichier n'existe pas encore sur un serveur neuf.
terminee() { { awk -F'\t' -v id="$1" '$1 == id' "$public/historique" 2>/dev/null || true; } | tail -1; }

# Affiche ce que fait l'action, puis rend son résultat. La fermer ne l'arrête pas.
suivre() {
  local id=$1 journal=$prive/journaux/$1 lu=0 taille dit="" nouveau essai
  quitter_le_suivi() {
    echo
    echo "L'action continue seule. La suivre de nouveau : sudo cadence suivre"
    exit 130
  }
  trap quitter_le_suivi INT
  for essai in 1 2 3 4 5 6 7 8 9 10; do
    [ ! -e "$journal" ] || break
    sleep "0.$essai"
  done
  while true; do
    nouveau=$(terminee "$id")
    taille=$(stat -c %s "$journal" 2>/dev/null || echo 0)
    if [ "$taille" -gt "$lu" ]; then
      tail -c "+$((lu + 1))" "$journal" | head -c "$((taille - lu))"
      lu=$taille
    fi
    [ -z "$nouveau" ] || break
    if [ "$(champ "$public/action" id)" = "$id" ] && [ "$(champ "$public/action" detail)" != "$dit" ]; then
      dit=$(champ "$public/action" detail)
      [ -z "$dit" ] || echo "  $(champ "$public/action" etape), $dit"
    fi
    systemctl is-active --quiet "$unite_action" || { sleep 1 && solder && [ -n "$(terminee "$id")" ]; } ||
      echec "l'action n'a pas démarré, ou a disparu. Voir : sudo cadence etat"
    sleep 1
  done
  trap - INT
  case $(cut -f6 <<<"$nouveau") in
  reussie) return 0 ;;
  interrompue) echec "$(cut -f7 <<<"$nouveau")" ;;
  *) exit 1 ;;
  esac
}

suivre_la_derniere() {
  local id
  id=$(champ "$public/action" id)
  [ -n "$id" ] || echec "aucune action à suivre."
  suivre "$id"
}

# Depuis une connexion : tout ce qui demande une réponse, puis l'action détachée, puis son suivi.
demander() {
  local id
  [ "$1" != revenir ] || annoncer_retour
  if [ "${CADENCE_SUR_PLACE:-}" = oui ] || [ ! -d /run/systemd/system ]; then
    id=$(nouvel_identifiant)
    # Pas de « || » ici : il couperait l'arrêt à la première erreur dans tout ce qui suit.
    set +e
    (executer_action "$1" "$id" "$(demandeur)")
    set -e
    cat "$prive/journaux/$id"
    [ "$(terminee "$id" | cut -f6)" = reussie ] || exit 1
    return 0
  fi
  libre || echec "une autre commande cadence est en cours (sauvegarde, mise à jour…). La suivre : sudo cadence suivre"
  id=$(nouvel_identifiant)
  detacher _executer "$1" "$id" "$(demandeur)" 9>&- || echec "l'action n'a pas pu être lancée. Voir : sudo cadence etat"
  suivre "$id"
}

# Personne ne tient le verrou. Un essai sur un autre descripteur : rien n'est gardé.
libre() { (flock --timeout 0.3 8) 8>>"$racine/.verrou"; }

commencer_action() { # commencer_action <identifiant> <action> <demandeur>
  printf 'id=%s\naction=%s\nacteur=%s\ndebut=%s\netape=Préparation\netape_le=%s\ndetail=\nresultat=en-cours\n' \
    "$1" "$2" "$3" "$(date +%s)" "$(date +%s)" | publier action
}

terminer_action() { # terminer_action <résultat> <message>
  local fin message
  fin=$(date +%s)
  message=$(une_ligne <<<"$2")
  {
    grep -vE '^(resultat|fin|message|detail)=' "$public/action"
    printf 'resultat=%s\nfin=%s\nmessage=%s\n' "$1" "$fin" "$message"
  } | publier action
  {
    tail -n 49 "$public/historique" 2>/dev/null || true
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(champ "$public/action" id)" "$(champ "$public/action" action)" \
      "$(champ "$public/action" acteur)" "$(champ "$public/action" debut)" "$fin" "$1" "$message"
  } | publier historique
  find "$prive/journaux" -type f -mtime +30 -delete 2>/dev/null || true
}

# Ce que lira le porteur : une phrase, sans commande ni journal.
message_de_fin() { # message_de_fin <action> <résultat> <journal>
  local raison
  if [ "$2" = reussie ]; then
    case $1 in
    mettre-a-jour)
      grep -q "est déjà à jour" "$3" && echo "Cadence était déjà à jour." ||
        echo "Version $(reglage CADENCE_VERSION) installée."
      ;;
    revenir) echo "Version $(reglage CADENCE_VERSION) et ses données remises." ;;
    reprendre) echo "L'opération coupée est terminée. Version $(reglage CADENCE_VERSION)." ;;
    annuler) echo "Cadence tourne dans sa version d'avant, $(reglage CADENCE_VERSION). Rien n'est perdu." ;;
    sauvegarder)
      grep -q "que sur ce serveur" "$3" && echo "Copie faite, mais seulement sur ce serveur : la sauvegarde extérieure n'est pas réglée." ||
        echo "Copie chiffrée, envoyée hors du serveur et relue."
      ;;
    essayer-restauration) echo "La dernière copie se restaure, avec les mêmes données." ;;
    essayer-courriel) echo "Message accepté par votre relais. Vérifiez qu'il est arrivé, au besoin dans les indésirables." ;;
    esac
    return 0
  fi
  raison=$(sed -n -e 's/^ARRÊT : //p' -e 's/^COURRIEL NON ENVOYÉ : /courriel non envoyé : /p' "$3" | head -1)
  raison=${raison:-"la cause est dans le journal du serveur (sudo cadence suivre)."}
  echo "Échec : $raison$(grep -o "Cadence tourne de nouveau dans sa version d'avant.*" "$3" | tail -1 | sed 's/^/ /')"
}

# Corps de l'unité détachée. Le résultat est écrit par ce script-ci, chargé en entier : une action
# qui change la version installée ne change pas celui qui en rend compte.
executer_action() {
  local action=$1 id=$2 acteur=$3 ancienne=${4:-} journal code debut
  journal=$prive/journaux/$id
  [[ $id =~ ^[0-9a-f]{32}$ ]] || echec "identifiant refusé."
  case $action in
  sauvegarder | essayer-restauration) verrouiller 1800 ;;
  _continuer)
    action=mettre-a-jour
    exec 9<&0 # le verrou, déjà tenu
    flock --nonblock 9 || verrouiller 30
    ;;
  *) verrouiller 30 ;;
  esac
  export CADENCE_ACTION=$id
  commencer_action "$id" "$action" "$acteur"
  debut=$SECONDS
  set +e
  (
    set -e
    case $action in
    mettre-a-jour) if [ -n "$ancienne" ]; then finir_mise_a_jour "$ancienne"; else mettre_a_jour; fi ;;
    revenir) revenir ;;
    reprendre) reprendre ;;
    annuler) annuler ;;
    sauvegarder) sauvegarder_ailleurs ;;
    essayer-restauration)
      exiger_sans_coupure
      essayer_restauration
      ;;
    essayer-courriel) essayer_courriel ;;
    *) echec "action inconnue." ;;
    esac
  ) >"$journal" 2>&1 </dev/null
  code=$?
  set -e
  # Serveur qui s'éteint : le résultat se saura au démarrage.
  ! serveur_s_arrete || [ "$code" = 0 ] || exit 1
  ranger_unites
  surveiller >/dev/null 2>&1 || true
  [ "$code" = 0 ] && code=reussie || code=echouee
  echo "  terminé en $(((SECONDS - debut) / 60)) min $(((SECONDS - debut) % 60)) s" >>"$journal"
  terminer_action "$code" "$(message_de_fin "$action" "$code" "$journal")"
  [ "$code" = reussie ]
}

# Une action dite « en cours » que plus personne ne fait : coupée. L'écrire, une fois. L'état se lit
# verrou tenu : lu avant, une action qui finit à cet instant serait dite coupée alors qu'elle a réussi.
solder() {
  (
    flock --timeout 0.3 8 || exit 0
    [ "$(champ "$public/action" resultat)" = en-cours ] || exit 0
    dire_coupee
  ) 8>>"$racine/.verrou"
}

dire_coupee() {
  case $(operation type) in
  "") terminer_action interrompue "Coupée avant la fin. Cadence n'a pas été changé : vous pouvez la relancer." ;;
  sauvegarde) terminer_action interrompue "Coupée pendant la copie, Cadence arrêté : il va être relancé." ;;
  *) terminer_action interrompue "Coupée à l'étape « $(champ "$public/action" etape) ». Elle peut être reprise ou annulée." ;;
  esac
}

# Après la fin d'une unité, ou au démarrage du serveur. Cadence arrêté par une opération coupée :
# personne ne verrait l'écran, il se remet donc en marche seul, dans sa version d'avant. Si la nouvelle
# tourne déjà, la mise à jour se finit aussitôt, avant que du travail ne dépende d'un choix en attente.
reparer() {
  local essais essai sens=reprendre
  [ -f "$prive/operation" ] || return 0
  for essai in $(seq 60); do
    docker info >/dev/null 2>&1 && docker_passes info >/dev/null 2>&1 && break
    sleep 5
  done
  while systemctl is-active --quiet "$unite_action"; do sleep 1; done
  sleep 2
  solder
  libre || return 0
  if nouvelle_version_en_marche; then
    sens=reprendre
  elif cadence_tourne; then
    return 0
  elif [ "$(operation type)" = mise-a-jour ]; then
    sens=annuler
  fi
  essais=$(operation essais)
  [ "${essais:-0}" -lt 2 ] || return 0
  noter_operation essais "$((${essais:-0} + 1))"
  detacher _executer "$sens" "$(nouvel_identifiant)" automatique
}

# Demande venue de l'API par le socket de systemd (ADR 0035). Rien de ce qu'elle contient n'est
# utilisé avant d'avoir été contrôlé, et l'action est encore comparée ici à une liste écrite.
recevoir() {
  local dit verdict action id acteur service
  dit=$(timeout 10 head -c 1024 | docker run --rm --interactive --network none --read-only \
    --cap-drop ALL --security-opt no-new-privileges --memory 256m --cgroup-parent cadence.slice \
    --user 0:0 --volume "$prive:/prive" "cadence-service:$(reglage CADENCE_VERSION)" \
    python -m cadence.gestion_serveur recevoir /prive 2>/dev/null) || dit=""
  IFS=$'\t' read -r verdict action id acteur <<<"$dit"
  refuser_demande() {
    echo "demande refusée : $1" >&2 # journal de systemd
    printf 'NON\n%s\n' "$1" 2>/dev/null || true # le demandeur a pu raccrocher
    exit 0
  }
  [ -n "$verdict" ] || refuser_demande "le serveur n'a pas pu lire la demande"
  [ "$verdict" = ACCEPTEE ] || refuser_demande "$action"
  echo "demande acceptée : $action, par $acteur ($id)" >&2
  case $action in
  journaux-*)
    service=${action#journaux-}
    grep -qxF -- "$service" <<<"$(services_attendus)" || refuser_demande "ce service n'existe pas sur ce serveur"
    printf 'OUI\n'
    pile logs --no-color --no-log-prefix --timestamps --tail 300 "$service" 2>&1 |
      docker run --rm --interactive --network none --read-only --cap-drop ALL \
        --security-opt no-new-privileges --memory 512m --cgroup-parent cadence.slice --user 0:0 \
        --volume "$racine/.env:/racine/.env:ro" --volume "$racine/secrets:/racine/secrets:ro" \
        "cadence-service:$(reglage CADENCE_VERSION)" python -m cadence.gestion_serveur masquer /racine 2>/dev/null
    ;;
  mettre-a-jour | revenir | reprendre | annuler | sauvegarder | essayer-restauration | essayer-courriel)
    libre && ! systemctl is-active --quiet "$unite_action" ||
      refuser_demande "une autre action est en cours sur le serveur : attendez qu'elle se termine"
    detacher _executer "$action" "$id" "$acteur" 1>&2 || refuser_demande "le serveur n'a pas pu lancer cette action"
    for _ in $(seq 20); do
      [ "$(champ "$public/action" id)" != "$id" ] || break
      sleep 0.5
    done
    [ "$(champ "$public/action" id)" = "$id" ] || refuser_demande "l'action n'a pas démarré : une autre commande est peut-être en cours"
    printf 'OUI\n'
    ;;
  *) refuser_demande "action inconnue" ;;
  esac
}

# --- Copies ---------------------------------------------------------------------------------------------

# Copie complète, api et worker arrêtés par l'appelant. Laisse son dossier dans `copie`.
copie=""
faire_copie() {
  local dit
  etape "Copie des données"
  base_prete || echec "PostgreSQL ou Temporal ne démarre pas."
  dit=$(copies sauvegarder) || echec "la copie a échoué."
  copie=$(sed -n 's/^Sauvegarde complète : //p' <<<"$dit")
  [ -d "$copie" ] || echec "la copie a échoué."
  copies compter >"$copie/comptes.txt"
  # Ce que la base ne contient pas : sans la clé du coffre, les clés enregistrées sont perdues.
  cp "$racine/.env" "$copie/configuration.env"
  cp "$racine"/reglages/*.yaml "$copie/" 2>/dev/null || true
  printf 'ADRESSE=%s\n' "$(reglage ADRESSE)" >"$copie/migration.env"
  git -C "$depot" rev-parse HEAD >"$copie/version.txt"
  echo "  $copie"
}

# Copie, puis redémarrage quoi qu'il arrive.
sauvegarder() {
  local debut=$SECONDS
  tournait=non
  [ "$(situation)" != actif ] || tournait=oui
  relancer() {
    # Serveur qui s'éteint : l'opération notée sera finie au démarrage.
    ! serveur_s_arrete || return 0
    [ "$tournait" = oui ] || return 0
    if demarrer_services >/dev/null; then
      finir_operation
    else
      echo "Cadence n'a pas redémarré : sudo cadence reprendre" >&2
    fi
  }
  exiger_sans_coupure
  [ "$tournait" = non ] || commencer_operation sauvegarde
  trap relancer EXIT
  arreter_cadence || true
  faire_copie
  trap - EXIT
  relancer
  echo "  arrêt de $((SECONDS - debut)) s ; les passes en cours ont continué"
}

# Les données d'une copie ne connaissent pas les passes lancées après elle : personne ne les
# relirait, elles garderaient leur place et pourraient encore pousser du code. Les autres continuent.
ecarter_passes_inconnues() {
  local limite passe creee inconnues=()
  limite=$(stat -c %Y "$1/postgres.dump")
  while read -r passe; do
    [ -n "$passe" ] || continue
    creee=$(docker_passes inspect --format '{{.Created}}' "$passe")
    [ "$(date -d "$creee" +%s)" -le "$limite" ] ||
      inconnues+=("$(docker_passes inspect --format '{{index .Config.Labels "cadence.passe"}}' "$passe")")
  done < <(docker_passes ps --all --quiet --filter label=cadence.passe)
  [ "${#inconnues[@]}" -gt 0 ] || return 0
  pile run --rm --no-deps -T worker python - "${inconnues[@]}" <<'FIN' >/dev/null
import asyncio, sys, uuid
from cadence.bac_a_sable.configuration import ConfigurationBacASable
from cadence.bac_a_sable.runner import Runner

runner = Runner(ConfigurationBacASable())
for passe in sys.argv[1:]:
    asyncio.run(runner.supprimer(uuid.UUID(passe)))
FIN
  echo "  ${#inconnues[@]} passe(s) lancée(s) après cette copie : arrêtée(s)"
}

restaurer() {
  local source=${1:-}
  [ -d "$source" ] || echec "indiquer le dossier : sudo cadence restaurer $racine/sauvegardes/<date>"
  source=$(cd "$source" && pwd)
  confirmer "Les données de Cadence seront remplacées par celles de $(basename "$source"). L'état présent est d'abord copié."
  finir_restauration "$source"
}

finir_restauration() {
  local source=$1
  [ -f "$source/configuration.env" ] || echec "$source n'est pas une copie complète du serveur."
  arreter_cadence || true
  base_prete || echec "PostgreSQL ou Temporal ne démarre pas."
  faire_copie
  echo "  état d'avant : $copie"
  module reprendre "$source" "$racine"
  preparer_services
  etape "Restauration"
  copies restaurer "$source" >"$racine/demarrage.log" 2>&1 || {
    tail -n 5 "$racine/demarrage.log" >&2
    module reprendre "$copie" "$racine"
    echec "les données n'ont pas été remplacées. Relancer : sudo cadence demarrer"
  }
  mettre_base_a_jour || echec "la base restaurée n'a pas pu être mise à jour."
  ecarter_passes_inconnues "$source" || echec "des passes lancées après cette copie n'ont pas pu être arrêtées."
  demarrer_services || echec "un service ne démarre pas. Voir : sudo cadence etat"
  finir_operation
  echo "RESTAURÉ."
}

# --- Sauvegarde hors du serveur ---------------------------------------------------------------------------

reglages_restic=$racine/secrets/sauvegarde

# restic dans un conteneur : dépôt et accès par fichier, clé de chiffrement par fichier.
restic() {
  local cache=${projet}_restic
  docker run --rm --interactive --cgroup-parent cadence.slice --network "${CADENCE_RESEAU_SAUVEGARDE:-bridge}" --hostname cadence \
    --env-file "$reglages_restic/acces.env" --env RESTIC_PASSWORD_FILE=/reglages/cle \
    --env RESTIC_CACHE_DIR=/cache --volume "$cache:/cache" \
    --volume "$reglages_restic:/reglages:ro" --volume "$reglages_restic/ssh:/root/.ssh:ro" \
    --volume "${dossier_restic:-$racine/sauvegardes/.vide}:/cadence" "$restic_image" "$@"
}

sauvegarde_reglee() { [ -s "$reglages_restic/acces.env" ] && [ -s "$reglages_restic/cle" ]; }

configurer_sauvegarde() {
  local ou depot_s3 identifiant="" secret="" hote chemin port
  mkdir -p "$reglages_restic/ssh"
  cat <<'FIN'
Où garder les copies, chiffrées, ailleurs que sur ce serveur ?
  S3 ou compatible :  s3:https://<adresse du service>/<espace>/cadence
  Autre machine SSH :  sftp://<compte>@<machine>:<port>/<dossier>
FIN
  read -rp "Adresse : " ou || true
  case $ou in
  s3:https://*/*)
    depot_s3=$ou
    read -rp "Identifiant de la clé d'accès : " identifiant || true
    read -rsp "Clé secrète (rien ne s'affiche) : " secret || true
    echo
    [ -n "$identifiant" ] && [ -n "$secret" ] || echec "identifiant ou clé vide. Rien n'a changé."
    printf 'RESTIC_REPOSITORY=%s\nAWS_ACCESS_KEY_ID=%s\nAWS_SECRET_ACCESS_KEY=%s\n' \
      "$depot_s3" "$identifiant" "$secret" >"$reglages_restic/acces.env.nouveau"
    ;;
  sftp://*@*/*)
    [ -f "$reglages_restic/ssh/id_ed25519" ] ||
      ssh-keygen -q -t ed25519 -N '' -C cadence-sauvegarde -f "$reglages_restic/ssh/id_ed25519"
    hote=${ou#sftp://*@}
    chemin=${hote#*/}
    hote=${hote%%/*}
    port=${hote##*:}
    [ "$port" != "$hote" ] || port=22
    ssh-keyscan -p "$port" "${hote%:*}" >"$reglages_restic/ssh/known_hosts" 2>/dev/null ||
      echec "${hote%:*} ne répond pas en SSH. Rien n'a changé."
    echo "Empreintes de cette machine, à comparer avec celles que donne son hébergeur :"
    ssh-keygen -lf "$reglages_restic/ssh/known_hosts"
    echo "Ajouter cette ligne au fichier ~/.ssh/authorized_keys de son compte :"
    cat "$reglages_restic/ssh/id_ed25519.pub"
    read -rp "Puis Entrée. " _ || true
    [ -n "$chemin" ] || echec "dossier absent de l'adresse. Rien n'a changé."
    printf 'RESTIC_REPOSITORY=%s\n' "$ou" >"$reglages_restic/acces.env.nouveau"
    ;;
  *) echec "adresse non reconnue. Rien n'a changé." ;;
  esac
  [ ! -f "$reglages_restic/acces.env" ] || cp "$reglages_restic/acces.env" "$reglages_restic/acces.env.avant"
  mv "$reglages_restic/acces.env.nouveau" "$reglages_restic/acces.env"
  [ -s "$reglages_restic/cle" ] || od -An -N32 -tx1 /dev/urandom | tr -d ' \n' >"$reglages_restic/cle"
  if ! dit=$(restic cat config 2>&1 >/dev/null) && ! dit=$(restic init 2>&1 >/dev/null); then
    tail -n 3 <<<"$dit" >&2
    rm -f "$reglages_restic/acces.env"
    [ ! -f "$reglages_restic/acces.env.avant" ] || mv "$reglages_restic/acces.env.avant" "$reglages_restic/acces.env"
    echec "ce stockage refuse la connexion, ou contient déjà des copies faites avec une autre clé."
  fi
  rm -f "$reglages_restic/acces.env.avant" "$reglages_restic/cle-gardee"
  donner_cle
}

# Tout ce qu'il faut pour repartir d'un serveur vide, en un fichier à garder ailleurs.
donner_cle() {
  local fichier maison
  sauvegarde_reglee || echec "sauvegarde pas encore réglée : sudo cadence configurer-sauvegarde"
  maison=$(getent passwd "${SUDO_USER:-root}" | cut -d: -f6)
  fichier=$maison/cadence-recuperation.env
  {
    echo "# Cadence : sans ce fichier, les copies sont illisibles. A garder hors du serveur."
    cat "$reglages_restic/acces.env"
    echo "CLE=$(cat "$reglages_restic/cle")"
    [ ! -f "$reglages_restic/ssh/id_ed25519" ] ||
      echo "SSH=$(tar -C "$reglages_restic" -cz ssh | base64 -w0)"
  } >"$fichier"
  chown "${SUDO_USER:-root}" "$fichier"
  cat <<FIN
STOCKAGE PRÊT. Les copies sont chiffrées : sans leur clé, personne ne peut les lire, vous non plus.
1. Depuis votre poste, copier la clé et la ranger dans un gestionnaire de mots de passe :
     scp ${SUDO_USER:-root}@<adresse du serveur>:cadence-recuperation.env .
2. Puis ici : sudo cadence confirmer-cle
FIN
}

confirmer_cle() {
  local fin attendue maison
  sauvegarde_reglee || echec "sauvegarde pas encore réglée : sudo cadence configurer-sauvegarde"
  attendue=$(tail -c 6 "$reglages_restic/cle")
  cat <<'FIN'
Sur votre poste, dans le dossier de cadence-recuperation.env, une de ces lignes affiche les 6 caractères à taper :
  macOS, Linux, WSL :     grep '^CLE=' cadence-recuperation.env | tr -d '\r' | tail -c 7
  Windows (PowerShell) :  (Select-String '^CLE=.*(.{6})$' cadence-recuperation.env).Matches.Groups[1].Value
FIN
  # Une réponse vide ou incomplète n'est pas une mauvaise clé : la question est reposée.
  while true; do
    read -rp "Les 6 derniers caractères de la ligne CLE= : " fin || echec "pas de réponse. Rien n'a changé. Reprendre : sudo cadence confirmer-cle"
    fin=${fin//[[:space:]]/}
    [ "${#fin}" -ne 6 ] || break
    echo "Il en faut 6, vous en avez tapé ${#fin}. Utiliser la commande ci-dessus, puis réessayer."
  done
  [ "$fin" = "$attendue" ] || echec "ce n'est pas la fin de la clé. La copier de nouveau : sudo cadence donner-cle"
  touch "$reglages_restic/cle-gardee"
  maison=$(getent passwd "${SUDO_USER:-root}" | cut -d: -f6)
  rm -f "$maison/cadence-recuperation.env"
  echo "Bien notée. Première copie maintenant : sudo cadence sauvegarder"
}

noter() { # noter <fichier> <valeur> : relu par `surveiller`
  echo "$2" >"$racine/etat/$1.valeur"
}

sauvegarder_ailleurs() {
  local dit
  trap 'noter sauvegarde_echec 1; surveiller || true' EXIT
  sauvegarder
  trap 'noter sauvegarde_echec 1; surveiller || true' EXIT
  if ! sauvegarde_reglee; then
    trap - EXIT
    purger_copies
    echo "ATTENTION : cette copie n'est que sur ce serveur. Régler : sudo cadence configurer-sauvegarde"
    return 0
  fi
  etape "Envoi chiffré hors du serveur"
  dossier_restic=$copie
  dit=$(restic backup --quiet --tag cadence /cadence 2>&1) || { tail -n 3 <<<"$dit" >&2 && echec "l'envoi a échoué. La copie reste sur ce serveur : $copie"; }
  # 7 jours, 4 semaines, 6 mois ; le contenu relu au hasard chaque jour.
  dit=$(restic forget --quiet --tag cadence --keep-daily 7 --keep-weekly 4 --keep-monthly 6 --prune 2>&1) ||
    { tail -n 3 <<<"$dit" >&2 && echec "la copie est envoyée, mais le rangement des anciennes a échoué."; }
  dit=$(restic check --quiet --read-data-subset=5% 2>&1) ||
    { tail -n 3 <<<"$dit" >&2 && echec "le stockage rend des données abîmées."; }
  trap - EXIT
  noter sauvegarde_reussie "$(date +%s)"
  noter sauvegarde_echec 0
  purger_copies
  surveiller || true
  echo "SAUVEGARDE FAITE, chiffrée et relue, hors de ce serveur."
}

# Trois copies locales, plus celle du retour arrière.
purger_copies() {
  local garder dossier
  garder=$(cut -d' ' -f3 "$racine/precedente" 2>/dev/null || true)
  find "$racine/sauvegardes" -mindepth 1 -maxdepth 1 -type d -name '20*' | sort -r | tail -n +4 |
    while read -r dossier; do [ "$dossier" = "$garder" ] || rm -rf "$dossier"; done
}

rapatrier() { # rapatrier <dossier vide> : dernière copie distante, ou celle de $instantane
  local dit
  dossier_restic=$1
  dit=$(restic restore "${instantane:-latest}" --quiet --tag cadence --target / 2>&1) ||
    { tail -n 3 <<<"$dit" >&2 && return 1; }
  [ -s "$1/postgres.dump" ]
}

# La seule preuve qu'une sauvegarde est bonne : la restaurer, à côté, et compter.
essayer_restauration() {
  local dit
  sauvegarde_reglee || echec "sauvegarde pas encore réglée : sudo cadence configurer-sauvegarde"
  # Hors de toute fonction : le nettoyage à la sortie doit encore les connaître.
  dossier_essai=$(mktemp -d "$racine/sauvegardes/.essai.XXXXXX")
  projet_reel=$projet
  finir_essai() {
    pile down --volumes >/dev/null 2>&1 || true
    rm -rf "$dossier_essai"
    projet=$projet_reel
  }
  trap 'finir_essai; noter restauration_echec 1; surveiller || true' EXIT
  etape "Dernière copie distante, déchiffrée"
  rapatrier "$dossier_essai" || echec "la dernière copie n'a pas pu être relue."
  etape "Restauration dans une pile vide, à part"
  projet=$projet_reel-essai
  dit=$(copies restaurer "$dossier_essai" 2>&1) ||
    { tail -n 5 <<<"$dit" >&2 && echec "la dernière copie ne se restaure pas."; }
  copies compter | diff "$dossier_essai/comptes.txt" - >/dev/null ||
    echec "la copie restaurée ne contient pas les mêmes données que l'original."
  echo "  identique : $(total "$dossier_essai/comptes.txt"), copie du $(date -r "$dossier_essai/postgres.dump" '+%d/%m/%Y à %H:%M')"
  trap - EXIT
  finir_essai
  noter restauration_reussie "$(date +%s)"
  noter restauration_echec 0
  surveiller || true
  echo "RESTAURATION ESSAYÉE AVEC SUCCÈS. Cadence n'a pas été touché."
}

# Serveur perdu : tout reprendre sur un serveur vide, avec le seul fichier gardé par le porteur.
recuperer() {
  local fichier=${1:-} dossier
  instantane=${2:-latest}
  [ -f "$fichier" ] || echec "indiquer le fichier gardé hors du serveur : sudo cadence recuperer cadence-recuperation.env"
  case $(situation) in neuf | importation) ;; *) false ;; esac || echec "ce serveur n'est pas vide (situation : $(situation)). Pour revenir à une copie : sudo cadence restaurer <dossier>"
  mkdir -p "$reglages_restic/ssh"
  grep -E '^(RESTIC_REPOSITORY|AWS_[A-Z_]+)=' "$fichier" >"$reglages_restic/acces.env" || echec "$fichier est incomplet."
  sed -n 's/^CLE=//p' "$fichier" | tr -d '\r\n' >"$reglages_restic/cle"
  if grep -q '^SSH=' "$fichier"; then
    sed -n 's/^SSH=//p' "$fichier" | base64 -d | tar -C "$reglages_restic" -xz
  fi
  dossier=$racine/sauvegardes/$(date +%Y-%m-%d-%H%M%S)
  mkdir "$dossier"
  etape "Dernière copie distante, déchiffrée"
  rapatrier "$dossier" || { rm -rf "$dossier" && echec "la copie n'a pas pu être lue : stockage injoignable, ou mauvaise clé."; }
  touch "$reglages_restic/cle-gardee"
  importer "$dossier"
  echo "Avant d'activer : l'ancien serveur doit être arrêté pour de bon, sinon deux Cadence piloteraient les mêmes projets."
}

# --- Suivi ------------------------------------------------------------------------------------------------

services_attendus() {
  local service
  pile config --services | grep -vxE 'outils|passerelle-llm-base' | while read -r service; do
    [ "$service" = worker ] && [ "$(situation)" != actif ] || echo "$service"
  done
}

valeur() { cat "$racine/etat/$1.valeur" 2>/dev/null || echo 0; }

# « mémoire processeur » d'un groupe de processus : mémoire réellement tenue, sans le cache que le
# noyau rend à la demande ; secondes de processeur depuis le début.
usage_du_groupe() {
  local groupe=/sys/fs/cgroup$1 occupee cache
  [ -r "$groupe/memory.current" ] || return 1
  occupee=$(cat "$groupe/memory.current")
  cache=$(awk '$1 == "inactive_file" {print $2}' "$groupe/memory.stat")
  echo "$((occupee > cache ? occupee - cache : 0)) $(awk '$1 == "usage_usec" {printf "%.3f", $2 / 1000000}' "$groupe/cpu.stat")"
}

groupe_du_processus() { sed -n 's/^0:://p' "/proc/$1/cgroup" 2>/dev/null; }

# Ce que prend chaque service et chaque passe (`sudo cadence mesures`). Un service arrêté entre deux
# lignes est simplement absent de ce relevé.
relever_usages() {
  local nom pid memoire processeur passes=0 reste uid
  echo "# TYPE cadence_memoire_octets gauge"
  echo "# TYPE cadence_processeur_secondes_total counter"
  echo "# TYPE cadence_passe_memoire_octets gauge"
  while read -r nom pid; do
    read -r memoire processeur < <(usage_du_groupe "$(groupe_du_processus "$pid")") || continue
    echo "cadence_memoire_octets{service=\"$nom\"} $memoire"
    echo "cadence_processeur_secondes_total{service=\"$nom\"} $processeur"
  done < <(pile ps --quiet | xargs -r docker inspect \
    --format '{{index .Config.Labels "com.docker.compose.service"}} {{.State.Pid}}' 2>/dev/null)

  uid=$(stat -c %u "$etat/docker-passes")
  read -r reste _ < <(usage_du_groupe "/user.slice/user-$uid.slice") || reste=0
  while read -r nom pid; do
    read -r memoire processeur < <(usage_du_groupe "$(groupe_du_processus "$pid")") || continue
    reste=$((reste > memoire ? reste - memoire : 0))
    if [ "$nom" = proxy-sortie ]; then
      echo "cadence_memoire_octets{service=\"$nom\"} $memoire"
      echo "cadence_processeur_secondes_total{service=\"$nom\"} $processeur"
    else
      passes=$((passes + 1))
      echo "cadence_passe_memoire_octets{passe=\"${nom:0:8}\"} $memoire"
    fi
  done < <(docker_passes ps --quiet | xargs -r docker --host "unix://$socket_passes" inspect \
    --format '{{or (index .Config.Labels "cadence.passe") (index .Config.Labels "cadence.role")}} {{.State.Pid}}' 2>/dev/null)
  echo "cadence_memoire_octets{service=\"docker-des-passes\"} $reste"
  echo "# TYPE cadence_passes_en_cours gauge"
  echo "cadence_passes_en_cours $passes"
  # Limite d'une passe (4 Go) et réserve laissée au serveur : cadence.deploiement.
  echo "# TYPE cadence_passe_memoire_necessaire_octets gauge"
  echo "cadence_passe_memoire_necessaire_octets $(((4096 + 512) * 1024 * 1024))"
}

# Relevé lu par Prometheus (node-exporter, dossier etat/), chaque minute.
surveiller() {
  solder
  local service nouveau=$racine/etat/.cadence.prom.$$ tournent tout=1 actif redemarrer=0 url coupee=0
  [ "$(situation)" != neuf ] || return 0
  tournent=$(pile ps --status running --format '{{.Service}} {{.Health}}')
  {
    echo "# TYPE cadence_service_actif gauge"
    while read -r service; do
      actif=1
      grep -qE "^$service (healthy|starting)?\$" <<<"$tournent" || { actif=0 && tout=0; }
      echo "cadence_service_actif{service=\"$service\"} $actif"
    done < <(services_attendus)
    actif=1
    docker_passes info >/dev/null 2>&1 || { actif=0 && tout=0; }
    echo "cadence_service_actif{service=\"docker-des-passes\"} $actif"
    # Sans cette table, les passes atteindraient les autres applications : la remettre aussitôt.
    actif=1
    nft list table inet cadence >/dev/null 2>&1 ||
      systemctl reload-or-restart cadence-pare-feu.service >/dev/null 2>&1 || { actif=0 && tout=0; }
    echo "cadence_service_actif{service=\"pare-feu\"} $actif"
    [ ! -e /var/run/reboot-required ] || redemarrer=1
    [ ! -f "$prive/operation" ] || ! libre || [ ! -f "$prive/operation" ] || coupee=1
    echo "# TYPE cadence_operation_coupee gauge"
    echo "cadence_operation_coupee $coupee"
    echo "# TYPE cadence_redemarrage_attendu gauge"
    echo "cadence_redemarrage_attendu $redemarrer"
    for service in sauvegarde restauration; do
      echo "# TYPE cadence_${service}_reussie_horodatage_secondes gauge"
      echo "cadence_${service}_reussie_horodatage_secondes $(valeur ${service}_reussie)"
      echo "# TYPE cadence_${service}_echec gauge"
      echo "cadence_${service}_echec $(valeur ${service}_echec)"
    done
    relever_usages
  } >"$nouveau"
  chmod 644 "$nouveau"
  mv -f "$nouveau" "$racine/etat/cadence.prom"
  chercher_version || true
  relever_etat
  # Autorités publiques mises à jour par le système.
  [ "$tout" = 0 ] || preparer_autorites || true
  # Appel d'un service de surveillance extérieur : s'il ne le reçoit plus, c'est lui qui prévient.
  url=$(sed -n 's/^CADENCE_SURVEILLANCE_URL=//p' "$racine/.env" | tail -1)
  if [ "$tout" = 1 ] && [ -n "$url" ]; then
    curl -fsS --max-time 10 --retry 2 -o /dev/null --config - <<<"url = \"$url\"" 2>/dev/null || true
  fi
}

# Dernier code publié, demandé une fois par heure. `ls-remote` ne change rien au dépôt.
noter_disponible() {
  echo "$(date +%s) ${1:0:12}" >"$prive/disponible"
}

chercher_version() {
  local cible
  [ -z "$(find "$prive/disponible" -mmin -60 2>/dev/null)" ] || return 0
  cible=$(GIT_TERMINAL_PROMPT=0 timeout 30 git -C "$depot" ls-remote --exit-code origin "refs/heads/$branche" 2>/dev/null | cut -f1)
  [[ $cible =~ ^[0-9a-f]{40}$ ]] && noter_disponible "$cible"
}

# Ce que l'écran « Serveur » montre, écrit à côté de lui : l'API ne peut rien lire d'autre.
relever_etat() {
  local nom version disponible="" disponible_le="" precedente="" copie=""
  version=$(reglage CADENCE_VERSION)
  read -r disponible_le disponible <"$prive/disponible" 2>/dev/null || true
  [ ! -s "$racine/precedente" ] || read -r precedente _ copie <"$racine/precedente"
  [ -d "$copie" ] || precedente=""
  {
    echo "releve_le=$(date +%s)"
    echo "version=$version"
    echo "version_du=$(git -C "$depot" log -1 --format=%ct "$version" 2>/dev/null || true)"
    echo "disponible=$disponible"
    echo "disponible_le=$disponible_le"
    echo "situation=$(situation)"
    sed -n 's/^cadence_service_actif{service="\(.*\)"} \([01]\)$/service=\1 \2/p' "$racine/etat/cadence.prom"
    df --output=size,avail -B1 "$racine" | tail -1 | awk '{print "disque_total=" $1 "\ndisque_libre=" $2}'
    awk '$1 == "MemTotal:" {print "memoire_totale=" $2 * 1024} $1 == "MemAvailable:" {print "memoire_disponible=" $2 * 1024}' /proc/meminfo
    echo "sauvegarde_reglee=$(sauvegarde_reglee && echo 1 || echo 0)"
    echo "cle_gardee=$([ -e "$reglages_restic/cle-gardee" ] && echo 1 || echo 0)"
    for nom in sauvegarde_reussie sauvegarde_echec restauration_reussie restauration_echec; do
      echo "$nom=$(valeur $nom)"
    done
    echo "precedente=$precedente"
    [ -z "$precedente" ] || echo "precedente_copie=$(date -r "$copie/postgres.dump" +%s 2>/dev/null || true)"
    echo "redemarrage_attendu=$([ -e /var/run/reboot-required ] && echo 1 || echo 0)"
    echo "operation_coupee=$([ ! -f "$prive/operation" ] || ! libre || operation type)"
  } | publier etat
}

montrer_etat() {
  local service tournent age
  echo "Version $(reglage CADENCE_VERSION), $(reglage ADRESSE), situation : $(situation)"
  solder
  if ! libre; then
    [ "$(champ "$public/action" resultat)" != en-cours ] ||
      echo "EN COURS : $(champ "$public/action" action), étape « $(champ "$public/action" etape) ». sudo cadence suivre"
  else
    case $(operation type) in
    mise-a-jour)
      echo "MISE À JOUR COUPÉE avant la fin. La finir : sudo cadence reprendre"
      echo "                                 Revenir à la version d'avant : sudo cadence annuler"
      ;;
    retour) echo "RETOUR À LA VERSION D'AVANT COUPÉ. Le finir : sudo cadence reprendre" ;;
    sauvegarde) echo "SAUVEGARDE COUPÉE, Cadence arrêté. Le relancer : sudo cadence reprendre" ;;
    esac
  fi
  tournent=$(pile ps --status running --format '{{.Service}} {{.Health}}')
  services_attendus | while read -r service; do
    if grep -qE "^$service (healthy)?\$" <<<"$tournent"; then
      echo "  en marche   $service"
    else
      echo "  À VOIR      $service   (sudo cadence journaux $service)"
    fi
  done
  docker_passes info >/dev/null 2>&1 && echo "  en marche   docker-des-passes ($(docker_passes ps --quiet --filter label=cadence.passe.prefixe | grep -c .) passe(s))" ||
    echo "  À VOIR      docker-des-passes"
  echo "Disque : $(df --output=avail -h / | tail -1 | tr -d ' ') libres. Mémoire : $(free -h | awk '/^Mem/ {print $7}') disponibles. Passes à la fois : $(sed -n 's/^CADENCE_BAC_A_SABLE_PASSES_SIMULTANEES_MAX=//p' "$racine/secrets/worker.env")."
  if ! sauvegarde_reglee; then
    echo "Sauvegarde : PAS RÉGLÉE. sudo cadence configurer-sauvegarde"
  else
    [ -e "$reglages_restic/cle-gardee" ] || echo "Clé des sauvegardes : PAS CONFIRMÉE hors du serveur. sudo cadence donner-cle"
    age=$((($(date +%s) - $(valeur sauvegarde_reussie)) / 3600))
    [ "$(valeur sauvegarde_reussie)" = 0 ] && echo "Sauvegarde : AUCUNE RÉUSSIE. sudo cadence sauvegarder" ||
      echo "Dernière sauvegarde hors du serveur : il y a $age h"
    [ "$(valeur sauvegarde_echec)" = 0 ] || echo "Sauvegarde : LE DERNIER ESSAI A ÉCHOUÉ. sudo cadence sauvegarder"
  fi
  echo "Copies sur ce serveur : $(find "$racine/sauvegardes" -mindepth 1 -maxdepth 1 -name '20*' -printf '%f\n' | sort | paste -sd' ' -)"
}

regler() {
  [ -f "$racine/.env" ] || echec "pas encore de réglages : sudo cadence installer https://cadence.example.org"
  exiger_sans_coupure
  "${EDITOR:-nano}" "$racine/.env"
  [ "$(situation)" != neuf ] || return 0
  appliquer
}

appliquer() {
  module verifier "$racine" "$(reglage ADRESSE)" ||
    echec "les services gardent leurs réglages d'avant. Corriger : sudo cadence regler"
  preparer_services
  construire_passes
  demarrer_services || echec "un service ne démarre pas. Voir : sudo cadence etat"
}

recharger_sites() {
  ! facade_locale || echec "ici, vos autres sites sont servis par le Caddy du serveur, pas par celui de Cadence."
  pile exec -T caddy caddy validate --config /etc/caddy/Caddyfile >"$racine/demarrage.log" 2>&1 ||
    { tail -n 3 "$racine/demarrage.log" >&2 && echec "un fichier de $racine/sites est refusé. Cadence et les autres sites n'ont pas changé."; }
  pile exec -T caddy caddy reload --config /etc/caddy/Caddyfile --address unix//run/caddy/admin.sock >/dev/null 2>&1 ||
    echec "Caddy n'a pas rechargé ses sites. Voir : sudo cadence journaux caddy"
  echo "Sites rechargés."
}

aide() {
  cat <<'FIN'
sudo cadence …
  etat                         ce qui tourne, la place, la dernière sauvegarde
  installer https://…          première installation
  importer <dossier>           reprendre un poste (make migrer-vers-serveur)
  activer | abandonner         après importer : commencer à travailler, ou rendre la main au poste
  demarrer | arreter           les données et les passes en cours sont gardées
  mettre-a-jour | revenir      dernière version, ou retour juste après
  reprendre | annuler          après une coupure : finir la mise à jour, ou revenir à la version d'avant
  suivre                       ce que fait l'action en cours, même après une coupure de connexion
  regler                       modifier les réglages et les appliquer
  configurer-sauvegarde        stockage chiffré hors du serveur
  donner-cle | confirmer-cle   clé des sauvegardes, à garder ailleurs
  sauvegarder                  maintenant (chaque nuit sinon)
  essayer-restauration         restaurer la dernière copie, à part (chaque dimanche sinon)
  restaurer <dossier>          revenir à une copie de ce serveur
  recuperer <fichier> [copie]  serveur vide : tout reprendre depuis le stockage
  copies                       copies gardées hors du serveur
  sites                        recharger les autres applications (docs/MIGRATION-SERVEUR.md)
  journaux [service]           dernières lignes
  mesures [jours]              mémoire et processeur, par service et par passe (7 jours sinon)
  essayer-courriel             envoyer un message d'essai
  relier-caddy                 serveur qui a déjà un Caddy : lui ajouter l'adresse de Cadence
  port <numéro>                serveur qui a déjà un Caddy : changer le port local de Cadence
  utilisateur lister|ajouter|retirer [compte GitHub]   qui peut se connecter
  temporal …                   commandes de Temporal (docs/DEVELOPPEMENT.md)
Mode d'emploi : docs/EXPLOITATION.md
FIN
}

principal() {
  local commande=${1:-aide}
  [ "$#" -eq 0 ] || shift
  case $commande in
  aide | -h | --help) aide && return ;;
  esac
  exiger_prepare
  case $commande in
  etat | surveiller | journaux | mesures | utilisateur | temporal | copies | donner-cle | confirmer-cle) ;;
  # L'unité détachée prend le verrou elle-même.
  mettre-a-jour | revenir | reprendre | annuler | sauvegarder | essayer-restauration | suivre) ;;
  _*) ;; # suite d'une commande qui tient déjà le verrou
  *) verrouiller 5 ;;
  esac
  case $commande in
  installer) installer "$@" ;;
  importer) importer "$@" ;;
  recuperer) recuperer "$@" ;;
  _mettre-a-jour) suite_de_mise_a_jour "$@" ;;
  _continuer) executer_action _continuer "$@" ;;
  _executer) executer_action "$@" ;;
  _solder) solder && systemctl start --no-block cadence-reprise.service 2>/dev/null || true ;;
  _reparer) reparer ;;
  _recevoir) recevoir ;;
  _restaurer) finir_restauration "$@" ;;
  _relancer) preparer_services && demarrer_services ;;
  regler) regler ;;
  port) changer_port "$@" ;;
  surveiller) surveiller ;;
  abandonner) abandonner ;;
  *)
    exiger_installe
    case $commande in
    activer) activer ;;
    appliquer)
      exiger_sans_coupure
      appliquer
      ;;
    demarrer)
      [ "$(situation)" != importation ] || echec "l'importation n'est pas finie : relancer la même commande sudo cadence importer."
      [ "$(situation)" != abandonne ] || echec "ces données ont été rendues au poste (sudo cadence abandonner) : rien ne démarre ici."
      exiger_sans_coupure
      preparer_services
      demarrer_services || echec "un service ne démarre pas. Voir : sudo cadence etat"
      ;;
    arreter)
      pile down >/dev/null 2>&1
      echo "Cadence est arrêté. Les données sont gardées ; les passes en cours finissent seules."
      ;;
    mettre-a-jour | revenir | reprendre | annuler | sauvegarder | essayer-restauration) demander "$commande" ;;
    suivre) suivre_la_derniere ;;
    restaurer) restaurer "$@" ;;
    configurer-sauvegarde) configurer_sauvegarde ;;
    donner-cle) donner_cle ;;
    confirmer-cle) confirmer_cle ;;
    copies) restic snapshots --compact ;;
    etat) montrer_etat ;;
    sites) recharger_sites ;;
    mesures) pile exec -T api python -m cadence.mesures_serveur --jours "${1:-7}" ;;
    essayer-courriel) essayer_courriel ;;
    relier-caddy) relier_caddy ;;
    journaux) pile logs --tail 200 "$@" ;;
    utilisateur) pile run --rm --no-deps outils cadence-utilisateur "$@" ;;
    temporal) pile exec temporal temporal "$@" ;;
    *) aide >&2 && exit 1 ;;
    esac
    ;;
  esac
}

# Rien ne doit suivre cet appel : une commande qui change de version remplace ce fichier pendant
# qu'il tourne, puis finit par `exec` ou `exit`, sans rien en relire.
principal "$@"
