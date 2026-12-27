# Router health is not equivalent to a model being loaded. Used by Control.ps1.
function GetModelState($s){
    try{
        $r=Invoke-RestMethod -Uri ('http://127.0.0.1:'+$s.Port+'/models') -TimeoutSec 2 -ErrorAction Stop
        $models=@($r.data|Where-Object {$_})
        $states=@($models|ForEach-Object {if($_.status -is [string]){$_.status}elseif($_.status){$_.status.value}}|Where-Object {$_})
        if($states -contains 'loaded'){return 'Loaded'}
        if($states -contains 'loading'){return 'Loading'}
        if(!$states.Count){return 'Unknown'}
        return 'Not loaded'
    }catch{return 'Unknown'}
}

# Current validated model inventory, read from models.ini (the file llama.cpp
# actually loads) instead of the installation-time installation.json snapshot,
# which goes stale as soon as a model is added or removed. A section counts only
# when its model file (and optional mmproj) exists and the model is listed in
# the opencode.json catalog.
function Get-PaiestaModelInventory {
    $iniFile = Join-Path $root 'models\models.ini'
    if (!(Test-Path -LiteralPath $iniFile)) { return @() }
    $catalog = $null
    $configFile = Join-Path $root 'opencode.json'
    if (Test-Path -LiteralPath $configFile) {
        try {
            $cfg = Get-Content -LiteralPath $configFile -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($cfg.providers -and $cfg.providers.'paiesta-local' -and $cfg.providers.'paiesta-local'.models) {
                $catalog = @($cfg.providers.'paiesta-local'.models.PSObject.Properties | ForEach-Object { $_.Name })
            }
        } catch { $catalog = $null }
    }
    $entries = @{}
    $section = ''
    foreach ($line in [IO.File]::ReadAllLines($iniFile)) {
        if ($line -match '^\s*\[([^\]]+)\]') { $section = $Matches[1]; continue }
        if (!$section -or $section -eq '*') { continue }
        if ($line -match '^\s*([A-Za-z0-9_-]+)\s*=\s*(.+?)\s*$') {
            if (!$entries.ContainsKey($section)) { $entries[$section] = @{} }
            $entries[$section][$Matches[1].ToLowerInvariant()] = $Matches[2]
        }
    }
    $found = @()
    foreach ($name in $entries.Keys) {
        $e = $entries[$name]
        if (!$e.ContainsKey('model')) { continue }
        if (!(Test-Path -LiteralPath $e['model'] -PathType Leaf)) { continue }
        if ($e.ContainsKey('mmproj') -and !(Test-Path -LiteralPath $e['mmproj'] -PathType Leaf)) { continue }
        if ($null -ne $catalog -and $name -notin $catalog) { continue }
        $found += $name
    }
    return @($found | Sort-Object)
}

# Keeps installation.json's available_models snapshot in step with the current
# inventory; creates the file when a model-free install left it missing.
function Sync-PaiestaInstallationSnapshot {
    param([string[]]$Inventory)
    if ($null -eq $Inventory) { $Inventory = @(Get-PaiestaModelInventory) }
    $file = Join-Path $root 'installation.json'
    $cfg = $null
    if (Test-Path -LiteralPath $file) {
        try { $cfg = Get-Content -LiteralPath $file -Raw -Encoding UTF8 | ConvertFrom-Json } catch { $cfg = $null }
    }
    if ($null -eq $cfg) {
        $ver = if (Get-Command Get-PaiestaVersion -ErrorAction SilentlyContinue) { Get-PaiestaVersion } else { '0.1.0' }
        $cfg = [pscustomobject]@{ version = $ver; available_models = @() }
    }
    $cfg | Add-Member -NotePropertyName 'available_models' -NotePropertyValue @($Inventory) -Force
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    $temp = $file + '.tmp-' + $stamp
    $utf8 = [Text.UTF8Encoding]::new($false)
    [IO.File]::WriteAllText($temp, ($cfg | ConvertTo-Json -Depth 20), $utf8)
    try {
        if (Test-Path -LiteralPath $file) { [IO.File]::Replace($temp, $file, [NullString]::Value) }
        else { Move-Item -LiteralPath $temp -Destination $file -Force }
    } finally {
        Remove-Item -LiteralPath $temp -Force -ErrorAction SilentlyContinue
    }
}

