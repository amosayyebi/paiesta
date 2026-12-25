# ModelHub.ps1 — "Add model from Hugging Face" + per-model settings dialogs,
# and the Connectors tab/card registry. Loaded by Control.ps1, after
# Manager.ps1 (needs $script:model_mg / $script:model_buttons / $script:model_refresh)
# and after Theme.ps1 (dialogs call Invoke-PaiestaTheme themselves).

# ---------------------------------------------------------------------------
# Async runner for model_ops.py — same shape as Tasks.ps1's StartTaskCommand,
# kept separate so a slow HuggingFace listing/download never blocks either
# the scheduler polling or the main status-refresh timer.
# ---------------------------------------------------------------------------
$script:hubPending = $null

function Test-PaiestaRepoId([string]$repo) {
    # HuggingFace repo ids are exactly owner/name; nothing else may become a path.
    return ($repo -match '^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$' -and $repo -notmatch '(^|/)\.\.(/|$)')
}

# Add-model dialog state machine. Phases: idle -> listing -> listed -> selected
# -> downloading -> registering -> done | failed. Close is a separate action and
# never re-enters the download handler, so a double-click cannot start a second
# download or register the model twice.
function Test-PaiestaAddModelCanList($state) {
    return (!$state.closed -and $state.phase -notin @('listing', 'downloading', 'registering'))
}

function Test-PaiestaAddModelCanDownload($state) {
    return (!$state.closed -and $state.phase -eq 'selected' -and $state.file -and $state.revision)
}

function Start-ModelOpCommand([string[]]$cmdArgs,[scriptblock]$completion,[Windows.Forms.Label]$statusLabel,[scriptblock]$failure,[hashtable]$state) {
    if ($script:hubPending) { $statusLabel.Text = 'یک عملیات مدل دیگر در حال اجراست؛ صبر کنید.'; return }
    $py = Join-Path $root '.venv-mcp1\Scripts\python.exe'
    $script = Join-Path $PSScriptRoot 'model_ops.py'
    if (!(Test-Path -LiteralPath $script)) { $statusLabel.Text = 'model_ops.py یافت نشد؛ نصب را به‌روزرسانی کنید.'; return }
    if (!(Test-Path -LiteralPath (Join-Path $root 'runtime_download.py'))) { $statusLabel.Text = 'runtime_download.py در ریشهٔ نصب نیست؛ نصب را به‌روزرسانی کنید.'; return }
    $quoted = (@((Quote $script)) + ($cmdArgs | ForEach-Object { Quote $_ })) -join ' '
    $tag = [guid]::NewGuid().ToString('N')
    $out = Join-Path $root ('logs\modelop-' + $tag + '.out')
    $err = Join-Path $root ('logs\modelop-' + $tag + '.err')
    try {
        $proc = Start-Process -FilePath $py -ArgumentList $quoted -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err -PassThru -ErrorAction Stop
        $null = $proc.Handle
        $script:hubPending = @{ process = $proc; out = $out; err = $err; completion = $completion; statusLabel = $statusLabel; failure = $failure; state = $state }
    } catch {
        Remove-Item $out, $err -Force -ErrorAction SilentlyContinue
        $statusLabel.Text = $_.Exception.Message
    }
}

