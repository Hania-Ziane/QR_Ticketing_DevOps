# QR_Ticketing_DevOps

Smart Transit and QR Ticketing System, our DevOps and Cloud final project
(5th year Software Engineering, UMBB).

A passenger books a trip with booking-api and gets a ticket with a QR code.
At the station the QR code is scanned and validation-service accepts the
ticket only once.

## Database (Student 2)

The two services share one PostgreSQL 16 database with three tables:
`bookings`, `tickets` and `validations`. The schema is in
`db/init/01-schema.sql`. It has a UNIQUE `qr_token`, CHECK on the status
values, foreign keys, and a partial unique index so a ticket can have only one
SUCCESS validation.

### Run it with Docker Compose

```bash
cp .env.example .env        # then change the password in .env
docker compose up -d postgres
docker compose ps           # postgres must be "healthy"
```

The data is kept in the named volume `pgdata`. `docker compose down` keeps it,
`docker compose down -v` deletes it.

To run the services on your laptop against this database:

```bash
export DATABASE_URL=$(grep ^DATABASE_URL= .env | cut -d= -f2- | sed 's/@postgres:/@localhost:/')
```

The URL must start with `postgresql+psycopg2://`. With plain `postgresql://`
SQLAlchemy 2.1 looks for psycopg version 3 and the services do not start.

### Useful files

- `db/queries/validate_ticket.sql`: validates a ticket in one statement, so two scanners cannot both accept it
- `db/queries/monitoring.sql`: number of validations, accepted, rejected, last hour
- `db/seed-demo.sql`: a few demo bookings and tickets

```bash
docker compose exec -T postgres psql -U qr_user -d qr_ticketing < db/queries/monitoring.sql
```

### Tests, persistence, backup

```bash
./scripts/test-db.sh            # 8 tests on a temporary database, report in reports/db-tests.xml
./scripts/test-persistence.sh   # data still there after down and up
./scripts/backup.sh             # dump into backups/ (git-ignored)
./scripts/restore.sh backups/<file>.sql
```

`test-db.sh` only needs Docker, so it can run in the Jenkins Test stage.

### Kubernetes

The files are in `k8s/db/`. The real password is never in git, the Secret is
created from `.env`:

```bash
kubectl create secret generic postgres-secret --from-literal=POSTGRES_PASSWORD="$(grep ^POSTGRES_PASSWORD= .env | cut -d= -f2-)"
kubectl apply -f k8s/db/configmap.yaml -f k8s/db/configmap-init.yaml -f k8s/db/pvc.yaml -f k8s/db/deployment.yaml -f k8s/db/service.yaml
```

Inside the cluster the apps connect to host `postgres`, port 5432. The data is
on the PVC `postgres-pvc`, so it stays when the pod is recreated. I tested it
on k3d (one node).

AI tools helped us in understanding the project and in writing some of the code.

## Jenkins CI/CD Pipeline

The pipeline is defined in the `Jenkinsfile` at the root of the repository. It checks the `main` branch every 2 minutes (SCM polling, because Jenkins runs on a local laptop and cannot receive GitHub webhooks) and runs automatically when a new commit is found.

### Stages

| #   | Stage               | What it does                                                                                                           |
| --- | ------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| 1   | Checkout            | Retrieves the code from GitHub and reads the short Git commit ID (used as image version).                              |
| 2   | Build               | Installs the Python dependencies of each service in a clean `python:3.12-slim` container.                              |
| 3   | Test                | Runs `pytest` for `booking-api` and `validation-service`. If a test fails, the pipeline stops and nothing is deployed. |
| 4   | Build Docker Images | Builds one image per custom service from its Dockerfile.                                                               |
| 5   | Tag Images          | Tags each image with the Git commit ID and with the Jenkins build number (`build-N`).                                  |
| 6   | Push Images         | Logs in to Docker Hub with the Jenkins credential `dockerhub-creds` and pushes the images.                             |
| 7   | Deploy              | Updates the Kubernetes Deployments to the new image with `kubectl set image`, then waits for the rollout.              |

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

Requirements: Java 21, Docker Desktop (running) and `kubectl`.

```powershell
$env:PATH += ";C:\Users\<user>\AppData\Local\Programs\DockerDesktop\resources\bin"
$env:JENKINS_HOME="D:\jenkins\home"
java -jar D:\jenkins\jenkins.war --httpPort=8080
```

Then open http://localhost:8080 and create a Pipeline job:

- Definition: **Pipeline script from SCM**
- SCM: **Git**, with this repository URL
- Branch Specifier: `*/main`
- Script Path: `Jenkinsfile`

Start Jenkins with the same Windows user that created the k3d cluster, so `kubectl` reads the same `~/.kube/config`. Otherwise `kubectl` falls back to `localhost:8080`, which is Jenkins itself, and the Deploy stage fails.

### Demonstrated scenarios

- Successful run (build #9): all seven stages pass, including Deploy; both Deployments roll out to the new images.
- Failed run (build #5): an intentionally failing test (`booking-api/tests/test_fail_demo.py`, kept on the branch `feature/failing-test`, never merged) makes the Test stage fail; the image, push and deploy stages are skipped, so nothing is deployed.
- Automated update (build #10): changing the booking-api version from 1.0.0 to 1.1.0 and merging it into `main` (pull request #10) started the pipeline by itself (SCM polling); after the rollout, `/docs` shows version 1.1.0.

### Responsibility

Student 4 (Khadidja Bourzama): Jenkins pipeline, automated tests execution, image tagging and registry integration.
