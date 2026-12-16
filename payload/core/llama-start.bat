@echo off
cd /d "%~dp0"
if exist INSTALL-INCOMPLETE (echo Installation incomplete & exit /b 1)
if not exist llama-server.exe (echo Missing llama.cpp runtime & exit /b 1)
llama-server.exe --models-preset ".\models\models.ini" --models-max 1 --jinja --host 127.0.0.1 --port 9931 --threads 5 --threads-batch 5 --flash-attn auto
pause
