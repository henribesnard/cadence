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

racine=${CADENCE_RACINE:-/opt/cadence}
etat=${CADENCE_ETAT:-/var/lib/cadence}
projet=${CADENCE_PROJET:-cadence}
depot=$racine/depot
installation=$racine/installation.env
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
etape() { echo "— $*"; }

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

pile() {
  local profils=""
  ! passerelle_reglee || profils=passerelle
  COMPOSE_PROFILES=$profils COMPOSE_FILE=$depot/infra/docker-compose.prod.yml \
    COMPOSE_ENV_FILES=$installation COMPOSE_PROJECT_NAME=$projet docker compose "$@"
}

total() { awk '{n += $2} END {print NR " tables, " n " lignes"}' "$1"; }

copies() {
  COMPOSE_FILE=$depot/infra/docker-compose.prod.yml COMPOSE_ENV_FILES=$installation \
    COMPOSE_PROJECT_NAME=$projet CADENCE_SERVEUR=oui \
    CADENCE_SAUVEGARDES=$racine/sauvegardes "$depot/infra/sauvegarde.sh" "$@"
}

docker_passes() { docker --host "unix://$socket_passes" "$@"; }

# Module Python de Cadence, avec accès aux seuls fichiers de l'installation, sans réseau.
module() {
  docker run --rm --network none --user 0:0 --volume "$racine:$racine" \
    --volume "$racine/reglages:/etc/cadence:ro" \
    "cadence-service:$(reglage CADENCE_VERSION)" python -m cadence.deploiement "$@"
}

