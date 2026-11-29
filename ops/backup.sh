#!/bin/sh
# Dump a STYK database to a private folder and delete dumps past their keeping time.
# Uploaded material is never in the database, so it is never in a backup.
set -eu
umask 077
cd "$(dirname "$0")/.."

project=${STYK_PROJECT:-styk}
dir=${STYK_BACKUP_DIR:-$HOME/backups/styk}
# Deleted accounts and courses stay in old dumps, so this is how long they outlive deletion.
days=${STYK_BACKUP_DAYS:-14}

mkdir -p "$dir"
file="$dir/$project-$(date -u +%Y%m%dT%H%M%SZ).dump"
trap 'rm -f "$file.partial"' EXIT

# Sign-in sessions are left out: they are not worth restoring and would let a reader sign in.
docker compose -p "$project" exec -T db \
  pg_dump -U styk -d styk --format=custom --exclude-table-data=django_session > "$file.partial"
# Refuse a dump that cannot be read back.
docker compose -p "$project" exec -T db pg_restore --list < "$file.partial" > /dev/null
mv "$file.partial" "$file"
echo "Saved $file"

# Only after a good dump, so that failures never leave nothing to restore.
find "$dir" -maxdepth 1 -type f -name "$project-2*.dump" -mmin "+$((days * 1440))" -print -delete
