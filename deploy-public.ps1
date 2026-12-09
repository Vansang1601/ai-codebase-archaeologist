# =============================================================================
# One-Click Public HTTPS Deployment via Docker Compose + Cloudflare Quick Tunnel
# Usage: .\deploy-public.ps1
# =============================================================================
$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

Write-Host "======================================================" -ForegroundColor Cyan
Write-Host "  Codebase Archaeologist - Public HTTPS Tunnel Deploy" -ForegroundColor Cyan
Write-Host "======================================================" -ForegroundColor Cyan

# 1. Verify Docker Engine is running
docker info --format "{{.ServerVersion}}" 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Docker Desktop is not running. Please open Docker Desktop and re-run this script." -ForegroundColor Red
    exit 1
}

# 2. Start full stack (postgres, backend, worker, frontend)
Write-Host "[STEP 1/3] Starting Docker Compose stack..." -ForegroundColor Yellow
docker compose up -d

# Wait for backend health
Write-Host "[STEP 2/3] Waiting for backend & frontend to be ready..." -ForegroundColor Yellow
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        $resp = Invoke-WebRequest -Uri "http://127.0.0.1:3000/health" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
        if ($resp.StatusCode -eq 200) {
            $ready = $true
            break
        }
    } catch {}
    Start-Sleep -Seconds 2
}
if (-not $ready) {
    Write-Host "[ERROR] Frontend/Backend proxy did not respond on http://127.0.0.1:3000/health." -ForegroundColor Red
    docker compose ps
    exit 1
}
Write-Host "[OK] Local stack is healthy at http://localhost:3000" -ForegroundColor Green

# 3. Launch persistent Cloudflare Quick Tunnel inside the same Docker network
$Network = (docker inspect archaeologist_complete_source-frontend-1 --format "{{range `$k, `$v := .NetworkSettings.Networks}}{{`$k}}{{end}}").Trim()
if (-not $Network) {
    $Network = "archaeologist_complete_source_default"
}

Write-Host "[STEP 3/3] Starting Cloudflare HTTPS Tunnel on network '$Network'..." -ForegroundColor Yellow
docker rm -f archaeologist-tunnel 2>$null | Out-Null
docker run -d `
    --name archaeologist-tunnel `
    --restart unless-stopped `
    --network $Network `
    cloudflare/cloudflared:latest `
    tunnel --no-autoupdate --url http://frontend:3000 | Out-Null

# Wait up to 30s for the trycloudflare.com URL to appear in container logs
$PublicUrl = ""
for ($i = 0; $i -lt 30; $i++) {
    $logs = docker logs archaeologist-tunnel 2>&1 | Out-String
    if ($logs -match "https://[a-z0-9-]+\.trycloudflare\.com") {
        $PublicUrl = $Matches[0]
        break
    }
    Start-Sleep -Seconds 1
}

if (-not $PublicUrl) {
    Write-Host "[WARN] Tunnel started, but public URL has not appeared yet. Check logs with:" -ForegroundColor Yellow
    Write-Host "  docker logs -f archaeologist-tunnel" -ForegroundColor White
    exit 1
}

Write-Host ""
Write-Host "======================================================" -ForegroundColor Green
Write-Host "  DEPLOYED! Public HTTPS URL:" -ForegroundColor Green
Write-Host "  $PublicUrl" -ForegroundColor Cyan
Write-Host "======================================================" -ForegroundColor Green
Write-Host "  - Local Web:   http://localhost:3000" -ForegroundColor Gray
Write-Host "  - Health API:  $PublicUrl/health" -ForegroundColor Gray
Write-Host "  - Stop tunnel: docker rm -f archaeologist-tunnel" -ForegroundColor Gray
