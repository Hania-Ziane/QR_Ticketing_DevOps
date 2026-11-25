#!/usr/bin/env bash
# Shows that the data survives "docker compose down" + "up" thanks to the
# named volume. Usage: ./scripts/test-persistence.sh
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a

psql_c() {
    docker compose exec -T postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c "$1"
}
wait_healthy() {
    for _ in $(seq 1 30); do
        if [ "$(docker inspect -f '{{.State.Health.Status}}' qr-postgres 2>/dev/null)" = "healthy" ]; then
            return 0
        fi
        sleep 2
    done
    echo "postgres did not become healthy"; exit 1
}

echo "== 1. start postgres"
docker compose up -d postgres
wait_healthy

marker="persist-$(date +%s)"
echo "== 2. insert a booking + ticket with token $marker"
psql_c "WITH b AS (INSERT INTO bookings (passenger_name, departure, destination)
        VALUES ('Persistence Test', 'Boumerdes', 'Algiers') RETURNING id)
        INSERT INTO tickets (booking_id, qr_token) SELECT id, '$marker' FROM b;"
before=$(psql_c "SELECT count(*) FROM bookings;")
echo "bookings before down: $before"

echo "== 3. docker compose down (without -v, so the volume is kept)"
docker compose down
docker volume ls --filter name=pgdata

echo "== 4. docker compose up again"
docker compose up -d postgres
wait_healthy

after=$(psql_c "SELECT count(*) FROM bookings;")
found=$(psql_c "SELECT count(*) FROM tickets WHERE qr_token = '$marker';")
echo "bookings after up: $after"
echo "ticket $marker found: $found"

if [ "$before" = "$after" ] && [ "$found" = "1" ]; then
    echo "PASS: data is still there after down/up"
else
    echo "FAIL: data was lost"; exit 1
fi
