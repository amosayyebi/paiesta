param(
    [ValidateSet('plan','install','rollback','check')][string]$Action = 'plan',
    [Parameter(Mandatory=$true)][string]$Root,
    [string]$Package = $PSScriptRoot,
    [string]$Sha256,
    [string]$Index,
    [string]$Signature,
    [string]$PublicKey,
    [ValidateSet('preview','stable')][string]$Channel = 'preview',
    [switch]$Stopped
)
$ErrorActionPreference = 'Stop'
$options = @($Action, '--root', $Root, '--package', $Package, '--channel', $Channel)
if ($Sha256) { $options += @('--sha256', $Sha256) }
if ($Index) { $options += @('--index', $Index) }
if ($Signature) { $options += @('--signature', $Signature) }
if ($PublicKey) { $options += @('--public-key', $PublicKey) }
if ($Stopped) { $options += '--stopped' }
& python (Join-Path $PSScriptRoot 'update_manager.py') @options
exit $LASTEXITCODE
