param([string]$Root = "$env:USERPROFILE\Payesta-Core-RC26-PythonTest")
$ErrorActionPreference = 'Stop'
$out = Join-Path $Root ('dependency-audit-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $out | Out-Null
$envs = [ordered]@{mcp1='.venv-mcp1\Scripts\python.exe';mcp2='.venv\Scripts\python.exe';search='searxng-windows\.venv\Scripts\python.exe';mizito='mcp\mizito-connector\.venv\Scripts\python.exe'}
$venv = Join-Path $env:TEMP ('paiesta-audit-' + [guid]::NewGuid().ToString('N'))
& (Join-Path $Root $envs.mcp1) -m venv $venv
if ($LASTEXITCODE -ne 0) { throw 'Audit venv failed' }
$audit = Join-Path $venv 'Scripts\python.exe'
& $audit -m pip --isolated install --index-url https://pypi.org/simple pip-audit
if ($LASTEXITCODE -ne 0) { throw 'Audit tool install failed' }
& $audit -m pip_audit --version | Set-Content (Join-Path $out 'audit-version.txt')
foreach ($name in $envs.Keys) {
  $py = Join-Path $Root $envs[$name]
  if (!(Test-Path -LiteralPath $py)) { "$name missing" | Add-Content (Join-Path $out 'scan-status.txt'); continue }
  $req = Join-Path $out "$name-requirements.txt"
  $inventoryCode = @'
import importlib.metadata as m
names = {d.metadata['Name'] + '==' + d.version for d in m.distributions() if d.metadata['Name'].lower() not in ('searxng', 'mizito-mcp')}
print('\n'.join(sorted(names)))
'@
  $inventoryCode | & $py - | Set-Content -Encoding ASCII $req
  if ($LASTEXITCODE -ne 0) { throw "Inventory failed: $name" }
  & $py --version | Set-Content (Join-Path $out "$name-python.txt")
  $dest=Join-Path $out "$name.json"
  & $audit -m pip_audit --disable-pip --no-deps --vulnerability-service osv -r $req -f json -o $dest
  $code=$LASTEXITCODE
  "$name exit=$code report=$(Test-Path -LiteralPath $dest)" | Add-Content (Join-Path $out 'scan-status.txt')
}
$exe=Join-Path $Root 'llama-server.exe'
if (Test-Path -LiteralPath $exe) {
  # Redirect native stdout/stderr separately, avoiding Windows PowerShell NativeCommandError.
  $proc=Start-Process -FilePath $exe -ArgumentList '--version' -NoNewWindow -Wait -PassThru -RedirectStandardOutput (Join-Path $out 'llama-stdout.txt') -RedirectStandardError (Join-Path $out 'llama-stderr.txt')
  "llama version exit=$($proc.ExitCode)" | Add-Content (Join-Path $out 'scan-status.txt')
  Get-FileHash -LiteralPath $exe -Algorithm SHA256 | Select-Object Algorithm,Hash | ConvertTo-Json | Set-Content (Join-Path $out 'llama-hash.json')
}
'Local SearXNG and Mizito project packages excluded from PyPI scan; require separate source/provenance audit.' | Add-Content (Join-Path $out 'scan-status.txt')
Write-Host "Reports: $out. Exit 1 from pip-audit with valid report indicates findings; review JSON for skipped packages."
