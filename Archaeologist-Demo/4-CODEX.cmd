@echo off
setlocal
cd /d "%~dp0.."
if not exist "Archaeologist-Demo\CODEX.md" goto bad
if not exist "frontend\" goto bad
if not exist "backend\" goto bad
where codex >nul 2>nul
if errorlevel 1 (
 echo Khong tim thay CLI. Mo Codex trong IDE va dan lenh cuoi BAT-DAU.txt.
 pause
 exit /b 1
)
call codex "Doc tep Archaeologist-Demo/CODEX.md trong thu muc hien tai va thuc hien day du cac buoc. Uu tien ban chay duoc cho buoi bao cao. Tra loi bang tieng Viet."
if errorlevel 1 pause
exit /b
:bad
echo Dat thu muc Archaeologist-Demo ngay canh frontend va backend, sau do chay lai.
pause
