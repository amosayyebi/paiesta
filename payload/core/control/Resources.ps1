# Read-only, machine-wide telemetry. Missing counters are explicitly unavailable.
function InitializeResources($page){
 $layout=New-Object Windows.Forms.TableLayoutPanel;$layout.Dock='Fill';$layout.ColumnCount=2;$layout.RowCount=3;$layout.Padding=New-Object Windows.Forms.Padding(12)
 foreach($i in 1..2){[void]$layout.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new('Percent',50))}
 foreach($i in 1..2){[void]$layout.RowStyles.Add([Windows.Forms.RowStyle]::new('Percent',45))};[void]$layout.RowStyles.Add([Windows.Forms.RowStyle]::new('Percent',10))
 $script:resourceCards=@{}
 $i=0;foreach($name in 'CPU','RAM','GPU','VRAM'){
  $g=New-Object Windows.Forms.GroupBox;$g.Text=$name;$g.Dock='Fill';$g.Padding=New-Object Windows.Forms.Padding(14);$g.Font=New-PaiestaFont 'Segoe UI' 12
  $value=New-Object Windows.Forms.Label;$value.Dock='Top';$value.Height=45;$value.Font=New-PaiestaFont 'Segoe UI' 20 ([Drawing.FontStyle]::Bold);$value.Text='--'
  $progress=New-Object Windows.Forms.ProgressBar;$progress.Dock='Top';$progress.Height=20;$progress.Maximum=100
  $detail=New-Object Windows.Forms.Label;$detail.Dock='Fill';$detail.Text='Waiting for sample';$detail.Padding=New-Object Windows.Forms.Padding(0,12,0,0);$detail.Font=New-PaiestaFont 'Segoe UI' 10
  $g.Controls.Add($detail);$g.Controls.Add($progress);$g.Controls.Add($value);$layout.Controls.Add($g,($i%2),[int][math]::Floor($i/2));$script:resourceCards[$name]=@{Value=$value;Bar=$progress;Detail=$detail};$i++
 }
 $script:resourceStamp=New-Object Windows.Forms.Label;$script:resourceStamp.Dock='Fill';$script:resourceStamp.Text='System totals, not Payesta-only usage. NVIDIA GPU telemetry.';$layout.Controls.Add($script:resourceStamp,0,2);$layout.SetColumnSpan($script:resourceStamp,2);$page.Controls.Add($layout)
}
function SetResource($name,$percent,$detail){
 $c=$script:resourceCards[$name];$c.Detail.Text=$detail
 if($null -eq $percent){$c.Value.Text='Unavailable';$c.Bar.Value=0;return}
 $v=[math]::Min(100,[math]::Max(0,[double]$percent));$c.Value.Text=('{0:0.0}%' -f $v);$c.Bar.Value=[int]$v
 try{Set-PaiestaProgressColor $c.Bar $v}catch{}
}
function RefreshResources {
 if($script:resourcesRefreshBusy){return};$script:resourcesRefreshBusy=$true
 try{
 try{$cpu=Get-CimInstance Win32_Processor -ErrorAction Stop;$load=@($cpu|Where-Object {$null -ne $_.LoadPercentage});if(!$load.Count){throw 'No CPU sample'};$avg=($load|Measure-Object LoadPercentage -Average).Average;SetResource 'CPU' $avg (('{0} logical processors' -f (($cpu|Measure-Object NumberOfLogicalProcessors -Sum).Sum)))}catch{SetResource 'CPU' $null 'CPU counter unavailable'}
 try{$os=Get-CimInstance Win32_OperatingSystem -ErrorAction Stop;$total=[double]$os.TotalVisibleMemorySize;$free=[double]$os.FreePhysicalMemory;if($total -le 0){throw 'No RAM sample'};SetResource 'RAM' (100*($total-$free)/$total) ('{0:0.0} / {1:0.0} GiB used; {2:0.0} GiB free' -f (($total-$free)/1MB),($total/1MB),($free/1MB))}catch{SetResource 'RAM' $null 'RAM counter unavailable'}
 try{$n=Get-Command nvidia-smi.exe -ErrorAction Stop;$raw=RunHidden $n.Source '--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu --format=csv,noheader,nounits' 3000;$rows=@($raw -split '\r?\n'|Where-Object {$_.Trim()});if(!$rows.Count){throw 'No GPU sample'};$parts=$rows[0] -split ',\s*';if($parts.Count -ne 5){throw 'Invalid GPU sample'};$u=0.0;$used=0.0;$total=0.0;$culture=[Globalization.CultureInfo]::InvariantCulture;$style=[Globalization.NumberStyles]::Float
 if([double]::TryParse($parts[3],$style,$culture,[ref]$u)){SetResource 'GPU' $u ($parts[0]+' | '+$parts[4]+' C | GPU 0 of '+$rows.Count)}else{SetResource 'GPU' $null $parts[0]}
 if([double]::TryParse($parts[1],$style,$culture,[ref]$used) -and [double]::TryParse($parts[2],$style,$culture,[ref]$total) -and $total -gt 0){SetResource 'VRAM' (100*$used/$total) ('{0:0} / {1:0} MiB used; {2:0} MiB free' -f $used,$total,($total-$used))}else{SetResource 'VRAM' $null 'GPU memory counter unavailable'}
 }catch{SetResource 'GPU' $null 'NVIDIA telemetry unavailable';SetResource 'VRAM' $null 'NVIDIA telemetry unavailable'}
 $script:resourceStamp.Text='Updated '+(Get-Date -Format 'HH:mm:ss')+' | System totals | NVIDIA GPU 0 | read-only monitoring'
 }finally{$script:resourcesRefreshBusy=$false}
}
