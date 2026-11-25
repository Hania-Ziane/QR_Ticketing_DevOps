#!/usr/bin/env bash
# Database tests for the Jenkins "Test" stage. Only Docker is needed.
# 1. start a throwaway postgres (no volume, removed at the end)
# 2. run db/tests with pytest inside a python container on the same network
# 3. copy the JUnit report to db/tests/report.xml for Jenkins
set -euo pipefail
cd "$(dirname "$0")/.."
# Git Bash on Windows turns "/work" into "C:/Program Files/Git/work", this stops it.
# It does nothing on Linux.
export MSYS_NO_PATHCONV=1

NET=qr-db-test-net
DB=qr-db-test-postgres
RUNNER=qr-db-test-runner
# throwaway credentials for a container that lives a few seconds, not a real secret
TEST_PASSWORD=${TEST_PASSWORD:-test_only}

cleanup() {
    docker rm -f "$RUNNER" "$DB" >/dev/null 2>&1 || true
    docker network rm "$NET" >/dev/null 2>&1 || true
}
trap cleanup EXIT
cleanup

docker network create "$NET" >/dev/null
docker run -d --name "$DB" --network "$NET" \
    -e POSTGRES_DB=qr_test -e POSTGRES_USER=qr_test -e POSTGRES_PASSWORD="$TEST_PASSWORD" \
    postgres:16-alpine >/dev/null

echo "waiting for postgres..."
for _ in $(seq 1 30); do
    if docker exec "$DB" pg_isready -U qr_test -d qr_test >/dev/null 2>&1; then break; fi
    sleep 1
done
# pg_isready can say yes during the first init restart, so wait a bit more
sleep 2

docker create --name "$RUNNER" --network "$NET" \
    -e DATABASE_URL="postgresql://qr_test:${TEST_PASSWORD}@${DB}:5432/qr_test" \
    -w /work python:3.12-slim \
    sh -c "pip install -q --disable-pip-version-check --root-user-action=ignore psycopg2-binary pytest \
           && pytest -v db/tests --junitxml=db/tests/report.xml" >/dev/null
# docker cp instead of a bind mount: works the same on Linux (Jenkins) and Git Bash on Windows
docker cp db "$RUNNER":/work/db

status=0
docker start -a "$RUNNER" || status=$?
docker cp "$RUNNER":/work/db/tests/report.xml db/tests/report.xml >/dev/null 2>&1 || true
exit $status
