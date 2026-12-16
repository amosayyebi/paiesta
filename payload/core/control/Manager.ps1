# Loaded by Control.ps1. All destructive operations are scoped to the recorded Paiesta process tree.
function GetModelLimit {
 $f=Join-Path $root 'control\model-limit.txt'
 if(Test-Path $f){$v=0;if([int]::TryParse((Get-Content $f -Raw).Trim(),[ref]$v) -and $v -ge 1 -and $v -le 3){return $v}}
 return 1
}
function RunHidden($exe,$arguments,$timeout=4000){
 $si=New-Object Diagnostics.ProcessStartInfo;$si.FileName=$exe;$si.Arguments=$arguments;$si.UseShellExecute=$false;$si.CreateNoWindow=$true;$si.RedirectStandardOutput=$true;$si.RedirectStandardError=$true;$si.StandardOutputEncoding=[Text.Encoding]::UTF8;$si.StandardErrorEncoding=[Text.Encoding]::UTF8
 $proc=[Diagnostics.Process]::Start($si)
 try{$output=$proc.StandardOutput.ReadToEndAsync();$err=$proc.StandardError.ReadToEndAsync();if(!$proc.WaitForExit($timeout)){$proc.Kill();throw "Command timed out: $exe"};if($proc.ExitCode -ne 0){throw "$exe failed: $($err.Result)"};return $output.Result}finally{$proc.Dispose()}
}
function InvokeHiddenKill([int]$processId){[void](RunHidden (Join-Path $env:SystemRoot 'System32\taskkill.exe') "/PID $processId /T /F" 10000)}
function OwnerPath {Join-Path $root 'logs\agent-owner.json'}
function AgentRecord {if(Test-Path (OwnerPath)){Get-Content (OwnerPath) -Raw|ConvertFrom-Json}}
function ProcessMatches($record,$process){return ($null -ne $process -and [int]$record.pid -eq [int]$process.ProcessId -and [string]$record.created -eq $process.CreationDate.ToUniversalTime().Ticks.ToString() -and [string]$record.exe -eq [string]$process.ExecutablePath)}
function UpdateAgentTree($rows=$null) {
 $record=AgentRecord;if(!$record){return}
 if($null -eq $rows){$rows=@(Get-CimInstance Win32_Process -ErrorAction Stop)}
 $ids=@{}
 $known=@($record)+@($record.children|Where-Object {$_})
 foreach($k in $known){
  $match=$rows|Where-Object {$_.ProcessId -eq $k.pid}|Select-Object -First 1
  if(ProcessMatches $k $match){$ids[[int]$match.ProcessId]=$true}
 }
 # Desktop launchers may exit after handing off to the GUI process. Recover only
 # a direct child with the recorded executable and a narrow creation-time window.
 if($record.mode -eq 'Desktop' -and $record.launchUtc -and !$ids.ContainsKey([int]$record.pid)){
  $anchor=$rows|Where-Object {$_.ProcessId -eq $record.pid}|Select-Object -First 1
  if(!$anchor){
   $start=[DateTime]::Parse([string]$record.launchUtc).ToUniversalTime()
   foreach($proc in $rows){
    if($proc.ParentProcessId -eq $record.pid -and $proc.ExecutablePath -eq $record.exe -and $proc.CommandLine -notmatch '--type=' -and $proc.CreationDate.ToUniversalTime() -ge $start.AddSeconds(-1) -and $proc.CreationDate.ToUniversalTime() -le $start.AddSeconds(30)){
     $ids[[int]$proc.ProcessId]=$true
    }
   }
  }
 }
 do{
  $changed=$false
  foreach($proc in $rows){
   if($ids.ContainsKey([int]$proc.ParentProcessId) -and !$ids.ContainsKey([int]$proc.ProcessId)){
    $parent=$rows|Where-Object {$_.ProcessId -eq $proc.ParentProcessId}|Select-Object -First 1
    if($parent -and $proc.CreationDate -ge $parent.CreationDate -and $proc.ExecutablePath){
     $ids[[int]$proc.ProcessId]=$true;$changed=$true
    }
   }
  }
 }while($changed)
 $record.children=@($rows|Where-Object {$ids.ContainsKey([int]$_.ProcessId) -and $_.ProcessId -ne $record.pid}|ForEach-Object {@{pid=$_.ProcessId;created=$_.CreationDate.ToUniversalTime().Ticks.ToString();exe=$_.ExecutablePath;processName=$_.Name}})
 $record|ConvertTo-Json -Depth 6|Set-Content (OwnerPath) -Encoding UTF8
 return $record
}
function StopAgent {
 $record=UpdateAgentTree
 if(!$record){$others=@(Get-Process -Name OpenCode,opencode-cli,opencode -ErrorAction SilentlyContinue);if($others.Count){throw 'Unowned OpenCode is running. Close it manually; no foreign process was stopped.'};Log 'No owned OpenCode running';return}
 $known=@($record)+@($record.children|Where-Object {$_})
 # Stop only identities verified against current executable and creation time.
 foreach($k in $known){$proc=Get-CimInstance Win32_Process -Filter ('ProcessId='+[int]$k.pid);if(ProcessMatches $k $proc){try{InvokeHiddenKill ([int]$k.pid)}catch{Log $_.Exception.Message}}}
 $deadline=(Get-Date).AddSeconds(10)
 do{ $alive=@(foreach($k in $known){$proc=Get-CimInstance Win32_Process -Filter ('ProcessId='+[int]$k.pid);if(ProcessMatches $k $proc){$k.pid}});if(!$alive.Count){break};Start-Sleep -Milliseconds 250 }while((Get-Date) -lt $deadline)
 if($alive.Count){throw "Agent stop not verified: $($alive -join ',')"}
 $others=@(Get-Process -Name OpenCode,opencode-cli,opencode -ErrorAction SilentlyContinue);if($others.Count){throw 'An unowned or detached OpenCode remains; close it manually.'}
 Remove-Item (OwnerPath) -ErrorAction SilentlyContinue;Log 'Owned OpenCode agent process tree stopped and verified.'
}
function RouterGuard {
 $s=$services[0];if(!(Owned $s) -or !(EndpointOwned $s @(Tree $s))){throw 'Start the owned Paiesta llama Router first. External servers are not controlled.'}
}
function ReadModels {RouterGuard;$r=Invoke-RestMethod -Uri 'http://127.0.0.1:9931/models' -TimeoutSec 3 -ErrorAction Stop;if($null -eq $r.data){throw 'Router did not return model data'};return @($r.data|Where-Object {$_})}
function ModelStatus($m){if($m.status -is [string]){return $m.status};if($m.status.value){if($m.status.failed){return 'failed'};return [string]$m.status.value};return 'unknown'}
function ModelAction($verb,$name){RouterGuard;$r=Invoke-RestMethod -Uri ('http://127.0.0.1:9931/models/'+$verb) -Method Post -ContentType 'application/json' -Body (@{model=$name}|ConvertTo-Json -Compress) -TimeoutSec 8 -ErrorAction Stop;if($r.success -ne $true){throw "Router did not confirm $verb for $name"};Log "Router accepted $verb for $name; refresh status to verify."}
function PresetSections {
 $file=Join-Path $root 'models\models.ini';$lines=[IO.File]::ReadAllLines($file);$section='';foreach($line in $lines){if($line -match '^\s*\[([^\]]+)\]'){$section=$Matches[1]}elseif($section -and $section -ne '*' -and $line -match '^\s*ctx-size\s*=\s*(\d+)') { [pscustomobject]@{Name=$section;Context=[int]$Matches[1]} }}
}
function SaveContext($name,[int]$size){
 if((Owned $services[0]) -or (PortBusy $services[0])){throw 'Stop llama Router before changing context settings.'}
 if($size -lt 1024 -or $size -gt 262144){throw 'Context must be between 1024 and 262144.'}
 $iniFile=Join-Path $root 'models\models.ini'
 $configFile=Join-Path $root 'opencode.json'
 if(!(Test-Path -LiteralPath $iniFile)){throw 'models.ini not found.'}
 if(!(Test-Path -LiteralPath $configFile)){throw 'Paiesta opencode.json not found.'}

 # Validate both target settings before writing either file.
 $lines=[IO.File]::ReadAllLines($iniFile)
 $section='';$count=0
 for($idx=0;$idx -lt $lines.Length;$idx++){
  if($lines[$idx] -match '^\s*\[([^\]]+)\]'){$section=$Matches[1]}
  elseif($section -ceq $name -and $lines[$idx] -match '^\s*ctx-size\s*='){$lines[$idx]='ctx-size = '+$size;$count++}
 }
 if($count -ne 1){throw 'Expected exactly one context setting in models.ini; no change made.'}

 $cfg=Get-Content -LiteralPath $configFile -Raw -Encoding UTF8 | ConvertFrom-Json
 if(!$cfg.providers -or !$cfg.providers.'paiesta-local' -or !$cfg.providers.'paiesta-local'.models){throw 'Paiesta local model provider is missing from opencode.json.'}
 $modelProperty=$cfg.providers.'paiesta-local'.models.PSObject.Properties[$name]
 if(!$modelProperty){throw "Model '$name' is missing from opencode.json; no change made."}
 if(!$modelProperty.Value.limit){throw "Model '$name' has no limit configuration in opencode.json; no change made."}
 $modelProperty.Value.limit.context=$size

 $stamp=Get-Date -Format 'yyyyMMdd-HHmmss-fff'
 $iniBackup=$iniFile+'.backup-'+$stamp+'.bak'
 $jsonBackup=$configFile+'.backup-'+$stamp+'.bak'
 $iniTemp=$iniFile+'.tmp-'+$stamp
 $jsonTemp=$configFile+'.tmp-'+$stamp
 Copy-Item -LiteralPath $iniFile -Destination $iniBackup -ErrorAction Stop
 Copy-Item -LiteralPath $configFile -Destination $jsonBackup -ErrorAction Stop
 $utf8=[System.Text.UTF8Encoding]::new($false)
 $iniReplaced=$false;$jsonReplaced=$false
 try{
  [IO.File]::WriteAllLines($iniTemp,$lines,$utf8)
  $jsonText=ConvertTo-Json -InputObject $cfg -Depth 100
  [IO.File]::WriteAllText($jsonTemp,($jsonText+[Environment]::NewLine),$utf8)
  [IO.File]::Replace($iniTemp,$iniFile,$null);$iniReplaced=$true
  [IO.File]::Replace($jsonTemp,$configFile,$null);$jsonReplaced=$true
 }catch{
  if($iniReplaced){Copy-Item -LiteralPath $iniBackup -Destination $iniFile -Force -ErrorAction SilentlyContinue}
  if($jsonReplaced){Copy-Item -LiteralPath $jsonBackup -Destination $configFile -Force -ErrorAction SilentlyContinue}
  throw "Context update failed; original configuration was restored where necessary. $($_.Exception.Message)"
 }finally{
  Remove-Item -LiteralPath $iniTemp,$jsonTemp -Force -ErrorAction SilentlyContinue
 }
 Log "Context saved in models.ini and opencode.json: $name = $size. Restart Router and Agent; backups: $iniBackup ; $jsonBackup"
}

