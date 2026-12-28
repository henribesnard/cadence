#!/usr/bin/env bash
# Sauvegarde et restauration d'un poste : PostgreSQL et Temporal, toujours ensemble (RL-19).
#
#   cd backend && make sauvegarder                  # dans ~/cadence-sauvegardes/<date>
#   cd backend && make restaurer SAUVEGARDE=<dossier>
#
# `make poste` appelle aussi `controler` : il refuse de démarrer sur un poste à moitié restauré.
#
# Les deux se répondent : une base restaurée sans Temporal (ou l'inverse) ferait refaire ou
# oublier du travail. Arrêter l'API et le worker avant. Le dossier contient toutes les données du
# poste : il est créé lisible par vous seul, hors du dépôt.
#
# La restauration prépare tout à côté (bases provisoires, dossier provisoire), puis échange : tout
# revient, ou rien ne change et le message le dit. Elle vaut aussi pour une machine neuve.
set -euo pipefail

compose=(docker compose -f "$(dirname "$0")/docker-compose.dev.yml")
dossier_des_sauvegardes=${CADENCE_SAUVEGARDES:-$HOME/cadence-sauvegardes}

echec() {
  echo "$*" >&2
  exit 1
}

# Commande dans un conteneur de l'image Temporal, serveur arrêté, sur le même volume.
volume_temporal() {
  "${compose[@]}" run --rm --no-deps -T --entrypoint sh temporal -c "$1"
}

# Requête sur la base de service, d'où l'on peut créer, renommer et supprimer les autres.
sql_service() {
  # shellcheck disable=SC2016
  "${compose[@]}" exec -T postgres sh -c \
    'psql -q -v ON_ERROR_STOP=1 -v base="$POSTGRES_DB" -U "$POSTGRES_USER" -d postgres -tA' <<<"$1"
}

