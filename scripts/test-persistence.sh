#!/usr/bin/env bash
# Proves the data survives "docker compose down" and "up" again, because it
# is kept in the named volume pgdata, not inside the container.
# Run from the repository root: ./scripts/test-persistence.sh
set -euo pipefail

# runs the SQL given on stdin inside the postgres container
run_sql() {
    docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA -v ON_ERROR_STOP=1'
}

docker compose up -d --wait postgres

echo "INSERT INTO bookings (passenger_name, departure, destination) VALUES ('Persistence Test', 'Boumerdes', 'Algiers');" | run_sql > /dev/null
before=$(echo "SELECT count(*) FROM bookings;" | run_sql)
echo "bookings before: $before"

docker compose down              # removes the container, NOT the volume
docker compose up -d --wait postgres

after=$(echo "SELECT count(*) FROM bookings;" | run_sql)
echo "bookings after:  $after"

if [ "$before" = "$after" ]; then
    echo "PASS: the data is still there after down and up"
else
    echo "FAIL: the data was lost"
    exit 1
fi
