param([string]$Root=(Split-Path $PSScriptRoot -Parent))
$ErrorActionPreference='Stop'
try {
    $Root=[IO.Path]::GetFullPath($Root)
    if (Test-Path (Join-Path $Root 'INSTALL-INCOMPLETE')) {throw 'Installation incomplete.'}
    $active=@(Get-CimInstance Win32_Process -Filter "Name='OpenCode.exe' OR Name='opencode-cli.exe' OR Name='opencode.exe'" -ErrorAction Stop)
    if($active.Count){throw 'Close ALL OpenCode Desktop windows and its background backend first. No existing process will be stopped automatically.'}
    $config=Join-Path $Root 'opencode.json'
    $cfg=Get-Content -LiteralPath $config -Raw -Encoding UTF8 | ConvertFrom-Json
    if(!$cfg.mcp.servers -or !$cfg.providers.'paiesta-local'){throw 'Missing Paiesta project configuration.'}
    foreach($entry in $cfg.mcp.servers.PSObject.Properties){
        $s=$entry.Value
        if($s.type -eq 'local'){
            foreach($part in @($s.command)[0..1]){
                if(!$part -or !([IO.Path]::GetFullPath([string]$part).StartsWith($Root.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase))){throw "Local MCP outside Paiesta: $($entry.Name)"}
            }
        }
    }
    $exe=Join-Path $env:LOCALAPPDATA 'Programs\ai.opencode.desktop\OpenCode.exe'
    if(!(Test-Path -LiteralPath $exe)){
        $choices=@((Join-Path $env:ProgramFiles 'ai.opencode.desktop\OpenCode.exe'),(Join-Path $env:ProgramFiles 'OpenCode\OpenCode.exe'))
        $exe=$choices|Where-Object {Test-Path -LiteralPath $_}|Select-Object -First 1
    }
    if(!$exe){throw 'OpenCode Desktop not found. Install the desktop application from its official website.'}
    $profile=Join-Path $Root 'opencode-profile'
    $vars=@{OPENCODE_CONFIG=$config; OPENCODE_CONFIG_DIR=(Join-Path $Root '.opencode'); OPENCODE_CONFIG_CONTENT=$null; XDG_CONFIG_HOME=(Join-Path $profile 'config'); XDG_DATA_HOME=(Join-Path $profile 'data'); XDG_CACHE_HOME=(Join-Path $profile 'cache'); XDG_STATE_HOME=(Join-Path $profile 'state')}
    foreach($key in 'XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_CACHE_HOME','XDG_STATE_HOME'){[void](New-Item -ItemType Directory -Force -Path $vars[$key])}
    $old=@{}
    try{
        foreach($key in $vars.Keys){$old[$key]=[Environment]::GetEnvironmentVariable($key,'Process');[Environment]::SetEnvironmentVariable($key,$vars[$key],'Process')}
        $started=[DateTime]::UtcNow
        $p=Start-Process -FilePath $exe -WorkingDirectory $Root -PassThru
        $record=Get-CimInstance Win32_Process -Filter ("ProcessId="+$p.Id) -ErrorAction Stop
        [void](New-Item -ItemType Directory -Force -Path (Join-Path $Root 'logs'))
        $created=if($record){$record.CreationDate.ToUniversalTime().Ticks.ToString()}else{'0'}
        @{pid=$p.Id;created=$created;exe=$exe;launchUtc=$started.ToString('o');children=@()} | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $Root 'logs\agent-owner.json') -Encoding UTF8
        Write-Host "OpenCode Desktop launch requested, PID $($p.Id). Choose project: $Root"
        Write-Host 'Profile isolation is not yet verified. Run CHECK-OPENCODE.ps1 after opening the project.'
    }finally{foreach($key in $old.Keys){[Environment]::SetEnvironmentVariable($key,$old[$key],'Process')}}
}catch{throw}
