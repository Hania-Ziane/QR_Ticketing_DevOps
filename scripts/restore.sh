#!/usr/bin/env bash
# Restore a dump made by backup.sh. Usage: ./scripts/restore.sh backups/xxx.sql
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a

if [ $# -ne 1 ] || [ ! -f "$1" ]; then
    echo "usage: $0 backups/<file>.sql"
    exit 1
fi
# ON_ERROR_STOP so a broken dump stops instead of half restoring.
# stdout is hidden (it only shows setval lines), errors still appear on stderr.
docker compose exec -T postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
    -v ON_ERROR_STOP=1 -q < "$1" > /dev/null
echo "restored $1"
