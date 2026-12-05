# Kubernetes demonstration (Student 5), for the screenshots and the defense.
# Run it after scripts\k8s-setup.ps1, from the repo root:
#   powershell -ExecutionPolicy Bypass -File .\scripts\k8s-demo.ps1
#   powershell -ExecutionPolicy Bypass -File .\scripts\k8s-demo.ps1 -Step recovery
# Steps: status, traffic, scale, recovery, persistence, monitoring (default: all,
# with a pause between steps; -NoPause to run straight through).
# Every command is printed before it runs, so the output can be shown as is.

param(
    [ValidateSet("all", "status", "traffic", "scale", "recovery", "persistence", "monitoring")]
    [string]$Step = "all",
    [switch]$NoPause
)

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

function Title($text) { Write-Host "`n==================== $text ====================" -ForegroundColor Cyan }
function Info($text) { Write-Host $text -ForegroundColor Green }
# Prints the command, then runs it.
function Show($cmd) { Write-Host "`nPS> $cmd" -ForegroundColor Yellow; Invoke-Expression $cmd }
function Wait-Key { if (-not $NoPause) { Read-Host "`nPress Enter for the next step" | Out-Null } }

# Number of rows in a table, read directly in PostgreSQL.
function Get-Count($table) {
    $out = kubectl exec deploy/postgres -- psql -U qr_user -d qr_ticketing -t -A -c "select count(*) from $table" 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    return [int]("$out".Trim())
}

# Runs a PromQL query inside the Prometheus pod. Returns the list of results
# (an empty list when nothing matches), or $null when Prometheus cannot be reached.
function Get-Prometheus($query) {
    $url = "http://localhost:9090/api/v1/query?query=" + [uri]::EscapeDataString($query)
    $json = kubectl exec -n monitoring deploy/prometheus -- wget -qO- $url 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    $result = @(($json -join "" | ConvertFrom-Json).data.result | Where-Object { $_ })
    return ,$result     # the comma keeps an empty list from becoming $null
}

function Step-Status {
    Title "1. Cluster status: Deployments, Services, PVC and pods"
    Show "kubectl get nodes"
    Show "kubectl get deployments,services,pvc"
    Show "kubectl get pods -o wide"
}

function Step-Traffic {
    Title "2. Using the application from inside the cluster (service to service)"
    Info "A Job books tickets on booking-api and scans them on validation-service,"
    Info "using the Service names http://booking-api:8000 and http://validation-service:8001."
    Show "kubectl delete job demo-traffic --ignore-not-found"
    Show "kubectl apply -f k8s/demo/traffic-job.yaml"
    Show "kubectl wait --for=condition=complete job/demo-traffic --timeout=180s"
    Show "kubectl logs job/demo-traffic --tail=6"
    Info "`nWhat was stored in PostgreSQL:"
    Show 'kubectl exec deploy/postgres -- psql -U qr_user -d qr_ticketing -c "select result, count(*) from validations group by result"'
}

function Step-Scale {
    Title "3. Scaling: each service runs 2 replicas"
    Show "kubectl get deployment booking-api validation-service"
    Info "`nThe Service sends requests to all ready pods (one endpoint per pod):"
    Show "kubectl get endpointslices -l kubernetes.io/service-name=validation-service"
    Info "`nScaling validation-service up to 3 replicas, then back to 2:"
    Show "kubectl scale deployment validation-service --replicas=3"
    Show "kubectl rollout status deployment/validation-service --timeout=120s"
    Show "kubectl get pods -l app=validation-service -o wide"
    Show "kubectl scale deployment validation-service --replicas=2"
    Show "kubectl get deployment validation-service"
}

