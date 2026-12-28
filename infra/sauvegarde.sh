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
# La base traitée est celle de CADENCE_DATABASE_URL, quel que soit son nom (RL-36) : `make` transmet
# l'adresse. Une base hors du conteneur PostgreSQL du compose est refusée : le poste ne sait pas la
# remettre avec Temporal. L'adresse contient un mot de passe : elle n'est jamais affichée.
#
# La restauration prépare tout à côté (bases provisoires, dossier provisoire), puis échange : tout
# revient, ou rien ne change et le message le dit. Elle vaut aussi pour une machine neuve.
set -euo pipefail

infra=$(cd "$(dirname "$0")" && pwd)
compose=(docker compose -f "$infra/docker-compose.dev.yml")
dossier_des_sauvegardes=${CADENCE_SAUVEGARDES:-$HOME/cadence-sauvegardes}

echec() {
  echo "$*" >&2
  exit 1
}

# Commande dans un conteneur de l'image Temporal, serveur arrêté, sur le même volume.
volume_temporal() {
  "${compose[@]}" run --rm --no-deps -T --entrypoint sh temporal -c "$1"
}

# Base et compte de Cadence, lus dans CADENCE_DATABASE_URL par `lire_base`.
base=""
compte=""

# Requête sur la base de service, d'où l'on peut créer, renommer et supprimer les autres.
sql_service() {
  # shellcheck disable=SC2016  # variables lues dans le conteneur
  "${compose[@]}" exec -T -e "BASE=$base" postgres sh -c \
    'psql -q -v ON_ERROR_STOP=1 -v base="$BASE" -U "$POSTGRES_USER" -d postgres -tA' <<<"$1"
}

# Commande dans le conteneur, sur la base `$1`. PGDATABASE : un nom contenant « = » ou « :// »
# serait pris par `-d` pour une adresse de connexion.
dans_la_base() {
  local nom=$1
  shift
  # shellcheck disable=SC2016
  "${compose[@]}" exec -T -e "PGDATABASE=$nom" postgres sh -c '"$0" -U "$POSTGRES_USER" "$@"' "$@"
}

# Nom (« "x" ») et texte (« 'x' ») écrits dans une requête.
nom_sql() {
  local g='"'
  printf '%s' "$g${1//$g/$g$g}$g"
}

texte_sql() {
  local g="'"
  printf '%s' "$g${1//$g/$g$g}$g"
}

# Remplit `base` et `compte`. Faux si Cadence utilise un autre PostgreSQL que celui du conteneur.
lire_base() {
  local lu serveur
  lu=$(uv run --project "$infra/../backend" python -m cadence.base_du_poste) ||
    echec "Rien n'a changé. Charger le même fichier d'environnement que Cadence, puis recommencer."
  {
    IFS= read -r base
    IFS= read -r compte
    IFS= read -r serveur
  } <<<"$lu"
  [ "$serveur" = "$(sql_service "SELECT system_identifier FROM pg_control_system()")" ]
}

exiger_base_du_conteneur() {
  lire_base ||
    echec "La base « $base » de CADENCE_DATABASE_URL n'est pas dans le PostgreSQL du poste (conteneur du compose) : cette commande ne sait pas la copier ni la remettre avec Temporal. Rien n'a changé. Vérifier l'adresse et le port, ou sauvegarder cette base avec ses propres outils."
}

