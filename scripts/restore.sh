#!/bin/sh
# Replace the database and data room files with a backup. Everything current is lost.
#   scripts/restore.sh backups/20260101T000000Z --yes
set -eu
source="${1:?give a backup folder}"
[ "${2:-}" = "--yes" ] || { echo "This overwrites all current data. Add --yes to go ahead."; exit 1; }
source="$(cd "$source" && pwd)"
[ -s "$source/database.dump" ] && [ -s "$source/documents.tar.gz" ] || { echo "Incomplete backup"; exit 1; }
cd "$(dirname "$0")/.."
docker compose stop web api
docker compose exec -T postgres pg_restore -U postgres -d venturelens --clean --if-exists --single-transaction < "$source/database.dump"
docker compose run --rm -T --no-deps --entrypoint sh api -c 'find /app/storage -mindepth 1 -delete && tar -C /app/storage -xzf -' < "$source/documents.tar.gz"
docker compose up -d web api
