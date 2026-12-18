@echo off
setlocal
pushd "%~dp0.."
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\start-local-final-633.ps1
if errorlevel 1 goto failed
echo Website: http://localhost:3000
popd
exit /b 0
:failed
popd
exit /b 1