# Temporal est commun à toutes les bases du conteneur : un Cadence branché sur une autre compte
# aussi, par exemple quand ce terminal n'a pas chargé le bon fichier d'environnement.
exiger_cadence_arrete() {
  local occupees api
  # Une API qui vient de démarrer n'a encore ouvert aucune connexion à la base.
  api=$(uv run --project "$infra/../backend" python -m cadence.poste --api) ||
    echec "Impossible de vérifier que l'API est arrêtée. Rien n'a changé."
  [ -z "$api" ] ||
    echec "Cadence tourne encore : $api répond. L'arrêter par Ctrl+C dans son terminal, puis recommencer. Rien n'a changé."
  occupees=$(sql_service "SELECT string_agg(DISTINCT datname, ', ') FROM pg_stat_activity
    WHERE datname NOT IN ('postgres', 'litellm') AND backend_type = 'client backend'")
  [ -z "$occupees" ] ||
    echec "Cadence tourne encore (ou un autre programme lit sa base : $occupees) : arrêter l'API et le worker, par Ctrl+C dans leur terminal, puis recommencer. Rien n'a changé."
}

avertir() {
  cat <<'FIN'
À savoir :
- elle contient toutes les données de vos projets : la garder en lieu sûr, ne pas l'envoyer ;
- le fichier d'environnement (.env) n'y est pas : le copier à part. Sans sa valeur CADENCE_COFFRE_CLE, les clés
  enregistrées dans Réglages restent illisibles après une restauration.
FIN
}

relancer_temporal() {
  "${compose[@]}" up --detach --wait postgres temporal >/dev/null
}

# Ce que la copie contient, et ce qu'elle ne contient pas.
annoncer_base() {
  local projets=0 autres
  if [ "$(dans_la_base "$base" psql -tAc "SELECT to_regclass('public.projet') IS NOT NULL")" = t ]; then
    projets=$(dans_la_base "$base" psql -tAc "SELECT count(*) FROM projet")
  fi
  echo "Base de Cadence : « $base », projets : $projets."
  autres=$(sql_service "SELECT string_agg(datname, ', ' ORDER BY datname) FROM pg_database
    WHERE NOT datistemplate AND datname NOT IN ('postgres', 'litellm', :'base',
      :'base' || '_avant', :'base' || '_avant_reprise', :'base' || '_restauration')")
  [ -z "$autres" ] ||
    echo "Attention : ce PostgreSQL contient aussi $autres, qui n'est pas dans cette copie. Si vos projets y sont, charger le même fichier d'environnement que Cadence, puis recommencer."
}

sauvegarder() {
  umask 077
  local dossier
  dossier=$dossier_des_sauvegardes/$(date +%Y-%m-%d-%H%M%S)
  "${compose[@]}" up --detach --wait postgres temporal >/dev/null
  exiger_base_du_conteneur
  existe "$base" ||
    echec "La base « $base » de CADENCE_DATABASE_URL n'existe pas dans le PostgreSQL du poste. Rien n'a été copié. Charger le même fichier d'environnement que Cadence, puis recommencer."
  exiger_cadence_arrete
  mkdir -p "$dossier_des_sauvegardes"
  mkdir "$dossier"
  # Temporal d'abord : arrêté, plus rien n'avance pendant la copie des deux.
  trap relancer_temporal EXIT
  "${compose[@]}" stop temporal >/dev/null
  # `litellm` : dépenses de la passerelle, et clés ajoutées depuis l'interface (chiffrées).
  dans_la_base "$base" pg_dump -Fc >"$dossier/postgres.dump"
  if existe litellm; then
    dans_la_base litellm pg_dump -Fc >"$dossier/litellm.dump"
  fi
  volume_temporal 'tar -C /home/temporal --exclude ./.avant --exclude ./.restauration -cf - .' \
    >"$dossier/temporal.tar"
  verifier "$dossier"
  relancer_temporal
  trap - EXIT
  echo "Sauvegarde complète : $dossier"
  annoncer_base
  avertir
}

verifier() {
  local copie sommaire contenue
  [ -s "$1/postgres.dump" ] && [ -s "$1/temporal.tar" ] ||
    echec "Sauvegarde incomplète dans $1 : il faut postgres.dump et temporal.tar. Rien n'est restauré."
  for copie in postgres litellm; do
    [ "$copie" = postgres ] || [ -e "$1/$copie.dump" ] || continue
    sommaire=$("${compose[@]}" exec -T postgres pg_restore --list <"$1/$copie.dump") ||
      echec "$copie.dump illisible dans $1. Rien n'est restauré."
    [ "$copie" = postgres ] || continue
    # `pg_dump` écrit le nom de la base dans la copie : celles d'avant ce contrôle l'ont aussi.
    contenue=$(sed -n '/^; *dbname: /{s///p;q;}' <<<"$sommaire")
    [ "$contenue" = "$base" ] ||
      echec "Cette copie contient la base « $contenue », pas « $base », celle de Cadence (CADENCE_DATABASE_URL). Rien n'est restauré. Une copie faite par une ancienne version peut ainsi ne pas contenir vos projets : en choisir une autre, ou charger le fichier d'environnement qui allait avec."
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

# Prépare `<nom>_restauration` depuis la copie `$2`. Tout appartient au compte `$3` : celui de ce
# poste, même si celui de la copie portait un autre nom (`--no-owner`).
preparer_base() {
  local nom=$1 copie=$2 proprietaire=$3 provisoire
  bases+=("$nom")
  provisoire=$(nom_sql "${nom}_restauration")
  sql_service "DROP DATABASE IF EXISTS $provisoire" 2>/dev/null
  sql_service "CREATE DATABASE $provisoire OWNER $(nom_sql "$proprietaire")"
  provisoire=${nom}_restauration
  provisoire=${provisoire//\\/\\\\}
  dans_la_base postgres pg_restore -d "dbname='${provisoire//"'"/"\\'"}'" \
    --no-owner --role="$proprietaire" --single-transaction <"$copie"
}

existe() {
  [ "$(sql_service "SELECT count(*) FROM pg_database WHERE datname = $(texte_sql "$1")")" = 1 ]
}

# Chaque base prend le nom d'une autre : `nom` devient `nom$2`, `nom$1` devient `nom`. En une
# transaction : toutes échangées, ou aucune. Sur une machine neuve, il en manque.
renommer() {
  local nom requete="BEGIN;"
  for nom in "${bases[@]}"; do
    ! existe "$nom" || requete+="ALTER DATABASE $(nom_sql "$nom") RENAME TO $(nom_sql "$nom$2");"
    ! existe "$nom$1" || requete+="ALTER DATABASE $(nom_sql "$nom$1") RENAME TO $(nom_sql "$nom");"
  done
  sql_service "$requete COMMIT;"
}

# Arrêt brutal (`kill -9`, coupure de courant) après l'échange des bases : PostgreSQL et Temporal
# peuvent ne plus aller ensemble, et le script n'a rien pu remettre ni dire.
restauration_inachevee() {
  existe "${base}_avant"
}

# Avant RL-36, la restauration portait sur la base par défaut du conteneur, même si Cadence en
# utilisait une autre : coupée, elle a pu changer Temporal seul.
base_par_defaut() {
  # shellcheck disable=SC2016
  "${compose[@]}" exec -T postgres sh -c 'printf %s "$POSTGRES_DB"'
}

controler() {
  # Un autre PostgreSQL que celui du poste n'a pas pu être restauré par ce script.
  lire_base || return 0
  if ! restauration_inachevee; then
    ! existe "$(base_par_defaut)_avant" ||
      echec "Une restauration lancée par une ancienne version de Cadence a été coupée avant la fin. Elle ne portait pas sur « $base », mais Temporal a pu changer. Rien n'a été démarré. Restaurer une copie complète de « $base » (make restaurer SAUVEGARDE=<dossier>), puis make poste ; sans une telle copie, ne rien supprimer et le signaler."
    return 0
  fi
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
    sql_service "DROP DATABASE IF EXISTS $(nom_sql "$nom$1")" 2>/dev/null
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
  local dossier=$1 proprietaire
  "${compose[@]}" up --detach --wait postgres temporal >/dev/null
  exiger_base_du_conteneur
  # PostgreSQL coupe les noms à 63 octets : « <base>_avant » pourrait désigner la base elle-même.
  [ "$(printf %s "${base}_avant_reprise" | wc -c)" -le 63 ] ||
    echec "Le nom de la base « $base » est trop long pour être restauré par cette commande. Rien n'a changé."
  verifier "$dossier"
  dossier=$(cd "$dossier" && pwd)
  exiger_cadence_arrete
  if restauration_inachevee; then
    cote=_avant_reprise
    echo "Une restauration coupée avant la fin est reprise."
  fi
  # Machine neuve : la base de Cadence n'y est pas encore si son nom n'est pas celui par défaut.
  existe "$base" ||
    sql_service "CREATE DATABASE $(nom_sql "$base") OWNER $(nom_sql "$compte")"
  echo "L'état actuel est d'abord sauvegardé."
  sauvegarder
  trap revenir_en_arriere EXIT
  # Machine neuve : ce rôle, commun à toutes les bases, n'est dans aucune copie (migration 0015).
  sql_service "DO \$\$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cadence_assistant') THEN
      CREATE ROLE cadence_assistant NOLOGIN;
    END IF; END \$\$"
  if [ "$(sql_service "SELECT rolsuper FROM pg_roles WHERE rolname = $(texte_sql "$compte")")" = f ]; then
    sql_service "GRANT cadence_assistant TO $(nom_sql "$compte")"
  fi
  preparer_base "$base" "$dossier/postgres.dump" "$compte"
  if [ -e "$dossier/litellm.dump" ]; then
    proprietaire=$(sql_service "SELECT current_user")
    preparer_base litellm "$dossier/litellm.dump" "$proprietaire"
  fi
  # Suit la base dans l'échange : `controler` peut nommer le dossier à reprendre.
  sql_service "COMMENT ON DATABASE $(nom_sql "${base}_restauration") IS $(texte_sql "$dossier")"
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
  # Marque laissée par une ancienne version (voir `controler`) : Temporal est de nouveau en accord.
  sql_service "DROP DATABASE IF EXISTS $(nom_sql "$(base_par_defaut)_avant")" 2>/dev/null
  [ -z "$passerelle" ] || docker start "$passerelle" >/dev/null
  echo "Restauré depuis $dossier. Avant de relancer : revenir à la version de Cadence d'alors, et remettre le fichier d'environnement qui allait avec (CADENCE_COFFRE_CLE)."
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
