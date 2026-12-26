param([ValidateSet("api","ui","both")]$Part="both", [string]$SampleArchive=$env:SAMPLE_ARCHIVE)
$ErrorActionPreference="Stop"
$root=Split-Path $PSScriptRoot
$work=Join-Path ([IO.Path]::GetTempPath()) "arch-review-656471c"
New-Item -Path $work -ItemType Directory -Force | Out-Null
$env:BACKEND_INTERNAL_URL="http://127.0.0.1:8100"
$env:NEXT_TELEMETRY_DISABLED="1"
if($Part -ne "ui"){
    if(Get-NetTCPConnection -LocalPort 8100 -State Listen -ErrorAction SilentlyContinue){throw "Port 8100 in use"}
    $name="arch-review-656471c"
    $env:POSTGRES_PASSWORD=[guid]::NewGuid().ToString("N")
    if((docker ps -a --format "{{.Names}}") -contains $name){
        if((docker inspect --format '{{.Config.Image}}' $name) -ne "postgres:16-alpine"){throw "Unexpected DB container"}
        docker start $name | Out-Null
        $env:POSTGRES_PASSWORD=((docker inspect --format '{{json .Config.Env}}' $name | ConvertFrom-Json) | Where-Object { $_ -like 'POSTGRES_PASSWORD=*' }).Substring(18)
    }else{
        docker run -d --name $name -p 127.0.0.1:55432:5432 -e POSTGRES_PASSWORD postgres:16-alpine | Out-Null
    }
    if($LASTEXITCODE){throw "PostgreSQL startup failed"}
    $env:DATABASE_URL="postgresql+psycopg://postgres:$env:POSTGRES_PASSWORD@127.0.0.1:55432/postgres"
    $env:ENVIRONMENT="development"
    $env:ALLOW_DEV_LOGIN="false"
    $env:AUTH_SECRET=[guid]::NewGuid().ToString("N")+[guid]::NewGuid().ToString("N")
    $env:CORS_ORIGINS=$env:PUBLIC_URL="http://127.0.0.1:3100"
    $env:PYTHONUTF8="1"
    $env:REPO_WORKDIR=Join-Path $work 'repos'
    $settings = & "$PSScriptRoot/final-settings.ps1"
    foreach ($key in 'LLM_PROVIDER','LLM_BASE_URL','LLM_MODEL','LLM_TIMEOUT','LLM_MAX_CONCURRENT','LLM_CONTEXT_TOKENS','LLM_MAX_TOKENS','EMBEDDING_MODEL','EMBEDDING_BASE_URL') {
        [Environment]::SetEnvironmentVariable($key, ($settings.$key -replace 'host\.docker\.internal','127.0.0.1'), 'Process')
    }
    if($SampleArchive){$env:SAMPLE_ARCHIVE=(Resolve-Path -LiteralPath $SampleArchive).Path}
    $python=Join-Path $root '.venv\Scripts\python.exe'
    Start-Sleep -Seconds 4
    $api=Start-Process -FilePath $python -ArgumentList '-B -m uvicorn app.main:app --host 127.0.0.1 --port 8100' -WorkingDirectory "$root\backend" -WindowStyle Hidden -RedirectStandardError "$work\api.err" -RedirectStandardOutput "$work\api.log" -PassThru
    Start-Sleep -Seconds 5
    if($api.HasExited){throw "API failed, check $work\api.err"}
    $worker=Start-Process -FilePath $python -ArgumentList '-B -m worker.main' -WorkingDirectory "$root\parser-worker" -WindowStyle Hidden -RedirectStandardError "$work\worker.err" -RedirectStandardOutput "$work\worker.log" -PassThru
    Write-Output "API $($api.Id), worker $($worker.Id), logs $work"
}
if($Part -ne "api"){
    if(Get-NetTCPConnection -LocalPort 3100 -State Listen -ErrorAction SilentlyContinue){throw "Port 3100 in use"}
    $ui=Start-Process -FilePath node -ArgumentList 'node_modules/next/dist/bin/next start -H 127.0.0.1 -p 3100' -WorkingDirectory "$root\frontend" -WindowStyle Hidden -RedirectStandardError "$work\ui.err" -RedirectStandardOutput "$work\ui.log" -PassThru
    Write-Output "UI $($ui.Id) http://127.0.0.1:3100"
}
