@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo ERROR: Python venv not found in Payesta.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "%~dp0scripts\diagnose_mizito.py"
echo.
pause
