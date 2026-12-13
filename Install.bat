@echo off
cd /d "%~dp0"
py -3.12 --version >nul 2>&1
if errorlevel 1 (
 echo Install Python 3.12 64-bit from https://www.python.org/downloads/ first.
 pause
 exit /b 1
)
py -3.12 -m venv .venv
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo Installation complete. Double-click Start.bat to open Spell Checker.
pause
exit /b 0
:failed
echo Installation failed. Check the error above.
pause
exit /b 1
