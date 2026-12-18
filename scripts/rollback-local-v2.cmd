@echo off
setlocal
pushd "%~dp0.."
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\rollback-local-v2.ps1
if errorlevel 1 goto failed
echo Website: http://localhost:3000 (V2)
popd
exit /b 0
:failed
popd
exit /b 1
