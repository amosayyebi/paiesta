# ModelSettings.ps1 — the single place that is allowed to write a per-model
# setting. Paiesta describes one model in three different files that must
# never disagree: models.ini (what llama.cpp loads), opencode.json (what the
# agent believes about that model) and llama-start.bat (the manual/standalone
# launch path, which hardcodes --models-max at install time and otherwise
# never gets touched again). Every function below either changes all of the
# relevant files together, atomically, or changes none of them.

function Find-IniSection([Collections.Generic.List[string]]$lines,[string]$name) {
    $start = -1; $end = $lines.Count
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match '^\s*\[([^\]]+)\]') {
            if ($start -ge 0) { $end = $i; break }
            if ($Matches[1] -ceq $name) { $start = $i }
        }
    }
    if ($start -lt 0) { return $null }
    return @{ Start = $start; End = $end }
}

# Sets or removes a single "key = value" line inside an existing ini section.
# $value = $null removes the key if present (used for load-on-startup=false).
# Mutates $lines in place and returns the section's (possibly shifted) end.
function Set-IniKey([Collections.Generic.List[string]]$lines,[int]$start,[int]$end,[string]$key,$value) {
    for ($i = $start + 1; $i -lt $end; $i++) {
        if ($lines[$i] -match ('^\s*' + [regex]::Escape($key) + '\s*=')) {
            if ($null -eq $value) { $lines.RemoveAt($i); return ($end - 1) }
            $lines[$i] = "$key = $value"
            return $end
        }
    }
    if ($null -eq $value) { return $end }
    $lines.Insert($start + 1, "$key = $value")
    return ($end + 1)
}

function Sync-LauncherModelsMax {
    <# Keeps llama-start.bat's --models-max in lockstep with control/model-limit.txt.
       Called both right after "Save max models" and as part of every per-model
       settings save, so the two can never drift apart again. #>
    $batFile = Join-Path $root 'llama-start.bat'
    if (!(Test-Path -LiteralPath $batFile)) { throw 'llama-start.bat not found; cannot verify launcher sync.' }
    $limit = GetModelLimit
    $text = Get-Content -LiteralPath $batFile -Raw -Encoding UTF8
    if ($text -notmatch '--models-max\s+\d+') { throw 'llama-start.bat does not contain --models-max; refusing to guess where to write it.' }
    $updated = [regex]::Replace($text, '--models-max\s+\d+', ('--models-max ' + $limit))
    if ($updated -eq $text) { return $false }
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    $backup = $batFile + '.backup-' + $stamp + '.bak'
    $temp = $batFile + '.tmp-' + $stamp
    Copy-Item -LiteralPath $batFile -Destination $backup -ErrorAction Stop
    try {
        [IO.File]::WriteAllText($temp, $updated, [Text.ASCIIEncoding]::new())
        [IO.File]::Replace($temp, $batFile, [NullString]::Value)
    } catch {
        Copy-Item -LiteralPath $backup -Destination $batFile -Force -ErrorAction SilentlyContinue
        throw "llama-start.bat update failed; original restored. $($_.Exception.Message)"
    } finally {
        Remove-Item -LiteralPath $temp -Force -ErrorAction SilentlyContinue
    }
    return $true
}

function Get-PaiestaConfigJournalPath { return (Join-Path $root 'control\config-journal.json') }

