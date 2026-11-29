#!/bin/sh
# Prove a dump restores, using a throwaway PostgreSQL that never touches a STYK database.
# Usage: ops/check-backup.sh [dump]   (default: the newest live dump)
set -eu
dir=${STYK_BACKUP_DIR:-$HOME/backups/styk}
file=${1:-$(ls -1 "$dir"/styk-2*.dump 2>/dev/null | tail -n 1)}
[ -s "$file" ] || { echo "No dump to check." >&2; exit 1; }

name="styk-backup-check-$$"
trap 'docker rm -f -v "$name" > /dev/null 2>&1 || true' EXIT
docker run -d --name "$name" --network none -e POSTGRES_USER=styk -e POSTGRES_HOST_AUTH_METHOD=trust \
  postgres:17-alpine > /dev/null
# Over TCP: the server used during first set-up listens on the socket only.
tries=0
until docker exec "$name" pg_isready -q -h 127.0.0.1 -U styk; do
  tries=$((tries + 1))
  [ "$tries" -lt 60 ] || { echo "The throwaway database did not start." >&2; exit 1; }
  sleep 1
done
docker exec -i "$name" pg_restore -U styk -d styk --exit-on-error --no-owner < "$file"
echo "Restores cleanly: $file"
docker exec "$name" psql -U styk -d styk -At -F ' ' -c "
  select 'users', count(*) from accounts_user union all
  select 'courses', count(*) from courses_course union all
  select 'objectives', count(*) from courses_objective union all
  select 'questions', count(*) from practice_question union all
  select 'answers', count(*) from practice_serving"