function Step-Recovery {
    Title "4. Pod recovery: delete a booking-api pod"
    Show "kubectl get pods -l app=booking-api"
    $pod = kubectl get pods -l app=booking-api -o "jsonpath={.items[0].metadata.name}"
    Show "kubectl delete pod $pod --wait=false"
    Info "`nThe other replica keeps serving while Kubernetes creates a replacement:"
    $timer = [Diagnostics.Stopwatch]::StartNew()
    Start-Sleep -Seconds 2
    while ($timer.Elapsed.TotalSeconds -lt 120) {
        Write-Host ("--- after {0,3:N0} s" -f $timer.Elapsed.TotalSeconds)
        kubectl get pods -l app=booking-api --no-headers
        $ready = kubectl get deployment booking-api -o "jsonpath={.status.readyReplicas}"
        $names = kubectl get pods -l app=booking-api -o "jsonpath={.items[*].metadata.name}"
        # recovered = the deleted pod is gone and 2 pods are ready again
        if ("$ready" -eq "2" -and "$names" -notmatch [regex]::Escape($pod)) { break }
        Start-Sleep -Seconds 3
    }
    Info ("`nRecovered: 2/2 pods ready again after {0:N0} s, without any manual action." -f $timer.Elapsed.TotalSeconds)
    Show "kubectl get deployment booking-api"
}

function Step-Persistence {
    Title "5. Data persistence: delete the postgres pod"
    $before = Get-Count "bookings"
    Info "Bookings in the database before: $before"
    Show "kubectl get pvc postgres-pvc"
    Show "kubectl delete pod -l app=postgres"
    Show "kubectl rollout status deployment/postgres --timeout=180s"
    $after = $null
    for ($i = 0; $i -lt 30 -and $null -eq $after; $i++) {
        $after = Get-Count "bookings"
        if ($null -eq $after) { Start-Sleep -Seconds 2 }
    }
    Show "kubectl get pods -l app=postgres"
    Info "`nBookings before: $before   after the new postgres pod started: $after"
    if ($null -ne $after -and $after -eq $before) { Info "Same data: it is stored on the PersistentVolumeClaim, not in the pod." }
    else { Write-Host "The counts differ, check the postgres pod." -ForegroundColor Red }
}

function Step-Monitoring {
    Title "6. Monitoring: logs, status, resources, Prometheus"
    Show "kubectl logs -l app=validation-service --tail=3 --prefix"
    Show "kubectl get pods"
    Show "kubectl top pods"
    Show "kubectl get pods -n monitoring"
    $validations = Get-Prometheus "sum by (result) (ticket_validations_total)"
    if ($null -ne $validations) {
        Info "`nTicket validations counted by Prometheus (all pods, since they started):"
        foreach ($r in $validations) { Write-Host ("  {0,-13} {1}" -f $r.metric.result, $r.value[1]) }
        $up = Get-Prometheus 'sum by (app) (up{job="apps"})'
        Info "Pods answering on /metrics:"
        foreach ($r in $up) { Write-Host ("  {0,-19} {1}" -f $r.metric.app, $r.value[1]) }
        $alerts = Get-Prometheus 'ALERTS'
        Info "Active alerts: $($alerts.Count)"
        foreach ($r in $alerts) { Write-Host ("  {0} ({1}) {2}" -f $r.metric.alertname, $r.metric.alertstate, $r.metric.app) }
    } else {
        Write-Host "`nPrometheus is not running (deploy it with scripts\k8s-setup.ps1)." -ForegroundColor Red
    }
    Info "`nDashboards:"
    Info "  kubectl port-forward -n monitoring svc/grafana 3000:3000      -> http://localhost:3000"
    Info "  kubectl port-forward -n monitoring svc/prometheus 9090:9090   -> http://localhost:9090/alerts"
}

$steps = [ordered]@{
    status = { Step-Status }; traffic = { Step-Traffic }; scale = { Step-Scale }
    recovery = { Step-Recovery }; persistence = { Step-Persistence }; monitoring = { Step-Monitoring }
}
if ($Step -eq "all") {
    $names = @($steps.Keys)
    for ($i = 0; $i -lt $names.Count; $i++) {
        & $steps[$names[$i]]
        if ($i -lt $names.Count - 1) { Wait-Key }
    }
} else {
    & $steps[$Step]
}
