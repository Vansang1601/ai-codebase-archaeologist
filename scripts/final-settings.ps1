$root = Split-Path $PSScriptRoot
$config = docker compose -f "$root/docker-compose.yml" -f "$root/docker-compose.v2.yml" -f "$root/docker-compose.final.yml" config --format json | ConvertFrom-Json
if ($LASTEXITCODE -or !$config.services.backend.environment.LLM_BASE_URL) { throw "Cannot resolve Final configuration." }
$config.services.backend.environment
