param(
    [string]$Root=(Split-Path $PSScriptRoot -Parent),
    [ValidateSet('Auto','Desktop','Web')][string]$Mode='Auto'
)
$ErrorActionPreference='Stop'

function Get-DesktopPath {
    $candidates=@(
        (Join-Path $env:LOCALAPPDATA 'Programs\ai.opencode.desktop\OpenCode.exe'),
        (Join-Path $env:ProgramFiles 'ai.opencode.desktop\OpenCode.exe'),
        (Join-Path $env:ProgramFiles 'OpenCode\OpenCode.exe')
    )
    $programFilesX86=[Environment]::GetEnvironmentVariable('ProgramFiles(x86)');if($programFilesX86){$candidates+=Join-Path $programFilesX86 'OpenCode\OpenCode.exe'}
    foreach($candidate in $candidates){if($candidate -and (Test-Path -LiteralPath $candidate)){return $candidate}}
    # Do not resolve OpenCode.exe through PATH here: Windows command lookup is case-insensitive,
    # so it can resolve the CLI binary opencode.exe and incorrectly launch its TUI as Desktop.
    return $null
}
function Get-CliPath {
    $candidates=@(
        (Join-Path $env:LOCALAPPDATA 'Programs\OpenCode\opencode.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\opencode\opencode.exe'),
        (Join-Path $env:USERPROFILE 'scoop\shims\opencode.exe')
    )
    foreach($candidate in $candidates){if($candidate -and (Test-Path -LiteralPath $candidate)){return $candidate}}
    $cmd=Get-Command 'opencode.exe' -ErrorAction SilentlyContinue
    if(!$cmd){$cmd=Get-Command 'opencode' -ErrorAction SilentlyContinue}
    if($cmd -and $cmd.Source -and (Test-Path -LiteralPath $cmd.Source)){return $cmd.Source}
    return $null
}
function Get-FreeLoopbackPort {
    $listener=[Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
    try{$listener.Start();return ([Net.IPEndPoint]$listener.LocalEndpoint).Port}finally{$listener.Stop()}
}
function New-WebPassword {
    $bytes=New-Object byte[] 32
    $rng=[Security.Cryptography.RandomNumberGenerator]::Create()
    try{$rng.GetBytes($bytes)}finally{$rng.Dispose()}
    return ([Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+','-').Replace('/','_'))
}
function Set-AgentEnvironment($config,$profile) {
    $vars=@{
        OPENCODE_CONFIG=$config
        OPENCODE_CONFIG_DIR=(Join-Path $Root '.opencode')
        OPENCODE_CONFIG_CONTENT=$null
        XDG_CONFIG_HOME=(Join-Path $profile 'config')
        XDG_DATA_HOME=(Join-Path $profile 'data')
        XDG_CACHE_HOME=(Join-Path $profile 'cache')
        XDG_STATE_HOME=(Join-Path $profile 'state')
    }
    foreach($key in 'XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_CACHE_HOME','XDG_STATE_HOME'){
        [void](New-Item -ItemType Directory -Force -Path $vars[$key])
    }
    return $vars
}
function Start-DesktopAgent([string]$Exe,[string]$Config,[string]$Profile) {
    $vars=Set-AgentEnvironment $Config $Profile
    $old=@{}
    try{
        foreach($key in $vars.Keys){$old[$key]=[Environment]::GetEnvironmentVariable($key,'Process');[Environment]::SetEnvironmentVariable($key,$vars[$key],'Process')}
        $started=[DateTime]::UtcNow
        $p=Start-Process -FilePath $Exe -WorkingDirectory $Root -PassThru
        Start-Sleep -Milliseconds 900
        if($p.HasExited -and !(Get-CimInstance Win32_Process -Filter "Name='OpenCode.exe'" -ErrorAction SilentlyContinue)){
            throw 'OpenCode Desktop exited during startup.'
        }
        $record=Get-CimInstance Win32_Process -Filter ("ProcessId="+$p.Id) -ErrorAction SilentlyContinue
        $created=if($record){$record.CreationDate.ToUniversalTime().Ticks.ToString()}else{'0'}
        return @{pid=$p.Id;created=$created;exe=$Exe;processName='OpenCode.exe';mode='Desktop';launchUtc=$started.ToString('o');children=@();url=$null;passwordProtected=$null;port=$null}
    }finally{foreach($key in $old.Keys){[Environment]::SetEnvironmentVariable($key,$old[$key],'Process')}}
}
function Start-WebAgent([string]$Exe,[string]$Config,[string]$Profile) {
    $vars=Set-AgentEnvironment $Config $Profile
    $port=Get-FreeLoopbackPort
    $password=New-WebPassword
    $vars['OPENCODE_PASSWORD']=$password
    $old=@{}
    $logs=Join-Path $Root 'logs'
    [void](New-Item -ItemType Directory -Force -Path $logs)
    $stamp=Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    $err=Join-Path $logs "OpenCode-Web-$stamp.err.log"
    try{
        foreach($key in $vars.Keys){$old[$key]=[Environment]::GetEnvironmentVariable($key,'Process');[Environment]::SetEnvironmentVariable($key,$vars[$key],'Process')}
        $started=[DateTime]::UtcNow
        $p=Start-Process -FilePath $Exe -ArgumentList @('serve','--hostname','127.0.0.1','--port',[string]$port) -WorkingDirectory $Root -WindowStyle Hidden -RedirectStandardOutput 'NUL' -RedirectStandardError $err -PassThru
        $deadline=(Get-Date).AddSeconds(20)
        $ready=$false
        do{
            Start-Sleep -Milliseconds 350
            if($p.HasExited){$details='';if(Test-Path $err){$details=Get-Content $err -Raw -ErrorAction SilentlyContinue};throw "OpenCode CLI server exited during startup. $details"}
            $tcp=New-Object Net.Sockets.TcpClient
            try{$ar=$tcp.BeginConnect('127.0.0.1',$port,$null,$null);if($ar.AsyncWaitHandle.WaitOne(250)){$tcp.EndConnect($ar);$ready=$true}}catch{}finally{$tcp.Dispose()}
        }while(!$ready -and (Get-Date) -lt $deadline)
        if(!$ready){throw "OpenCode CLI did not listen on 127.0.0.1:$port within 20 seconds."}
        $record=Get-CimInstance Win32_Process -Filter ("ProcessId="+$p.Id) -ErrorAction SilentlyContinue
        $created=if($record){$record.CreationDate.ToUniversalTime().Ticks.ToString()}else{'0'}
        Start-Sleep -Milliseconds 300
        $protected=(ConvertTo-SecureString $password -AsPlainText -Force | ConvertFrom-SecureString)
        return @{pid=$p.Id;created=$created;exe=$Exe;processName='opencode.exe';mode='Web';launchUtc=$started.ToString('o');children=@();url=("http://127.0.0.1:{0}/" -f $port);passwordProtected=$protected;port=$port;stderr=$err}
    }finally{foreach($key in $old.Keys){[Environment]::SetEnvironmentVariable($key,$old[$key],'Process')}}
}
try {
    $Root=[IO.Path]::GetFullPath($Root)
    if (Test-Path (Join-Path $Root 'INSTALL-INCOMPLETE')) {throw 'Installation incomplete.'}
    $config=Join-Path $Root 'opencode.json'
    if(!(Test-Path -LiteralPath $config)){throw 'Paiesta opencode.json not found.'}
    $cfg=Get-Content -LiteralPath $config -Raw -Encoding UTF8 | ConvertFrom-Json
    if(!$cfg.mcp.servers -or !$cfg.providers.'paiesta-local'){throw 'Missing Paiesta project configuration.'}
    foreach($entry in $cfg.mcp.servers.PSObject.Properties){
        $s=$entry.Value
        if($s.type -eq 'local'){
            $parts=@($s.command)
            if($parts.Count -lt 2){throw "Invalid local MCP command: $($entry.Name)"}
            foreach($part in $parts[0..1]){
                if(!$part -or !([IO.Path]::GetFullPath([string]$part).StartsWith($Root.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase))){throw "Local MCP outside Paiesta: $($entry.Name)"}
            }
        }
    }
    $active=@(Get-CimInstance Win32_Process -ErrorAction Stop|Where-Object {$_.Name -in @('OpenCode.exe','opencode-cli.exe','opencode.exe')})
    if($active.Count){throw 'An OpenCode process is already running. Stop it from Paiesta Control Center or close it manually first.'}
    $profile=Join-Path $Root 'opencode-profile'
    $desktop=Get-DesktopPath
    $cli=Get-CliPath
    $selected=$Mode
    if($selected -eq 'Auto'){
        if($desktop){$selected='Desktop'}else{$selected='Web'}
    }
    $record=$null
    if($selected -eq 'Desktop'){
        if(!$desktop){if($Mode -eq 'Auto' -and $cli){$selected='Web'}else{throw 'OpenCode Desktop is not installed.'}}
        else{
            try{$record=Start-DesktopAgent $desktop $config $profile}
            catch{
                if($Mode -eq 'Auto' -and $cli){$stillRunning=@(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue|Where-Object {$_.Name -in @('OpenCode.exe','opencode-cli.exe','opencode.exe')});if($stillRunning.Count){throw 'Desktop startup failed but an OpenCode process remains. Refusing to launch a second agent.'};Write-Warning ("Desktop startup failed; falling back to CLI Web. "+$_.Exception.Message);$selected='Web'}
                else{throw}
            }
        }
    }
    if($selected -eq 'Web'){
        if(!$cli){throw 'OpenCode CLI not found. Install the standalone CLI or select Desktop mode.'}
        $record=Start-WebAgent $cli $config $profile
    }
    if(!$record){throw 'OpenCode did not produce a process record.'}
    [void](New-Item -ItemType Directory -Force -Path (Join-Path $Root 'logs'))
    $record | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $Root 'logs\agent-owner.json') -Encoding UTF8
    if($record.mode -eq 'Web'){
        $securePassword=ConvertTo-SecureString -String $record.passwordProtected
        $plain=([System.Net.NetworkCredential]::new('',$securePassword)).Password
        $message="OpenCode Web is running locally.`r`n`r`nURL: $($record.url)`r`nUsername: opencode`r`nPassword: $plain`r`n`r`nThe browser will ask for these credentials. The server listens only on this PC (127.0.0.1)."
        Add-Type -AssemblyName System.Windows.Forms
        [void][Windows.Forms.MessageBox]::Show($message,'Paiesta - OpenCode Web','OK','Information')
        Start-Process $record.url
        Write-Host "OpenCode CLI Web started, PID $($record.pid), port $($record.port)."
    }else{
        Write-Host "OpenCode Desktop launch requested, PID $($record.pid). Choose project: $Root"
    }
}catch{throw}
