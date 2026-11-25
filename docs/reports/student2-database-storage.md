# Database and Storage - Student 2 report

**Hamla Ait Ellah** (GitHub: AyaHA20) - Student 2, Database and Storage
Project 2: Smart Transit and QR Ticketing System - DevOps & Cloud Computing, 5th year Software Engineering, UMBB
25 November 2026 - draft for the team report

## 1. My role and scope

I was responsible for the database of the project. The two services written by
Hania (booking-api and validation-service) already worked with a local SQLite
file, and both read a `DATABASE_URL` variable. My job was to give them a real
PostgreSQL database: the schema, the single-use rule for tickets at the
database level, persistent storage in Docker Compose, backup and restore,
automated database tests that Jenkins can run, and the Kubernetes manifests
for postgres that Tarek (Student 5) will deploy. I did not need MinIO or Redis:
the QR image is generated on the fly from the ticket token, and the services
do not use a cache.

## 2. What I built

**Schema** (`db/init/01-schema.sql`). Three tables. I kept exactly the names
used in Hania's SQLAlchemy models so her code did not need changes.

| Table | Columns | Constraints |
| --- | --- | --- |
| bookings | id, passenger_name, departure, destination, created_at | primary key |
| tickets | id, booking_id, qr_token, status, created_at, validated_at | UNIQUE qr_token, UNIQUE booking_id, FK to bookings, status IN (VALID, USED), a USED ticket must have validated_at |
| validations | id, ticket_id, validated_at, result | FK to tickets (NULL for unknown token), result IN (SUCCESS, REJECTED), index on ticket_id and validated_at, only one SUCCESS per ticket |

**Single-use rule.** A ticket is validated with one conditional statement:
`UPDATE tickets SET status='USED', validated_at=now() WHERE qr_token=... AND status='VALID'`.
Postgres locks the row while it updates it, so if two requests arrive at the
same time the second one waits, then sees `USED` and changes 0 rows. Hania's
validation-service already uses this UPDATE. I added a version that also logs
the attempt in the same statement (`db/queries/validate_ticket.sql`) and a
partial unique index that refuses a second SUCCESS row for the same ticket, as
a second safety net. `db/queries/monitoring.sql` counts total, accepted and
rejected validations for the monitoring part.

**Storage.** In `docker-compose.yml` the postgres service uses the
`postgres:16-alpine` image, a named volume `pgdata`, a `pg_isready`
healthcheck, credentials from `.env` (git-ignored, `.env.example` has fake
values) and a 256 MB memory limit. For Kubernetes, `k8s/db/` has a Secret
template with placeholders, two ConfigMaps (settings and the init SQL), a 1Gi
PVC, a Deployment with one replica and small requests/limits, and a ClusterIP
Service called `postgres`, the same name as in Compose.

## 3. How it works

```
booking-api  --INSERT booking + ticket-->  +-----------------------+
                                           | postgres (service     |
validation-service --UPDATE ... AND  -->   |  "postgres", port     |
   status='VALID', INSERT validation       |  5432), volume pgdata |
                                           +-----------------------+
both use DATABASE_URL=postgresql+psycopg2://user:pass@postgres:5432/qr_ticketing
```

| Command | Purpose |
| --- | --- |
| `docker compose up -d` | start postgres, the init SQL runs on the first start |
| `./scripts/test-db.sh` | DB tests on a throwaway postgres (Jenkins Test stage) |
| `./scripts/test-persistence.sh` | insert, `down` without `-v`, `up`, check |
| `./scripts/backup.sh` / `restore.sh` | pg_dump to `backups/` and back |

## 4. Tests and results

Postgres runs healthy in Compose and its data is in the named volume:

![docker compose ps and volume](../evidence/student2/01-compose-ps-and-volume.png)

The init SQL created the three tables with the constraints:

![psql \dt and \d tickets](../evidence/student2/02-psql-tables.png)

I ran Hania's two services on my laptop against this postgres. A booking is
created, the first scan is accepted (200), the second is refused (409) and an
unknown token gives 404:

![API flow on PostgreSQL](../evidence/student2/03-api-validation-flow.png)

I also ran the same rule directly in SQL with `db/queries/validate_ticket.sql`
(SUCCESS then REJECTED, output in `04-single-use-sql.png` of the evidence
folder). The data in the three tables after these tests:

![table data after the tests](../evidence/student2/05-psql-data.png)

The automated tests all pass. The race test starts 10 connections that validate
the same ticket at the same moment: exactly one gets SUCCESS. To be sure the
tests really check something, I removed `AND status = 'VALID'` on purpose and 3
tests failed, then I put it back.

![db tests](../evidence/student2/07-db-tests.png)

Persistence: the data is still there after `docker compose down` and `up`:

![persistence test](../evidence/student2/08-persistence-test.png)

Kubernetes: I created a small k3d cluster (one node, traefik and
metrics-server disabled) and applied `k8s/db/`. The PVC is Bound, the pod is
Running, the init SQL created the tables, the single-use rule works inside the
pod, and a separate pod connects through the Service name `postgres`:

![database on k3d](../evidence/student2/16-kubectl-db.png)

Pod recovery: I deleted the postgres pod, the Deployment created a new one,
and the data was still there because it is on the PVC (ticket 1 is still USED):

![pod recovery](../evidence/student2/17-pod-recovery.png)

## 5. Difficulties I really met and how I solved them

- **Different names.** The task sheet talked about route, travel date, `used_at`
  and results like accepted/already_used, but Hania's code used departure,
  destination, `validated_at`, VALID/USED and SUCCESS/REJECTED. I followed her
  code so nothing broke, and added constraints on top.
- **Missing driver.** validation-service had no `psycopg2-binary` in its
  requirements, so it could not connect to Postgres. I added it.
- **`No module named 'psycopg'`.** Both services crashed at startup with a plain
  `postgresql://` URL. SQLAlchemy 2.1 (the version pip installed) uses the
  psycopg v3 driver by default. Writing `postgresql+psycopg2://` in
  `DATABASE_URL` fixed it without touching the code.
- **Git Bash path conversion.** My test script failed with
  `the working directory 'C:/Program Files/Git/work' is invalid`. Git Bash on
  Windows rewrote `/work` into a Windows path. `export MSYS_NO_PATHCONV=1` fixed
  it and does nothing on Linux.
- **Executable bit.** On Windows my scripts were committed as 644, so Jenkins
  on Linux could not run them. I fixed it with `git update-index --chmod=+x`.
- **No cluster at first.** My laptop had kubectl but no cluster
  (`current-context is not set`), and `kubectl apply --dry-run=client` still
  needs a server to validate. First I wrote an offline check
  (`scripts/check-k8s-db.py`), then I installed k3d and disabled traefik and
  metrics-server so it stays light on 8 GB of RAM.

## 6. My contribution

My main work is on the branch `feature/database-storage` (13 commits under my
name), merged into `dev` with pull request #3. The Kubernetes test results came
after, in a second pull request from `feature/db-k8s-deploy-test`.

![my commits](../evidence/student2/11-git-log-my-commits.png)

![pull request](../evidence/student2/12-pull-request.png)