# One journaled transaction for every config write (models.ini, opencode.json,
# llama-start.bat, model-limit.txt). Stages all content, backs up, records a
# recovery journal, then replaces each file. If the process is interrupted
# mid-write, Repair-PaiestaConfigJournal restores the complete previous set on
# the next start.
function Invoke-PaiestaConfigTransaction {
    param([Parameter(Mandatory)][object[]]$Writes)
    if (!$Writes.Count) { throw 'Config transaction: nothing to write.' }
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    $journal = Get-PaiestaConfigJournalPath
    $entries = @()
    foreach ($w in $Writes) {
        if ([string]::IsNullOrWhiteSpace($w.Path)) { throw 'Config transaction: missing target path.' }
        $dir = Split-Path -Parent $w.Path
        if (!(Test-Path -LiteralPath $dir)) { throw "Config transaction: target folder missing: $dir" }
        $exists = Test-Path -LiteralPath $w.Path
        $entries += @{
            path   = $w.Path
            exists = $exists
            backup = $(if ($exists) { $w.Path + '.backup-' + $stamp + '.bak' } else { $null })
            temp   = $w.Path + '.tmp-' + $stamp
        }
    }
    $journalDir = Split-Path -Parent $journal
    if (!(Test-Path -LiteralPath $journalDir)) { New-Item -ItemType Directory -Force -Path $journalDir | Out-Null }
    [IO.File]::WriteAllText($journal, (@{ stamp = $stamp; entries = $entries } | ConvertTo-Json -Depth 6), [Text.UTF8Encoding]::new($false))
    try {
        for ($i = 0; $i -lt $Writes.Count; $i++) {
            if ($entries[$i].exists) { Copy-Item -LiteralPath $entries[$i].path -Destination $entries[$i].backup -ErrorAction Stop }
            [IO.File]::WriteAllText($entries[$i].temp, [string]$Writes[$i].Content, $Writes[$i].Encoding)
        }
        for ($i = 0; $i -lt $Writes.Count; $i++) {
            if ($entries[$i].exists) { [IO.File]::Replace($entries[$i].temp, $entries[$i].path, [NullString]::Value) }
            else { Move-Item -LiteralPath $entries[$i].temp -Destination $entries[$i].path -Force }
        }
        Remove-Item -LiteralPath $journal -Force -ErrorAction SilentlyContinue
        return $entries
    } catch {
        Repair-PaiestaConfigJournal
        throw "Config update failed; original files were restored. $($_.Exception.Message)"
    } finally {
        foreach ($e in $entries) { Remove-Item -LiteralPath $e.temp -Force -ErrorAction SilentlyContinue }
    }
}

function Repair-PaiestaConfigJournal {
    $journal = Get-PaiestaConfigJournalPath
    if (!(Test-Path -LiteralPath $journal)) { return $false }
    $restored = 0
    try {
        $data = Get-Content -LiteralPath $journal -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($e in @($data.entries)) {
            if ($e.backup -and (Test-Path -LiteralPath $e.backup)) {
                Copy-Item -LiteralPath $e.backup -Destination $e.path -Force -ErrorAction Stop
                $restored++
            } elseif (!$e.exists -and (Test-Path -LiteralPath $e.path)) {
                Remove-Item -LiteralPath $e.path -Force -ErrorAction SilentlyContinue
                $restored++
            }
        }
    } catch {
        Log "Config journal recovery failed: $($_.Exception.Message)"
    } finally {
        Remove-Item -LiteralPath $journal -Force -ErrorAction SilentlyContinue
    }
    if ($restored -gt 0) { Log "Config journal recovered $restored file(s) from an interrupted write." }
    return ($restored -gt 0)
}

function Set-PaiestaModelLimit([int]$Limit) {
    if ($Limit -lt 1 -or $Limit -gt 3) { throw 'Max models must be between 1 and 3.' }
    if ((Owned $services[0]) -or (PortBusy $services[0])) { throw 'Stop llama Router before changing max models.' }
    $limitFile = Join-Path $root 'control\model-limit.txt'
    $batFile = Join-Path $root 'llama-start.bat'
    if (!(Test-Path -LiteralPath $batFile)) { throw 'llama-start.bat not found; cannot verify launcher sync.' }
    $batText = Get-Content -LiteralPath $batFile -Raw -Encoding UTF8
    if ($batText -notmatch '--models-max\s+\d+') { throw 'llama-start.bat does not contain --models-max; refusing to guess where to write it.' }
    $batUpdated = [regex]::Replace($batText, '--models-max\s+\d+', ('--models-max ' + $Limit))
    $writes = @(
        @{ Path = $limitFile; Content = [string]$Limit; Encoding = [Text.ASCIIEncoding]::new() },
        @{ Path = $batFile; Content = $batUpdated; Encoding = [Text.ASCIIEncoding]::new() }
    )
    Invoke-PaiestaConfigTransaction -Writes $writes | Out-Null
    Log "Max models saved: $Limit (model-limit.txt and llama-start.bat --models-max updated together)."
}

