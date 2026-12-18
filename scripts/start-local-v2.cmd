@echo off
setlocal
pushd "%~dp0.."
set "ARCH_V2_ROOT=%CD%"
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $d=Join-Path $env:ARCH_V2_ROOT 'research/model_artifacts/kaggle-v2'; $exe=Join-Path $env:ARCH_V2_ROOT 'research/work/llama-runtime-b13146/llama-server.exe'; $u='http://127.0.0.1:11436'; function TestAdapter { try { $r=Invoke-RestMethod ($u+'/lora-adapters') -TimeoutSec 2; $a=if($null -ne $r.value){$r.value}else{$r}; return @($a | Where-Object { $_.scale -eq 1 -and [IO.Path]::GetFileName($_.path) -eq 'adapter-v2.gguf' }).Count -gt 0 } catch { return $false } }; if (-not (TestAdapter)) { if(Get-NetTCPConnection -LocalPort 11436 -State Listen -ErrorAction SilentlyContinue){ throw 'Port 11436 is occupied by another service' }; $base=Join-Path $d 'qwen2.5-coder-7b-instruct-q4_k_m.gguf'; $adapter=Join-Path $d 'adapter-v2.gguf'; foreach($x in @($exe,$base,$adapter)){ if(-not (Test-Path -LiteralPath $x -PathType Leaf)){throw ('Missing file: '+$x)} }; $q=[char]34; $p=Start-Process -FilePath $exe -ArgumentList @('--model',($q+$base+$q),'--lora',($q+$adapter+$q),'--alias','archaeologist:v2','--host','127.0.0.1','--port','11436','--ctx-size','1024','--parallel','1','--n-gpu-layers','14') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $d 'local-v2.stdout.log') -RedirectStandardError (Join-Path $d 'local-v2.stderr.log'); $deadline=(Get-Date).AddMinutes(2); while(-not (TestAdapter)){if($p.HasExited -or (Get-Date) -ge $deadline){throw 'V2 failed to start; check the llama.cpp log'}; Start-Sleep -Seconds 2} }"
if errorlevel 1 goto failed
docker compose -f docker-compose.yml -f docker-compose.v2.yml up -d --build
if errorlevel 1 goto failed
echo Website: http://localhost:3000
popd
exit /b 0
:failed
popd
exit /b 1
