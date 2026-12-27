@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0control\Open-Agent.ps1"
if errorlevel 1 pause