function Set-PaiestaModelConfig {
    param(
        [Parameter(Mandatory)][string]$Name,
        [switch]$IsNew,
        [string]$ModelPath,
        [Parameter(Mandatory)][int]$CtxSize,
        [Parameter(Mandatory)][int]$Ngl,
        [Parameter(Mandatory)][int]$Threads,
        [bool]$LoadOnStartup,
        [bool]$ToolsCapable,
        [Parameter(Mandatory)][int]$OutputLimit,
        [string]$Mmproj = '',
        [bool]$VisionEnabled = $false
    )
    if ((Owned $services[0]) -or (PortBusy $services[0])) { throw 'Stop llama Router before changing model settings.' }
    if ($Name -notmatch '^[A-Za-z0-9._-]+$') { throw 'Model name may only contain letters, digits, dot, underscore and hyphen.' }
    if ($CtxSize -lt 1024 -or $CtxSize -gt 262144) { throw 'Context must be between 1024 and 262144.' }
    if ($Ngl -lt 0 -or $Ngl -gt 999) { throw 'GPU layers (ngl) must be between 0 and 999.' }
    if ($Threads -lt 1 -or $Threads -gt 256) { throw 'Threads must be between 1 and 256.' }
    if ($OutputLimit -lt 1 -or $OutputLimit -gt $CtxSize) { throw 'Output limit must be between 1 and the context size.' }
    if ($IsNew -and [string]::IsNullOrWhiteSpace($ModelPath)) { throw 'A new model requires a file path.' }

    $iniFile = Join-Path $root 'models\models.ini'
    $configFile = Join-Path $root 'opencode.json'
    if (!(Test-Path -LiteralPath $iniFile)) { throw 'models.ini not found.' }
    if (!(Test-Path -LiteralPath $configFile)) { throw 'opencode.json not found.' }

    # ---- Stage 1: compute every change in memory; write nothing yet. ----
    $iniLines = [Collections.Generic.List[string]]::new([IO.File]::ReadAllLines($iniFile))
    $section = Find-IniSection $iniLines $Name
    if ($IsNew -and $section) { throw "Model already present in models.ini: $Name" }
    if (!$IsNew -and !$section) { throw "Model not found in models.ini: $Name" }

    if ($IsNew) {
        if ($iniLines.Count -gt 0 -and $iniLines[$iniLines.Count - 1] -ne '') { $iniLines.Add('') }
        $iniLines.Add("[$Name]")
        $iniLines.Add("model = $ModelPath")
        $iniLines.Add("ctx-size = $CtxSize")
        $iniLines.Add("ngl = $Ngl")
        $iniLines.Add("threads = $Threads")
        if ($LoadOnStartup) { $iniLines.Add('load-on-startup = 1') }
        if ($VisionEnabled -and $Mmproj) { $iniLines.Add("mmproj = $Mmproj") }
    } else {
        $s = $section.Start; $e = $section.End
        $e = Set-IniKey $iniLines $s $e 'ctx-size' $CtxSize
        $e = Set-IniKey $iniLines $s $e 'ngl' $Ngl
        $e = Set-IniKey $iniLines $s $e 'threads' $Threads
        $e = Set-IniKey $iniLines $s $e 'load-on-startup' $(if ($LoadOnStartup) { '1' } else { $null })
        $e = Set-IniKey $iniLines $s $e 'mmproj' $(if ($VisionEnabled -and $Mmproj) { $Mmproj } else { $null })
    }
    if ($LoadOnStartup) {
        # Exactly one model may auto-load: clear load-on-startup from every other section.
        $cur = ''
        for ($i = 0; $i -lt $iniLines.Count; $i++) {
            if ($iniLines[$i] -match '^\s*\[([^\]]+)\]') { $cur = $Matches[1]; continue }
            if ($cur -and $cur -cne $Name -and $iniLines[$i] -match '^\s*load-on-startup\s*=') { $iniLines.RemoveAt($i); $i-- }
        }
    }

    $cfg = Get-Content -LiteralPath $configFile -Raw -Encoding UTF8 | ConvertFrom-Json
    if (!$cfg.providers -or !$cfg.providers.'paiesta-local' -or !$cfg.providers.'paiesta-local'.models) {
        throw 'Paiesta local model provider is missing from opencode.json.'
    }
    $catalog = $cfg.providers.'paiesta-local'.models
    $existingProp = $catalog.PSObject.Properties[$Name]
    if ($IsNew) {
        if ($existingProp) { throw "Model already present in opencode.json: $Name" }
        $inputList = if ($VisionEnabled -and $Mmproj) { @('text','image') } else { @('text') }
        $entry = [pscustomobject]@{
            name = $Name
            capabilities = [pscustomobject]@{ tools = [bool]$ToolsCapable; input = $inputList; output = @('text') }
            limit = [pscustomobject]@{ context = $CtxSize; output = $OutputLimit }
        }
        $catalog | Add-Member -NotePropertyName $Name -NotePropertyValue $entry
    } else {
        if (!$existingProp) { throw "Model missing from opencode.json: $Name" }
        $existingProp.Value.capabilities.tools = [bool]$ToolsCapable
        $existingProp.Value.limit.context = $CtxSize
        $existingProp.Value.limit.output = $OutputLimit
        $inputList = if ($VisionEnabled -and $Mmproj) { @('text','image') } else { @('text') }
        if ($existingProp.Value.capabilities.PSObject.Properties['input']) {
            $existingProp.Value.capabilities.input = $inputList
        } else {
            $existingProp.Value.capabilities | Add-Member -NotePropertyName input -NotePropertyValue $inputList
        }
    }

    # After a model-free install the agent default can still point at a template
    # entry whose file is missing; keep it on a validated model.
    $inventoryNow = @(Get-PaiestaModelInventory)
    if ($IsNew) { $inventoryNow = @($inventoryNow + $Name) }
    $currentId = ([string]$cfg.model) -replace '^paiesta-local/', ''
    if ($currentId -notin $inventoryNow) { $cfg.model = 'paiesta-local/' + $Name }

    $batFile = Join-Path $root 'llama-start.bat'
    if (!(Test-Path -LiteralPath $batFile)) { throw 'llama-start.bat not found; cannot verify launcher sync.' }
    $limit = GetModelLimit
    $batText = Get-Content -LiteralPath $batFile -Raw -Encoding UTF8
    if ($batText -notmatch '--models-max\s+\d+') { throw 'llama-start.bat does not contain --models-max; refusing to guess where to write it.' }
    $batUpdated = [regex]::Replace($batText, '--models-max\s+\d+', ('--models-max ' + $limit))

    # ---- Stage 2: everything above succeeded; now write all three, or none. ----
    $utf8 = [Text.UTF8Encoding]::new($false)
    $jsonText = ConvertTo-Json -InputObject $cfg -Depth 100
    $writes = @(
        @{ Path = $iniFile; Content = (($iniLines -join [Environment]::NewLine) + [Environment]::NewLine); Encoding = $utf8 },
        @{ Path = $configFile; Content = ($jsonText + [Environment]::NewLine); Encoding = $utf8 },
        @{ Path = $batFile; Content = $batUpdated; Encoding = [Text.ASCIIEncoding]::new() }
    )
    $entries = Invoke-PaiestaConfigTransaction -Writes $writes
    $iniBackup = $entries[0].backup; $jsonBackup = $entries[1].backup; $batBackup = $entries[2].backup
    Log "Model '$Name' saved across models.ini, opencode.json and llama-start.bat (--models-max $limit). Restart Router and Agent to apply. Backups: $iniBackup ; $jsonBackup ; $batBackup"
    if (Get-Command Sync-PaiestaInstallationSnapshot -ErrorAction SilentlyContinue) { Sync-PaiestaInstallationSnapshot }
}