# An open port is never proof of service identity. Verify a service-specific
# marker in the health response before calling an unowned listener "external".
function Test-PaiestaServiceIdentity($s) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Uri ('http://127.0.0.1:' + $s.Port + $s.Health) -TimeoutSec 1 -ErrorAction Stop
        if ($r.StatusCode -ne 200) { return $false }
        # PS 5.1 returns Content as byte[] for non-text content types (e.g. JSON).
        $body = if ($r.Content -is [byte[]]) { [Text.Encoding]::UTF8.GetString($r.Content) } else { [string]$r.Content }
        switch ($s.Name) {
            'SearXNG'           { return ($body -match '(?i)searxng') }
            'Scheduler Service' { return ($body -match 'paiesta-scheduler') }
            'Search API broker' { return ($body -match 'providers_tracked') }
            'llama.cpp'         { return (($body -match '"status"') -and ($body -notmatch 'providers_tracked|paiesta-scheduler')) }
            default             { return $false }
        }
    } catch { return $false }
}

# Classifies a managed service from observed facts. Externally managed, disabled,
# missing, busy, unverified and healthy states are all distinct.
function Get-PaiestaServiceState {
    param(
        [string]$Name,
        [bool]$Disabled = $false,
        [bool]$External = $false,
        [bool]$Owned = $false,
        [bool]$PortBusy = $false,
        [bool]$EndpointOwned = $false,
        [bool]$Healthy = $false,
        [bool]$ExeExists = $true,
        [string]$ModelState = '',
        [double]$ElapsedSeconds = 0,
        [bool]$RestartPending = $false,
        [bool]$IdentityVerified = $false
    )
    $state = 'Stopped'
    if ($Disabled) {
        $state = 'Disabled'
    } elseif ($Owned) {
        if ($PortBusy -and $EndpointOwned -and $Healthy) {
            $state = 'Healthy'
            if ($Name -eq 'llama.cpp') {
                switch ($ModelState) {
                    'Loaded'     { $state = 'Healthy' }
                    'Loading'    { $state = 'Model loading' }
                    'Not loaded' { $state = 'Router ready / no model loaded' }
                    default      { $state = 'Router ready / model unverified' }
                }
            }
        } elseif ($PortBusy -and !$EndpointOwned) {
            $state = 'Port ownership unverified'
        } elseif ($ElapsedSeconds -lt 120) {
            $state = 'Starting'
        } else {
            $state = 'Unhealthy'
        }
        if ($RestartPending -and $state -in @('Starting', 'Model loading')) { $state = 'Restarting' }
    } elseif ($External) {
        if (!$PortBusy) { $state = 'External / not running' }
        elseif ($IdentityVerified) { $state = 'External / verified' }
        else { $state = 'Port busy / unverified owner' }
    } elseif ($PortBusy) {
        $state = 'Port busy / unverified owner'
    } elseif (!$ExeExists) {
        $state = 'Not installed'
    }
    return $state
}

# Vision status per model (Paiesta 2.0.0): enabled (mmproj present), missing
# (declared but file absent), not_downloaded (vision-capable in the registry),
# or not_supported.
function Get-PaiestaModelVisionSummary {
    $iniFile = Join-Path $root 'models\models.ini'
    if (!(Test-Path -LiteralPath $iniFile)) { return @() }
    $compat = $null
    $compatFile = Join-Path $root 'models\model-compatibility.json'
    if (Test-Path -LiteralPath $compatFile) {
        try { $compat = Get-Content -LiteralPath $compatFile -Raw -Encoding UTF8 | ConvertFrom-Json } catch { $compat = $null }
    }
    $entries = @{}; $section = ''
    foreach ($line in [IO.File]::ReadAllLines($iniFile)) {
        if ($line -match '^\s*\[([^\]]+)\]') { $section = $Matches[1]; continue }
        if (!$section -or $section -eq '*') { continue }
        if ($line -match '^\s*([A-Za-z0-9_-]+)\s*=\s*(.+?)\s*$') {
            if (!$entries.ContainsKey($section)) { $entries[$section] = @{} }
            $entries[$section][$Matches[1].ToLowerInvariant()] = $Matches[2]
        }
    }
    $out = @()
    foreach ($name in ($entries.Keys | Sort-Object)) {
        $e = $entries[$name]
        if (!$e.ContainsKey('model')) { continue }
        $declared = if ($e.ContainsKey('mmproj')) { $e['mmproj'] } else { '' }
        $exists = [bool]($declared -and (Test-Path -LiteralPath $declared -PathType Leaf))
        $capable = $false
        if ($compat -and $compat.models -and $compat.models.PSObject.Properties[$name]) {
            $capable = [bool]$compat.models.PSObject.Properties[$name].Value.vision
        }
        $status = if ($exists) { 'enabled' } elseif ($declared) { 'missing' } elseif ($capable) { 'not_downloaded' } else { 'not_supported' }
        $out += [pscustomobject]@{ name = $name; vision = $status; mmproj = $declared }
    }
    return $out
}