exiger_prepare() {
  [ "$(id -u)" = 0 ] || echec "à lancer avec sudo."
  docker info >/dev/null 2>&1 || echec "Docker ne répond pas. Voir : sudo systemctl status docker"
  docker_passes info >/dev/null 2>&1 ||
    echec "le Docker des passes ne répond pas. Lancer d'abord : sudo bash $depot/infra/serveur/preparer.sh"
  mkdir -p "$racine/reglages" "$racine/sites" "$racine/etat" "$racine/sauvegardes" "$racine/secrets/sauvegarde"
  chmod 755 "$racine" "$racine/reglages" "$racine/sites" "$racine/etat"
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

# --- Images -----------------------------------------------------------------------------------------

batir() {
  "$@" >>"$racine/construction.log" 2>&1 || {
    tail -n 15 "$racine/construction.log" >&2
    echec "la construction a échoué ; Cadence n'a pas été touché. Journal complet : $racine/construction.log"
  }
}

construire() {
  chmod -R go+rX "$depot" # lus dans les images par d'autres comptes
  local version=$1 images=$depot/infra/images
  etape "Construction de la version $version (jusqu'à 20 minutes la première fois)"
  : >"$racine/construction.log"
  batir docker build "${construire_options[@]}" -t "cadence-service:$version" \
    -f "$images/service/Dockerfile" "$depot"
  batir docker build "${construire_options[@]}" -t "cadence-web:$version" \
    -f "$images/web/Dockerfile" "$depot"
}

construire_passes() {
  local images=$depot/infra/images nom contexte proxy
  etape "Images des agents (dans le Docker des passes)"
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
  module distribuer "$racine" "$etat" "$gid" "$ip_passerelle"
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
  for essai in 1 2 3 4; do
    if curl -fsS --noproxy '*' --max-time 10 --resolve "$domaine:${port:-443}:127.0.0.1" -o /dev/null \
      "$adresse${port:+:$port}/api/sante" 2>/dev/null; then
      echo "  Cadence répond à $adresse"
      return 0
    fi
    sleep "$essai"
  done
  cat <<FIN
  Cadence tourne, mais $adresse ne répond pas encore en HTTPS. Vérifier que :
  - l'enregistrement DNS de $domaine (type A) porte bien l'adresse de ce serveur ;
  - l'hébergeur laisse entrer les ports 80 et 443.
  Le certificat est redemandé tout seul. Détail : sudo cadence journaux caddy
FIN
}

poser_unites() {
  [ -d /run/systemd/system ] || return 0
  cp "$depot"/infra/serveur/systemd/cadence-*.{service,timer} "$unites/"
  chmod 644 "$unites"/cadence-*.{service,timer}
  systemctl daemon-reload
  systemctl enable --quiet --now cadence-surveillance.timer cadence-sauvegarde.timer \
    cadence-essai-restauration.timer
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
  cat <<FIN
CADENCE EST INSTALLÉ. Reste à faire :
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
    rm -rf "$copie.partiel" && cp -r "$source" "$copie.partiel"
    chown -R root:root "$copie.partiel" && chmod -R go= "$copie.partiel"
    rm -rf "$copie" && mv "$copie.partiel" "$copie"
  fi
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
  cat <<FIN

DONNÉES IMPORTÉES. Aucun travail n'a commencé.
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

mettre_a_jour() {
  [ "$(situation)" = actif ] || echec "Cadence n'est pas actif ici (situation : $(situation))."
  local ancienne cible
  ancienne=$(git -C "$depot" rev-parse HEAD)
  git -C "$depot" fetch --quiet origin "$branche" || echec "GitHub ne répond pas. Rien n'a changé."
  cible=$(git -C "$depot" rev-parse FETCH_HEAD)
  if [ "$ancienne" = "$cible" ] && [ "$(reglage CADENCE_VERSION)" = "$(version_du_depot)" ]; then
    echo "Cadence est déjà à jour."
    return 0
  fi
  poser_version "$cible"
  # La suite appartient à la nouvelle version, ce fichier compris. Le verrou suit (descripteur 9).
  exec "$depot/infra/serveur/cadence.sh" _mettre-a-jour "$ancienne"
}

finir_mise_a_jour() {
  local version
  # Hors de toute fonction : le retour automatique, à la sortie, doit encore les connaître.
  ancienne=$1 copie_faite="" base_changee=non
  version=$(version_du_depot)
  ancienne_version=$(reglage CADENCE_VERSION)
  annuler() {
    trap - EXIT
    set +e
    # Les conteneurs de cette version vont disparaître, leurs journaux avec.
    if [ "$base_changee" = oui ]; then
      pile logs --tail 20 api worker >"$racine/echec-mise-a-jour.log" 2>&1
      echo "Dernières lignes de cette version : $racine/echec-mise-a-jour.log" >&2
    fi
    echo "La mise à jour a échoué, pour la raison écrite ci-dessus. Retour à la version d'avant…" >&2
    poser_version "$ancienne"
    regler_installation CADENCE_VERSION "$ancienne_version"
    if [ -n "$copie_faite" ] || [ "$(pile ps --status running --services | grep -cxE 'api|worker')" != 2 ]; then
      # Le script d'avant, avec sa pile à lui.
      if [ "$base_changee" = oui ]; then
        arreter_cadence
        copies restaurer "$copie_faite" >/dev/null 2>&1
        ecarter_passes_inconnues "$copie_faite" >&2
      fi
      pile down >/dev/null 2>&1
      "$depot/infra/serveur/cadence.sh" _relancer
    fi
    if [ "$(pile ps --status running --services | grep -cxE 'api|worker')" = 2 ]; then
      echo "Cadence tourne de nouveau dans sa version d'avant ($ancienne_version). Rien n'est perdu." >&2
    else
      echo "Cadence n'a pas pu redémarrer. Voir docs/EXPLOITATION.md, « Rien ne démarre »." >&2
    fi
    exit 1
  }
  trap annuler EXIT
  # Tout ce qui est long se fait pendant que Cadence tourne.
  construire "$version"
  regler_installation CADENCE_VERSION "$version"
  module verifier "$racine" "$(reglage ADRESSE)" || exit 1
  construire_passes
  etape "Arrêt court : les passes en cours continuent, la nouvelle version les reprendra"
  preparer_services
  arreter_cadence
  faire_copie
  copie_faite=$copie
  base_changee=oui
  mettre_base_a_jour || exit 1
  # Conteneurs et réseaux refaits à neuf : Compose rebranche mal un conteneur gardé sur un réseau
  # dont la définition a changé.
  pile down >/dev/null 2>&1
  demarrer_services || exit 1
  worker_tient || exit 1
  trap - EXIT
  echo "$ancienne_version $ancienne $copie_faite" >"$racine/precedente"
  poser_unites
  nettoyer_images
  echo "CADENCE EST À JOUR : version $version. Retour possible juste après : sudo cadence revenir"
}

# Un worker qui s'arrête au bout de quelques secondes a pu paraître en bonne santé.
worker_tient() {
  local avant apres
  avant=$(docker inspect --format '{{.State.StartedAt}}' "$(pile ps --quiet worker)")
  sleep "${CADENCE_ATTENTE_WORKER:-15}"
  apres=$(docker inspect --format '{{.State.StartedAt}}' "$(pile ps --quiet worker)")
  [ "$avant" = "$apres" ] || { echo "Le worker redémarre sans cesse : sudo cadence journaux worker" >&2 && return 1; }
}

revenir() {
  local version commit copie
  [ -s "$racine/precedente" ] || echec "aucune version précédente connue."
  read -r version commit copie <"$racine/precedente"
  [ -d "$copie" ] || echec "la copie d'avant la mise à jour n'est plus là. Choisir une copie dans « sudo cadence etat », puis : sudo cadence restaurer <dossier>"
  confirmer "Retour à la version $version, avec les données d'avant la mise à jour ($(basename "$copie")). Le travail fait depuis sera oublié par Cadence. L'état présent est d'abord copié."
  arreter_cadence
  poser_version "$commit"
  regler_installation CADENCE_VERSION "$version"
  rm -f "$racine/precedente"
  exec "$depot/infra/serveur/cadence.sh" _restaurer "$copie"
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
  relancer() { [ "$tournait" = non ] || demarrer_services >/dev/null || echo "Cadence n'a pas redémarré : sudo cadence demarrer" >&2; }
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
  echo "RESTAURÉ."
}

# --- Sauvegarde hors du serveur ---------------------------------------------------------------------------

reglages_restic=$racine/secrets/sauvegarde

# restic dans un conteneur : dépôt et accès par fichier, clé de chiffrement par fichier.
restic() {
  local cache=${projet}_restic
  docker run --rm --interactive --network "${CADENCE_RESEAU_SAUVEGARDE:-bridge}" --hostname cadence \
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
  read -rp "Lire la copie gardée sur votre poste, ligne CLE= : ses 6 derniers caractères ? " fin || true
  attendue=$(tail -c 6 "$reglages_restic/cle")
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

# Relevé lu par Prometheus (node-exporter, dossier etat/), chaque minute.
surveiller() {
  local service nouveau=$racine/etat/.cadence.prom.$$ tournent tout=1 actif redemarrer=0 url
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
    [ ! -e /var/run/reboot-required ] || redemarrer=1
    echo "# TYPE cadence_redemarrage_attendu gauge"
    echo "cadence_redemarrage_attendu $redemarrer"
    for service in sauvegarde restauration; do
      echo "# TYPE cadence_${service}_reussie_horodatage_secondes gauge"
      echo "cadence_${service}_reussie_horodatage_secondes $(valeur ${service}_reussie)"
      echo "# TYPE cadence_${service}_echec gauge"
      echo "cadence_${service}_echec $(valeur ${service}_echec)"
    done
  } >"$nouveau"
  chmod 644 "$nouveau"
  mv -f "$nouveau" "$racine/etat/cadence.prom"
  # Autorités publiques mises à jour par le système.
  [ "$tout" = 0 ] || preparer_autorites || true
  # Appel d'un service de surveillance extérieur : s'il ne le reçoit plus, c'est lui qui prévient.
  url=$(sed -n 's/^CADENCE_SURVEILLANCE_URL=//p' "$racine/.env" | tail -1)
  if [ "$tout" = 1 ] && [ -n "$url" ]; then
    curl -fsS --max-time 10 --retry 2 -o /dev/null --config - <<<"url = \"$url\"" 2>/dev/null || true
  fi
}

montrer_etat() {
  local service tournent age
  echo "Version $(reglage CADENCE_VERSION), $(reglage ADRESSE), situation : $(situation)"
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
  echo "Disque : $(df --output=avail -h / | tail -1 | tr -d ' ') libres. Mémoire : $(free -h | awk '/^Mem/ {print $7}') disponibles."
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
  etat | surveiller | journaux | utilisateur | temporal | copies | donner-cle | confirmer-cle) ;;
  sauvegarder | essayer-restauration) verrouiller 1800 ;;
  _*) ;; # suite d'une commande qui tient déjà le verrou
  *) verrouiller 5 ;;
  esac
  case $commande in
  installer) installer "$@" ;;
  importer) importer "$@" ;;
  recuperer) recuperer "$@" ;;
  _mettre-a-jour) finir_mise_a_jour "$@" ;;
  _restaurer) finir_restauration "$@" ;;
  _relancer) preparer_services && demarrer_services ;;
  regler) regler ;;
  surveiller) surveiller ;;
  abandonner) abandonner ;;
  *)
    exiger_installe
    case $commande in
    activer) activer ;;
    appliquer) appliquer ;;
    demarrer)
      [ "$(situation)" != importation ] || echec "l'importation n'est pas finie : relancer la même commande sudo cadence importer."
      [ "$(situation)" != abandonne ] || echec "ces données ont été rendues au poste (sudo cadence abandonner) : rien ne démarre ici."
      preparer_services
      demarrer_services || echec "un service ne démarre pas. Voir : sudo cadence etat"
      ;;
    arreter)
      pile down >/dev/null 2>&1
      echo "Cadence est arrêté. Les données sont gardées ; les passes en cours finissent seules."
      ;;
    mettre-a-jour) mettre_a_jour ;;
    revenir) revenir ;;
    sauvegarder) sauvegarder_ailleurs ;;
    restaurer) restaurer "$@" ;;
    configurer-sauvegarde) configurer_sauvegarde ;;
    donner-cle) donner_cle ;;
    confirmer-cle) confirmer_cle ;;
    essayer-restauration) essayer_restauration ;;
    copies) restic snapshots --compact ;;
    etat) montrer_etat ;;
    sites) recharger_sites ;;
    journaux) pile logs --tail 200 "$@" ;;
    utilisateur) pile run --rm --no-deps outils cadence-utilisateur "$@" ;;
    temporal) pile exec temporal temporal "$@" ;;
    *) aide >&2 && exit 1 ;;
    esac
    ;;
  esac
}

# Lu en entier avant d'être exécuté : une mise à jour remplace ce fichier pendant qu'il tourne.
principal "$@"
exit