# ---- Vision / mmproj management (Paiesta 2.0.0, roadmap stage 6) ----
# A vision-capable model (Gemma 4, Bonsai) needs an image projector (mmproj).
# The settings page shows whether it is downloaded, offers a download button,
# and a checkbox that enables/disables it. Disabling removes the mmproj key so
# the router restarts without the projector and frees memory.

function Get-PaiestaModelCompatibility {
    $path = Join-Path $root 'models\model-compatibility.json'
    if (!(Test-Path -LiteralPath $path)) { return $null }
    try { return (Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json) } catch { return $null }
}

function Get-PaiestaModelVision {
    param([Parameter(Mandatory)][string]$Name)
    $iniFile = Join-Path $root 'models\models.ini'
    $lines = [Collections.Generic.List[string]]::new([IO.File]::ReadAllLines($iniFile))
    $section = Find-IniSection $lines $Name
    if (!$section) { throw "Model not found in models.ini: $Name" }
    $declared = ''
    for ($i = $section.Start + 1; $i -lt $section.End; $i++) {
        if ($lines[$i] -match '^\s*mmproj\s*=\s*(.+?)\s*$') { $declared = $Matches[1] }
    }
    $compat = Get-PaiestaModelCompatibility
    $entry = $null
    if ($compat -and $compat.models -and $compat.models.PSObject.Properties[$Name]) {
        $entry = $compat.models.PSObject.Properties[$Name].Value
    }
    $visionCapable = $false; $expected = ''; $repo = ''
    if ($entry) {
        $visionCapable = [bool]$entry.vision
        $expected = [string]$entry.mmproj
        $repo = [string]$entry.repo
    }
    if ($expected) {
        $modelsDir = Join-Path $root 'models'
        $expected = $expected.Replace('__PAYESTA_MODELS___JSON', $modelsDir).Replace('__PAYESTA_MODELS__', $modelsDir)
    }
    $exists = ($declared -and (Test-Path -LiteralPath $declared -PathType Leaf))
    $enabled = [bool]($declared -and $exists)
    $expectedExists = [bool]($expected -and (Test-Path -LiteralPath $expected -PathType Leaf))
    $status = if ($enabled) { 'enabled' } elseif ($declared) { 'missing' } elseif ($visionCapable -and $expectedExists) { 'disabled' } elseif ($visionCapable) { 'not_downloaded' } else { 'not_supported' }
    return @{
        Name = $Name; VisionCapable = $visionCapable; Declared = $declared
        Mmproj = $(if ($declared) { $declared } else { $expected })
        Exists = [bool]$exists; Enabled = $enabled; Status = $status
        Repo = $repo; Expected = $expected
    }
}

