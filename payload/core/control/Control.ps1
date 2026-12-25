$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$root=Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'Check-Model.ps1')
. (Join-Path $PSScriptRoot 'Manager.ps1')
. (Join-Path $PSScriptRoot 'Theme.ps1')
. (Join-Path $PSScriptRoot 'ModelSettings.ps1')
. (Join-Path $PSScriptRoot 'ModelHub.ps1')
. (Join-Path $PSScriptRoot 'About.ps1')
[void](New-Item -ItemType Directory -Force -Path (Join-Path $root 'logs'))
$hash=[BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($root.ToLowerInvariant()))).Replace('-','')
$created=$false
$mutex=[Threading.Mutex]::new($true,('Local\PayestaControl-'+$hash),[ref]$created)
if (!$created) { [Windows.Forms.MessageBox]::Show('Control Center is already running. Check the system tray.');$mutex.Dispose();return }
$icons=@{};$trayIcons=@{}
foreach ($n in 'starting','healthy','warning','error','stopped') { $iconPath=Join-Path $PSScriptRoot "assets\$n.ico";$icons[$n]=[Drawing.Icon]::new($iconPath,32,32);$trayIcons[$n]=[Drawing.Icon]::new($iconPath,[Windows.Forms.SystemInformation]::SmallIconSize) }
$form=New-Object Windows.Forms.Form
$ver='';try{$ver=(Get-Content (Join-Path $root 'VERSION') -ErrorAction Stop | Select-Object -First 1).Trim()}catch{};if(!$ver){$ver='2.1.1'};$form.Text='Paiesta Core '+$ver+' | Control Center';$form.Size=New-Object Drawing.Size(1120,620);$form.MinimumSize=$form.Size;$form.StartPosition='CenterScreen';$form.Icon=$icons['starting'];$form.BackColor=[Drawing.Color]::White
$grid=New-Object Windows.Forms.DataGridView;$grid.Dock='Top';$grid.Height=235;$grid.ReadOnly=$true;$grid.AllowUserToAddRows=$false;$grid.AllowUserToDeleteRows=$false;$grid.MultiSelect=$false;$grid.SelectionMode='FullRowSelect';$grid.AutoSizeColumnsMode='Fill';$grid.RowHeadersVisible=$false
foreach($col in 'Module','Status','Endpoint','PID','Uptime') {[void]$grid.Columns.Add($col,$col)}
$log=New-Object Windows.Forms.TextBox;$log.Multiline=$true;$log.ReadOnly=$true;$log.ScrollBars='Vertical';$log.Dock='Fill';$log.Font=New-Object Drawing.Font('Consolas',10)
$bar=New-Object Windows.Forms.FlowLayoutPanel;$bar.Dock='Top';$bar.Height=78
$head=New-Object Windows.Forms.Label;$head.Dock='Top';$head.Height=52;$head.Text='   PAIESTA   ·   Control Center';$head.TextAlign='MiddleLeft';$head.Font=$script:PaiestaFontTitle;$head.ForeColor=$script:Pal.Accent;$head.BackColor=$script:Pal.Bg0
$headRule=New-Object Windows.Forms.Panel;$headRule.Dock='Top';$headRule.Height=2;$headRule.BackColor=$script:Pal.Border
$tabs=New-Object Windows.Forms.TabControl;$tabs.Dock='Fill'
$servicesTab=New-Object Windows.Forms.TabPage('Services');$modelsTab=New-Object Windows.Forms.TabPage('Models');$connectorsTab=New-Object Windows.Forms.TabPage('Connectors');$resourcesTab=New-Object Windows.Forms.TabPage('Resources');$logsTab=New-Object Windows.Forms.TabPage('Logs');$settingsTab=New-Object Windows.Forms.TabPage('Settings');$aboutTab=New-Object Windows.Forms.TabPage('About')
$tasksTab=New-Object Windows.Forms.TabPage('Tasks')
$tabs.TabPages.AddRange(@($servicesTab,$modelsTab,$connectorsTab,$resourcesTab,$tasksTab,$logsTab,$settingsTab,$aboutTab))
. (Join-Path $PSScriptRoot 'Tasks.ps1')
$servicesTab.Controls.Add($bar);$servicesTab.Controls.Add($grid);$logsTab.Controls.Add($log)
$form.Controls.Add($tabs);$form.Controls.Add($headRule);$form.Controls.Add($head)
. (Join-Path $PSScriptRoot 'Resources.ps1')
InitializeResources $resourcesTab
$settingsLabel=New-Object Windows.Forms.Label;$settingsLabel.Dock='Top';$settingsLabel.Height=105;$settingsLabel.Padding=New-Object Windows.Forms.Padding(10);$settingsLabel.Text="OpenCode launch preference:`r`nAuto prefers Desktop and falls back to CLI Web. Desktop and Web can also be selected manually.`r`nWeb mode starts a loopback-only server and opens the browser; the local login password is shown at startup.`r`nModel limits and context: Models tab. Resource polling: 5 seconds while visible. Logs: Logs tab or logs folder."
$agentModePanel=New-Object Windows.Forms.FlowLayoutPanel;$agentModePanel.Dock='Top';$agentModePanel.Height=42;$agentModePanel.Padding=New-Object Windows.Forms.Padding(10,4,4,4)
$agentModeLabel=New-Object Windows.Forms.Label;$agentModeLabel.Text='Agent mode:';$agentModeLabel.AutoSize=$true;$agentModeLabel.Margin=New-Object Windows.Forms.Padding(3,8,4,3)
$agentModeCombo=New-Object Windows.Forms.ComboBox;$agentModeCombo.DropDownStyle='DropDownList';$agentModeCombo.Width=120;[void]$agentModeCombo.Items.AddRange(@('Auto','Desktop','Web'))
$agentModePath=Join-Path $PSScriptRoot 'agent-mode.txt';$savedAgentMode='Auto'
if(Test-Path -LiteralPath $agentModePath){$candidate=(Get-Content -LiteralPath $agentModePath -Raw).Trim();if($candidate -in @('Auto','Desktop','Web')){$savedAgentMode=$candidate}}
$agentModeCombo.SelectedItem=$savedAgentMode
$saveAgentMode=New-Object Windows.Forms.Button;$saveAgentMode.Text='Save preference';$saveAgentMode.AutoSize=$true
$saveAgentMode.Add_Click({try{Set-Content -LiteralPath $agentModePath -Value ([string]$agentModeCombo.SelectedItem) -Encoding ASCII;Log "OpenCode mode preference saved: $($agentModeCombo.SelectedItem)"}catch{Log $_.Exception.Message}})
$agentModePanel.Controls.AddRange(@($agentModeLabel,$agentModeCombo,$saveAgentMode))
$settingsTab.Controls.Add($settingsLabel);$settingsTab.Controls.Add($agentModePanel)
$sr=Join-Path $root 'searxng-windows';$sp=Join-Path $sr '.venv\Scripts\python.exe'
$apiPoolEnabled=$false
$settingsPath=Join-Path $sr 'config\settings.yml'
if(Test-Path -LiteralPath $settingsPath){
 $insideApiPool=$false
 foreach($rawLine in Get-Content -LiteralPath $settingsPath){
  $normalized=$rawLine.Trim().Replace('"','').Replace("'",'')
  if($normalized -eq '- name: api pool'){$insideApiPool=$true;continue}
  if($insideApiPool -and $normalized.StartsWith('- name:')){break}
  if($insideApiPool -and $normalized -match '^disabled:\s*(true|false)\s*$'){$apiPoolEnabled=($Matches[1].ToLowerInvariant() -eq 'false');break}
 }
}
$brokerDisabled=(-not $apiPoolEnabled)
$externalSearch=$false
$services=@(
 @{Name='llama.cpp';Exe=(Join-Path $root 'llama-server.exe');Args=@('--models-preset',(Join-Path $root 'models\models.ini'),'--models-max',(GetModelLimit),'--jinja','--host','127.0.0.1','--port','9931');Dir=$root;Port=9931;Health='/health';Env=@{};Required=$true;Process=$null;Started=$null},
 @{Name='SearXNG';Exe=$sp;Args=@((Join-Path $sr 'searxng\searx\webapp.py'));Dir=(Join-Path $sr 'searxng');Port=8888;Health='/';Env=@{SEARXNG_SETTINGS_PATH=(Join-Path $sr 'config\settings.yml');PYTHONUTF8='1'};Required=$true;Process=$null;Started=$null},
 @{Name='Search API broker';Exe=$sp;Args=@((Join-Path $sr 'api_pool\app.py'));Dir=$sr;Port=8890;Health='/health';Env=@{API_POOL_ENV_FILE=(Join-Path $sr 'config\api-pool.env');PYTHONUTF8='1'};Required=$false;Disabled=$brokerDisabled;Process=$null;Started=$null},
 @{Name='Scheduler Service';Exe=(Join-Path $root '.venv-mcp1\Scripts\python.exe');Args=@((Join-Path $root 'scheduler\engine.py'),'serve');Dir=$root;Port=8891;Health='/health';Env=@{PYTHONUTF8='1';PYTHONIOENCODING='utf-8'};Required=$true;Process=$null;Started=$null}
)
if (Test-Path -LiteralPath (Join-Path $root 'search-mode.json')) {
 try {$searchMode=Get-Content (Join-Path $root 'search-mode.json') -Raw|ConvertFrom-Json;if($searchMode.mode -eq 'external'){$externalSearch=$true;Write-Host 'SearXNG is externally managed; Paiesta will not start or stop it.'}} catch {Write-Warning 'Search mode metadata could not be read; external search service will not be managed.'}
}
if($externalSearch){foreach($s in $services){if($s.Name -eq 'SearXNG'){$s.External=$true}}}
foreach($s in $services){[void]$grid.Rows.Add($s.Name,'Checking',('127.0.0.1:'+$s.Port),'-')}
foreach($name in 'QAD SQLite','MCP 1.x','MCP 2.x','Mizito connector','OpenCode Agent') {[void]$grid.Rows.Add($name,'Not checked','On demand','-')}
function Log($msg){$line=('{0:HH:mm:ss}  {1}' -f (Get-Date),$msg);try{if($log.IsHandleCreated){$log.AppendText($line+[Environment]::NewLine);if($log.Lines.Count -gt 1500){$keep=@($log.Lines|Select-Object -Last 1200);$log.Lines=$keep}}}catch{};try{Add-Content -LiteralPath (Join-Path $root 'logs\control.log') -Value $line -Encoding UTF8}catch{}}
function Quote([string]$v){if($v.Contains('"')){throw 'Unexpected quote in path'};return '"'+$v+'"'}
function Scan-PaiestaModelFolder {
 try {
  $py = Join-Path $root '.venv-mcp1\Scripts\python.exe'
  $script = Join-Path $root 'scripts\model_folder.py'
  if (!(Test-Path -LiteralPath $py) -or !(Test-Path -LiteralPath $script)) { return }
  $raw = & $py $script --root $root 2>$null
  if ($LASTEXITCODE -eq 0 -and $raw) {
   $r = $raw | ConvertFrom-Json -ErrorAction Stop
   if ($r.added -and @($r.added).Count -gt 0) { Log ("Model folder scan registered: " + (@($r.added) -join ', ')) }
  }
 } catch { Log "Model folder scan: $($_.Exception.Message)" }
}
function PortBusy($s){$c=New-Object Net.Sockets.TcpClient;try{$r=$c.BeginConnect('127.0.0.1',$s.Port,$null,$null);if(!$r.AsyncWaitHandle.WaitOne(200)){return $false};$c.EndConnect($r);return $true}catch{return $false}finally{$c.Dispose()}}
function Healthy($s){try{$r=Invoke-WebRequest -UseBasicParsing -Uri ('http://127.0.0.1:'+$s.Port+$s.Health) -TimeoutSec 1 -ErrorAction Stop;return ($r.StatusCode -eq 200)}catch{return $false}}
function Owned($s){return ($null -ne $s.Process -and !$s.Process.HasExited)}
# Capture process ancestry and creation time; do not identify a process by PID alone.
function Tree($s,$rows=$null){
 if($null -eq $rows){$rows=@(Get-CimInstance Win32_Process -ErrorAction Stop)}
 $ids=@{};if(Owned $s){$ids[[int]$s.Process.Id]=$true}
 do{$changed=$false;foreach($p in $rows){if($ids.ContainsKey([int]$p.ParentProcessId) -and !$ids.ContainsKey([int]$p.ProcessId)){$ids[[int]$p.ProcessId]=$true;$changed=$true}}}while($changed)
 return @($rows|Where-Object {$ids.ContainsKey([int]$_.ProcessId)})
}
function SameProcess($record){
 if($null -eq $record -or !$record.ProcessId){return $false}
 $p=Get-CimInstance Win32_Process -Filter ("ProcessId="+[int]$record.ProcessId) -ErrorAction Stop
 return ($null -ne $p -and $p.CreationDate -eq $record.CreationDate)
}
function EndpointOwned($s,$tree){
 try{$owners=@(Get-NetTCPConnection -LocalPort $s.Port -State Listen -ErrorAction Stop|Where-Object {$_.LocalAddress -in @('127.0.0.1','0.0.0.0','::','::1')}|Select-Object -ExpandProperty OwningProcess -Unique);$ids=@($tree|ForEach-Object {[int]$_.ProcessId});return ($owners.Count -gt 0 -and @($owners|Where-Object {$_ -notin $ids}).Count -eq 0)}catch{return $false}
}
function StartService($s){
 if(Test-Path (Join-Path $root 'INSTALL-INCOMPLETE')){throw 'Installation incomplete'}
 if($s.External){throw "$($s.Name): externally managed; Paiesta will not start it"}
 if(Owned $s){return};if(@($s.LastTree|Where-Object {SameProcess $_}).Count -gt 0){throw "$($s.Name): previous child still alive; restart blocked"};if(PortBusy $s){throw "$($s.Name): port already in use; will not adopt or stop foreign process"}
 if(!(Test-Path -LiteralPath $s.Exe)){throw "$($s.Name) executable not installed"}
 if($s.Name -eq 'llama.cpp'){Scan-PaiestaModelFolder;$s.Args[3]=[string](GetModelLimit);$inventory=@(Get-PaiestaModelInventory);if($inventory.Count -eq 0){throw 'No configured model'};Sync-PaiestaInstallationSnapshot $inventory}
 $old=@{};foreach($k in $s.Env.Keys){$old[$k]=[Environment]::GetEnvironmentVariable($k,'Process');[Environment]::SetEnvironmentVariable($k,$s.Env[$k],'Process')}
 try{$tag=$s.Name -replace '[^a-zA-Z0-9]','_';$stamp=Get-Date -Format 'yyyyMMdd-HHmmss-fff';$out=Join-Path $root "logs\$tag-$stamp.log";$err=Join-Path $root "logs\$tag-$stamp.err.log";$arguments=($s.Args|ForEach-Object {Quote $_}) -join ' ';$s.Process=Start-Process -FilePath $s.Exe -ArgumentList $arguments -WorkingDirectory $s.Dir -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err -PassThru;$s.Started=Get-Date;$s.LastTree=@(Tree $s);$s.ReadyLogged=$false;Log "Started $($s.Name), PID $($s.Process.Id); awaiting health check"}finally{foreach($k in $old.Keys){[Environment]::SetEnvironmentVariable($k,$old[$k],'Process')}}
}
function StopService($s){
 if($s.External){Log "$($s.Name): externally managed; Paiesta leaves it alone";return}
 if(!(Owned $s)){
   if(@($s.LastTree|Where-Object {SameProcess $_}).Count -gt 0){throw "Previous child process still alive: $($s.Name); no foreign process will be stopped"}
   if(PortBusy $s){throw "External port owner: $($s.Name)"};Log "$($s.Name): no owned process to stop";return
 }
 $p=$s.Process;$oldId=$p.Id;$snapshot=@(Tree $s);$s.LastTree=$snapshot
 Log "Stopping $($s.Name), PID $oldId, tree: $($snapshot.ProcessId -join ',')"
 if(!$p.HasExited){InvokeHiddenKill $oldId;if(!$p.WaitForExit(8000)){throw "Stop failed: $($s.Name)"}}
 $deadline=(Get-Date).AddSeconds(12)
 do{$alive=@($snapshot|Where-Object {SameProcess $_});$busy=PortBusy $s;if(!$alive.Count -and !$busy){break};Start-Sleep -Milliseconds 250}while((Get-Date) -lt $deadline)
 if($alive.Count -or $busy){throw "Stop not verified: $($s.Name); remaining PIDs $($alive.ProcessId -join ','); port busy=$busy"}
 Log "Stop verified: $($s.Name), previous PID $oldId exited, tree gone and port free"
 $s.Process=$null;$s.Started=$null;$s.LastTree=@();$s.ReadyLogged=$false
}
$tray=New-Object Windows.Forms.NotifyIcon;$tray.Icon=$trayIcons['starting'];$tray.Visible=$true;$tray.Text='Paiesta Core'
$menu=New-Object Windows.Forms.ContextMenuStrip;$tray.ContextMenuStrip=$menu
function RefreshStatus {
 # Single full-system process enumeration shared by every Tree()/UpdateAgentTree() call
 # below, instead of each one re-scanning the whole process table on its own.
 $allProcRows=@(Get-CimInstance Win32_Process -ErrorAction Stop)
 $states=@();for($i=0;$i -lt $services.Count;$i++){
  $s=$services[$i];$own=Owned $s;$busy=PortBusy $s;$ok=$false;$pidText='-';$uptime='-'
  $endpointOwned=$false;$exeExists=(Test-Path -LiteralPath $s.Exe);$modelState='';$elapsed=0.0
  if($own){
   $pidText=[string]$s.Process.Id;$elapsed=((Get-Date)-$s.Started).TotalSeconds;$uptime='{0:dd\.hh\:mm\:ss}' -f ((Get-Date)-$s.Started)
   $s.LastTree=@(Tree $s $allProcRows)
   $endpointOwned=($busy -and (EndpointOwned $s $s.LastTree))
   if($endpointOwned){$ok=Healthy $s}
   if($ok -and $s.Name -eq 'llama.cpp'){$modelState=GetModelState $s}
  }
  $identity=$false
  if(!$own -and $busy -and $s.External){$identity=Test-PaiestaServiceIdentity $s}
  $state=Get-PaiestaServiceState -Name $s.Name -Disabled ([bool]$s.Disabled) -External ([bool]$s.External) -Owned $own -PortBusy $busy -EndpointOwned $endpointOwned -Healthy $ok -ExeExists $exeExists -ModelState $modelState -ElapsedSeconds $elapsed -RestartPending ([bool]$s.RestartPending) -IdentityVerified $identity
  if($own){
   if($state -in @('Healthy','Router ready / no model loaded') -and !$s.ReadyLogged){
    $s.ReadyLogged=$true
    if($s.RestartPending -and $s.OldPID -ne $s.Process.Id){Log "Restart verified: $($s.Name), old PID $($s.OldPID), new PID $pidText, router/model state: $state, ready after $([math]::Round(((Get-Date)-$s.RestartAt).TotalSeconds,1))s";$s.RestartPending=$false}
    else{Log "Ready: $($s.Name), PID $pidText, startup $([math]::Round($elapsed.TotalSeconds,1))s"}
   }
  }elseif(!$busy -and $null -ne $s.Process){$state='Exited'}
  $grid.Rows[$i].Cells[1].Value=$state;$grid.Rows[$i].Cells[3].Value=$pidText;$grid.Rows[$i].Cells[4].Value=$uptime;$states+=$state
 }
 $grid.Rows[4].Cells[1].Value=if(Test-Path (Join-Path $root 'data\qad.sqlite')){'Local DB present; not probed'}else{'Missing'}
 $grid.Rows[5].Cells[1].Value=if(Test-Path (Join-Path $root '.venv-mcp1\Scripts\python.exe')){'Installed; on demand'}else{'Missing'}
 $grid.Rows[6].Cells[1].Value=if(Test-Path (Join-Path $root '.venv\Scripts\python.exe')){'Installed; on demand'}else{'Missing'}
 $grid.Rows[7].Cells[1].Value=if(Test-Path (Join-Path $root 'mcp\mizito-connector\.venv\Scripts\python.exe')){'Installed; not probed'}else{'Not installed'}
 $ar=UpdateAgentTree $allProcRows;$agentState='Stopped / not owned';$agentPid='-';$agentEndpoint='On demand'
if($ar){
 $expectedName=if($ar.mode -eq 'Web'){'opencode.exe'}else{'OpenCode.exe'}
 $known=@($ar)+@($ar.children|Where-Object {$_})
 $ap=@(foreach($k in $known){
  $proc=Get-CimInstance Win32_Process -Filter ('ProcessId='+[int]$k.pid) -ErrorAction SilentlyContinue
  if((ProcessMatches $k $proc) -and $proc.Name -ieq $expectedName -and ($ar.mode -eq 'Web' -or $proc.CommandLine -notmatch '--type=')){$proc}
 })
 if($ap.Count){
  $agentPid=[string]$ap[0].ProcessId
  if($ar.mode -eq 'Web'){
   $agentEndpoint=[string]$ar.url
   try{
    $secure=ConvertTo-SecureString -String ([string]$ar.passwordProtected)
    $plain=([System.Net.NetworkCredential]::new('',$secure)).Password
    $token=[Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes('opencode:'+$plain))
    $check=Invoke-WebRequest -UseBasicParsing -Uri ('http://127.0.0.1:{0}/api/info' -f [int]$ar.port) -Headers @{Authorization=('Basic '+$token)} -TimeoutSec 2 -ErrorAction Stop
    if($check.StatusCode -eq 200){$agentState='Web ready'}else{$agentState='Web process running'}
   }catch{$agentState='Web process running / API not verified'}
  }else{$agentState='Desktop running'}
 }else{$agentState='Root exited / check backend'}
}
$grid.Rows[8].Cells[1].Value=$agentState;$grid.Rows[8].Cells[2].Value=$agentEndpoint;$grid.Rows[8].Cells[3].Value=$agentPid
if($script:connectorStatusLabels -and $script:connectorStatusLabels['opencode']){$script:connectorStatusLabels['opencode'].Text="Status: $agentState  |  Endpoint: $agentEndpoint  |  PID: $agentPid";$script:connectorStatusLabels['opencode'].ForeColor=Get-PaiestaStatusColor $agentState}
 $kind='warning';if($states[3] -in @('Unhealthy','Exited')){$kind='error'}elseif($states[0] -in @('Unhealthy','Exited')){$kind='error'}elseif(@($states|Where-Object {$_ -in @('Starting','Restarting','Model loading')}).Count -gt 0){$kind='starting'}elseif($states[0] -eq 'Healthy' -and $states[1] -in @('Healthy','Not installed','External / verified','External / not running') -and $states[2] -in @('Healthy','Not installed','Disabled') -and $states[3] -eq 'Healthy'){$kind='healthy'}elseif(@($states|Where-Object {$_ -notin @('Stopped','Not installed')}).Count -eq 0){$kind='stopped'};$tray.Icon=$trayIcons[$kind];$form.Icon=$icons[$kind];$tray.Text="Paiesta Core - $kind"
}
function Act([string]$action,[bool]$all=$false){try{if($all){$targets=$services}else{if($grid.SelectedRows.Count -ne 1 -or $grid.SelectedRows[0].Index -ge $services.Count){throw 'Select a managed server row'};$targets=@($services[$grid.SelectedRows[0].Index])};foreach($s in $targets){try{switch($action){'Start'{if($all -and ($s.Disabled -or $s.External -or !(Test-Path $s.Exe))){continue};if($s.Disabled){throw 'Search API broker is disabled in SearXNG config/settings.yml'};if(!(Owned $s)){$s.RestartPending=$false};StartService $s};'Stop'{if($all -and $s.External){continue};StopService $s;$s.RestartPending=$false};'Restart'{if($s.External){throw "$($s.Name): externally managed; Paiesta will not restart it"};if(!(Owned $s)){throw 'Restart requires an owned running server; use Start'};$s.OldPID=$s.Process.Id;$s.RestartAt=Get-Date;$s.RestartPending=$true;$tray.Icon=$trayIcons['starting'];$tray.Text='Paiesta Core - Restarting';$grid.Rows[$grid.SelectedRows[0].Index].Cells[1].Value='Restarting';$form.Refresh();StopService $s;StartService $s;if($s.Process.Id -eq $s.OldPID){$s.RestartPending=$false;throw 'New PID is identical; restart not verified'}}}}catch{Log $_.Exception.Message}}}catch{Log $_.Exception.Message};RefreshStatus}
$script:agentLaunchProcess=$null
$script:agentLaunchStdout=$null
$script:agentLaunchStderr=$null
$script:agentLaunchStarted=$null
function OpenAgent {
 try{
  if($script:agentLaunchProcess -and !$script:agentLaunchProcess.HasExited){Log 'OpenCode launch is already in progress.';return}
  # AgentRecord is a cheap file read (logs\agent-owner.json); it avoids the full-system
  # Win32_Process enumeration that UpdateAgentTree performs. Liveness is still verified
  # below via a per-PID filtered CIM query, so this does not weaken the ownership check -
  # it only removes the expensive, unnecessary full-table scan from the button-click path.
  # The descendant tree itself is kept fresh by the periodic RefreshStatus cycle and by
  # StopAgent (which calls UpdateAgentTree before it kills anything).
  $existing=AgentRecord
  if($existing -and $existing.mode -eq 'Desktop'){
   $rootProc=Get-CimInstance Win32_Process -Filter ('ProcessId='+[int]$existing.pid) -ErrorAction SilentlyContinue
   if(ProcessMatches $existing $rootProc){Log 'OpenCode Desktop is already running under Paiesta control.';return}
  }
  if($existing -and $existing.mode -eq 'Web'){
   $rootProc=Get-CimInstance Win32_Process -Filter ('ProcessId='+[int]$existing.pid) -ErrorAction SilentlyContinue
   if(ProcessMatches $existing $rootProc){
    $secure=ConvertTo-SecureString -String ([string]$existing.passwordProtected)
    $plain=([System.Net.NetworkCredential]::new('',$secure)).Password
    $message="OpenCode Web is already running.`r`n`r`nURL: $($existing.url)`r`nUsername: opencode`r`nPassword: $plain`r`n`r`nThe browser will ask for these credentials."
    [void][Windows.Forms.MessageBox]::Show($message,'Paiesta - OpenCode Web','OK','Information')
    Start-Process ([string]$existing.url)
    Log "Opened existing OpenCode Web session at $($existing.url)"
    return
   }
  }
  $mode=[string]$agentModeCombo.SelectedItem
  if($mode -notin @('Auto','Desktop','Web')){$mode='Auto'}
  $launcher=Join-Path $PSScriptRoot 'Open-Agent.ps1'
  if(!(Test-Path -LiteralPath $launcher)){throw 'Open-Agent.ps1 was not found.'}
  $logs=Join-Path $root 'logs';[void](New-Item -ItemType Directory -Force -Path $logs)
  $stamp=Get-Date -Format 'yyyyMMdd-HHmmss-fff'
  $script:agentLaunchStdout=Join-Path $logs "OpenCode-launch-$stamp.out.log"
  $script:agentLaunchStderr=Join-Path $logs "OpenCode-launch-$stamp.err.log"
  $psExe=Join-Path $PSHOME 'powershell.exe'
  if(!(Test-Path -LiteralPath $psExe)){$psExe=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'}
  $args=@('-NoLogo','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',$launcher,'-Root',$root,'-Mode',$mode)
  $quoted=($args|ForEach-Object {'"'+([string]$_).Replace('"','\"')+'"'}) -join ' '
  $script:agentLaunchStarted=Get-Date
  $script:agentLaunchProcess=Start-Process -FilePath $psExe -ArgumentList $quoted -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput $script:agentLaunchStdout -RedirectStandardError $script:agentLaunchStderr -PassThru
  Log "OpenCode $mode launch dispatched asynchronously (launcher PID $($script:agentLaunchProcess.Id)); Control Center remains responsive."
 }catch{
  Log $_.Exception.Message
  [void][Windows.Forms.MessageBox]::Show($_.Exception.Message,'Paiesta - OpenCode launch failed','OK','Error')
 }
}
function Button($name,$handler){$b=New-Object Windows.Forms.Button;$b.Text=$name;$b.AutoSize=$true;$b.Add_Click($handler);$bar.Controls.Add($b)}
Button 'Start' {Act 'Start'};Button 'Stop' {Act 'Stop'};Button 'Restart' {Act 'Restart'};Button 'Start All' {Act 'Start' $true};Button 'Stop All' {Act 'Stop' $true};Button 'Logs' {Start-Process explorer.exe (Quote (Join-Path $root 'logs'))};Button 'Open Paiesta Agent' {OpenAgent};Button 'Stop Agent' {try{StopAgent}catch{Log $_.Exception.Message}};Button 'Restart Agent' {try{StopAgent;OpenAgent}catch{Log $_.Exception.Message}};Button 'Models / VRAM' {ShowModelManager};Button 'Open Project' {try{Start-Process explorer.exe (Quote $root);Log 'Open this directory in your installed OpenCode.'}catch{Log $_.Exception.Message}}
$open=$menu.Items.Add('Open Control Center');$open.Add_Click({$form.Show();$form.WindowState='Normal';$form.Activate()});$tray.Add_MouseClick({if($_.Button -eq 'Left'){$form.Show();$form.WindowState='Normal';$form.Activate()}})
$agentItem=$menu.Items.Add('Open Paiesta Agent');$agentItem.Add_Click({OpenAgent});$stopAgentItem=$menu.Items.Add('Stop Paiesta Agent');$stopAgentItem.Add_Click({try{StopAgent}catch{Log $_.Exception.Message}});$restartAgentItem=$menu.Items.Add('Restart Paiesta Agent');$restartAgentItem.Add_Click({try{StopAgent;OpenAgent}catch{Log $_.Exception.Message}});$modelItem=$menu.Items.Add('Models / VRAM');$modelItem.Add_Click({$form.Show();$form.WindowState='Normal';ShowModelManager});$start=$menu.Items.Add('Start All');$start.Add_Click({Act 'Start' $true});$stop=$menu.Items.Add('Stop All');$stop.Add_Click({Act 'Stop' $true});$exit=$menu.Items.Add('Exit (stop owned services)');$script:quitting=$false;$exit.Add_Click({try{StopAgent}catch{Log $_.Exception.Message;return};Act 'Stop' $true;if(@($services|Where-Object {(Owned $_) -or @($_.LastTree|Where-Object {SameProcess $_}).Count -gt 0}).Count -gt 0){Log 'Exit blocked: owned service remains running';return};$script:quitting=$true;$form.Close()})
$form.Add_FormClosing({if(!$script:quitting -and $_.CloseReason -eq 'UserClosing'){$_.Cancel=$true;$form.Hide()}})
InitializeModelManager $modelsTab
Initialize-ModelHubButtons
Initialize-PaiestaConnectors $connectorsTab
Initialize-PaiestaAbout $aboutTab
InitializeTasks $tasksTab
$tabs.Add_SelectedIndexChanged({if($tabs.SelectedTab -eq $modelsTab){try{& $script:model_refresh}catch{Log $_.Exception.Message}}elseif($tabs.SelectedTab -eq $resourcesTab){RefreshResources}elseif($tabs.SelectedTab -eq $tasksTab){try{RefreshTasks}catch{$script:taskNote.Text=$_.Exception.Message}}})
$timer=New-Object Windows.Forms.Timer;$timer.Interval=15000;$script:statusRefreshBusy=$false;$timer.Add_Tick({try{if($script:agentLaunchProcess -and $script:agentLaunchProcess.HasExited){$exitCode=$script:agentLaunchProcess.ExitCode;$script:agentLaunchProcess.Dispose();$script:agentLaunchProcess=$null;if($exitCode -eq 0){Log 'OpenCode launch helper completed.'}else{$detail='';if(Test-Path -LiteralPath $script:agentLaunchStderr){$detail=Get-Content -LiteralPath $script:agentLaunchStderr -Raw -ErrorAction SilentlyContinue};if(!$detail -and (Test-Path -LiteralPath $script:agentLaunchStdout)){$detail=Get-Content -LiteralPath $script:agentLaunchStdout -Raw -ErrorAction SilentlyContinue};Log "OpenCode launch helper failed (exit $exitCode): $detail";[void][Windows.Forms.MessageBox]::Show(("OpenCode could not be started. See logs:`r`n$($script:agentLaunchStderr)`r`n`r`n$detail"),'Paiesta - OpenCode launch failed','OK','Error')}};if($form.Visible -and !$script:statusRefreshBusy){$script:statusRefreshBusy=$true;try{RefreshStatus}finally{$script:statusRefreshBusy=$false}};if($tabs.SelectedTab -eq $resourcesTab -and $form.Visible){RefreshResources};if($tabs.SelectedTab -eq $tasksTab -and $form.Visible){try{RefreshTasks}catch{$script:taskNote.Text=$_.Exception.Message}}}catch{Log $_.Exception.Message}});$timer.Start()
try{Invoke-PaiestaTheme $form}catch{Log "Theme not fully applied: $($_.Exception.Message)"}
try{Log 'Ready. External services are never stopped.';try{Repair-PaiestaConfigJournal|Out-Null}catch{Log "Config journal recovery: $($_.Exception.Message)"};Scan-PaiestaModelFolder;RefreshStatus;[Windows.Forms.Application]::Run($form)}finally{$timer.Stop();$timer.Dispose();$script:model_mt.Stop();$script:model_mt.Dispose();if($script:hubTimer){$script:hubTimer.Stop();$script:hubTimer.Dispose()};if($script:taskTimer){$script:taskTimer.Stop();$script:taskTimer.Dispose()};Dispose-PaiestaFonts;$tray.Visible=$false;$tray.Dispose();foreach($i in $icons.Values){$i.Dispose()};foreach($i in $trayIcons.Values){$i.Dispose()};$mutex.ReleaseMutex();$mutex.Dispose()}
