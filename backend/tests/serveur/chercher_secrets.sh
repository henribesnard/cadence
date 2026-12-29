#!/usr/bin/env bash
# Cherche les valeurs secrètes du serveur dans ses journaux et dans tous les arguments de commande
# relevés. Écrit le nombre de valeurs cherchées, puis les fichiers fautifs. N'affiche aucune valeur.
set -euo pipefail
cd /opt/cadence
valeurs=$(mktemp)
trap 'rm -f "$valeurs" "$valeurs.base"' EXIT
{
  cat .env secrets/*.env secrets/sauvegarde/acces.env
  echo "CLE=$(cat secrets/sauvegarde/cle)"
} | grep -E '^[A-Z_]*(CLE|KEY|SECRET|PASSWORD|TOKEN|CHIFFREMENT|DATABASE_URL)[A-Z_]*=' |
  cut -d= -f2- | tr -d "'\"" | awk 'length($0) >= 16' | sort -u >"$valeurs"
wc -l <"$valeurs"
for conteneur in $(docker ps -aq); do docker logs "$conteneur" 2>&1; done >/root/journaux.log
journalctl --no-pager >/root/systemd.log
# Prisma, dans l'image de LiteLLM, montre celui-ci dans ses arguments (ADR 0032, décision 19) : il
# n'ouvre que la base de la passerelle. Il ne doit pas pour autant se trouver dans un journal.
sed -n 's/^BASE_MOT_DE_PASSE=//p' secrets/passerelle-base.env | tr -d "'\"" >"$valeurs.base"
grep -lFf "$valeurs.base" /root/journaux.log /root/systemd.log ./*.log || true
grep -lFf "$valeurs" /root/arguments.log /root/journaux.log /root/systemd.log ./*.log || true
