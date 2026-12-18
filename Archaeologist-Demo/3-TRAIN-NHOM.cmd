@echo off
setlocal
cd /d "%~dp0"
set "P="
py -3 -c "import sys; assert sys.version_info[:2] >= (3,9)" >nul 2>nul && set "P=py -3"
if not defined P python -c "import sys; assert sys.version_info[:2] >= (3,9)" >nul 2>nul && set "P=python"
if not defined P (
 echo Can Python 3.9+ de mo may chu hoac train. Dang mo ban HTML co san.
 start "" "Archaeologist-Bao-cao.html"
 pause
 exit /b 1
)
%P% training\train.py && %P% src\build.py
if errorlevel 1 echo Chua chay xong. Kiem tra thong bao phia tren.
pause