function Complete-ModelOpCommand {
    $pending = $script:hubPending; if (!$pending) { return }
    if (!$pending.process.HasExited) { return }
    try {
        $exit = $pending.process.ExitCode
        $raw = if (Test-Path $pending.out) { Get-Content $pending.out -Raw -Encoding UTF8 -ErrorAction SilentlyContinue } else { '' }
        $stderr = if (Test-Path $pending.err) { Get-Content $pending.err -Raw -Encoding UTF8 -ErrorAction SilentlyContinue } else { '' }
        $script:hubPending = $null
        if ($pending.state -and $pending.state.closed) { return }
        if ($exit -ne 0) {
            if ($pending.failure) { & $pending.failure $stderr.Trim() } else { $pending.statusLabel.Text = ('خطا: ' + ($stderr.Trim())) }
            return
        }
        $result = $raw | ConvertFrom-Json -ErrorAction Stop
        if ($pending.completion) { & $pending.completion $result }
    } catch {
        $script:hubPending = $null
        if ($pending.state -and $pending.state.closed) { return }
        if ($pending.failure) { & $pending.failure $_.Exception.Message } else { $pending.statusLabel.Text = $_.Exception.Message }
    } finally {
        $pending.process.Dispose()
        Remove-Item $pending.out, $pending.err -Force -ErrorAction SilentlyContinue
    }
}
$script:hubTimer = New-Object Windows.Forms.Timer
$script:hubTimer.Interval = 400
$script:hubTimer.Add_Tick({ Complete-ModelOpCommand })
$script:hubTimer.Start()

# ---------------------------------------------------------------------------
# Reads the settings Set-PaiestaModelConfig would otherwise have to guess, so
# the "Model settings" dialog opens pre-filled with what is actually on disk.
# ---------------------------------------------------------------------------
function Get-PaiestaModelCurrentSettings([string]$name) {
    $iniFile = Join-Path $root 'models\models.ini'
    $lines = [Collections.Generic.List[string]]::new([IO.File]::ReadAllLines($iniFile))
    $section = Find-IniSection $lines $name
    if (!$section) { throw "Model not found in models.ini: $name" }
    $values = @{ CtxSize = 8192; Ngl = 999; Threads = 5; LoadOnStartup = $false }
    for ($i = $section.Start + 1; $i -lt $section.End; $i++) {
        if ($lines[$i] -match '^\s*ctx-size\s*=\s*(\d+)') { $values.CtxSize = [int]$Matches[1] }
        elseif ($lines[$i] -match '^\s*ngl\s*=\s*(\d+)') { $values.Ngl = [int]$Matches[1] }
        elseif ($lines[$i] -match '^\s*threads\s*=\s*(\d+)') { $values.Threads = [int]$Matches[1] }
        elseif ($lines[$i] -match '^\s*load-on-startup\s*=\s*1') { $values.LoadOnStartup = $true }
    }
    $configFile = Join-Path $root 'opencode.json'
    try {
        $cfg = Get-Content -LiteralPath $configFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $prop = $cfg.providers.'paiesta-local'.models.PSObject.Properties[$name]
        if ($prop) {
            $values.ToolsCapable = [bool]$prop.Value.capabilities.tools
            $values.OutputLimit = [int]$prop.Value.limit.output
        }
    } catch {}
    if (!$values.ContainsKey('ToolsCapable')) { $values.ToolsCapable = $false }
    if (!$values.ContainsKey('OutputLimit')) { $values.OutputLimit = [math]::Min(4096, $values.CtxSize) }
    return $values
}

