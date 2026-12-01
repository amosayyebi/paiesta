$ErrorActionPreference='Stop'
$root=$PSScriptRoot
& (Join-Path $root '.venv-mcp1\Scripts\python.exe') (Join-Path $root 'scripts\test_scheduler.py')
if($LASTEXITCODE -ne 0){throw 'Scheduler test failed'}
