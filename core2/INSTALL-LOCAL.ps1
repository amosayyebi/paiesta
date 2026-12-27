param([string]$Root = "$env:USERPROFILE\Paiesta-2.2", [string]$Cache, [switch]$SkipModel)
$ErrorActionPreference = 'Stop'
$python = Get-Command python.exe -ErrorAction SilentlyContinue
if (!$python) { throw 'Install Python 3.12 or later from python.org, then reopen this installer.' }
$arguments = @((Join-Path $PSScriptRoot 'install_local.py'), '--root', $Root)
if ($Cache) { $arguments += @('--cache', $Cache) }
if ($SkipModel) { $arguments += '--skip-model' }
& $python.Source @arguments
exit $LASTEXITCODE
