# Creates the local Kubernetes cluster (k3d) and deploys postgres, booking-api
# and validation-service. Student 5.
#
# Run it on the laptop where Jenkins runs, from PowerShell, in the repo root:
#   .\scripts\k8s-setup.ps1
# If PowerShell refuses to run scripts:
#   powershell -ExecutionPolicy Bypass -File .\scripts\k8s-setup.ps1
#
# Needs: Docker Desktop (running), kubectl, k3d (winget install k3d.k3d), and
# a .env file in the repo root (copy .env.example and change the password).
#
# It is safe to run again: the cluster and the Secret are kept, and the two
# app Deployments are only created if they do not exist yet, so the image
# deployed by Jenkins is never rolled back. Use -Force to re-apply them anyway.

param(
    [string]$ClusterName = "qr-ticketing",
    [switch]$Force
)

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Fail($msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }
# Native commands do not stop the script on error, so check the exit code.
function Check($what) { if ($LASTEXITCODE -ne 0) { Fail "$what failed (exit code $LASTEXITCODE)" } }

Step "Checking the tools"
foreach ($tool in "docker", "kubectl", "k3d") {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Fail "$tool not found in PATH. k3d: winget install k3d.k3d   kubectl: winget install Kubernetes.kubectl"
    }
}
docker info --format "{{.ServerVersion}}" | Out-Null
Check "docker info (is Docker Desktop running?)"

Step "Reading the database password from .env"
if (-not (Test-Path ".env")) { Fail ".env not found. Copy .env.example to .env and change the password." }
$line = Get-Content ".env" | Where-Object { $_ -match '^POSTGRES_PASSWORD=' } | Select-Object -First 1
if (-not $line) { Fail "POSTGRES_PASSWORD is missing in .env" }
$password = $line.Substring("POSTGRES_PASSWORD=".Length).Trim()
if ($password -eq "" -or $password -eq "change_me") { Fail "Change POSTGRES_PASSWORD in .env first." }
# The password goes inside DATABASE_URL, so characters like @ : / # would break the URL.
if ($password -notmatch '^[A-Za-z0-9._~-]+$') {
    Fail "Use only letters, digits and . _ ~ - in POSTGRES_PASSWORD (it is put inside DATABASE_URL)."
}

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
    $exists = kubectl get deployment $app --ignore-not-found -o name
    if ($exists -and -not $Force) {
        Write-Host "deployment/$app already exists, kept as is (image set by Jenkins). Use -Force to re-apply."
    } else {
        kubectl apply -f "k8s/$app/deployment.yaml"
        Check "kubectl apply k8s/$app"
    }
}
foreach ($app in "booking-api", "validation-service") {
    kubectl rollout status "deployment/$app" --timeout=180s
    Check "$app rollout"
}

Step "Done"
kubectl get pods -o wide
Write-Host "`nTry the APIs:"
Write-Host "  kubectl port-forward svc/booking-api 8000:8000         then open http://localhost:8000/docs"
Write-Host "  kubectl port-forward svc/validation-service 8001:8001  then open http://localhost:8001/docs"
Write-Host "`nJenkins: start it with the same Windows user (java -jar jenkins.war), so its"
Write-Host "kubectl reads the same $env:USERPROFILE\.kube\config and finds this cluster."
