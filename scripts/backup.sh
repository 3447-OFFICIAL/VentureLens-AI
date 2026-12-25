#!/bin/sh
# Back up the database and the data room files of the running compose stack.
#   scripts/backup.sh [folder]
# The result holds confidential deal material: encrypt it and keep it off this server.
set -eu
cd "$(dirname "$0")/.."
target="${1:-backups}/$(date -u +%Y%m%dT%H%M%SZ)"
umask 077
mkdir -p "$target"
docker compose exec -T postgres pg_dump -U postgres -Fc venturelens > "$target/database.dump"
docker compose exec -T api tar -C /app/storage -czf - . > "$target/documents.tar.gz"
echo "$target"