function Set-PaiestaModelVision {
    param([Parameter(Mandatory)][string]$Name, [Parameter(Mandatory)][bool]$Enable, [string]$Mmproj = '')
    $cur = Get-PaiestaModelCurrentSettings $Name
    $vision = Get-PaiestaModelVision $Name
    $path = if ($Mmproj) { $Mmproj } elseif ($vision.Declared) { $vision.Declared } else { $vision.Expected }
    if ($Enable -and (!$path -or !(Test-Path -LiteralPath $path -PathType Leaf))) {
        throw "Vision file not found; download the mmproj first. Expected: $path"
    }
    Set-PaiestaModelConfig -Name $Name -CtxSize ([int]$cur.CtxSize) -Ngl ([int]$cur.Ngl) `
        -Threads ([int]$cur.Threads) -LoadOnStartup ([bool]$cur.LoadOnStartup) `
        -ToolsCapable ([bool]$cur.ToolsCapable) -OutputLimit ([int]$cur.OutputLimit) `
        -Mmproj $path -VisionEnabled $Enable
    return (Get-PaiestaModelVision $Name)
}

function Add-PaiestaModelMmproj {
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][string]$Repo,
        [Parameter(Mandatory)][string]$File,
        [string]$Revision = '', [long]$Size = 0, [string]$Sha256 = '', [string]$CacheDir = ''
    )
    if (!$CacheDir) { $CacheDir = Join-Path $root ('models\' + ($Repo -replace '/','\')) }
    $py = Join-Path $root '.venv-mcp1\Scripts\python.exe'
    $script = Join-Path $PSScriptRoot 'model_ops.py'
    if (!(Test-Path -LiteralPath $py)) { throw 'Python runtime not found: .venv-mcp1' }
    $cmdArgs = @('download', $Repo, $File, $CacheDir)
    if ($Revision) { $cmdArgs += @('--revision', $Revision) }
    if ($Size -gt 0) { $cmdArgs += @('--size', [string]$Size) }
    if ($Sha256) { $cmdArgs += @('--sha256', $Sha256) }
    $raw = & $py $script @cmdArgs 2>&1
    if ($LASTEXITCODE -ne 0) { throw ('mmproj download failed: ' + (($raw | ForEach-Object { [string]$_ }) -join ' ')) }
    $result = ((($raw | ForEach-Object { [string]$_ }) -join "`n") | ConvertFrom-Json)
    return [string]$result.path
}

function Install-PaiestaModelMmproj {
    param([Parameter(Mandatory)][string]$Name)
    $vision = Get-PaiestaModelVision $Name
    if (!$vision.VisionCapable) { throw "Model $Name is not declared vision-capable in model-compatibility.json." }
    if (!$vision.Repo) { throw "No Hugging Face repo is recorded for $Name; set it in model-compatibility.json." }
    $py = Join-Path $root '.venv-mcp1\Scripts\python.exe'
    $script = Join-Path $PSScriptRoot 'model_ops.py'
    $listing = & $py $script 'list-mmproj' $vision.Repo 2>&1
    if ($LASTEXITCODE -ne 0) { throw ('mmproj listing failed: ' + (($listing | ForEach-Object { [string]$_ }) -join ' ')) }
    $data = ((($listing | ForEach-Object { [string]$_ }) -join "`n") | ConvertFrom-Json)
    $wanted = Split-Path -Leaf $vision.Expected
    $match = $data.files | Where-Object { (Split-Path -Leaf $_.file) -eq $wanted } | Select-Object -First 1
    if (!$match) { $match = $data.files | Select-Object -First 1 }
    if (!$match) { throw "No mmproj file found in $($vision.Repo)." }
    $path = Add-PaiestaModelMmproj -Name $Name -Repo $vision.Repo -File $match.file `
        -Revision $data.revision -Size ([long]$match.bytes) -Sha256 ([string]$match.sha256)
    return (Set-PaiestaModelVision -Name $Name -Enable $true -Mmproj $path)
}
