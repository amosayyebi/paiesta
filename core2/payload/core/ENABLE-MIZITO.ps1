$ErrorActionPreference='Stop'
$root=$PSScriptRoot
if (Test-Path (Join-Path $root 'INSTALL-INCOMPLETE')) { throw 'Installation incomplete' }
$envfile=Join-Path $root 'mcp\mizito-connector\.env'
if (!(Test-Path $envfile)) { throw 'Configure Mizito .env first' }
Write-Host 'Verify .env has your own credentials. Read/write/admin switches remain under your control.'
& (Join-Path $root '.venv\Scripts\python.exe') (Join-Path $root 'scripts\enable_mizito.py')
if ($LASTEXITCODE -ne 0) { throw 'Could not enable Mizito' }
