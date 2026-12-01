@echo off
setlocal
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"
set "ROOT=__PAYESTA_ROOT__"
"%ROOT%\.venv\Scripts\python.exe" "%ROOT%\scripts\mizito-qad-sync\RUN-DAILY-QAD-SYNC.py" --apply
set "RESULT=%ERRORLEVEL%"
echo.
echo Payesta daily sync exit code: %RESULT%
exit /b %RESULT%
