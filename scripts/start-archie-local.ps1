# Isolated loopback profile. Stop this session before switching variants.
param(
    [ValidateSet('final-633','upgrade','curated','base')][string]$Model='final-633',
    [switch]$WithInference,
    [switch]$InferenceOnly,
    [switch]$EvaluateCandidate,
    [switch]$Build,
    [switch]$Detach
)
$ErrorActionPreference='Stop'
if ($EvaluateCandidate -and (!$InferenceOnly -or $Model -ne 'curated')) {
    throw 'Candidate evaluation requires -Model curated -InferenceOnly.'
}
$root=Split-Path $PSScriptRoot
$work=Join-Path $root 'research/work/archie-local'
$artifacts=Join-Path $root 'research/model_artifacts'
$ui=Join-Path $root 'frontend'
$base=Join-Path $artifacts 'kaggle-v2/qwen2.5-coder-7b-instruct-q4_k_m.gguf'
$exe=Join-Path $root 'research/work/llama-runtime-b13146/llama-server.exe'
$adapter=$null
if ($Model -eq 'upgrade') {
    $adapter=Join-Path $artifacts 'kaggle-upgrade/adapter-upgrade.gguf'
    $checksum='23d9886fed9e7015550aec5ff253496e5423bece442a39f1ccdfaa653e93bad6'
} elseif ($Model -eq 'final-633') {
    $adapter=Join-Path $artifacts 'kaggle-final/adapter-final.gguf'
    $checksum='8c30ecac08658fb767cbe72942ed61fd03a00a55099534e95b94e473b667cfb5'
} elseif ($Model -eq 'curated') {
    $adapter=Join-Path $artifacts 'kaggle-curated/adapter-archie-curated.gguf'
}
$port=@{'base'=11436;'final-633'=11437;'upgrade'=11438;'curated'=11439}[$Model]
$aliasName="archaeologist:$Model"
$llama="http://127.0.0.1:$port"
$env:ARCHIE_LOCAL='1'
$env:NEXT_TELEMETRY_DISABLED='1'
$env:BACKEND_INTERNAL_URL='http://127.0.0.1:8100'
if ($Build) {
    Push-Location $ui
    try {
        & node --require ./local-build.cjs node_modules/next/dist/bin/next build
        if ($LASTEXITCODE){throw 'Local Next build failed.'}
    } finally {Pop-Location}
}
function Assert-FreePort([int]$Number) {
    if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $Number) {
        throw "Port $Number is already in use. Existing services left unchanged."
    }
}
function Get-AvailableDevice {
    if (Get-Process -Name llama-server,llama-cli -ErrorAction SilentlyContinue) {throw 'A llama.cpp model process already exists.'}
    foreach ($p in 11436,11437,11438,11439) {Assert-FreePort $p}
    if ((Invoke-RestMethod 'http://127.0.0.1:11434/api/ps' -TimeoutSec 4).models) {
        throw 'Ollama has loaded a model. Wait for unload.'
    }
    $ram=(Get-Counter '\Memory\Available MBytes').CounterSamples[0].CookedValue
    $limit=(Get-Counter '\Memory\Commit Limit').CounterSamples[0].CookedValue
    $used=(Get-Counter '\Memory\Committed Bytes').CounterSamples[0].CookedValue
    if ($ram -lt 3072 -or ($limit-$used) -lt 5120MB) {
        throw "Insufficient RAM/commit headroom ($ram MiB available, $([int](($limit-$used)/1MB)) MiB commit free). Need 3072/5120 MiB."
    }
    $devices = & $exe --list-devices 2>&1 | Out-String
    $choices = [regex]::Matches($devices,'(?im)^\s*(Vulkan\d+):\s+(?:NVIDIA|AMD)[^\r\n]*?,\s*(\d+) MiB free') |
        Where-Object { [int]$_.Groups[2].Value -ge 3100 } |
        Sort-Object { [int]$_.Groups[2].Value } -Descending
    if (!$choices) { throw 'Need an NVIDIA or AMD Vulkan device with 3100 MiB free.' }
    return (@($choices)[0]).Groups[1].Value

}
New-Item -ItemType Directory -Path $work -Force | Out-Null
$owned=New-Object System.Collections.ArrayList
function Start-LocalPart($name,$binary,$arguments,$directory) {
    $child=Start-Process -FilePath $binary -ArgumentList $arguments -WorkingDirectory $directory -PassThru -WindowStyle Hidden -RedirectStandardError "$work/$name.err.log" -RedirectStandardOutput "$work/$name.out.log"
    [void]$owned.Add($child)
    Write-Host "$name PID $($child.Id)"
}
function Wait-LocalPart($url,$seconds) {
    $until=(Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $until) {
        if ($owned | Where-Object HasExited) {throw "Service exited. Check $work"}
        try {
            $r=Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 4
            if ($r.StatusCode -eq 200) {return}
        } catch {}
        Start-Sleep -Seconds 1
    }
    throw "Timeout waiting for $url"
}
try {
    if (!$InferenceOnly) {
        Assert-FreePort 3100
        Assert-FreePort 8100
        if (!(Test-Path "$ui/dist/archie/BUILD_ID")) {throw 'Build the isolated UI with -Build first.'}
    }
    if ($WithInference -or $InferenceOnly) {
        $device=Get-AvailableDevice
        if ((Get-FileHash $base).Hash -ne '509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c'){throw 'Base SHA mismatch'}
        $options=@('--model',('"' + $base + '"'),'--alias',$aliasName,'--host','127.0.0.1','--port',"$port",'--ctx-size','2048','--parallel','1','--device',$device,'--n-gpu-layers','16','--batch-size','128','--ubatch-size','64','--threads','4','--sleep-idle-seconds','300')
        if ($adapter) {
            if (!(Test-Path -LiteralPath $adapter -PathType Leaf)){throw "Adapter not installed: $adapter"}
            if ($Model -eq 'curated') {
                $manifestPath=Join-Path $artifacts 'kaggle-curated/curated-manifest.json'
                if (!(Test-Path $manifestPath)){throw 'Curated adapter is not validated. Run scripts/import-curated.ps1.'}
                $manifest=Get-Content $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
                if ((!$EvaluateCandidate -and $manifest.approved_for_inference -ne $true) -or $manifest.gguf_sha256 -ne (Get-FileHash $adapter).Hash.ToLowerInvariant()){throw 'Curated adapter checksum/status failed.'}
            } elseif ((Get-FileHash $adapter).Hash.ToLowerInvariant() -ne $checksum){throw 'Adapter SHA mismatch'}
            $options+=@('--lora',('"' + $adapter + '"'))
        }
        $template=Join-Path $artifacts 'kaggle-upgrade/adapter/chat_template.jinja'
        if ($Model -eq 'curated') {
            $template=Join-Path $artifacts 'kaggle-curated/adapter/chat_template.jinja'
        }
        if ((Get-FileHash $template).Hash -ne 'cd8e9439f0570856fd70470bf8889ebd8b5d1107207f67a5efb46e342330527f'){throw 'Chat template SHA mismatch'}
        $options+=@('--jinja','--chat-template-file',('"' + $template + '"'))
        if ((Get-AvailableDevice) -ne $device){throw 'GPU changed'}
        Start-LocalPart "model-$Model" $exe $options $work
        Wait-LocalPart "$llama/health" 180
        if ((Invoke-RestMethod "$llama/v1/models" -TimeoutSec 5).data.id -notcontains $aliasName){throw 'Wrong model alias'}
        $loaded=Invoke-RestMethod "$llama/lora-adapters" -TimeoutSec 5
        if ($null -ne $loaded.value){$loaded=$loaded.value}
        if ($adapter) {
            if ($loaded.Count -ne 1 -or $loaded[0].scale -ne 1 -or $loaded[0].path -ne $adapter){throw 'Expected exactly one matching adapter'}
        } elseif ($loaded) {throw 'Base must be adapter free'}
        Write-Host "$aliasName verified at $llama"
    }
    if (!$InferenceOnly) {
        $secretFile = Join-Path $work '.local-auth-secret'
        if (Test-Path $secretFile) {
            $env:AUTH_SECRET = (Get-Content $secretFile -Raw).Trim()
        } else {
            $env:AUTH_SECRET = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
            Set-Content -Path $secretFile -Value $env:AUTH_SECRET -NoNewline -Encoding ASCII
        }
        $env:DATABASE_URL="sqlite:///"+($work.Replace('\','/'))+"/local.sqlite"
        $env:REPO_WORKDIR="$work/repos"
        $env:ENVIRONMENT='development'
        $env:ALLOW_DEV_LOGIN='false'
        $env:PUBLIC_URL=$env:CORS_ORIGINS='http://127.0.0.1:3100'
        $env:PYTHONUTF8='1'
        if ($WithInference) {
            $env:LLM_PROVIDER='openai_compatible'
            $env:LLM_BASE_URL="$llama/v1"
            $env:LLM_MODEL=$aliasName
        } else {
            $env:LLM_PROVIDER='mock'
            $env:LLM_BASE_URL='http://127.0.0.1:11434'
            $env:LLM_MODEL='archie-static'
        }
        $env:LLM_API_KEY=''
        $env:LLM_PROFILES='{}'
        $env:LLM_TASK_PROFILES='{}'
        $env:LLM_CONTEXT_TOKENS='2048'
        $env:LLM_MAX_TOKENS='384'
        $env:LLM_TIMEOUT=$env:LLM_TIMEOUT_SECONDS='180'
        $env:LLM_MAX_CONCURRENT='1'
        $env:EMBEDDING_MODEL='all-minilm:22m'
        $env:EMBEDDING_BASE_URL='http://127.0.0.1:11434'
        $python="$root/.venv/Scripts/python.exe"
        Start-LocalPart 'api' $python '-B -m uvicorn app.main:app --host 127.0.0.1 --port 8100' "$root/backend"
        Wait-LocalPart "$env:BACKEND_INTERNAL_URL/health" 60
        Start-LocalPart 'worker' $python '-B -m worker.main' "$root/parser-worker"
        Start-LocalPart 'ui' 'node' 'node_modules/next/dist/bin/next start -H 127.0.0.1 -p 3100' $ui
        Wait-LocalPart $env:PUBLIC_URL 60
        $health=Invoke-RestMethod "$env:PUBLIC_URL/api/llm/health" -TimeoutSec 10
        if ($WithInference -and ($health.model -ne $aliasName -or !$health.available)){throw 'Model health mismatch'}
        Write-Host "$env:PUBLIC_URL ready. Mode: $(if($WithInference){$aliasName}else{'static-offline'})"
    }
    if ($Detach) {
        Write-Host "Detached local services running at $env:PUBLIC_URL and $env:BACKEND_INTERNAL_URL"
        return
    }
    while (!($owned | Where-Object HasExited)) {Start-Sleep -Seconds 4}
    throw "A service exited. Check $work"
} finally {
    if (!$Detach) {
        foreach ($child in $owned) {
            if (!$child.HasExited){Stop-Process -Id $child.Id -ErrorAction SilentlyContinue}
        }
    }
}