exiger_cadence_arrete() {
  local connexions
  connexions=$(sql_service "SELECT count(*) FROM pg_stat_activity
    WHERE datname = :'base' AND backend_type = 'client backend'")
  [ "$connexions" = 0 ] ||
    echec "Cadence tourne encore (ou un autre programme lit sa base) : arrêter l'API et le worker, par Ctrl+C dans leur terminal, puis recommencer. Rien n'a changé."
}

avertir() {
  cat <<'FIN'
À savoir :
- cette copie contient toutes les données de vos projets : la garder en lieu sûr, ne pas l'envoyer ;
- le fichier .env n'y est pas : le copier à part. Sans sa valeur CADENCE_COFFRE_CLE, les clés
  enregistrées dans Réglages restent illisibles après une restauration.
FIN
}

relancer_temporal() {
  "${compose[@]}" up --detach --wait postgres temporal >/dev/null
}

sauvegarder() {
  umask 077
  local dossier
  dossier=$dossier_des_sauvegardes/$(date +%Y-%m-%d-%H%M%S)
  "${compose[@]}" up --detach --wait postgres temporal >/dev/null
  exiger_cadence_arrete
  mkdir -p "$dossier_des_sauvegardes"
  mkdir "$dossier"
  # Temporal d'abord : arrêté, plus rien n'avance pendant la copie des deux.
  trap relancer_temporal EXIT
  "${compose[@]}" stop temporal >/dev/null
  # `litellm` : dépenses de la passerelle, et clés ajoutées depuis l'interface (chiffrées).
  # shellcheck disable=SC2016  # variables lues dans le conteneur
  "${compose[@]}" exec -T postgres sh -c \
    'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' >"$dossier/postgres.dump"
  # shellcheck disable=SC2016
  if [ "$("${compose[@]}" exec -T postgres sh -c \
    'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "SELECT count(*) FROM pg_database WHERE datname = \$\$litellm\$\$"')" = 1 ]; then
    # shellcheck disable=SC2016
    "${compose[@]}" exec -T postgres sh -c \
      'pg_dump -U "$POSTGRES_USER" -d litellm -Fc' >"$dossier/litellm.dump"
  fi
  volume_temporal 'tar -C /home/temporal --exclude ./.avant --exclude ./.restauration -cf - .' \
    >"$dossier/temporal.tar"
  verifier "$dossier"
  relancer_temporal
  trap - EXIT
  echo "Sauvegarde complète : $dossier"
  avertir
}

verifier() {
  local base
  [ -s "$1/postgres.dump" ] && [ -s "$1/temporal.tar" ] ||
    echec "Sauvegarde incomplète dans $1 : il faut postgres.dump et temporal.tar. Rien n'est restauré."
  for base in postgres litellm; do
    [ "$base" = postgres ] || [ -e "$1/$base.dump" ] || continue
    "${compose[@]}" exec -T postgres pg_restore --list <"$1/$base.dump" >/dev/null ||
      echec "$base.dump illisible dans $1. Rien n'est restauré."
  done
  grep -q 'temporal\.db$' <<<"$(tar -tf "$1/temporal.tar")" ||
    echec "temporal.tar illisible dans $1. Rien n'est restauré."
}

# --- Restauration : préparer, échanger, ou revenir en arrière ---------------------------------

bases=() # à remplacer
bases_echangees=non
passerelle=""
# Suffixe de l'état mis de côté. Tant que `<base>_avant` existe, une restauration n'est pas finie :
# une reprise laisse cette marque en place jusqu'à sa réussite et met le sien ailleurs.
cote=_avant

preparer_base() {
  local nom=$1 copie=$2
  bases+=("$nom")
  sql_service "DROP DATABASE IF EXISTS \"${nom}_restauration\"" 2>/dev/null
  sql_service "CREATE DATABASE \"${nom}_restauration\""
  # `--no-owner` : tout appartient au compte de ce poste, même s'il a changé de nom.
  # shellcheck disable=SC2016
  "${compose[@]}" exec -T -e "BASE=${nom}_restauration" postgres sh -c \
    'pg_restore -U "$POSTGRES_USER" -d "$BASE" --no-owner --single-transaction' <"$copie"
}

existe() {
  [ "$(sql_service "SELECT count(*) FROM pg_database WHERE datname = '$1'")" = 1 ]
}

# Chaque base prend le nom d'une autre : `nom` devient `nom$2`, `nom$1` devient `nom`. En une
# transaction : toutes échangées, ou aucune. Sur une machine neuve, il en manque.
renommer() {
  local nom requete="BEGIN;"
  for nom in "${bases[@]}"; do
    ! existe "$nom" || requete+="ALTER DATABASE \"$nom\" RENAME TO \"$nom$2\";"
    ! existe "$nom$1" || requete+="ALTER DATABASE \"$nom$1\" RENAME TO \"$nom\";"
  done
  sql_service "$requete COMMIT;"
}

# Arrêt brutal (`kill -9`, coupure de courant) après l'échange des bases : PostgreSQL et Temporal
# peuvent ne plus aller ensemble, et le script n'a rien pu remettre ni dire.
restauration_inachevee() {
  existe "$(sql_service "SELECT :'base'")_avant"
}

controler() {
  restauration_inachevee || return 0
  local copie
  copie=$(sql_service "SELECT shobj_description(oid, 'pg_database') FROM pg_database
    WHERE datname = :'base'")
  echec "Une restauration a été coupée avant la fin : les données de Cadence et de Temporal peuvent ne plus aller ensemble. Rien n'a été démarré. Relancez-la, elle ira jusqu'au bout :
  make restaurer SAUVEGARDE=\"${copie:-<le même dossier>}\"
puis make poste. L'état d'avant est dans $dossier_des_sauvegardes."
}

supprimer_bases() {
  local nom
  for nom in "${bases[@]}"; do
    sql_service "DROP DATABASE IF EXISTS \"$nom$1\"" 2>/dev/null
  done
}

VOLUME='cd /home/temporal; ailleurs() { find . -mindepth 1 -maxdepth 1 ! -name .avant ! -name .restauration -exec "$@"; };'

revenir_en_arriere() {
  trap - EXIT
  set +e
  local intact=oui
  if [ "$bases_echangees" = oui ]; then
    renommer "$cote" _restauration || intact=non
  fi
  volume_temporal "$VOLUME"'
    if [ -d .avant ]; then ailleurs rm -rf {} + ; cd .avant; ailleurs mv {} .. \; ; cd ..; fi
    rm -rf .avant .restauration' || intact=non
  [ "$intact" = non ] || supprimer_bases _restauration
  relancer_temporal || intact=non
  [ -z "$passerelle" ] || docker start "$passerelle" >/dev/null
  if [ "$intact" = oui ] && [ "$cote" != _avant ]; then
    echo "Reprise impossible, pour la raison écrite ci-dessus : la restauration coupée la première fois n'est toujours pas finie. Ne pas démarrer Cadence. Corriger la cause, puis relancer la même commande." >&2
  elif [ "$intact" = oui ]; then
    echo "Restauration impossible, pour la raison écrite ci-dessus. Rien n'a changé : le poste est tel qu'avant." >&2
  else
    echo "Restauration interrompue, et l'état d'avant n'a pas pu être remis en entier : ne pas démarrer Cadence. Relancer la même commande ; l'état d'avant est dans $dossier_des_sauvegardes." >&2
  fi
  exit 1
}

restaurer() {
  local dossier=$1 base_principale
  "${compose[@]}" up --detach --wait postgres temporal >/dev/null
  verifier "$dossier"
  dossier=$(cd "$dossier" && pwd)
  exiger_cadence_arrete
  if restauration_inachevee; then
    cote=_avant_reprise
    echo "Une restauration coupée avant la fin est reprise."
  fi
  echo "L'état actuel est d'abord sauvegardé."
  sauvegarder
  trap revenir_en_arriere EXIT
  # Machine neuve : ce rôle, commun à toutes les bases, n'est dans aucune copie (migration 0015).
  sql_service "DO \$\$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cadence_assistant') THEN
      CREATE ROLE cadence_assistant NOLOGIN;
    END IF; END \$\$"
  base_principale=$(sql_service "SELECT :'base'")
  preparer_base "$base_principale" "$dossier/postgres.dump"
  if [ -e "$dossier/litellm.dump" ]; then
    preparer_base litellm "$dossier/litellm.dump"
  fi
  # Suit la base dans l'échange : `controler` peut nommer le dossier à reprendre.
  sql_service "COMMENT ON DATABASE \"${base_principale}_restauration\" IS '${dossier//\'/\'\'}'"
  "${compose[@]}" stop temporal >/dev/null
  volume_temporal "rm -rf /home/temporal/.avant /home/temporal/.restauration
    mkdir /home/temporal/.restauration && tar -C /home/temporal/.restauration -xf - &&
    [ -s /home/temporal/.restauration/temporal.db ]" <"$dossier/temporal.tar"
  # La passerelle garde des connexions ouvertes : arrêtée le temps de l'échange.
  passerelle=$("${compose[@]}" --profile passerelle ps --quiet --status running passerelle-llm)
  [ -z "$passerelle" ] || docker stop "$passerelle" >/dev/null
  supprimer_bases "$cote"
  renommer _restauration "$cote"
  bases_echangees=oui
  volume_temporal "$VOLUME"' set -e; mkdir .avant; ailleurs mv {} .avant/ \;
    cd .restauration; ailleurs mv {} .. \; ; cd ..; [ -s temporal.db ]'
  relancer_temporal
  trap - EXIT
  # Tout est en place : l'ancien état ne sert plus (il est aussi dans la sauvegarde faite avant).
  "${compose[@]}" exec -T temporal sh -c 'rm -rf /home/temporal/.avant /home/temporal/.restauration'
  supprimer_bases _avant_reprise
  supprimer_bases _avant
  [ -z "$passerelle" ] || docker start "$passerelle" >/dev/null
  echo "Restauré depuis $dossier. Avant de relancer : revenir à la version de Cadence d'alors, et remettre le fichier .env qui allait avec (CADENCE_COFFRE_CLE)."
}

case ${1:-} in
sauvegarder) sauvegarder ;;
restaurer)
  [ -n "${2:-}" ] || echec "Indiquer le dossier : make restaurer SAUVEGARDE=$dossier_des_sauvegardes/<date>"
  restaurer "$2"
  ;;
controler) controler ;;
*) echec "Usage : $0 sauvegarder | restaurer <dossier> | controler" ;;
esac
