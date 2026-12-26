param([switch]$InferenceOnly)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$modelDir = Join-Path $root 'research/model_artifacts/kaggle-v2'
$finalDir = Join-Path $root 'research/model_artifacts/kaggle-final'
$exe = Join-Path $root 'research/work/llama-runtime-b13146/llama-server.exe'
$base = Join-Path $modelDir 'qwen2.5-coder-7b-instruct-q4_k_m.gguf'
$finalAdapter = Join-Path $finalDir 'adapter-final.gguf'
$config = & "$PSScriptRoot/final-settings.ps1"
$port = ([uri]$config.LLM_BASE_URL).Port
$url = "http://127.0.0.1:$port"

foreach ($file in @($exe, $base, $finalAdapter)) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing model runtime artifact: $file" }
}

function Get-ModelState {
    $health = Invoke-RestMethod "$url/health" -TimeoutSec 4
    $models = Invoke-RestMethod "$url/v1/models" -TimeoutSec 4
    $adapters = Invoke-RestMethod "$url/lora-adapters" -TimeoutSec 4
    if ($adapters -isnot [array] -and $null -ne $adapters.value) { $adapters = @($adapters.value) }
    $modelIds = @($models.data | ForEach-Object { $_.id })
    [pscustomobject]@{
        Healthy = ($health.status -eq 'ok')
        Final = ($modelIds -contains 'archaeologist:final-633' -and
            @($adapters | Where-Object { $_.scale -eq 1 -and [IO.Path]::GetFileName($_.path) -eq 'adapter-final.gguf' }).Count -gt 0)
    }
}

$state = $null
try { $state = Get-ModelState } catch { }
if (-not ($state -and $state.Healthy -and $state.Final)) {
    if (Get-Process -Name llama-server -ErrorAction SilentlyContinue) {
        throw 'Another llama-server is running. No process was stopped.'
    }
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $port in use."
    }
    $device = & $exe --list-devices 2>&1 | Select-String 'Vulkan(\d+): NVIDIA GeForce RTX 3050 .*?, (\d+) MiB free' | Select-Object -First 1
    if (-not $device -or [int]$device.Matches[0].Groups[2].Value -lt 3100) { throw 'RTX 3050 needs at least 3100 MiB free.' }
    $gpu = 'Vulkan' + $device.Matches[0].Groups[1].Value
    $os = Get-CimInstance Win32_OperatingSystem
    # Win32_OperatingSystem reports both counters in KiB.
    if ($os.FreePhysicalMemory / 1024 -lt 3072 -or $os.FreeVirtualMemory / 1024 -lt 5120) {
        throw "Insufficient memory for Final (available RAM $([int]($os.FreePhysicalMemory/1024)) MiB, need 3072 MiB)."
    }
    $embedUrl = $config.EMBEDDING_BASE_URL -replace 'host\.docker\.internal', '127.0.0.1'
    $loadedModels = try { (Invoke-RestMethod "$embedUrl/api/ps" -TimeoutSec 3).models } catch { @() }
    if ($loadedModels) { throw "Ollama has a loaded model. Wait for idle unload before starting Final." }
    $quotedBase = '"' + $base + '"'
    $quotedAdapter = '"' + $finalAdapter + '"'
    $args = @('--model', $quotedBase, '--lora', $quotedAdapter, '--alias', 'archaeologist:final-633',
        '--host', '127.0.0.1', '--port', "$port", '--ctx-size', $config.LLM_CONTEXT_TOKENS, '--parallel', '1', '--device', $gpu, '--n-gpu-layers', '16', '--batch-size', '128', '--ubatch-size', '64', '--threads', '4', '--sleep-idle-seconds', '300')
    $template = Join-Path $root 'research/model_artifacts/kaggle-upgrade/adapter/chat_template.jinja'
    if ((Test-Path -LiteralPath $template -PathType Leaf) -and (Get-FileHash $template).Hash -eq 'cd8e9439f0570856fd70470bf8889ebd8b5d1107207f67a5efb46e342330527f') {
        $args += @('--jinja', '--chat-template-file', ('"' + $template + '"'))
    }
    $server = Start-Process -FilePath $exe -ArgumentList $args -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $finalDir 'final.stdout.log') `
        -RedirectStandardError (Join-Path $finalDir 'final.stderr.log')
    $deadline = (Get-Date).AddMinutes(3)
    $loaded = $false
    while ((Get-Date) -lt $deadline) {
        if ($server.HasExited) { break }
        try {
            $state = Get-ModelState
            if ($state.Healthy -and $state.Final) { $loaded = $true; break }
        } catch { }
        Start-Sleep -Seconds 2
    }
    if (-not $loaded) {
        if (Test-Path (Join-Path $finalDir 'final.stderr.log')) {
            Get-Content (Join-Path $finalDir 'final.stderr.log') -Tail 30
        }
        throw 'Final adapter did not become ready; backend model configuration was not changed.'
    }
}

if ($InferenceOnly) { Write-Host "Final ready at $url"; return }
$compose = @('-f', 'docker-compose.yml', '-f', 'docker-compose.v2.yml', '-f', 'docker-compose.final.yml', 'up', '-d', '--no-build', '--pull', 'never', 'postgres', 'backend', 'worker', 'frontend')
& docker compose @compose
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose failed to start the backend with Final.' }

$deadline = (Get-Date).AddMinutes(2)
$backendReady = $false
while ((Get-Date) -lt $deadline) {
    try {
        $health = Invoke-RestMethod 'http://127.0.0.1:8000/api/llm/health' -TimeoutSec 5
        if ($health.available -and $health.model_available -and $health.model -eq 'archaeologist:final-633') {
            $backendReady = $true
            break
        }
    } catch { }
    Start-Sleep -Seconds 2
}
if (-not $backendReady) { throw 'The llama.cpp Final model runs, but FastAPI did not verify the configured Final model. Roll back with scripts/start-local-v2.cmd.' }
Write-Host 'Final adapter verified by llama.cpp and FastAPI.'
Write-Host 'Website: http://localhost:3000'
