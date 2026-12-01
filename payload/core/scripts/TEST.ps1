$ErrorActionPreference='Continue'
$root=Split-Path -Parent $PSScriptRoot
Write-Host '== llama API 9931 =='
try { $res=Invoke-RestMethod -Uri 'http://127.0.0.1:9931/v1/models' -TimeoutSec 10; $res.data | Select-Object id | Format-Table } catch { Write-Warning $_ }
Write-Host "`n== Python/MCP smoke test =="
& "$PSScriptRoot\..\.venv-mcp1\Scripts\python.exe" `
  "$PSScriptRoot\test_imports.py"
Write-Host '== OpenCode CLI =='
$oc=Get-Command opencode -ErrorAction SilentlyContinue
if ($oc) { & opencode --version; & opencode mcp list } else { Write-Warning 'OpenCode Desktop may be installed without CLI in PATH. In Desktop open the Payesta folder and check MCP connections.' }
