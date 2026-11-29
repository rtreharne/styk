#!/bin/sh
# Replace a STYK database with a dump. The site is down while this runs.
# Usage: ops/restore.sh <dump>   (STYK_PROJECT=styk-dev for the development copy)
set -eu
cd "$(dirname "$0")/.."
project=${STYK_PROJECT:-styk}
file=${1:?give the dump to restore}
[ -s "$file" ] || { echo "No such dump: $file" >&2; exit 1; }

printf 'This replaces everything in the "%s" database with %s.\nType the project name to go on: ' "$project" "$file"
read -r answer
[ "$answer" = "$project" ] || { echo "Nothing changed."; exit 1; }

# Keep what is there now, in case the wrong dump was chosen.
STYK_PROJECT="$project" ops/backup.sh
docker compose -p "$project" stop web worker
docker compose -p "$project" exec -T db dropdb -U styk --force styk
docker compose -p "$project" exec -T db createdb -U styk styk
docker compose -p "$project" exec -T db pg_restore -U styk -d styk --exit-on-error --no-owner < "$file"
echo "Restored. Start the site with: docker compose -p $project up -d"
