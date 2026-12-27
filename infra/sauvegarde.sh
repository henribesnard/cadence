#!/usr/bin/env bash
# Sauvegarde et restauration d'un poste : PostgreSQL et Temporal, toujours ensemble (RL-19).
#
#   cd backend && make sauvegarder                  # dans ~/cadence-sauvegardes/<date>
#   cd backend && make restaurer SAUVEGARDE=<dossier>
#
# Les deux se répondent : une base restaurée sans Temporal (ou l'inverse) ferait refaire ou
# oublier du travail. Arrêter l'API et le worker avant. Le dossier contient toutes les données du
# poste : il est créé lisible par vous seul, hors du dépôt.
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

relancer_temporal() {
  "${compose[@]}" up --detach --wait postgres temporal >/dev/null
}

sauvegarder() {
  umask 077
  local dossier
  dossier=$dossier_des_sauvegardes/$(date +%Y-%m-%d-%H%M%S)
  "${compose[@]}" up --detach --wait postgres temporal >/dev/null
  mkdir -p "$dossier_des_sauvegardes"
  mkdir "$dossier"
  # Temporal d'abord : arrêté, plus rien n'avance pendant la copie des deux.
  trap relancer_temporal EXIT
  "${compose[@]}" stop temporal >/dev/null
  # `litellm` : dépenses de la passerelle, si elle a déjà servi.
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
  volume_temporal 'tar -C /home/temporal -cf - .' >"$dossier/temporal.tar"
  verifier "$dossier"
  relancer_temporal
  trap - EXIT
  echo "Sauvegarde complète : $dossier"
}

verifier() {
  [ -s "$1/postgres.dump" ] && [ -s "$1/temporal.tar" ] ||
    echec "Sauvegarde incomplète dans $1 : il faut postgres.dump et temporal.tar. Rien n'est restauré."
  "${compose[@]}" exec -T postgres pg_restore --list <"$1/postgres.dump" >/dev/null ||
    echec "postgres.dump illisible dans $1."
  grep -q 'temporal\.db$' <<<"$(tar -tf "$1/temporal.tar")" || echec "temporal.tar illisible dans $1."
}

restaurer() {
  local dossier=$1
  "${compose[@]}" up --detach --wait postgres >/dev/null
  verifier "$dossier"
  echo "L'état actuel est d'abord sauvegardé."
  sauvegarder
  trap 'echo "Restauration interrompue : relancer la même commande avant de démarrer Cadence." >&2' EXIT
  "${compose[@]}" stop temporal >/dev/null
  local base
  for base in postgres litellm; do
    [ -s "$dossier/$base.dump" ] || continue
    # En une transaction : la base est entièrement remplacée, ou inchangée.
    # shellcheck disable=SC2016
    "${compose[@]}" exec -T -e "BASE=$base" postgres sh -c '
      [ "$BASE" = postgres ] && BASE=$POSTGRES_DB
      pg_restore -U "$POSTGRES_USER" -d "$BASE" --clean --if-exists --single-transaction' \
      <"$dossier/$base.dump"
  done
  volume_temporal 'rm -rf /home/temporal/* && tar -C /home/temporal -xf -' <"$dossier/temporal.tar"
  relancer_temporal
  trap - EXIT
  echo "Restauré depuis $dossier. Revenir à la version de Cadence d'alors avant de relancer."
}

case ${1:-} in
sauvegarder) sauvegarder ;;
restaurer)
  [ -n "${2:-}" ] || echec "Indiquer le dossier : make restaurer SAUVEGARDE=$dossier_des_sauvegardes/<date>"
  restaurer "$2"
  ;;
*) echec "Usage : $0 sauvegarder | restaurer <dossier>" ;;
esac
