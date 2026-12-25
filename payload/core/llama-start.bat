@echo off
cd /d "%~dp0"
if exist INSTALL-INCOMPLETE (echo Installation incomplete & exit /b 1)
if not exist llama-server.exe (echo Missing llama.cpp runtime & exit /b 1)
if exist ".venv-mcp1\Scripts\python.exe" if exist "scripts\model_folder.py" ".venv-mcp1\Scripts\python.exe" "scripts\model_folder.py" --root "%CD%" >nul 2>nul
llama-server.exe --models-preset ".\models\models.ini" --models-max 1 --jinja --host 127.0.0.1 --port 9931 --threads 5 --threads-batch 5 --flash-attn auto
pause