# Shared field block used by both the "Add model" and "Model settings" dialogs,
# so the two never drift into asking for different things in different units.
function Add-PaiestaModelFieldGrid($layout,[int]$rowOffset,[hashtable]$initial) {
    $ctx = New-Object Windows.Forms.NumericUpDown; $ctx.Minimum = 1024; $ctx.Maximum = 262144; $ctx.Increment = 1024; $ctx.Width = 90; $ctx.Value = $initial.CtxSize
    $ngl = New-Object Windows.Forms.NumericUpDown; $ngl.Minimum = 0; $ngl.Maximum = 999; $ngl.Width = 70; $ngl.Value = $initial.Ngl
    $threads = New-Object Windows.Forms.NumericUpDown; $threads.Minimum = 1; $threads.Maximum = 256; $threads.Width = 70; $threads.Value = $initial.Threads
    $output = New-Object Windows.Forms.NumericUpDown; $output.Minimum = 1; $output.Maximum = 262144; $output.Increment = 256; $output.Width = 90; $output.Value = $initial.OutputLimit
    $startup = New-Object Windows.Forms.CheckBox; $startup.Text = 'بارگذاری خودکار هنگام شروع (load-on-startup)'; $startup.AutoSize = $true; $startup.Checked = [bool]$initial.LoadOnStartup
    $tools = New-Object Windows.Forms.CheckBox; $tools.Text = 'این مدل از Tool Calling پشتیبانی می‌کند'; $tools.AutoSize = $true; $tools.Checked = [bool]$initial.ToolsCapable
    $rows = @(
        @('طول کانتکس (ctx-size)', $ctx), @('لایه‌های روی GPU (ngl)', $ngl),
        @('Threads', $threads), @('سقف خروجی (output limit)', $output)
    )
    for ($i = 0; $i -lt $rows.Count; $i++) {
        $l = New-Object Windows.Forms.Label; $l.Text = $rows[$i][0]; $l.AutoSize = $true; $rows[$i][1].Dock = 'Top'
        $layout.Controls.Add($l, 0, $rowOffset + $i); $layout.Controls.Add($rows[$i][1], 1, $rowOffset + $i)
    }
    $layout.Controls.Add($startup, 1, $rowOffset + 4)
    $layout.Controls.Add($tools, 1, $rowOffset + 5)
    return @{ Ctx = $ctx; Ngl = $ngl; Threads = $threads; Output = $output; Startup = $startup; Tools = $tools }
}

# ---------------------------------------------------------------------------
# "Model settings" — opens on the model selected in the grid, writes the
# three files together through Set-PaiestaModelConfig.
# ---------------------------------------------------------------------------
function Show-PaiestaModelSettings {
    if (!$script:model_mg.SelectedRows.Count) { throw 'یک مدل را از جدول انتخاب کنید.' }
    $name = [string]$script:model_mg.SelectedRows[0].Cells[0].Value
    $current = Get-PaiestaModelCurrentSettings $name
    $vision = Get-PaiestaModelVision $name

    $d = New-Object Windows.Forms.Form; $d.Text = "تنظیمات مدل — $name"; $d.Size = New-Object Drawing.Size(540,540)
    $d.StartPosition = 'CenterParent'; $d.FormBorderStyle = 'FixedDialog'; $d.MaximizeBox = $false; $d.MinimizeBox = $false
    $layout = New-Object Windows.Forms.TableLayoutPanel; $layout.Dock = 'Fill'; $layout.ColumnCount = 2; $layout.RowCount = 10
    $layout.Padding = New-Object Windows.Forms.Padding(12)
    [void]$layout.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new('Percent',45))
    [void]$layout.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new('Percent',55))
    $d.Controls.Add($layout)
    $fields = Add-PaiestaModelFieldGrid $layout 0 $current

    $visionLabel = New-Object Windows.Forms.Label; $visionLabel.AutoSize = $true; $visionLabel.Text = 'پردازش تصویر (mmproj)'
    $visionStatus = New-Object Windows.Forms.Label; $visionStatus.AutoSize = $true
    $visionStatus.Text = switch ($vision.Status) {
        'enabled' { "فعال — $($vision.Declared)" }
        'missing' { "فایل اعلام‌شده پیدا نشد — $($vision.Declared)" }
        'not_downloaded' { "دانلود نشده — انتظار: $($vision.Expected)" }
        default { 'این مدل پردازش تصویر ندارد.' }
    }
    $visionCheck = New-Object Windows.Forms.CheckBox; $visionCheck.AutoSize = $true
    $visionCheck.Text = 'فعال بودن پردازش تصویر (خاموش = ریستارت لاما سرور بدون تصویر)'
    $visionCheck.Checked = [bool]$vision.Enabled
    $visionCheck.Enabled = [bool]$vision.Exists
    $visionDl = New-Object Windows.Forms.Button; $visionDl.AutoSize = $true
    $visionDl.Text = 'دانلود فایل پردازش تصویر (mmproj)'
    $visionDl.Enabled = [bool]($vision.VisionCapable -and !$vision.Exists)
    $layout.Controls.Add($visionLabel, 0, 6); $layout.Controls.Add($visionStatus, 1, 6)
    $layout.Controls.Add($visionDl, 0, 7); $layout.Controls.Add($visionCheck, 1, 7)

    $status = New-Object Windows.Forms.Label; $status.Dock = 'Top'; $status.Height = 40; $status.Text = 'تغییرات روی models.ini + opencode.json + llama-start.bat با هم اعمال می‌شود.'
    $layout.Controls.Add($status,0,8); $layout.SetColumnSpan($status,2)
    $save = New-Object Windows.Forms.Button; $save.Text = 'ذخیرهٔ تنظیمات مدل'
    $modelRefresh = $script:model_refresh
    $visionDl.Add_Click({
        try {
            $visionStatus.Text = 'در حال دریافت فهرست فایل‌های mmproj…'
            $result = Install-PaiestaModelMmproj -Name $name
            $visionCheck.Checked = [bool]$result.Enabled
            $visionCheck.Enabled = [bool]$result.Exists
            $visionDl.Enabled = $false
            $visionStatus.Text = "فعال — $($result.Declared)"
            & $modelRefresh
        } catch { $visionStatus.Text = $_.Exception.Message }
    }.GetNewClosure())
    $save.Add_Click({
        try {
            Set-PaiestaModelConfig -Name $name -CtxSize ([int]$fields.Ctx.Value) -Ngl ([int]$fields.Ngl.Value) -Threads ([int]$fields.Threads.Value) `
                -LoadOnStartup $fields.Startup.Checked -ToolsCapable $fields.Tools.Checked -OutputLimit ([int]$fields.Output.Value) `
                -Mmproj ([string]$vision.Mmproj) -VisionEnabled ([bool]$visionCheck.Checked)
            & $modelRefresh
            $d.DialogResult = 'OK'; $d.Close()
        } catch { $status.Text = $_.Exception.Message }
    }.GetNewClosure())
    $layout.Controls.Add($save,1,9)
    try { Invoke-PaiestaTheme $d } catch {}
    [void]$d.ShowDialog($form); $d.Dispose()
}

