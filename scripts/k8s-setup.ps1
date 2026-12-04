# Creates the local Kubernetes cluster (k3d) and deploys postgres, booking-api,
# validation-service and the monitoring stack (Prometheus + Grafana). Student 5.
#
# Run it on the laptop where Jenkins runs, from PowerShell, in the repo root:
#   .\scripts\k8s-setup.ps1
# If PowerShell refuses to run scripts:
#   powershell -ExecutionPolicy Bypass -File .\scripts\k8s-setup.ps1
#
# Needs: Docker Desktop (running), kubectl, k3d (winget install k3d.k3d), and
# a .env file in the repo root (copy .env.example and change the passwords).
#
# It is safe to run again: the cluster and the Secrets are kept, and when the
# app Deployments already exist the manifests are re-applied (replicas, probes...)
# but the image deployed by Jenkins is kept. -Force uses the image of the files.
# -NoMonitoring skips Prometheus and Grafana.

param(
    [string]$ClusterName = "qr-ticketing",
    [switch]$Force,
    [switch]$NoMonitoring
)

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Fail($msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }
# Native commands do not stop the script on error, so check the exit code.
function Check($what) { if ($LASTEXITCODE -ne 0) { Fail "$what failed (exit code $LASTEXITCODE)" } }

# Reads NAME=value from .env. The value goes inside a URL or a command line,
# so only simple characters are accepted.
function Get-EnvSecret($name) {
    $line = Get-Content ".env" | Where-Object { $_ -match "^$name=" } | Select-Object -First 1
    if (-not $line) { Fail "$name is missing in .env (see .env.example)." }
    $value = $line.Substring($name.Length + 1).Trim()
    if ($value -eq "" -or $value -eq "change_me") { Fail "Change $name in .env first." }
    if ($value -notmatch '^[A-Za-z0-9._~-]+$') {
        Fail "Use only letters, digits and . _ ~ - in $name."
    }
    return $value
}

Step "Checking the tools"
foreach ($tool in "docker", "kubectl", "k3d") {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Fail "$tool not found in PATH. k3d: winget install k3d.k3d   kubectl: winget install Kubernetes.kubectl"
    }
}
docker info --format "{{.ServerVersion}}" | Out-Null
Check "docker info (is Docker Desktop running?)"

Step "Reading the passwords from .env"
if (-not (Test-Path ".env")) { Fail ".env not found. Copy .env.example to .env and change the passwords." }
$password = Get-EnvSecret "POSTGRES_PASSWORD"
if (-not $NoMonitoring) { $grafanaPassword = Get-EnvSecret "GRAFANA_ADMIN_PASSWORD" }

Step "Creating the k3d cluster '$ClusterName' (if needed)"
$clusters = k3d cluster list -o json | ConvertFrom-Json
Check "k3d cluster list"
if ($clusters | Where-Object { $_.name -eq $ClusterName }) {
    Write-Host "Cluster already exists, starting it in case it is stopped."
    k3d cluster start $ClusterName
    Check "k3d cluster start"
} else {
    # One server node, no agents: enough for a laptop. --wait: wait until it is ready.
    k3d cluster create $ClusterName --servers 1 --agents 0 --wait
    Check "k3d cluster create"
}
# k3d writes %USERPROFILE%\.kube\config; make sure kubectl uses this cluster.
kubectl config use-context "k3d-$ClusterName"
Check "kubectl config use-context"
kubectl wait --for=condition=Ready node --all --timeout=120s
Check "waiting for the node"

Step "Creating the Secret postgres-secret from .env"
# dry-run + apply: creates it, or updates it if it already exists
kubectl create secret generic postgres-secret --from-literal=POSTGRES_PASSWORD="$password" --dry-run=client -o yaml | kubectl apply -f -
Check "creating the Secret"

Step "Deploying the database (k8s/db)"
kubectl apply -f k8s/db/configmap.yaml -f k8s/db/configmap-init.yaml -f k8s/db/pvc.yaml -f k8s/db/deployment.yaml -f k8s/db/service.yaml
Check "kubectl apply k8s/db"
kubectl rollout status deployment/postgres --timeout=180s
Check "postgres rollout"

Step "Deploying booking-api and validation-service"
kubectl apply -f k8s/booking-api/service.yaml -f k8s/validation-service/service.yaml
Check "kubectl apply services"
foreach ($app in "booking-api", "validation-service") {
    $file = "k8s/$app/deployment.yaml"
    $current = kubectl get deployment $app --ignore-not-found -o "jsonpath={.spec.template.spec.containers[0].image}"
    if ($current -and -not $Force) {
        # Re-apply the file (replicas, probes, ...) but keep the image Jenkins deployed,
        # otherwise the service would go back to the first version written in the file.
        Write-Host "deployment/$app exists: applying $file, keeping the image $current"
        $yaml = (Get-Content $file -Raw) -replace "image: lily14khadija/${app}:\S+", "image: $current"
        $yaml | kubectl apply -f -
    } else {
        kubectl apply -f $file
    }
    Check "kubectl apply $file"
}
foreach ($app in "booking-api", "validation-service") {
    kubectl rollout status "deployment/$app" --timeout=300s
    Check "$app rollout"
}

if (-not $NoMonitoring) {
    Step "Deploying the monitoring stack (k8s/monitoring: Prometheus + Grafana)"
    kubectl apply -f k8s/monitoring/namespace.yaml
    Check "creating the namespace monitoring"
    kubectl create secret generic grafana-secret -n monitoring --from-literal=GF_SECURITY_ADMIN_PASSWORD="$grafanaPassword" --dry-run=client -o yaml | kubectl apply -f -
    Check "creating the Secret grafana-secret"
    kubectl apply -k k8s/monitoring
    Check "kubectl apply -k k8s/monitoring"
    foreach ($app in "prometheus", "grafana") {
        kubectl rollout status "deployment/$app" -n monitoring --timeout=300s
        Check "$app rollout"
    }
}

Step "Done"
kubectl get pods -o wide
if (-not $NoMonitoring) { kubectl get pods -n monitoring }
Write-Host "`nTry the APIs:"
Write-Host "  kubectl port-forward svc/booking-api 8000:8000         then open http://localhost:8000/docs"
Write-Host "  kubectl port-forward svc/validation-service 8001:8001  then open http://localhost:8001/docs"
if (-not $NoMonitoring) {
    Write-Host "Monitoring:"
    Write-Host "  kubectl port-forward -n monitoring svc/grafana 3000:3000       then open http://localhost:3000"
    Write-Host "  kubectl port-forward -n monitoring svc/prometheus 9090:9090    then open http://localhost:9090/alerts"
}
Write-Host "Demo (scaling, pod recovery, data persistence, traffic, logs):"
Write-Host "  .\scripts\k8s-demo.ps1"
Write-Host "`nJenkins: start it with the same Windows user (java -jar jenkins.war), so its"
Write-Host "kubectl reads the same $env:USERPROFILE\.kube\config and finds this cluster."
