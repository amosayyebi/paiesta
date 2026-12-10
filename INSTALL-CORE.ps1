param(
 [string]$Root = "$env:USERPROFILE\Paiesta",
 [string]$RuntimeSource,
 [string]$ModelsSource,
 [string]$CacheDir,
 [ValidateSet('auto','cuda','cpu','vulkan','none')][string]$RuntimeKind = 'auto',
 [ValidateSet('auto','existing','ultralight','light','balanced','large','skip')][string]$ModelProfile = 'auto',
 [string]$LlamaTag = 'b12708',
 [switch]$DownloadRuntime,
 [switch]$SkipSearch,
 [switch]$SkipOCR,
 [switch]$InstallSearch,
 [switch]$SkipMizito,
 [switch]$ConfigureGlobal,
 [switch]$NonInteractive,
 [switch]$NoShortcut
)
$ErrorActionPreference = 'Stop'
$py = Get-Command py.exe -ErrorAction Stop
$Root = [IO.Path]::GetFullPath($Root)
$arguments = @('-3.14', (Join-Path $PSScriptRoot 'install_core.py'), '--root', $Root, '--runtime-kind', $RuntimeKind)
if ($RuntimeSource) { $arguments += @('--runtime-source', $RuntimeSource) }
if ($CacheDir) { $arguments += @('--cache-dir', $CacheDir) }
if ($NonInteractive) { $arguments += '--non-interactive' }
$arguments += @('--model-profile', $ModelProfile, '--llama-tag', $LlamaTag)
if ($DownloadRuntime) { $arguments += '--download-runtime' }
if ($ModelsSource) { $arguments += @('--models-source', $ModelsSource) }
if ($SkipSearch) { $arguments += '--skip-search' }
if ($SkipOCR) { $arguments += '--skip-ocr' }
if ($InstallSearch) { $arguments += '--install-search' }
if ($SkipMizito) { $arguments += '--skip-mizito' }
if ($ConfigureGlobal) { $arguments += '--configure-global' }
$log = Join-Path $PSScriptRoot ('install-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')
Start-Transcript -Path $log | Out-Null
try {
 & $py.Source @arguments
 if ($LASTEXITCODE -ne 0) { throw "Payesta Core installation failed (exit $LASTEXITCODE)." }
 if ($NoShortcut) { return }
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
