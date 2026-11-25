#!/usr/bin/env bash
# Saves the whole database in backups/ (this folder is git-ignored).
# Run from the repository root: ./scripts/backup.sh
set -euo pipefail

mkdir -p backups
file="backups/qr_ticketing-$(date +%Y%m%d-%H%M%S).sql"

# --clean --if-exists: the dump first drops the tables, so restore gives the same state
# --no-owner: the dump can be loaded with another user name
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' > "$file"

echo "backup written: $file ($(wc -l < "$file") lines)"
