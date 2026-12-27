param([int]$Port = 8892, [switch]$PrintToken, [switch]$Preview, [int]$RuntimePort = 0)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$env:PAYESTA_ROOT = $root
if (Test-Path -LiteralPath (Join-Path $root 'runtime-location.txt')) {
    $env:PAIESTA_LLAMA_SERVER = Join-Path $root (Get-Content -LiteralPath (Join-Path $root 'runtime-location.txt') -Raw).Trim()
}
if ($Preview) { $env:PAYESTA_DATA_DIR = Join-Path $root "data\preview" }
if ($RuntimePort -eq 0) { $RuntimePort = if ($Preview) { 19931 } else { 9931 } }
$env:PAIESTA_INFERENCE_PORT = "$RuntimePort"
$env:PAIESTA_CORE_API_PORT = "$Port"
$python = Join-Path $root ".venv-mcp1\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { $python = "python" }
if ($PrintToken) {
    & $python (Join-Path $root "scripts\core_api.py") --print-token
    exit $LASTEXITCODE
}
Write-Host "Paiesta Workspace: http://127.0.0.1:$Port/"
if ($Preview) {
    Write-Host "Retrieve the preview token in another terminal: .\OPEN-WORKSPACE.ps1 -Preview -PrintToken"
} else {
    Write-Host "Retrieve the local token in another terminal: .\OPEN-WORKSPACE.ps1 -PrintToken"
}
& $python (Join-Path $root "scripts\core_api.py") --port $Port
exit $LASTEXITCODE
