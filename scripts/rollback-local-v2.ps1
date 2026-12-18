$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$modelDir = Join-Path $root 'research/model_artifacts/kaggle-v2'
$finalDir = Join-Path $root 'research/model_artifacts/kaggle-final'
$exe = Join-Path $root 'research/work/llama-runtime-b13146/llama-server.exe'
$base = Join-Path $modelDir 'qwen2.5-coder-7b-instruct-q4_k_m.gguf'
$v2Adapter = Join-Path $modelDir 'adapter-v2.gguf'
$finalAdapter = Join-Path $finalDir 'adapter-final.gguf'
$url = 'http://127.0.0.1:11436'

foreach ($file in @($exe, $base, $v2Adapter)) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing V2 runtime artifact: $file" }
}
function Get-ModelState {
    $health = Invoke-RestMethod "$url/health" -TimeoutSec 4
    $models = Invoke-RestMethod "$url/v1/models" -TimeoutSec 4
    $adapters = Invoke-RestMethod "$url/lora-adapters" -TimeoutSec 4
    if ($adapters -isnot [array]) { $adapters = @($adapters.value) }
    $modelIds = @($models.data | ForEach-Object { $_.id })
    [pscustomobject]@{
        Healthy = ($health.status -eq 'ok')
        V2 = ($modelIds -contains 'archaeologist:v2' -and
            @($adapters | Where-Object { $_.scale -eq 1 -and [IO.Path]::GetFileName($_.path) -eq 'adapter-v2.gguf' }).Count -gt 0)
    }
}
$state = $null
try { $state = Get-ModelState } catch { }
if (-not ($state -and $state.Healthy -and $state.V2)) {
    $listeners = @(Get-NetTCPConnection -LocalPort 11436 -State Listen -ErrorAction SilentlyContinue)
    foreach ($listener in $listeners) {
        $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)"
        $knownRuntime = $proc.ExecutablePath -eq $exe -and $proc.CommandLine.Contains($base) -and $proc.CommandLine.Contains('--port 11436')
        $managedModel = $proc.CommandLine.Contains($v2Adapter) -or
            $proc.CommandLine.Contains($finalAdapter) -or $proc.CommandLine.Contains('archaeologist:base-q4')
        if (-not ($knownRuntime -and $managedModel)) {
            throw "Port 11436 is occupied by an unrecognized process (PID $($listener.OwningProcess)); it was left untouched."
        }
        Stop-Process -Id $listener.OwningProcess -Force
    }
    Start-Sleep -Seconds 2
    $quotedBase = '"' + $base + '"'
    $quotedAdapter = '"' + $v2Adapter + '"'
    $args = @('--model', $quotedBase, '--lora', $quotedAdapter, '--alias', 'archaeologist:v2',
        '--host', '127.0.0.1', '--port', '11436', '--ctx-size', '1024', '--parallel', '1', '--n-gpu-layers', '14')
    $server = Start-Process -FilePath $exe -ArgumentList $args -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $modelDir 'local-v2.stdout.log') `
        -RedirectStandardError (Join-Path $modelDir 'local-v2.stderr.log')
    $deadline = (Get-Date).AddMinutes(3)
    $loaded = $false
    while ((Get-Date) -lt $deadline) {
        if ($server.HasExited) { break }
        try {
            $state = Get-ModelState
            if ($state.Healthy -and $state.V2) { $loaded = $true; break }
        } catch { }
        Start-Sleep -Seconds 2
    }
    if (-not $loaded) {
        Get-Content (Join-Path $modelDir 'local-v2.stderr.log') -Tail 30 -ErrorAction SilentlyContinue
        throw 'V2 failed to load; inspect the llama.cpp log.'
    }
}

& docker compose -f docker-compose.yml -f docker-compose.v2.yml up -d backend
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose failed to activate the V2 backend configuration.' }
$deadline = (Get-Date).AddMinutes(2)
$backendReady = $false
while ((Get-Date) -lt $deadline) {
    try {
        $health = Invoke-RestMethod 'http://127.0.0.1:8000/api/llm/health' -TimeoutSec 5
        if ($health.available -and $health.model_available -and $health.model -eq 'archaeologist:v2') {
            $backendReady = $true
            break
        }
    } catch { }
    Start-Sleep -Seconds 2
}
if (-not $backendReady) { throw 'V2 is loaded by llama.cpp, but FastAPI did not confirm the V2 model.' }
Write-Host 'V2 restored and verified by llama.cpp and FastAPI.'
