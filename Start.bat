@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
 echo Run Install.bat first.
 pause
 exit /b 1
)
echo Starting Spell Checker from "%~dp0"
"%~dp0.venv\Scripts\python.exe" "%~dp0src\app.py"
if errorlevel 1 pause
