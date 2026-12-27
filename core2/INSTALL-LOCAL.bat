@echo off
powershell.exe -NoProfile -File "%~dp0INSTALL-LOCAL.ps1" %*
if errorlevel 1 pause
