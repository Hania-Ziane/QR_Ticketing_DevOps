# QR_Ticketing_DevOps

**Smart Transit and QR Ticketing System** – final project of the DevOps & Cloud Computing module (5th year Software Engineering, UMBB, 2026–2027).

A passenger books a trip with **booking-api** and gets a ticket with a QR code. At the station the QR code is scanned and **validation-service** accepts the ticket only once.

## Table of contents

1. [Team and responsibilities](#1-team-and-responsibilities)
2. [Description and functionalities](#2-description-and-functionalities)
3. [Technologies](#3-technologies)
4. [Architecture](#4-architecture)
5. [Repository structure](#5-repository-structure)
6. [Run with Docker Compose](#6-run-with-docker-compose)
7. [Use the application](#7-use-the-application)
8. [Database (Student 2)](#8-database-student-2)
9. [Jenkins CI/CD pipeline (Student 4)](#9-jenkins-cicd-pipeline-student-4)
10. [Kubernetes deployment and monitoring (Student 5)](#10-kubernetes-deployment-and-monitoring-student-5)
11. [Tests](#11-tests)
12. [Git workflow](#12-git-workflow)
13. [AI tools](#13-ai-tools)

## 1. Team and responsibilities

| Student | Name | Role | Main contributions |
|---|---|---|---|
| Student 1 | Hania Ziane | Application / API and Worker / Service Developer | `booking-api` and `validation-service` (FastAPI), QR code generation, atomic single-use validation, unit and integration tests |
| Student 2 | Hamla Ait Ellah | Database and Storage Engineer | PostgreSQL schema and constraints, persistent storage, backup and restore scripts, database tests |
| Student 3 | Chaouch Ryhem | Containerization Engineer | Dockerfiles, `docker-compose.yml`, `qr-net` network, healthchecks, resource limits |
| Student 4 | Bourzama khadidja | CI/CD Engineer | Jenkinsfile, automated test execution, image tagging, Docker Hub integration, automated deployment |
| Student 5 | Tarek Chaouki Benziada | Kubernetes and Monitoring Engineer | Kubernetes manifests, k3d cluster, scaling, recovery, Prometheus and Grafana |

## 2. Description and functionalities

- Create a passenger booking and a unique ticket.
- Generate a QR code (PNG) that contains only a random opaque token (no personal data).
- Validate a ticket from its QR token and refuse any second use (HTTP 409).
- Store bookings, tickets and every validation attempt in PostgreSQL.
- Expose Prometheus metrics to monitor the number of validations.

Payment is not implemented (not required by the project statement).

## 3. Technologies

| Component | Technology |
|---|---|
| booking-api, validation-service | Python 3.12, FastAPI, SQLAlchemy |
| Database | PostgreSQL 16 |
| Containers | Docker, Docker Compose |
| CI/CD | Git, GitHub, Jenkins |
| Registry | Docker Hub |
| Orchestration | Kubernetes (k3s via k3d) |
| Monitoring | Prometheus, Grafana |

## 4. Architecture

```mermaid
flowchart LR
    P[Passenger / Agent] --> B[booking-api :8000]
    P --> V[validation-service :8001]
    B --> DB[(PostgreSQL 16)]
    V --> DB
    DEV[Developer] -->|push / merge to main| GH[GitHub]
    GH --> J[Jenkins]
    J -->|tests, build, tag, push| R[Docker Hub]
    J -->|kubectl set image| K[Kubernetes k3d]
    R --> K
    K --> PR[Prometheus / Grafana]
```

The two services do not call each other: they communicate through the shared PostgreSQL database. A ticket is validated with one conditional `UPDATE ... WHERE qr_token = ? AND status = 'VALID'`, so two simultaneous scans cannot both succeed.

| Service | Port | Role |
|---|---|---|
| booking-api | 8000 | Creates bookings and tickets, returns the QR code |
| validation-service | 8001 | Validates a token once, records every attempt |
| postgres | 5432 | Stores bookings, tickets and validations |

## 5. Repository structure

```
booking-api/          FastAPI service, Dockerfile, tests
validation-service/   FastAPI service, Dockerfile, tests
db/                   schema (db/init), queries (db/queries), demo data
scripts/              database, backup, persistence, Kubernetes scripts
k8s/                  Kubernetes manifests (database, services, monitoring)
docker-compose.yml    complete local deployment
Jenkinsfile           CI/CD pipeline
.env.example          configuration template (fake values)
```

## 6. Run with Docker Compose

Requirements: Docker Desktop (running).

```bash
cp .env.example .env        # then change the password in .env (letters and digits only)
docker compose up -d --build
docker compose ps           # postgres, booking-api and validation-service must be "healthy"
```

- Compose builds the two images, creates the network `qr-net` and the volume `pgdata`, and starts PostgreSQL first. The APIs start when PostgreSQL is healthy.
- The services reach the database with the host name `postgres` (the Compose service name).
- `DATABASE_URL` is built in Compose from `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB` in `.env`. No password is written in the repository.
- Each container is limited to 256 MB of memory and 0.5 CPU.
- Images are named `qr-ticketing/booking-api:${IMAGE_TAG:-dev}` and `qr-ticketing/validation-service:${IMAGE_TAG:-dev}`.
- The data is kept in the named volume `pgdata`. `docker compose down` keeps it, `docker compose down -v` deletes it.

## 7. Use the application

Swagger pages: http://localhost:8000/docs (booking-api) and http://localhost:8001/docs (validation-service).

```bash
# 1. Create a booking and its ticket
curl -X POST http://localhost:8000/bookings/ -H "Content-Type: application/json" \
  -d '{"passenger_name":"Amine","departure":"Boumerdes","destination":"Algiers"}'

# 2. Read the ticket (qr_token) and its QR code image
curl http://localhost:8000/tickets/1
curl http://localhost:8000/tickets/1/qr --output ticket1.png

# 3. Validate the ticket: first scan 200 VALID, second scan 409 ALREADY USED
curl -X POST http://localhost:8001/validate/ -H "Content-Type: application/json" \
  -d '{"qr_token":"<token>"}'
```

An unknown token returns 404 `NOT FOUND`; invalid data returns 422.

## 8. Database (Student 2)

The two services share one PostgreSQL 16 database with three tables: `bookings`, `tickets` and `validations`. The schema is in `db/init/01-schema.sql`. It has a UNIQUE `qr_token`, CHECK on the status values, foreign keys, and a partial unique index so a ticket can have only one SUCCESS validation.

To run only the database and use it from your laptop:

```bash
docker compose up -d postgres
export DATABASE_URL=$(grep ^DATABASE_URL= .env | cut -d= -f2- | sed 's/@postgres:/@localhost:/')
```

The URL must start with `postgresql+psycopg2://`. With plain `postgresql://` SQLAlchemy 2.1 looks for psycopg version 3 and the services do not start.

Useful files:

- `db/queries/validate_ticket.sql`: validates a ticket in one statement, so two scanners cannot both accept it
- `db/queries/monitoring.sql`: number of validations, accepted, rejected, last hour
- `db/seed-demo.sql`: a few demo bookings and tickets

```bash
docker compose exec -T postgres psql -U qr_user -d qr_ticketing < db/queries/monitoring.sql
```

Tests, persistence, backup:

```bash
./scripts/test-db.sh            # 8 tests on a temporary database, report in reports/db-tests.xml
./scripts/test-persistence.sh   # data still there after down and up
./scripts/backup.sh             # dump into backups/ (git-ignored)
./scripts/restore.sh backups/<file>.sql
```

`test-db.sh` only needs Docker, so it can run in the Jenkins Test stage.

## 9. Jenkins CI/CD pipeline (Student 4)

The pipeline is defined in the `Jenkinsfile` at the root of the repository. It checks the main branch every 2 minutes (SCM polling, because Jenkins runs on a local laptop and cannot receive GitHub webhooks) and runs automatically when a new commit is found.

### Stages

| # | Stage | What it does |
|---|---|---|
| 1 | Checkout | Retrieves the code from GitHub and reads the short Git commit ID (used as image version). |
| 2 | Build | Installs the Python dependencies of each service in a clean `python:3.12-slim` container. |
| 3 | Test | Runs pytest for booking-api and validation-service. If a test fails, the pipeline stops and nothing is deployed. |
| 4 | Build Docker Images | Builds one image per custom service from its Dockerfile. |
| 5 | Tag Images | Tags each image with the Git commit ID and with the Jenkins build number (`build-N`). |
| 6 | Push Images | Logs in to Docker Hub with the Jenkins credential `dockerhub-creds` and pushes the images. |
| 7 | Deploy | Updates the Kubernetes Deployments to the new image with `kubectl set image`, then waits for the rollout. |

### Image versioning

Images are published on Docker Hub and are never identified only by `latest`:

- `lily14khadija/booking-api:<commit-id>` and `lily14khadija/booking-api:build-<N>`
- `lily14khadija/validation-service:<commit-id>` and `lily14khadija/validation-service:build-<N>`

Registry links:

- https://hub.docker.com/r/lily14khadija/booking-api
- https://hub.docker.com/r/lily14khadija/validation-service

### Credentials

No password or token is stored in the repository. The Docker Hub access token is stored in Jenkins (Manage Jenkins > Credentials) under the ID `dockerhub-creds`.

### Running Jenkins locally (Windows)

Requirements: Java 21, Docker Desktop (running) and kubectl.

```powershell
$env:PATH += ";C:\Users\<user>\AppData\Local\Programs\DockerDesktop\resources\bin"
$env:JENKINS_HOME="D:\jenkins\home"
java -jar D:\jenkins\jenkins.war --httpPort=8080
```

Then open http://localhost:8080 and create a Pipeline job:

- Definition: Pipeline script from SCM
- SCM: Git, with this repository URL
- Branch Specifier: `*/main`
- Script Path: `Jenkinsfile`

Start Jenkins with the **same Windows user** that created the k3d cluster, so `kubectl` reads the same `~/.kube/config`. Otherwise `kubectl` falls back to `localhost:8080`, which is Jenkins itself, and the Deploy stage fails.

### Demonstrated scenarios

- **Successful run (build #9):** all seven stages pass, including Deploy; both Deployments roll out to the new images.
- **Failed run (build #5):** an intentionally failing test (`booking-api/tests/test_fail_demo.py`, kept on the branch `feature/failing-test`, never merged) makes the Test stage fail; the image, push and deploy stages are skipped, so nothing is deployed.
- **Automated update (build #10):** changing the booking-api version from 1.0.0 to 1.1.0 and merging it into main (pull request #10) started the pipeline by itself (SCM polling); after the rollout, `/docs` shows version 1.1.0.

## 10. Kubernetes deployment and monitoring (Student 5)

The application runs on a one-node **k3d** cluster named `qr-ticketing` (k3s inside Docker). All manifests are in `k8s/`.

### Resources

| Resource | Kind | Role |
|---|---|---|
| booking-api, validation-service | Deployment + Service | 2 replicas each, ports 8000 and 8001 |
| postgres | Deployment + Service | PostgreSQL 16, 1 replica, port 5432 |
| postgres-pvc | PersistentVolumeClaim | 1 Gi, data survives pod restarts |
| postgres-config, postgres-init | ConfigMap | Database name and user, SQL schema |
| postgres-secret, grafana-secret | Secret | Passwords, created from the git-ignored `.env` |
| prometheus, grafana | Deployment + Service | Monitoring, namespace `monitoring` |
| demo-traffic | Job | Books and validates tickets (demonstration) |

All Services are `ClusterIP`; inside the cluster the apps reach the database at host `postgres`, port 5432. Availability is handled with an init container (waits for PostgreSQL), startup/readiness/liveness probes on `/health`, a rolling update with `maxUnavailable: 0`, a `preStop` hook and resource requests and limits.

### Deploy

Requirements: Windows, PowerShell, Docker Desktop (at least 6 GB of memory), kubectl, k3d and a `.env` file copied from `.env.example`.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\k8s-setup.ps1   # cluster, secrets, database, services, monitoring
kubectl get pods
kubectl get pods -n monitoring
```

The setup script can be run again at any time: it re-applies the manifests without rolling back the image deployed by Jenkins.

Access the application and Swagger:

```bash
kubectl port-forward svc/booking-api 8000:8000
kubectl port-forward svc/validation-service 8001:8001
```

### Demonstrations

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\k8s-demo.ps1    # runs the demonstrations step by step
```

| Demonstration | Result |
|---|---|
| Communication between services | Job `demo-traffic`: 20 VALID, 10 ALREADY USED, 4 NOT FOUND; same counts in PostgreSQL and Prometheus |
| Scaling | validation-service scaled from 2 to 3 replicas and back |
| Pod recovery | A deleted booking-api pod is replaced, 2/2 Ready after 9 s |
| Data persistence | postgres pod deleted, back after 10 s, same 21 bookings (PVC) |
| Update without downtime | Rolling update at 5 requests/s: 278 requests, 0 failed |
| Update through Jenkins | Builds #9 and #10 |
| Alerting | `ReplicaMissing` fires when validation-service has only one pod |

### Monitoring

- Basic: `kubectl get pods`, `kubectl describe pod`, `kubectl logs -l app=validation-service --prefix`, `kubectl top pods`.
- Both services expose `GET /metrics` (`bookings_created_total`, `ticket_validations_total` with a `result` label). Prometheus scrapes every pod every 15 s.
- Four alerts: `ServiceDown`, `ReplicaMissing`, `HighMemoryUsage`, `ManyRejectedValidations`.
- Grafana loads its data source and the dashboard "QR Ticketing" automatically (provisioning).

### Database only (manual deployment)

The database manifests are in `k8s/db/`. The Secret is created from `.env`:

```bash
kubectl create secret generic postgres-secret --from-literal=POSTGRES_PASSWORD="$(grep ^POSTGRES_PASSWORD= .env | cut -d= -f2-)"
kubectl apply -f k8s/db/configmap.yaml -f k8s/db/configmap-init.yaml -f k8s/db/pvc.yaml -f k8s/db/deployment.yaml -f k8s/db/service.yaml
```

## 11. Tests

```bash
# booking-api (11 tests) and validation-service (12 tests), from each service folder
python -m pytest -v

# database (8 tests, needs only Docker)
./scripts/test-db.sh
```

Each service has its own `requirements.txt`; use its virtual environment. The Jenkins Test stage runs the same tests in a clean container.

## 12. Git workflow

- Branches: `main`, `dev` and one feature branch per task (`feature/booking-api`, `feature/validation-service`, `feature/database-storage`, `feature/docker`, `feature/jenkins`, ...).
- Every change reaches `main` through a reviewed pull request.
- Commit messages follow the Conventional Commits style (`feat:`, `ci:`, `test:`, `docs:`).
- Secrets are never committed: `.env`, `backups/` and local databases are git-ignored; only `.env.example` is tracked.

## 13. AI tools

AI tools helped us in understanding the project and in writing some of the code. Each team member understands and can explain their own part.