function InitializeModelManager($dlg) {
 try{if(-not ('PayestaProgressNative' -as [type])){Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public static class PayestaProgressNative { [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, int m, IntPtr w, IntPtr l); }'}}catch{}
 $script:model_mg=New-Object Windows.Forms.DataGridView;$script:model_mg.Dock='Top';$script:model_mg.Height=260;$script:model_mg.ReadOnly=$true;$script:model_mg.AllowUserToAddRows=$false;$script:model_mg.MultiSelect=$false;$script:model_mg.SelectionMode='FullRowSelect';$script:model_mg.AutoSizeColumnsMode='Fill';foreach($col in 'Model','State','Preset context'){[void]$script:model_mg.Columns.Add($col,$col)}
 $script:model_gpu=New-Object Windows.Forms.Label;$script:model_gpu.Dock='Top';$script:model_gpu.Height=45
 $script:model_vram=New-Object Windows.Forms.ProgressBar;$script:model_vram.Dock='Top';$script:model_vram.Height=18
 $script:vramTip=New-Object Windows.Forms.ToolTip;$script:vramTip.SetToolTip($script:model_vram,'VRAM usage: total GPU memory used by all applications')
 $script:model_note=New-Object Windows.Forms.Label;$script:model_note.Dock='Fill';$script:model_note.Text='Stop Agent before unloading an active model. Router status is not a generation indicator.'
 $script:model_buttons=New-Object Windows.Forms.FlowLayoutPanel;$script:model_buttons.Dock='Top';$script:model_buttons.Height=110
 $dlg.Controls.Add($script:model_note);$dlg.Controls.Add($script:model_buttons);$dlg.Controls.Add($script:model_mg);$dlg.Controls.Add($script:model_vram);$dlg.Controls.Add($script:model_gpu)
 $script:model_refresh={
  $selected=if($script:model_mg.SelectedRows.Count){[string]$script:model_mg.SelectedRows[0].Cells[0].Value}else{''};$script:model_mg.Rows.Clear();$preset=@(PresetSections);$live=@();try{$live=@(ReadModels);$script:model_note.Text='Live router status. Load/unload requests are verified on refresh.'}catch{$script:model_note.Text=$_.Exception.Message}
  foreach($m in $preset){$match=$live|Where-Object {$_.id -ceq $m.Name}|Select-Object -First 1;$state=if($match){ModelStatus $match}else{'Unavailable / router offline'};$idx=$script:model_mg.Rows.Add($m.Name,$state,$m.Context);if($m.Name -eq $selected){$script:model_mg.ClearSelection();$script:model_mg.Rows[$idx].Selected=$true};if($state -eq 'loaded'){$script:model_mg.Rows[$idx].DefaultCellStyle.ForeColor=[Drawing.Color]::DarkGreen}}
  foreach($m in $live){if($m.id -notin @($preset.Name)){[void]$script:model_mg.Rows.Add($m.id,(ModelStatus $m),'-')}}
  try{$n=Get-Command nvidia-smi.exe -ErrorAction Stop;$raw=(RunHidden $n.Source '--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu --format=csv,noheader,nounits' 3000).Trim();$parts=($raw -split '\r?\n')[0] -split ',\s*';$used=0.0;$total=0.0;if($parts.Count -ne 5 -or ![double]::TryParse($parts[1],[ref]$used) -or ![double]::TryParse($parts[2],[ref]$total) -or $total -le 0){throw 'GPU telemetry invalid'};$script:model_vram.Value=[int][math]::Min(100,[math]::Max(0,100*$used/$total));$pct=100*$used/$total;$colorState=if($pct -ge 90){2}elseif($pct -ge 75){3}else{1};if('PayestaProgressNative' -as [type]){[void][PayestaProgressNative]::SendMessage($script:model_vram.Handle,1040,[IntPtr]$colorState,[IntPtr]::Zero)};$script:model_gpu.Text=('{0} | VRAM Usage: {1:0.0}% | {2} / {3} MiB | GPU {4}% | {5} C' -f $parts[0],$pct,$used,$total,$parts[3],$parts[4]);$script:vramTip.SetToolTip($script:model_vram,('VRAM Usage: {0:0.0}% | used {1:0} MiB | total {2:0} MiB | free {3:0} MiB' -f $pct,$used,$total,($total-$used)))}catch{$script:model_gpu.Text='VRAM Usage: unavailable (NVIDIA telemetry unavailable)';$script:model_vram.Value=0;$script:vramTip.SetToolTip($script:model_vram,'VRAM usage unavailable')}
 }
 $add={param($label,$action) $b=New-Object Windows.Forms.Button;$b.Text=$label;$b.AutoSize=$true;$b.Add_Click($action);$script:model_buttons.Controls.Add($b)}
 & $add 'Refresh' {try{& $script:model_refresh}catch{$script:model_note.Text=$_.Exception.Message}}
 & $add 'Load' {try{if(!$script:model_mg.SelectedRows.Count){throw 'Select model'};ModelAction 'load' ([string]$script:model_mg.SelectedRows[0].Cells[0].Value);& $script:model_refresh}catch{$script:model_note.Text=$_.Exception.Message;Log $_.Exception.Message}}
 & $add 'Unload' {try{if(!$script:model_mg.SelectedRows.Count){throw 'Select model'};if([Windows.Forms.MessageBox]::Show('Stop owned Agent and unload selected model? Active work will be interrupted.','Confirm','YesNo') -ne 'Yes'){return};StopAgent;ModelAction 'unload' ([string]$script:model_mg.SelectedRows[0].Cells[0].Value);& $script:model_refresh}catch{$script:model_note.Text=$_.Exception.Message;Log $_.Exception.Message}}
 & $add 'Unload All' {try{if([Windows.Forms.MessageBox]::Show('Stop owned Agent and unload all active models?','Confirm','YesNo') -ne 'Yes'){return};StopAgent;foreach($m in @(ReadModels)){if((ModelStatus $m) -in @('loaded','loading','sleeping')){ModelAction 'unload' $m.id}};& $script:model_refresh}catch{$script:model_note.Text=$_.Exception.Message;Log $_.Exception.Message}}
 & $add 'Emergency Stop' {try{if([Windows.Forms.MessageBox]::Show('Stop owned Agent and llama Router? All active generation will end.','Confirm','YesNo') -ne 'Yes'){return};try{StopAgent}catch{Log $_.Exception.Message};StopService $services[0];& $script:model_refresh}catch{$script:model_note.Text=$_.Exception.Message;Log $_.Exception.Message}}
 $script:model_limit=New-Object Windows.Forms.NumericUpDown;$script:model_limit.Minimum=1;$script:model_limit.Maximum=3;$script:model_limit.Value=GetModelLimit;$script:model_limit.Width=45;$script:model_buttons.Controls.Add($script:model_limit)
 & $add 'Save max models' {try{if((Owned $services[0]) -or (PortBusy $services[0])){throw 'Stop llama Router before changing max models.'};Set-Content (Join-Path $root 'control\model-limit.txt') ([string]$script:model_limit.Value) -Encoding ASCII;Log "Max models saved: $($script:model_limit.Value)";$script:model_note.Text='Saved; start Router to apply.'}catch{$script:model_note.Text=$_.Exception.Message}}
 $script:model_ctx=New-Object Windows.Forms.NumericUpDown;$script:model_ctx.Minimum=1024;$script:model_ctx.Maximum=262144;$script:model_ctx.Increment=1024;$script:model_ctx.Value=8192;$script:model_ctx.Width=85;$script:model_buttons.Controls.Add($script:model_ctx)
 $script:model_mg.Add_SelectionChanged({if($script:model_mg.SelectedRows.Count){$v=0;if([int]::TryParse([string]$script:model_mg.SelectedRows[0].Cells[2].Value,[ref]$v) -and $v -ge $script:model_ctx.Minimum -and $v -le $script:model_ctx.Maximum){$script:model_ctx.Value=$v}}})
 & $add 'Save selected context' {try{if(!$script:model_mg.SelectedRows.Count){throw 'Select model'};SaveContext ([string]$script:model_mg.SelectedRows[0].Cells[0].Value) ([int]$script:model_ctx.Value);& $script:model_refresh}catch{$script:model_note.Text=$_.Exception.Message}}
 $script:model_mt=New-Object Windows.Forms.Timer;$script:model_mt.Interval=30000;$script:model_mt.Add_Tick({if($form.Visible -and $tabs.SelectedTab -eq $modelsTab -and !$script:model_ctx.ContainsFocus -and !$script:model_limit.ContainsFocus){try{& $script:model_refresh}catch{$script:model_note.Text=$_.Exception.Message}}});$script:model_mt.Start()
}
function ShowModelManager {$tabs.SelectedTab=$modelsTab;try{& $script:model_refresh}catch{$script:model_note.Text=$_.Exception.Message}}
