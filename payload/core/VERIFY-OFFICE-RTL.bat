@echo off
setlocal
cd /d "__PAYESTA_ROOT__"
if not exist ".venv-mcp1\Scripts\python.exe" (echo ERROR: .venv-mcp1 Python not found & pause & exit /b 1)
".venv-mcp1\Scripts\python.exe" "scripts\VERIFY-OFFICE-RTL.py"
pause
