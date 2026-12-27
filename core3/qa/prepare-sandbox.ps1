$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$inputRoot = Join-Path $PSScriptRoot 'sandbox-input'
$results = Join-Path $PSScriptRoot 'sandbox-results'
$portable = Join-Path $inputRoot 'python'
New-Item -ItemType Directory -Force -Path $inputRoot,$results,$portable | Out-Null
$pythonHome = (& python -c 'import sys;print(sys.base_prefix)').Trim()
foreach ($file in @('python.exe','python3.dll')) {
    Copy-Item -LiteralPath (Join-Path $pythonHome $file) -Destination $portable
}
Get-ChildItem -LiteralPath $pythonHome -File -Filter '*.dll' |
    Where-Object { $_.Name -match '^(python\d+|vcruntime\d+(?:_\d+)?)\.dll$' } |
    Copy-Item -Destination $portable
foreach ($directory in @('DLLs','Lib')) {
    $destination = Join-Path $portable $directory
    New-Item -ItemType Directory -Force -Path $destination | Out-Null
    $source = Join-Path $pythonHome $directory
    & robocopy.exe $source $destination /E /XD site-packages __pycache__ /XF '*.pyc' /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Python staging failed for $directory" }
}
Copy-Item -LiteralPath (Join-Path $root 'dist\paiesta-3.0.0-preview-windows.zip') -Destination $inputRoot
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'package_qa.py'),(Join-Path $PSScriptRoot 'guest-test.ps1') -Destination $inputRoot
$escapedInput = [Security.SecurityElement]::Escape($inputRoot)
$escapedResults = [Security.SecurityElement]::Escape($results)
$config = @"
<Configuration>
  <VGpu>Disable</VGpu>
  <Networking>Disable</Networking>
  <ClipboardRedirection>Disable</ClipboardRedirection>
  <MappedFolders>
    <MappedFolder><HostFolder>$escapedInput</HostFolder><SandboxFolder>C:\PaiestaQA</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>$escapedResults</HostFolder><SandboxFolder>C:\PaiestaQAResults</SandboxFolder><ReadOnly>false</ReadOnly></MappedFolder>
  </MappedFolders>
  <LogonCommand><Command>powershell.exe -NoProfile -File C:\PaiestaQA\guest-test.ps1</Command></LogonCommand>
</Configuration>
"@
$path = Join-Path $PSScriptRoot 'paiesta-release-test.wsb'
$config | Set-Content -LiteralPath $path -Encoding UTF8
Write-Host "Sandbox test configuration: $path"
Write-Host "Results will be written to $results"
