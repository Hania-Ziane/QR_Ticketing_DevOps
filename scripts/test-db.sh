#!/usr/bin/env bash
# Runs the database tests (db/tests) on a temporary PostgreSQL, so the real
# data is never touched. Used on my laptop and in the Jenkins Test stage.
# Run from the repository root: ./scripts/test-db.sh
# The JUnit report is written to reports/db-tests.xml (git-ignored).
set -euo pipefail
export MSYS_NO_PATHCONV=1    # stops Git Bash on Windows from changing /paths

NET=qr-test-net
DB=qr-test-db
RUNNER=qr-test-runner

cleanup() {
    docker rm -f "$DB" "$RUNNER" > /dev/null 2>&1 || true
    docker network rm "$NET" > /dev/null 2>&1 || true
}
trap cleanup EXIT
cleanup

docker network create "$NET" > /dev/null

# Temporary database: no published port, only reachable on this private
# network, deleted at the end. "trust" means no password, so there is no
# secret to keep in this file.
docker create --name "$DB" --network "$NET" \
    -e POSTGRES_DB=qr_test -e POSTGRES_HOST_AUTH_METHOD=trust \
    postgres:16-alpine > /dev/null
docker cp db/init/01-schema.sql "$DB":/docker-entrypoint-initdb.d/01-schema.sql
docker start "$DB" > /dev/null

echo "waiting for the test database..."
# the first start runs the init SQL on a socket only, TCP opens when it is done
for i in $(seq 1 30); do
    if docker exec "$DB" pg_isready -h 127.0.0.1 -U postgres > /dev/null 2>&1; then break; fi
    sleep 1
done
docker exec "$DB" pg_isready -h 127.0.0.1 -U postgres

# Test runner: plain Python image, the tests are copied in (no bind mount,
# that works the same on Windows and on the Jenkins agent).
docker create --name "$RUNNER" --network "$NET" \
    -e PGHOST="$DB" -e PGUSER=postgres -e PGDATABASE=qr_test \
    -w /work python:3.12-slim \
    sh -c "pip install -q --disable-pip-version-check --root-user-action=ignore pytest psycopg2-binary \
           && pytest -v db/tests --junitxml=reports/db-tests.xml" > /dev/null
docker cp db "$RUNNER":/work/db

status=0
docker start -a "$RUNNER" || status=$?

mkdir -p reports
docker cp "$RUNNER":/work/reports/db-tests.xml reports/db-tests.xml > /dev/null 2>&1 || true

if [ "$status" -eq 0 ]; then echo "DB TESTS PASSED"; else echo "DB TESTS FAILED"; fi
exit "$status"
