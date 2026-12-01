$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$root=Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'Check-Model.ps1')
. (Join-Path $PSScriptRoot 'Manager.ps1')
[void](New-Item -ItemType Directory -Force -Path (Join-Path $root 'logs'))
$hash=[BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($root.ToLowerInvariant()))).Replace('-','')
$created=$false
$mutex=[Threading.Mutex]::new($true,('Local\PayestaControl-'+$hash),[ref]$created)
if (!$created) { [Windows.Forms.MessageBox]::Show('Control Center is already running. Check the system tray.');$mutex.Dispose();return }
$icons=@{};$trayIcons=@{}
foreach ($n in 'starting','healthy','warning','error','stopped') { $iconPath=Join-Path $PSScriptRoot "assets\$n.ico";$icons[$n]=[Drawing.Icon]::new($iconPath,32,32);$trayIcons[$n]=[Drawing.Icon]::new($iconPath,[Windows.Forms.SystemInformation]::SmallIconSize) }
$form=New-Object Windows.Forms.Form
$form.Text='Payesta Core RC2.6 Preview | Control Center';$form.Size=New-Object Drawing.Size(1120,620);$form.MinimumSize=$form.Size;$form.StartPosition='CenterScreen';$form.Icon=$icons['starting'];$form.BackColor=[Drawing.Color]::White
$grid=New-Object Windows.Forms.DataGridView;$grid.Dock='Top';$grid.Height=235;$grid.ReadOnly=$true;$grid.AllowUserToAddRows=$false;$grid.AllowUserToDeleteRows=$false;$grid.MultiSelect=$false;$grid.SelectionMode='FullRowSelect';$grid.AutoSizeColumnsMode='Fill';$grid.RowHeadersVisible=$false
foreach($col in 'Module','Status','Endpoint','PID','Uptime') {[void]$grid.Columns.Add($col,$col)}
$log=New-Object Windows.Forms.TextBox;$log.Multiline=$true;$log.ReadOnly=$true;$log.ScrollBars='Vertical';$log.Dock='Fill';$log.Font=New-Object Drawing.Font('Consolas',10)
$bar=New-Object Windows.Forms.FlowLayoutPanel;$bar.Dock='Top';$bar.Height=78
$head=New-Object Windows.Forms.Label;$head.Dock='Top';$head.Height=45;$head.Text='  PAYESTA CORE   |   Control Center';$head.Font=New-Object Drawing.Font('Segoe UI',16,[Drawing.FontStyle]::Bold);$head.ForeColor=[Drawing.Color]::White;$head.BackColor=[Drawing.Color]::FromArgb(6,53,100)
$tabs=New-Object Windows.Forms.TabControl;$tabs.Dock='Fill'
$servicesTab=New-Object Windows.Forms.TabPage('Services');$modelsTab=New-Object Windows.Forms.TabPage('Models');$resourcesTab=New-Object Windows.Forms.TabPage('Resources');$logsTab=New-Object Windows.Forms.TabPage('Logs');$settingsTab=New-Object Windows.Forms.TabPage('Settings')
$tasksTab=New-Object Windows.Forms.TabPage('Tasks')
$tabs.TabPages.AddRange(@($servicesTab,$modelsTab,$resourcesTab,$tasksTab,$logsTab,$settingsTab))
. (Join-Path $PSScriptRoot 'Tasks.ps1')
$servicesTab.Controls.Add($bar);$servicesTab.Controls.Add($grid);$logsTab.Controls.Add($log)
$form.Controls.Add($tabs);$form.Controls.Add($head)
. (Join-Path $PSScriptRoot 'Resources.ps1')
InitializeResources $resourcesTab
$settingsLabel=New-Object Windows.Forms.Label;$settingsLabel.Dock='Fill';$settingsLabel.Text="Model limits and context: Models tab (stop Router before saving).`r`nDesktop profile: opencode-profile`r`nResource polling: 5 seconds, while Resources is visible.`r`nLogs: Logs tab or logs folder.";$settingsTab.Controls.Add($settingsLabel)
$sr=Join-Path $root 'searxng-windows';$sp=Join-Path $sr '.venv\Scripts\python.exe'
$services=@(
 @{Name='llama.cpp';Exe=(Join-Path $root 'llama-server.exe');Args=@('--models-preset',(Join-Path $root 'models\models.ini'),'--models-max',(GetModelLimit),'--jinja','--host','127.0.0.1','--port','9931');Dir=$root;Port=9931;Health='/health';Env=@{};Required=$true;Process=$null;Started=$null},
 @{Name='SearXNG';Exe=$sp;Args=@((Join-Path $sr 'searxng\searx\webapp.py'));Dir=(Join-Path $sr 'searxng');Port=8888;Health='/';Env=@{SEARXNG_SETTINGS_PATH=(Join-Path $sr 'config\settings.yml');PYTHONUTF8='1'};Required=$true;Process=$null;Started=$null},
 @{Name='Search API broker';Exe=$sp;Args=@((Join-Path $sr 'api_pool\app.py'));Dir=$sr;Port=8890;Health='/health';Env=@{API_POOL_ENV_FILE=(Join-Path $sr 'config\api-pool.env');PYTHONUTF8='1'};Required=$false;Process=$null;Started=$null},
 @{Name='Scheduler Service';Exe=(Join-Path $root '.venv-mcp1\Scripts\python.exe');Args=@((Join-Path $root 'scheduler\engine.py'),'serve');Dir=$root;Port=8891;Health='/health';Env=@{PYTHONUTF8='1';PYTHONIOENCODING='utf-8'};Required=$true;Process=$null;Started=$null}
)
foreach($s in $services){[void]$grid.Rows.Add($s.Name,'Checking',('127.0.0.1:'+$s.Port),'-')}
foreach($name in 'QAD SQLite','MCP 1.x','MCP 2.x','Mizito connector','OpenCode Desktop') {[void]$grid.Rows.Add($name,'Not checked','On demand','-')}
function Log($msg){$line=('{0:HH:mm:ss}  {1}' -f (Get-Date),$msg);$log.AppendText($line+[Environment]::NewLine);try{Add-Content -LiteralPath (Join-Path $root 'logs\control-rc24.log') -Value $line -Encoding UTF8}catch{}}
function Quote([string]$v){if($v.Contains('"')){throw 'Unexpected quote in path'};return '"'+$v+'"'}
function PortBusy($s){$c=New-Object Net.Sockets.TcpClient;try{$r=$c.BeginConnect('127.0.0.1',$s.Port,$null,$null);if(!$r.AsyncWaitHandle.WaitOne(200)){return $false};$c.EndConnect($r);return $true}catch{return $false}finally{$c.Dispose()}}
function Healthy($s){try{$r=Invoke-WebRequest -UseBasicParsing -Uri ('http://127.0.0.1:'+$s.Port+$s.Health) -TimeoutSec 1 -ErrorAction Stop;return ($r.StatusCode -eq 200)}catch{return $false}}
function Owned($s){return ($null -ne $s.Process -and !$s.Process.HasExited)}
# Capture process ancestry and creation time; do not identify a process by PID alone.
function Tree($s){
 $rows=@(Get-CimInstance Win32_Process -ErrorAction Stop)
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
 if(Owned $s){return};if(@($s.LastTree|Where-Object {SameProcess $_}).Count -gt 0){throw "$($s.Name): previous child still alive; restart blocked"};if(PortBusy $s){throw "$($s.Name): port already in use; will not adopt or stop foreign process"}
 if(!(Test-Path -LiteralPath $s.Exe)){throw "$($s.Name) executable not installed"}
 if($s.Name -eq 'llama.cpp'){$s.Args[3]=[string](GetModelLimit);$cfg=Get-Content (Join-Path $root 'installation.json') -Raw|ConvertFrom-Json;if(@($cfg.available_models).Count -eq 0){throw 'No configured model'}}
 $old=@{};foreach($k in $s.Env.Keys){$old[$k]=[Environment]::GetEnvironmentVariable($k,'Process');[Environment]::SetEnvironmentVariable($k,$s.Env[$k],'Process')}
 try{$tag=$s.Name -replace '[^a-zA-Z0-9]','_';$stamp=Get-Date -Format 'yyyyMMdd-HHmmss-fff';$out=Join-Path $root "logs\$tag-$stamp.log";$err=Join-Path $root "logs\$tag-$stamp.err.log";$arguments=($s.Args|ForEach-Object {Quote $_}) -join ' ';$s.Process=Start-Process -FilePath $s.Exe -ArgumentList $arguments -WorkingDirectory $s.Dir -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err -PassThru;$s.Started=Get-Date;$s.LastTree=@(Tree $s);$s.ReadyLogged=$false;Log "Started $($s.Name), PID $($s.Process.Id); awaiting health check"}finally{foreach($k in $old.Keys){[Environment]::SetEnvironmentVariable($k,$old[$k],'Process')}}
}
function StopService($s){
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
$tray=New-Object Windows.Forms.NotifyIcon;$tray.Icon=$trayIcons['starting'];$tray.Visible=$true;$tray.Text='Payesta Core'
$menu=New-Object Windows.Forms.ContextMenuStrip;$tray.ContextMenuStrip=$menu
function RefreshStatus {
 $states=@();for($i=0;$i -lt $services.Count;$i++){
  $s=$services[$i];$own=Owned $s;$busy=PortBusy $s;$ok=$false;$state='Stopped';$pidText='-';$uptime='-'
  if($own){
   $pidText=[string]$s.Process.Id;$elapsed=(Get-Date)-$s.Started;$uptime='{0:dd\.hh\:mm\:ss}' -f $elapsed
   $s.LastTree=@(Tree $s)
   if($busy -and (EndpointOwned $s $s.LastTree)){$ok=Healthy $s}
   if($ok){
    $state='Healthy'
    if($s.Name -eq 'llama.cpp'){
     $modelState=GetModelState $s
     switch($modelState){'Loaded'{$state='Healthy'};'Loading'{$state='Model loading'};'Not loaded'{$state='Router ready / no model loaded'};default{$state='Router ready / model unverified'}}
    }
   }elseif($busy -and !(EndpointOwned $s $s.LastTree)){$state='Port ownership unverified'}elseif($elapsed.TotalSeconds -lt 120){$state='Starting'}else{$state='Unhealthy'}
   if($s.RestartPending -and $state -in @('Starting','Model loading')){$state='Restarting'}
   if($state -in @('Healthy','Router ready / no model loaded') -and !$s.ReadyLogged){
    $s.ReadyLogged=$true
    if($s.RestartPending -and $s.OldPID -ne $s.Process.Id){Log "Restart verified: $($s.Name), old PID $($s.OldPID), new PID $pidText, router/model state: $state, ready after $([math]::Round(((Get-Date)-$s.RestartAt).TotalSeconds,1))s";$s.RestartPending=$false}
    else{Log "Ready: $($s.Name), PID $pidText, startup $([math]::Round($elapsed.TotalSeconds,1))s"}
   }
  }elseif($busy){$state='External / port busy'}elseif($null -ne $s.Process){$state='Exited'}elseif(!(Test-Path -LiteralPath $s.Exe)){$state='Not installed'}
  $grid.Rows[$i].Cells[1].Value=$state;$grid.Rows[$i].Cells[3].Value=$pidText;$grid.Rows[$i].Cells[4].Value=$uptime;$states+=$state
 }
 $grid.Rows[4].Cells[1].Value=if(Test-Path (Join-Path $root 'data\qad.sqlite')){'Local DB present; not probed'}else{'Missing'}
 $grid.Rows[5].Cells[1].Value=if(Test-Path (Join-Path $root '.venv-mcp1\Scripts\python.exe')){'Installed; on demand'}else{'Missing'}
 $grid.Rows[6].Cells[1].Value=if(Test-Path (Join-Path $root '.venv\Scripts\python.exe')){'Installed; on demand'}else{'Missing'}
 $grid.Rows[7].Cells[1].Value=if(Test-Path (Join-Path $root 'mcp\mizito-connector\.venv\Scripts\python.exe')){'Installed; not probed'}else{'Not installed'}
 $ar=UpdateAgentTree;$agentState='Stopped / not owned';$agentPid='-';if($ar){$known=@($ar)+@($ar.children|Where-Object {$_});$ap=@(foreach($k in $known){$proc=Get-CimInstance Win32_Process -Filter ('ProcessId='+[int]$k.pid);if((ProcessMatches $k $proc) -and $proc.Name -eq 'OpenCode.exe' -and $proc.CommandLine -notmatch '--type='){$proc}});if($ap.Count){$agentState='Running';$agentPid=[string]$ap[0].ProcessId}else{$agentState='Root exited / check backend'}};$grid.Rows[8].Cells[1].Value=$agentState;$grid.Rows[8].Cells[3].Value=$agentPid
 $kind='warning';if($states[3] -in @('Unhealthy','Exited')){$kind='error'}elseif($states[0] -in @('Unhealthy','Exited')){$kind='error'}elseif(@($states|Where-Object {$_ -in @('Starting','Restarting','Model loading')}).Count -gt 0){$kind='starting'}elseif($states[0] -eq 'Healthy' -and $states[1] -eq 'Healthy' -and $states[2] -in @('Healthy','Not installed') -and $states[3] -eq 'Healthy'){$kind='healthy'}elseif(@($states|Where-Object {$_ -notin @('Stopped','Not installed')}).Count -eq 0){$kind='stopped'};$tray.Icon=$trayIcons[$kind];$form.Icon=$icons[$kind];$tray.Text="Payesta Core - $kind"
}
function Act([string]$action,[bool]$all=$false){try{if($all){$targets=$services}else{if($grid.SelectedRows.Count -ne 1 -or $grid.SelectedRows[0].Index -ge $services.Count){throw 'Select a managed server row'};$targets=@($services[$grid.SelectedRows[0].Index])};foreach($s in $targets){try{switch($action){'Start'{if($all -and !(Test-Path $s.Exe)){continue};if(!(Owned $s)){$s.RestartPending=$false};StartService $s};'Stop'{StopService $s;$s.RestartPending=$false};'Restart'{if(!(Owned $s)){throw 'Restart requires an owned running server; use Start'};$s.OldPID=$s.Process.Id;$s.RestartAt=Get-Date;$s.RestartPending=$true;$tray.Icon=$trayIcons['starting'];$tray.Text='Payesta Core - Restarting';$grid.Rows[$grid.SelectedRows[0].Index].Cells[1].Value='Restarting';$form.Refresh();StopService $s;StartService $s;if($s.Process.Id -eq $s.OldPID){$s.RestartPending=$false;throw 'New PID is identical; restart not verified'}}}}catch{Log $_.Exception.Message}}}catch{Log $_.Exception.Message};RefreshStatus}
function OpenAgent {try{& (Join-Path $PSScriptRoot 'Open-Agent.ps1') -Root $root;[void](UpdateAgentTree);Log 'Desktop launched; select RC2 project.'}catch{Log $_.Exception.Message}}
function Button($name,$handler){$b=New-Object Windows.Forms.Button;$b.Text=$name;$b.AutoSize=$true;$b.Add_Click($handler);$bar.Controls.Add($b)}
Button 'Start' {Act 'Start'};Button 'Stop' {Act 'Stop'};Button 'Restart' {Act 'Restart'};Button 'Start All' {Act 'Start' $true};Button 'Stop All' {Act 'Stop' $true};Button 'Logs' {Start-Process explorer.exe (Quote (Join-Path $root 'logs'))};Button 'Open Payesta Agent' {OpenAgent};Button 'Stop Agent' {try{StopAgent}catch{Log $_.Exception.Message}};Button 'Restart Agent' {try{StopAgent;OpenAgent}catch{Log $_.Exception.Message}};Button 'Models / VRAM' {ShowModelManager};Button 'Open Project' {try{Start-Process explorer.exe (Quote $root);Log 'Open this directory in your installed OpenCode.'}catch{Log $_.Exception.Message}}
$open=$menu.Items.Add('Open Control Center');$open.Add_Click({$form.Show();$form.WindowState='Normal';$form.Activate()});$tray.Add_MouseClick({if($_.Button -eq 'Left'){$form.Show();$form.WindowState='Normal';$form.Activate()}})
$agentItem=$menu.Items.Add('Open Payesta Agent');$agentItem.Add_Click({OpenAgent});$stopAgentItem=$menu.Items.Add('Stop Payesta Agent');$stopAgentItem.Add_Click({try{StopAgent}catch{Log $_.Exception.Message}});$restartAgentItem=$menu.Items.Add('Restart Payesta Agent');$restartAgentItem.Add_Click({try{StopAgent;OpenAgent}catch{Log $_.Exception.Message}});$modelItem=$menu.Items.Add('Models / VRAM');$modelItem.Add_Click({$form.Show();$form.WindowState='Normal';ShowModelManager});$start=$menu.Items.Add('Start All');$start.Add_Click({Act 'Start' $true});$stop=$menu.Items.Add('Stop All');$stop.Add_Click({Act 'Stop' $true});$exit=$menu.Items.Add('Exit (stop owned services)');$script:quitting=$false;$exit.Add_Click({try{StopAgent}catch{Log $_.Exception.Message;return};Act 'Stop' $true;if(@($services|Where-Object {(Owned $_) -or @($_.LastTree|Where-Object {SameProcess $_}).Count -gt 0}).Count -gt 0){Log 'Exit blocked: owned service remains running';return};$script:quitting=$true;$form.Close()})
$form.Add_FormClosing({if(!$script:quitting -and $_.CloseReason -eq 'UserClosing'){$_.Cancel=$true;$form.Hide()}})
InitializeModelManager $modelsTab
InitializeTasks $tasksTab
$tabs.Add_SelectedIndexChanged({if($tabs.SelectedTab -eq $modelsTab){try{& $script:model_refresh}catch{Log $_.Exception.Message}}elseif($tabs.SelectedTab -eq $resourcesTab){RefreshResources}elseif($tabs.SelectedTab -eq $tasksTab){try{RefreshTasks}catch{$script:taskNote.Text=$_.Exception.Message}}})
$timer=New-Object Windows.Forms.Timer;$timer.Interval=5000;$timer.Add_Tick({try{RefreshStatus;if($tabs.SelectedTab -eq $resourcesTab -and $form.Visible){RefreshResources};if($tabs.SelectedTab -eq $tasksTab -and $form.Visible){try{RefreshTasks}catch{$script:taskNote.Text=$_.Exception.Message}}}catch{Log $_.Exception.Message}});$timer.Start()
try{Log 'Ready. External services are never stopped.';RefreshStatus;[Windows.Forms.Application]::Run($form)}finally{$timer.Stop();$script:model_mt.Stop();$script:model_mt.Dispose();$tray.Visible=$false;$tray.Dispose();foreach($i in $icons.Values){$i.Dispose()};foreach($i in $trayIcons.Values){$i.Dispose()};$mutex.ReleaseMutex();$mutex.Dispose()}
