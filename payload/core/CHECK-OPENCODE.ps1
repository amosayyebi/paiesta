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
Write-Host "Desktop backend(s): $($backendIds -join ', ')"
Write-Host "QAD configured: $qad"
Write-Host "Expected QAD:   $wanted"
Write-Host "Missing Paiesta tools: $($missing -join ', ')"
Write-Host "Other Payesta MCP processes detected: $($foreign.Count)"
if($backendIds.Count -eq 1 -and !$missing.Count -and !$foreign.Count -and $qad -ieq $wanted -and (Test-Path -LiteralPath $wanted)){
    Write-Host 'PASS: Process paths and configured QAD match Paiesta. Actual agent tool calls still need testing.' -ForegroundColor Green
}else{Write-Warning 'NOT VERIFIED: Do not run write tests until the other MCP processes are explained and Paiesta paths match.';exit 2}
