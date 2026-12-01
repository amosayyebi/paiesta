@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0INSTALL-CORE.ps1" %*
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
