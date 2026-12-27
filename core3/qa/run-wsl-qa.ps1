param([string]$Distribution = 'Ubuntu-24.04')
$ErrorActionPreference = 'Stop'
$env:WSL_UTF8 = '1'
$qaRoot = $PSScriptRoot
$package = Join-Path (Split-Path -Parent $qaRoot) 'dist\paiesta-3.0.0-preview-linux.tar.gz'
$script = Join-Path $qaRoot 'package_qa.py'
$linuxScript = (& wsl.exe -d $Distribution -- wslpath -a $script).Trim()
if ($LASTEXITCODE -ne 0) { throw 'WSL distribution is unavailable' }
$linuxPackage = (& wsl.exe -d $Distribution -- wslpath -a $package).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Could not resolve package in WSL' }
& wsl.exe -d $Distribution -- python3 $linuxScript $linuxPackage 2>&1 |
    Tee-Object -FilePath (Join-Path $qaRoot 'wsl-results.txt')
if ($LASTEXITCODE -ne 0) { throw 'WSL package qualification failed' }
