# QR_Ticketing_DevOps

Smart Transit and QR Ticketing System, DevOps & Cloud Computing final project
(5th year Software Engineering, UMBB).

A passenger books a trip, gets a ticket with a unique QR code, and the ticket is
checked by a validation API when the passenger boards. A ticket can be used only
once. Bookings, tickets and every validation attempt are stored in PostgreSQL.
Payments are simulated.

Services:

- `booking-api` (FastAPI): creates bookings and tickets, returns the QR code as PNG.
- `validation-service` (FastAPI): validates a ticket by its QR token, refuses a used one.
- `postgres` (PostgreSQL 16, alpine image): shared database.

## Database and storage

Everything about the database is in `db/`, `scripts/`, `docker-compose.yml`
and `k8s/db/`.

### Tables

| Table | Main columns | Notes |
| --- | --- | --- |
| bookings | id, passenger_name, departure, destination, created_at | |
| tickets | id, booking_id, qr_token, status, created_at, validated_at | qr_token is UNIQUE, status is VALID or USED, one ticket per booking |
| validations | id, ticket_id, validated_at, result | one row per scan, result SUCCESS or REJECTED, ticket_id is NULL for an unknown token |

The names are the same as in the SQLAlchemy models of the two services, so
their code did not need changes. The tables are created by
`db/init/01-schema.sql`, which postgres runs once when its volume is empty.
The services also call `create_all()` at startup, but it skips tables that
already exist.

### Single use

A ticket is validated with one conditional UPDATE:

```sql
UPDATE tickets SET status = 'USED', validated_at = now()
 WHERE qr_token = '...' AND status = 'VALID'
```

Postgres locks the row during the update. If two scanners (or two replicas of
validation-service) send the same token at the same time, the second one waits,
then sees `USED` and updates 0 rows, so it is rejected. Every attempt is logged in
`validations`. There is also a partial unique index that allows only one
SUCCESS row per ticket, as a second safety net. The full statement (update +
log in one query) is in `db/queries/validate_ticket.sql`.

For monitoring the number of validations: `db/queries/monitoring.sql`.

No MinIO or Redis: the QR image is generated on the fly from `qr_token`, so
there is no file to store, and the services do not use a cache.

### Run the database with Docker Compose

```bash
cp .env.example .env          # then change the password in .env
docker compose up -d
docker compose ps             # postgres should be "healthy"
docker compose exec postgres psql -U qr_user -d qr_ticketing -c '\dt'
```

The services connect with
`DATABASE_URL=postgresql+psycopg2://<user>:<password>@postgres:5432/qr_ticketing`.
Keep the `+psycopg2`: SQLAlchemy 2.1 uses the psycopg v3 driver for a plain
`postgresql://` URL and we only install psycopg2.

Data is in the named volume `pgdata`, so it survives `docker compose down`.
Only `docker compose down -v` deletes it.

### Scripts

| Command | What it does |
| --- | --- |
| `./scripts/test-db.sh` | DB tests (pytest) on a throwaway postgres, only needs Docker. For the Jenkins Test stage, writes `db/tests/report.xml` |
| `./scripts/test-persistence.sh` | inserts a row, `docker compose down` (no -v), `up`, checks the row is still there |
| `./scripts/backup.sh` | pg_dump to `backups/` (git-ignored) |
| `./scripts/restore.sh backups/<file>.sql` | restores a dump |
| `python scripts/check-k8s-db.py k8s/db` | offline check of the k8s files (needs pyyaml) |

The DB tests check that the tables exist, that qr_token is unique, that the
second validation of a ticket is refused, and that only 1 of 10 simultaneous
validations of the same ticket succeeds.

### Kubernetes

Manifests for postgres are in `k8s/db/` (Secret template, ConfigMaps with the
init SQL, a 1Gi PVC, Deployment with small requests/limits, ClusterIP Service
called `postgres`). How to deploy them is in `k8s/db/README.md`. I tested
them on a local k3d cluster: PVC Bound, pod Running, reachable through the
Service, and the data survives when the pod is deleted.

## Individual responsibilities

- Hania Ziane (Student 1): API and services, booking-api and validation-service.
- Hamla Ait Ellah (Student 2, AyaHA20): database and storage. PostgreSQL schema
  with constraints and indexes, single-use rule at the database level,
  validation counting query, postgres in Docker Compose with a named volume and
  healthcheck, persistence/backup/restore scripts, DB tests for Jenkins,
  Kubernetes manifests for the database.
- Tarek (Student 5, tarekfff): Kubernetes and monitoring.
- Students 3 and 4 (Docker/Compose, Jenkins CI/CD): to be completed by the team.

AI tools helped us in understanding the project and in writing some of the code.
