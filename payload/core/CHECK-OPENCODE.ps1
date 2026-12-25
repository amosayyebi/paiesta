$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')
$prefix=$root+'\'
$all=@(Get-CimInstance Win32_Process)
$backs=@($all|Where-Object {$_.Name -ieq 'opencode-cli.exe' -and $_.CommandLine -match '\bserve\b'})
$backendIds=@($backs|ForEach-Object {[int]$_.ProcessId})
$desc=@{};foreach($id in $backendIds){$desc[$id]=$true}
do{$changed=$false;foreach($p in $all){if($desc.ContainsKey([int]$p.ParentProcessId) -and !$desc.ContainsKey([int]$p.ProcessId)){$desc[[int]$p.ProcessId]=$true;$changed=$true}}}while($changed)
$expected=@('general.py','qad.py','office.py','searxng_mcp.py','user_documents.py','scheduler_mcp.py')
$found=@{};$foreign=@()
foreach($p in $all){
    if($p.Name -notmatch '^python(w)?\.exe$' -or !$p.CommandLine){continue}
    $line=$p.CommandLine -replace '\\','/'
    if($line -notmatch '(?i)/mcp/(general\.py|qad\.py|office\.py|searxng_mcp\.py|user_documents\.py|scheduler_mcp\.py|mizito-gateway/gateway\.py|mizito-connector/[^ ]*)'){continue}
    $name=$Matches[1]
    $inside=($p.CommandLine.IndexOf($prefix+'mcp\',[StringComparison]::OrdinalIgnoreCase) -ge 0)
    if($inside -and $desc.ContainsKey([int]$p.ProcessId)){$found[$name]=$true}
    if(!$inside){$foreign+=$p}
    Write-Host ('{0,-6} PID {1,-6} parent {2,-6} {3}' -f $(if($inside){'Paiesta'}else{'OTHER'}),$p.ProcessId,$p.ParentProcessId,$name)
}
$cfg=Get-Content (Join-Path $root 'opencode.json') -Raw -Encoding UTF8|ConvertFrom-Json
$qad=$cfg.mcp.servers.'qad-memory'.environment.PAYESTA_QAD_DB
$wanted=Join-Path $root 'data\qad.sqlite'
$missing=@($expected|Where-Object {!$found.ContainsKey($_)})
# Shell connection: the shell must expose Paiesta's tools directly (Code Mode
# off), keep the catalog inside a session profile, and use a tool-capable model.
$codeModeOn=@($cfg.mcp.servers.PSObject.Properties|Where-Object {$_.Value.codemode -eq $true}|ForEach-Object {$_.Name})
$noProfile=@($cfg.mcp.servers.PSObject.Properties|Where-Object {!$_.Value.environment.PAIESTA_TOOL_PROFILE}|ForEach-Object {$_.Name})
$profiles=@{}
$tp=Join-Path $root 'mcp\tool-profiles.json'
if(Test-Path -LiteralPath $tp){$profiles=(Get-Content -LiteralPath $tp -Raw -Encoding UTF8|ConvertFrom-Json).profiles}
$badProfile=@($cfg.mcp.servers.PSObject.Properties|Where-Object {$_.Value.environment.PAIESTA_TOOL_PROFILE -and -not $profiles.PSObject.Properties[$_.Value.environment.PAIESTA_TOOL_PROFILE]}|ForEach-Object {$_.Name})
$defaultModel=($cfg.model -replace '^paiesta-local/','')
$modelEntry=$cfg.providers.'paiesta-local'.models.$defaultModel
$toolsCapable=[bool]($modelEntry -and $modelEntry.capabilities.tools -eq $true)
Write-Host "Desktop backend(s): $($backendIds -join ', ')"
Write-Host "QAD configured: $qad"
Write-Host "Expected QAD:   $wanted"
Write-Host "Missing Paiesta tools: $($missing -join ', ')"
Write-Host "Other Paiesta MCP processes detected: $($foreign.Count)"
Write-Host "Code Mode servers (tools hidden): $($codeModeOn -join ', ')"
Write-Host "Servers without a tool profile: $($noProfile -join ', ')"
Write-Host "Servers with an unknown profile: $($badProfile -join ', ')"
Write-Host "Default model: $defaultModel (tools=$toolsCapable)"
if($backendIds.Count -eq 1 -and !$missing.Count -and !$foreign.Count -and $qad -ieq $wanted -and (Test-Path -LiteralPath $wanted) -and !$codeModeOn.Count -and !$noProfile.Count -and !$badProfile.Count -and $toolsCapable){
    Write-Host 'PASS: Process paths, configured QAD and the shell connection match Paiesta. Actual agent tool calls still need testing.' -ForegroundColor Green
}else{Write-Warning 'NOT VERIFIED: Do not run write tests until the other MCP processes are explained, Paiesta paths match, and the shell connection is clean (Code Mode off, tool profile set, tool-capable default model).';exit 2}
