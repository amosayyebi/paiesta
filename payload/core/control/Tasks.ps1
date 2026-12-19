# Local scheduler management. External Python calls run asynchronously; UI timer polls completion.
function StartTaskCommand([string]$command,[string]$id,[string]$file,[scriptblock]$completion){
 if($script:taskPending){$script:taskNote.Text='A scheduler request is already running; please wait.';return}
 $py=Join-Path $root '.venv-mcp1\Scripts\python.exe'
 $engine=Join-Path $root 'scheduler\engine.py'
 $args=(Quote $engine)+' '+$command
 if($id){if($id -notmatch '^[a-f0-9]{32}$'){throw 'Invalid task ID'};$args+=' '+$id}
 if($file){$args+=' --input-file '+(Quote $file)}
 $tag=[guid]::NewGuid().ToString('N');$out=Join-Path $root ('logs\task-'+$tag+'.out');$err=Join-Path $root ('logs\task-'+$tag+'.err')
 # Task names/queries are free text and often non-ASCII (e.g. Persian). Without
 # forcing UTF-8 here, Python's stdout falls back to the console code page when
 # redirected to a file, and 'list' (which prints task names/queries) can throw
 # a UnicodeEncodeError and exit non-zero while 'create' (ASCII-only reply) and
 # the always-running Scheduler Service (which sets these same two variables
 # itself) both keep working — exactly the "runs fine but tab shows nothing"
 # split this guards against.
 $envOverride=@{PYTHONUTF8='1';PYTHONIOENCODING='utf-8'}
 $old=@{};foreach($k in $envOverride.Keys){$old[$k]=[Environment]::GetEnvironmentVariable($k,'Process');[Environment]::SetEnvironmentVariable($k,$envOverride[$k],'Process')}
 try{
  $proc=Start-Process -FilePath $py -ArgumentList $args -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err -PassThru -ErrorAction Stop
  # Cache the process handle so ExitCode is readable after exit (PS 5.1).
  $null=$proc.Handle
  $script:taskPending=@{process=$proc;out=$out;err=$err;completion=$completion;input=$file}
  $script:taskNote.Text='Scheduler request running…'
 }catch{Remove-Item $out,$err -Force -ErrorAction SilentlyContinue;if($file){Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue};throw}
 finally{foreach($k in $old.Keys){[Environment]::SetEnvironmentVariable($k,$old[$k],'Process')}}
}
function CompleteTaskCommand {
 $pending=$script:taskPending;if(!$pending){return}
 # Check completion before touching any resource: the cleanup below runs in
 # finally, and an early return from inside try would dispose the process and
 # delete its output files while the scheduler request is still running.
 if(!$pending.process.HasExited){return}
 try{
  $exit=$pending.process.ExitCode
  $raw=if(Test-Path $pending.out){Get-Content $pending.out -Raw -Encoding UTF8 -ErrorAction SilentlyContinue}else{''}
  $stderr=if(Test-Path $pending.err){Get-Content $pending.err -Raw -Encoding UTF8 -ErrorAction SilentlyContinue}else{''}
  if($exit -ne 0){throw ('Scheduler command failed (exit '+$exit+'): '+$stderr)}
  $result=$raw|ConvertFrom-Json -ErrorAction Stop
  $callback=$pending.completion
  $script:taskPending=$null
  if($callback){& $callback $result}
 }catch{$script:taskPending=$null;$script:taskNote.Text=$_.Exception.Message;Log $_.Exception.Message}
 finally{$pending.process.Dispose();Remove-Item $pending.out,$pending.err -Force -ErrorAction SilentlyContinue;if($pending.input){Remove-Item -LiteralPath $pending.input -Force -ErrorAction SilentlyContinue}}
}
function GetTaskActionLabel($action){
 switch([string]$action){
  'web_search' {return 'Web search'}
  'memory_search' {return 'Memory search'}
  'memory_add' {return 'Add to memory'}
  default {return [string]$action}
 }
}
function GetTaskDescription($task){
 $data=$null
 try{
  if($task.args -is [string]){$data=$task.args|ConvertFrom-Json -ErrorAction Stop}else{$data=$task.args}
 }catch{$data=$null}
 $description=''
 switch([string]$task.action){
  'web_search' {if($data.query){$description='Search the web for: '+[string]$data.query}}
  'memory_search' {if($data.query){$description='Search saved memory for: '+[string]$data.query}}
  'memory_add' {
   $parts=@();if($data.subject){$parts+=('Subject: '+[string]$data.subject)};if($data.content){$parts+=('Content: '+[string]$data.content)}
   $description=$parts -join ' | '
  }
 }
 if([string]::IsNullOrWhiteSpace($description) -and $data){try{$description=$data|ConvertTo-Json -Compress -Depth 5}catch{}}
 if([string]::IsNullOrWhiteSpace($description)){$description='No task details provided'}
 return ($description -replace '\s+',' ').Trim()
}
function RenderTasks($items){
 $id=if($script:taskGrid.SelectedRows.Count){[string]$script:taskGrid.SelectedRows[0].Cells[0].Value}else{''}
 $script:taskGrid.Rows.Clear()
 foreach($t in @($items)){
  if(!$t){continue}
  $due=if($t.state -eq 'active'){([DateTimeOffset]::Parse($t.next_due_utc)).ToLocalTime().ToString('yyyy-MM-dd HH:mm:ss')}else{'-'}
  $description=GetTaskDescription $t
  $displayDescription=if($description.Length -gt 180){$description.Substring(0,177)+'…'}else{$description}
  $i=$script:taskGrid.Rows.Add($t.id,$t.name,$displayDescription,(GetTaskActionLabel $t.action),$t.state,$due,$t.attempts,$t.successes,$t.last_status)
  $script:taskGrid.Rows[$i].Cells[1].ToolTipText=$description
  $script:taskGrid.Rows[$i].Cells[2].ToolTipText=$description
  if($id -eq $t.id){$script:taskGrid.ClearSelection();$script:taskGrid.Rows[$i].Selected=$true}
 }
 $dbFile=Join-Path $root 'data\qad.sqlite'
 $dbInfo=if(Test-Path -LiteralPath $dbFile){$fi=Get-Item -LiteralPath $dbFile;('{0} ({1:N0} KB, modified {2:yyyy-MM-dd HH:mm:ss})' -f $fi.FullName,($fi.Length/1KB),$fi.LastWriteTime)}else{'data\qad.sqlite not found under '+$root}
 $script:taskNote.Text="Description shows the task parameters/query. Hover over a description to read its full text. Results in History and QAD latest_jobs. DB: $dbInfo"
}
function RefreshTasks {StartTaskCommand 'list' '' '' {param($items)RenderTasks $items}}
function SelectedTask {if(!$script:taskGrid.SelectedRows.Count){throw 'Select a task first'};return [string]$script:taskGrid.SelectedRows[0].Cells[0].Value}
function ShowTaskHistory {$id=SelectedTask;StartTaskCommand 'history' $id '' {param($rows)$script:taskHistory.Text=($rows|ConvertTo-Json -Depth 8)}}
function NewSchedulerTask {
 $d=New-Object Windows.Forms.Form;$d.Text='New Payesta task';$d.Size=New-Object Drawing.Size(550,460);$d.StartPosition='CenterParent';$d.FormBorderStyle='FixedDialog';$d.MaximizeBox=$false;$d.MinimizeBox=$false
 $hint=New-Object Windows.Forms.Label;$hint.Dock='Top';$hint.Height=48
 $hint.Text="Action is the OPERATION the task performs, not its topic — the subject/query text below can be about anything, in any language. Only these three bounded operations are supported by design (no arbitrary code/shell/LLM jobs); ask to add a new specific operation if one of these three truly doesn't fit."
 $d.Controls.Add($hint)
 $layout=New-Object Windows.Forms.TableLayoutPanel;$layout.Dock='Fill';$layout.ColumnCount=2;$layout.RowCount=7;$layout.Padding=New-Object Windows.Forms.Padding(10);[void]$layout.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new('Percent',30));[void]$layout.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new('Percent',70));$d.Controls.Add($layout)
 $name=New-Object Windows.Forms.TextBox;$action=New-Object Windows.Forms.ComboBox;$action.DropDownStyle='DropDownList';$action.Items.AddRange(@('memory_search','memory_add','web_search'));$action.SelectedIndex=0
 $subject=New-Object Windows.Forms.TextBox;$content=New-Object Windows.Forms.TextBox;$content.Multiline=$true;$content.Height=75
 $interval=New-Object Windows.Forms.NumericUpDown;$interval.Minimum=10;$interval.Maximum=31536000;$interval.Value=30
 $max=New-Object Windows.Forms.NumericUpDown;$max.Minimum=1;$max.Maximum=100;$max.Value=1
 $fields=@($name,$action,$subject,$content,$interval,$max);$labels=@('Name','Action','Subject (write only)','Content / query','Delay / interval (sec)','Max runs (1-100)')
 for($i=0;$i -lt $fields.Count;$i++){ $l=New-Object Windows.Forms.Label;$l.Text=$labels[$i];$l.AutoSize=$true;$fields[$i].Dock='Top';$layout.Controls.Add($l,0,$i);$layout.Controls.Add($fields[$i],1,$i) }
 $ok=New-Object Windows.Forms.Button;$ok.Text='Register task';$ok.DialogResult='OK';$layout.Controls.Add($ok,1,6);$d.AcceptButton=$ok
 try{Invoke-PaiestaTheme $d}catch{}
 if($d.ShowDialog($form) -ne 'OK'){$d.Dispose();return}
 $kind=[string]$action.SelectedItem;$args=if($kind -eq 'memory_add'){@{subject=$subject.Text;content=$content.Text}}else{@{query=$content.Text}}
 $obj=@{name=$name.Text;action=$kind;args=$args;interval_seconds=[int]$interval.Value;max_runs=[int]$max.Value};$d.Dispose()
 if($kind -eq 'memory_add'){if([Windows.Forms.MessageBox]::Show('Authorize this scheduled action and cadence? Repeated memory writes create repeated records.','Confirm','YesNo') -ne 'Yes'){return}}
 $f=Join-Path $root ('logs\task-create-'+[guid]::NewGuid().ToString('N')+'.json')
 [IO.File]::WriteAllText($f,($obj|ConvertTo-Json -Depth 5),[Text.UTF8Encoding]::new($false));StartTaskCommand 'create' '' $f {param($result)Log ('Task registered: '+$result.id);RefreshTasks}
}
function InitializeTasks($page){
 $script:taskGrid=New-Object Windows.Forms.DataGridView;$script:taskGrid.Dock='Top';$script:taskGrid.Height=230;$script:taskGrid.ReadOnly=$true;$script:taskGrid.AllowUserToAddRows=$false;$script:taskGrid.AllowUserToDeleteRows=$false;$script:taskGrid.SelectionMode='FullRowSelect';$script:taskGrid.MultiSelect=$false;$script:taskGrid.AutoSizeColumnsMode='Fill';$script:taskGrid.RowHeadersVisible=$false
 foreach($c in 'ID','Name','Description','Action','State','Next (local)','Attempts','Successes','Last outcome'){[void]$script:taskGrid.Columns.Add($c,$c)};$script:taskGrid.Columns[0].Visible=$false
 $script:taskGrid.Columns[1].FillWeight=18;$script:taskGrid.Columns[2].FillWeight=42;$script:taskGrid.Columns[3].FillWeight=12;$script:taskGrid.Columns[4].FillWeight=9;$script:taskGrid.Columns[5].FillWeight=16;$script:taskGrid.Columns[6].FillWeight=8;$script:taskGrid.Columns[7].FillWeight=8;$script:taskGrid.Columns[8].FillWeight=14
 $script:taskGrid.Columns[2].DefaultCellStyle.WrapMode=[Windows.Forms.DataGridViewTriState]::True;$script:taskGrid.AutoSizeRowsMode='AllCells'
 $buttons=New-Object Windows.Forms.FlowLayoutPanel;$buttons.Dock='Top';$buttons.Height=42
 $script:taskNote=New-Object Windows.Forms.Label;$script:taskNote.Dock='Top';$script:taskNote.Height=36
 $script:taskHistory=New-Object Windows.Forms.TextBox;$script:taskHistory.Dock='Fill';$script:taskHistory.Multiline=$true;$script:taskHistory.ReadOnly=$true;$script:taskHistory.ScrollBars='Both'
 $page.Controls.Add($script:taskHistory);$page.Controls.Add($script:taskNote);$page.Controls.Add($buttons);$page.Controls.Add($script:taskGrid)
 $add={param($label,$handler) $b=New-Object Windows.Forms.Button;$b.Text=$label;$b.AutoSize=$true;$b.Add_Click($handler);$buttons.Controls.Add($b)}
 & $add 'New Task' {try{NewSchedulerTask}catch{$script:taskNote.Text=$_.Exception.Message}}
 & $add 'Refresh' {try{RefreshTasks}catch{$script:taskNote.Text=$_.Exception.Message}}
 $script:taskTimer=New-Object Windows.Forms.Timer;$script:taskTimer.Interval=300;$script:taskTimer.Add_Tick({CompleteTaskCommand});$script:taskTimer.Start()
 & $add 'History' {try{ShowTaskHistory}catch{$script:taskNote.Text=$_.Exception.Message}}
 foreach($op in 'pause','resume','run_now','delete'){$b=New-Object Windows.Forms.Button;$b.Text=$op;$b.Tag=$op;$b.AutoSize=$true;$b.Add_Click({param($sender,$eventArgs) try{$operation=[string]$sender.Tag;if($operation -eq 'delete' -and [Windows.Forms.MessageBox]::Show('Remove task definition? History will be kept.','Confirm','YesNo') -ne 'Yes'){return};$id=SelectedTask;StartTaskCommand $operation $id '' {param($result)RefreshTasks}}catch{$script:taskNote.Text=$_.Exception.Message}});$buttons.Controls.Add($b)}
}
