#!/usr/bin/env bash
# Dump the database to backups/<db>_<date>.sql using pg_dump inside the
# running postgres container. Usage: ./scripts/backup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a

mkdir -p backups
file="backups/${POSTGRES_DB}_$(date +%Y%m%d_%H%M%S).sql"
# --clean --if-exists so the dump can be restored over an existing database
docker compose exec -T postgres pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
    --clean --if-exists --no-owner > "$file"
echo "backup written to $file ($(wc -l < "$file") lines)"
