param(
 [string]$Root = "$env:USERPROFILE\Payesta-Core-RC26-PythonTest",
 [string]$RuntimeSource = "$env:USERPROFILE\Payesta-Core-RC25-Test",
 [string]$ModelsSource = "$env:USERPROFILE\Payesta\models",
 [ValidateSet('auto','cuda','cpu','vulkan','none')][string]$RuntimeKind = 'cuda',
 [ValidateSet('auto','existing','ultralight','skip')][string]$ModelProfile = 'existing',
 [string]$LlamaTag = 'b12708',
 [switch]$DownloadRuntime,
 [switch]$SkipSearch,
 [switch]$SkipMizito,
 [switch]$ConfigureGlobal
)
$ErrorActionPreference = 'Stop'
$py = Get-Command py.exe -ErrorAction Stop
$arguments = @('-3.14', (Join-Path $PSScriptRoot 'install_core.py'), '--root', $Root, '--runtime-source', $RuntimeSource, '--runtime-kind', $RuntimeKind)
$arguments += @('--model-profile', $ModelProfile, '--llama-tag', $LlamaTag)
if ($DownloadRuntime) { $arguments += '--download-runtime' }
if ($ModelsSource) { $arguments += @('--models-source', $ModelsSource) }
if ($SkipSearch) { $arguments += '--skip-search' }
if ($SkipMizito) { $arguments += '--skip-mizito' }
if ($ConfigureGlobal) { $arguments += '--configure-global' }
$log = Join-Path $PSScriptRoot ('install-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')
Start-Transcript -Path $log | Out-Null
try {
 & $py.Source @arguments
 if ($LASTEXITCODE -ne 0) { throw "Payesta Core installation failed (exit $LASTEXITCODE)." }
 try {
  $desktop = [Environment]::GetFolderPath('DesktopDirectory')
  $link = Join-Path $desktop ((Split-Path -Leaf $Root) + ' Control.lnk')
  if (!(Test-Path -LiteralPath $link)) {
   $shell = New-Object -ComObject WScript.Shell
   $shortcut = $shell.CreateShortcut($link)
   $shortcut.TargetPath = (Join-Path $Root 'OPEN-CONTROL.vbs')
   $shortcut.WorkingDirectory = $Root
   $shortcut.IconLocation = (Join-Path $Root 'control\assets\starting.ico')
   $shortcut.Save()
  }
 } catch { Write-Warning ('Desktop shortcut failed: ' + $_.Exception.Message) }
} finally { Stop-Transcript | Out-Null }
Write-Host "Installation log: $log"
