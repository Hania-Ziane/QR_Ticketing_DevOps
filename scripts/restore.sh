#!/usr/bin/env bash
# Puts a backup back into the database. It REPLACES the current tables.
# Usage, from the repository root: ./scripts/restore.sh backups/qr_ticketing-XXXX.sql
set -euo pipefail

file="${1:?give the backup file, for example backups/qr_ticketing-20261125-170000.sql}"
[ -f "$file" ] || { echo "no such file: $file"; exit 1; }

# ON_ERROR_STOP: stop at the first error instead of half restoring
docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' < "$file" > /dev/null

echo "restored from $file"
