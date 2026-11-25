# Database on Kubernetes (k8s/db)

Notes for Tarek (Student 5) from Hamla (Student 2). These are the files for
postgres. I could not deploy them myself because I have no cluster on my laptop,
I only checked them offline with `scripts/check-k8s-db.py`. Tell me if something
breaks on k3d.

## Files

| File | Kind | Name |
| --- | --- | --- |
| secret.template.yaml | Secret (template, fake values) | postgres-secret |
| configmap.yaml | ConfigMap | postgres-config |
| configmap-init.yaml | ConfigMap with the init SQL | postgres-init |
| pvc.yaml | PersistentVolumeClaim, 1Gi, RWO | postgres-pvc |
| deployment.yaml | Deployment, 1 replica, Recreate | postgres |
| service.yaml | Service, ClusterIP | postgres |

## Deploy

```bash
# 1. the secret, with real values (never commit them)
kubectl create secret generic postgres-secret \
  --from-literal=POSTGRES_USER=qr_user \
  --from-literal=POSTGRES_PASSWORD='<password>' \
  --from-literal=DATABASE_URL='postgresql+psycopg2://qr_user:<password>@postgres:5432/qr_ticketing'

# 2. everything else (the template is skipped so it does not overwrite the real secret)
kubectl apply -f k8s/db/configmap.yaml -f k8s/db/configmap-init.yaml \
  -f k8s/db/pvc.yaml -f k8s/db/deployment.yaml -f k8s/db/service.yaml

# 3. check
kubectl get pvc,pods,svc -l app=postgres
kubectl exec deploy/postgres -- psql -U qr_user -d qr_ticketing -c '\dt'
```

## What the services need

- Host `postgres`, port `5432`, database `qr_ticketing` (same names as in docker-compose).
- Put this in the booking-api and validation-service Deployments:

```yaml
env:
  - name: DATABASE_URL
    valueFrom:
      secretKeyRef:
        name: postgres-secret
        key: DATABASE_URL
```

- Keep the `+psycopg2` in the URL. With plain `postgresql://` the SQLAlchemy
  version we install (2.1) looks for the `psycopg` v3 driver, which is not in
  requirements.txt, and the service crashes at startup.

## Things to know

- Only 1 replica. Two postgres pods on the same data would corrupt it. The API
  services can have several replicas without problem: the single-use rule is
  one atomic UPDATE in the database, so two replicas cannot both accept the
  same ticket (tested in db/tests).
- The init SQL runs only when the volume is empty. If you change
  db/init/01-schema.sql, regenerate configmap-init.yaml (command at the top of
  that file) and delete the PVC to start fresh (this deletes the data).
- Pod recovery demo: `kubectl delete pod -l app=postgres`, the Deployment makes a
  new pod, and the data is still there because it is on the PVC.
- Resources: requests 100m CPU / 128Mi, limits 500m / 256Mi.
- Monitoring: the number of validations comes from db/queries/monitoring.sql
  (`SELECT count(*) ... FROM validations`).
