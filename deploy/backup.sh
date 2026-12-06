#!/bin/sh
set -eu

COMPOSE_DIR=${COMPOSE_DIR:-/opt/recall/deploy}
DEST=${BACKUP_DIR:-/var/backups/recall}
STAMP=$(date +%F)

mkdir -p "$DEST"
chmod 700 "$DEST"

cd "$COMPOSE_DIR"

docker compose exec -T db pg_dump -U postgres -Fc lms > "$DEST/db-$STAMP.dump"

docker run --rm \
    -v recall_uploads:/data:ro \
    -v "$DEST":/backup \
    alpine tar -C /data -czf "/backup/uploads-$STAMP.tgz" .

echo "backup written to $DEST for $STAMP"