# ---------------------------------------------------------------------------
# "Add model from Hugging Face" — list-files, pick one, set initial settings,
# download, then register through the same Set-PaiestaModelConfig -IsNew.
# ---------------------------------------------------------------------------
function Show-PaiestaAddModel {
    $d = New-Object Windows.Forms.Form; $d.Text = 'افزودن مدل از Hugging Face'; $d.Size = New-Object Drawing.Size(640,620)
    $d.StartPosition = 'CenterParent'; $d.FormBorderStyle = 'FixedDialog'; $d.MaximizeBox = $false; $d.MinimizeBox = $false

    $top = New-Object Windows.Forms.FlowLayoutPanel; $top.Dock = 'Top'; $top.Height = 40
    $repoLabel = New-Object Windows.Forms.Label; $repoLabel.Text = 'شناسهٔ ریپو (مثال: bartowski/Qwen2.5-7B-Instruct-GGUF)'; $repoLabel.AutoSize = $true; $repoLabel.Padding = New-Object Windows.Forms.Padding(0,8,6,0)
    $repoBox = New-Object Windows.Forms.TextBox; $repoBox.Width = 300
    $listBtn = New-Object Windows.Forms.Button; $listBtn.Text = 'نمایش فایل‌ها'; $listBtn.AutoSize = $true
    $top.Controls.AddRange(@($repoLabel,$repoBox,$listBtn))

    $filesGrid = New-Object Windows.Forms.DataGridView; $filesGrid.Dock = 'Top'; $filesGrid.Height = 160; $filesGrid.ReadOnly = $true
    $filesGrid.AllowUserToAddRows = $false; $filesGrid.SelectionMode = 'FullRowSelect'; $filesGrid.MultiSelect = $false
    $filesGrid.AutoSizeColumnsMode = 'Fill'; $filesGrid.RowHeadersVisible = $false
    foreach ($c in 'فایل','حجم (MB)','نوع') { [void]$filesGrid.Columns.Add($c,$c) }

    $status = New-Object Windows.Forms.Label; $status.Dock = 'Top'; $status.Height = 44
    $status.Text = 'شناسهٔ ریپوی Hugging Face را وارد کنید و روی «نمایش فایل‌ها» بزنید.'

    $layout = New-Object Windows.Forms.TableLayoutPanel; $layout.Dock = 'Top'; $layout.Height = 230; $layout.ColumnCount = 2; $layout.RowCount = 7
    $layout.Padding = New-Object Windows.Forms.Padding(12)
    [void]$layout.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new('Percent',45))
    [void]$layout.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new('Percent',55))
    $nameLabel = New-Object Windows.Forms.Label; $nameLabel.Text = 'نام مدل در Paiesta'; $nameLabel.AutoSize = $true
    $nameBox = New-Object Windows.Forms.TextBox; $nameBox.Dock = 'Top'
    $layout.Controls.Add($nameLabel,0,0); $layout.Controls.Add($nameBox,1,0)
    $fields = Add-PaiestaModelFieldGrid $layout 1 @{ CtxSize = 8192; Ngl = 999; Threads = 5; OutputLimit = 4096; LoadOnStartup = $false; ToolsCapable = $false }

    $downloadBtn = New-Object Windows.Forms.Button; $downloadBtn.Text = 'دانلود و ثبت مدل'; $downloadBtn.AutoSize = $true; $downloadBtn.Enabled = $false
    $closeBtn = New-Object Windows.Forms.Button; $closeBtn.Text = 'بستن'; $closeBtn.AutoSize = $true
    $bottom = New-Object Windows.Forms.FlowLayoutPanel; $bottom.Dock = 'Bottom'; $bottom.Height = 42
    $bottom.Controls.AddRange(@($downloadBtn, $closeBtn))

    $d.Controls.Add($bottom); $d.Controls.Add($layout); $d.Controls.Add($status); $d.Controls.Add($filesGrid); $d.Controls.Add($top)

    $state = @{ closed = $false; phase = 'idle'; repo = ''; revision = ''; file = ''; bytes = 0; digest = ''; kind = ''; files = @{} }
    $d.Add_FormClosing({ $state.closed = $true }.GetNewClosure())
    $closeBtn.Add_Click({ $state.closed = $true; $d.Close() }.GetNewClosure())
    $repoBox.Add_TextChanged({
        if ($state.phase -in @('listed', 'selected') -and $repoBox.Text.Trim() -ne $state.repo) {
            $state.phase = 'idle'; $state.revision = ''; $state.file = ''; $state.bytes = 0; $state.digest = ''; $state.kind = ''
            $downloadBtn.Enabled = $false
        }
    }.GetNewClosure())
    $listBtn.Add_Click({
        $repo = $repoBox.Text.Trim()
        if (!$repo) { $status.Text = 'ابتدا شناسهٔ ریپو را وارد کنید.'; return }
        if (!(Test-PaiestaRepoId $repo)) { $status.Text = 'شناسهٔ ریپو نامعتبر است (قالب درست: owner/name).'; return }
        if (!(Test-PaiestaAddModelCanList $state)) { return }
        $state.phase = 'listing'; $state.repo = $repo; $state.revision = ''; $state.file = ''; $state.bytes = 0; $state.digest = ''; $state.kind = ''; $state.files = @{}
        $status.Text = 'در حال دریافت فهرست فایل‌ها از Hugging Face…'
        $filesGrid.Rows.Clear(); $downloadBtn.Enabled = $false
        Start-ModelOpCommand @('list-files',$repo) {
            param($r)
            if ($state.closed) { return }
            $state.revision = [string]$r.revision
            foreach ($f in @($r.files)) {
                $state.files[[string]$f.file] = $f
                [void]$filesGrid.Rows.Add($f.file,[math]::Round($f.bytes/1MB,1),[string]$f.kind)
            }
            $state.phase = 'listed'
            $status.Text = "ریپو $($r.repo) — نسخه $($state.revision) — $($filesGrid.Rows.Count) فایل GGUF یافت شد. یکی را انتخاب کنید."
        }.GetNewClosure() $status {
            param($msg)
            if ($state.closed) { return }
            $state.phase = 'failed'
            $status.Text = ('خطا: ' + $msg)
        }.GetNewClosure() $state
    }.GetNewClosure())

    $filesGrid.Add_SelectionChanged({
        if ($filesGrid.SelectedRows.Count) {
            $row = $filesGrid.SelectedRows[0]
            $file = [string]$row.Cells[0].Value
            $kind = [string]$row.Cells[2].Value
            $meta = $state.files[$file]
            $state.file = $file; $state.kind = $kind
            $state.bytes = if ($meta) { [long]$meta.bytes } else { 0 }
            $state.digest = if ($meta) { [string]$meta.sha256 } else { '' }
            if ($kind -eq 'model') {
                $state.phase = 'selected'
                $downloadBtn.Enabled = (Test-PaiestaAddModelCanDownload $state)
            } else {
                $state.phase = 'listed'
                $downloadBtn.Enabled = $false
                $status.Text = 'این فایل shard یا فایل کمکی است و به‌تنهایی قابل بارگذاری نیست؛ یک فایل کامل GGUF انتخاب کنید.'
            }
            if (!$nameBox.Text) {
                $guess = [IO.Path]::GetFileNameWithoutExtension($file) -replace '[^A-Za-z0-9._-]+','-'
                $nameBox.Text = $guess.Trim('-')
            }
        }
    }.GetNewClosure())

    $modelRefresh = $script:model_refresh
    $downloadBtn.Add_Click({
        try {
            if (!(Test-PaiestaAddModelCanDownload $state)) { return }
            if ($repoBox.Text.Trim() -ne $state.repo) { throw 'ریپو تغییر کرده؛ فهرست فایل‌ها را دوباره بگیرید.' }
            $name = $nameBox.Text.Trim()
            if ($name -notmatch '^[A-Za-z0-9._-]+$') { throw 'نام مدل فقط می‌تواند شامل حروف/اعداد انگلیسی، نقطه، خط تیره و زیرخط باشد.' }
            $cacheDir = Join-Path $root ('models\' + ($state.repo -replace '/','\'))
            $state.phase = 'downloading'
            $status.Text = 'در حال دانلود… بسته به حجم فایل ممکن است چند دقیقه طول بکشد.'
            $downloadBtn.Enabled = $false
            Start-ModelOpCommand @('download',$state.repo,$state.file,$cacheDir,'--revision',$state.revision,'--size',[string]$state.bytes,'--sha256',$state.digest) {
                param($r)
                if ($state.closed) { return }
                $state.phase = 'registering'
                try {
                    Set-PaiestaModelConfig -Name $name -IsNew -ModelPath $r.path -CtxSize ([int]$fields.Ctx.Value) -Ngl ([int]$fields.Ngl.Value) `
                        -Threads ([int]$fields.Threads.Value) -LoadOnStartup $fields.Startup.Checked -ToolsCapable $fields.Tools.Checked -OutputLimit ([int]$fields.Output.Value)
                    & $modelRefresh
                    $state.phase = 'done'
                    $status.Text = "مدل «$name» دانلود و در models.ini، opencode.json و llama-start.bat ثبت شد."
                    $downloadBtn.Text = 'دانلود شد'; $downloadBtn.Enabled = $false
                } catch { $state.phase = 'failed'; $status.Text = $_.Exception.Message; $downloadBtn.Enabled = $true }
            }.GetNewClosure() $status {
                param($msg)
                if ($state.closed) { return }
                $state.phase = 'failed'
                $status.Text = ('خطا: ' + $msg)
                $downloadBtn.Enabled = $true
            }.GetNewClosure() $state
        } catch { $status.Text = $_.Exception.Message; $downloadBtn.Enabled = $true }
    }.GetNewClosure())

    try { Invoke-PaiestaTheme $d } catch {}
    [void]$d.ShowDialog($form); $d.Dispose()
}

function Initialize-ModelHubButtons {
    $add = { param($label,$action) $b = New-Object Windows.Forms.Button; $b.Text = $label; $b.AutoSize = $true; $b.Add_Click($action); $script:model_buttons.Controls.Add($b) }
    & $add 'Add Model (Hugging Face)' { try { Show-PaiestaAddModel } catch { $script:model_note.Text = $_.Exception.Message } }
    & $add 'Scan model folder' { try { Scan-PaiestaModelFolder; & $script:model_refresh; $script:model_note.Text = 'پوشهٔ models\inbox بررسی شد؛ فایل‌های .gguf جدید به‌صورت خودکار ثبت می‌شوند.' } catch { $script:model_note.Text = $_.Exception.Message } }
    & $add 'Model Settings' { try { Show-PaiestaModelSettings } catch { $script:model_note.Text = $_.Exception.Message } }
}

# ---------------------------------------------------------------------------
# Connectors tab — one card per agent frontend Paiesta can drive. Only
# OpenCode exists today; a future shell is just one more entry here plus a
# render block, not a rewrite of this tab.
# ---------------------------------------------------------------------------
$script:PaiestaConnectors = @(
    @{ Id = 'opencode'; Name = 'OpenCode'; Description = 'عامل کدنویسی دسکتاپ/وب که پایستا آن را مدیریت می‌کند (راه‌اندازی، توقف، حالت Auto/Desktop/Web).' }
)

function Initialize-PaiestaConnectors($page) {
    $hint = New-Object Windows.Forms.Label; $hint.Dock = 'Top'; $hint.Height = 34
    $hint.Text = 'هر کانکتور یک پوستهٔ عامل است که به روتر محلی پایستا وصل می‌شود. در حال حاضر فقط OpenCode؛ پوسته‌های بعدی همین‌جا به‌صورت کارت اضافه می‌شوند.'
    $page.Controls.Add($hint)
    foreach ($c in $script:PaiestaConnectors) {
        $card = New-Object Windows.Forms.GroupBox; $card.Text = $c.Name; $card.Dock = 'Top'; $card.Height = 150; $card.Padding = New-Object Windows.Forms.Padding(12)
        $desc = New-Object Windows.Forms.Label; $desc.Dock = 'Top'; $desc.Height = 36; $desc.Text = $c.Description
        $statusLabel = New-Object Windows.Forms.Label; $statusLabel.Dock = 'Top'; $statusLabel.Height = 26; $statusLabel.Text = 'وضعیت: در حال بررسی…'
        $script:connectorStatusLabels = if ($script:connectorStatusLabels) { $script:connectorStatusLabels } else { @{} }
        $script:connectorStatusLabels[$c.Id] = $statusLabel
        $buttons = New-Object Windows.Forms.FlowLayoutPanel; $buttons.Dock = 'Top'; $buttons.Height = 42
        if ($c.Id -eq 'opencode') {
            $openBtn = New-Object Windows.Forms.Button; $openBtn.Text = 'Open'; $openBtn.AutoSize = $true; $openBtn.Add_Click({ OpenAgent })
            $stopBtn = New-Object Windows.Forms.Button; $stopBtn.Text = 'Stop'; $stopBtn.AutoSize = $true; $stopBtn.Add_Click({ try { StopAgent } catch { Log $_.Exception.Message } })
            $restartBtn = New-Object Windows.Forms.Button; $restartBtn.Text = 'Restart'; $restartBtn.AutoSize = $true; $restartBtn.Add_Click({ try { StopAgent; OpenAgent } catch { Log $_.Exception.Message } })
            $buttons.Controls.AddRange(@($openBtn,$stopBtn,$restartBtn))
        }
        $card.Controls.Add($buttons); $card.Controls.Add($statusLabel); $card.Controls.Add($desc)
        $page.Controls.Add($card)
    }
}
