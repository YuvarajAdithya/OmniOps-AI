@echo off
cd /d "%~dp0"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\dev.ps1" -SetupOnly
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m scripts.local_postgres serve --browser
if not errorlevel 1 exit /b 0
:failed
pause
exit /b 1
