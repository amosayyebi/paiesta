# Theme.ps1 — purely cosmetic restyling layer for the Control Center.
# Loaded by Control.ps1. Nothing here touches process management, service
# ownership, model load/unload or scheduler logic: it only changes colors,
# fonts and the tab strip's layout/drawing, and it runs AFTER every tab's
# controls already exist, so it has no effect on what any button does.

Add-Type -AssemblyName System.Drawing

# ---- Palette (dark, Magnitude-style dashboard) ----------------------------
$script:Pal = @{
    Bg0        = [Drawing.Color]::FromArgb(10,14,20)     # app / form background
    Bg1        = [Drawing.Color]::FromArgb(17,22,29)     # panels, grids, cards
    Bg2        = [Drawing.Color]::FromArgb(24,30,39)     # inputs, headers, hover
    Border     = [Drawing.Color]::FromArgb(36,44,54)
    Text       = [Drawing.Color]::FromArgb(231,236,242)
    TextDim    = [Drawing.Color]::FromArgb(140,151,166)
    Accent     = [Drawing.Color]::FromArgb(56,189,248)    # sky blue — brand accent
    AccentDark = [Drawing.Color]::FromArgb(14,116,144)
    AccentOver = [Drawing.Color]::FromArgb(99,210,255)
    Good       = [Drawing.Color]::FromArgb(34,197,94)
    Warn       = [Drawing.Color]::FromArgb(245,158,11)
    Bad        = [Drawing.Color]::FromArgb(239,68,68)
    Info       = [Drawing.Color]::FromArgb(167,139,250)
    Neutral    = [Drawing.Color]::FromArgb(107,114,128)
}
$script:PaiestaFonts = [Collections.Generic.List[Drawing.Font]]::new()
function New-PaiestaFont([string]$family, [single]$size, [Drawing.FontStyle]$style = [Drawing.FontStyle]::Regular) {
    $f = New-Object Drawing.Font($family, $size, $style)
    $script:PaiestaFonts.Add($f)
    return $f
}
function Dispose-PaiestaFonts {
    foreach ($f in $script:PaiestaFonts) { try { $f.Dispose() } catch { } }
    $script:PaiestaFonts.Clear()
}
$script:PaiestaFont      = New-PaiestaFont 'Segoe UI' 9.5
$script:PaiestaFontBold  = New-PaiestaFont 'Segoe UI' 9.5 ([Drawing.FontStyle]::Bold)
$script:PaiestaFontTitle = New-PaiestaFont 'Segoe UI Semibold' 15

# Buttons whose action is the "main" action of its panel get the accent fill;
# everything else gets a quieter neutral button. Matched by visible text.
$script:PrimaryButtonNames = @(
    'Start All','Open Payesta Agent','Refresh','New Task','Register task',
    'Save selected context','Save max models','Load'
)

# Stable state code -> palette key. Substring matching mislabels "Not installed",
# "Not loaded" and "Unverified" as healthy; an explicit table cannot. Unknown
# states fall back to Neutral so they never look healthy either.
$script:StatusColorTable = @{
    'healthy'                                = 'Good'
    'loaded'                                 = 'Good'
    'active'                                 = 'Good'
    'success'                                = 'Good'
    'web ready'                              = 'Good'
    'desktop running'                        = 'Good'
    'starting'                               = 'Warn'
    'restarting'                             = 'Warn'
    'loading'                                = 'Warn'
    'model loading'                          = 'Warn'
    'checking'                               = 'Warn'
    'pending'                                = 'Warn'
    'running'                                = 'Warn'
    'uncertain'                              = 'Warn'
    'port ownership unverified'              = 'Warn'
    'port busy / unverified owner'           = 'Warn'
    'router ready / model unverified'        = 'Warn'
    'web process running'                    = 'Warn'
    'web process running / api not verified' = 'Warn'
    'unhealthy'                              = 'Bad'
    'exited'                                 = 'Bad'
    'failed'                                 = 'Bad'
    'missing'                                = 'Bad'
    'unavailable / router offline'           = 'Bad'
    'root exited / check backend'            = 'Bad'
    'policy_blocked'                         = 'Bad'
    'stopped'                                = 'Neutral'
    'stopped / not owned'                    = 'Neutral'
    'disabled'                               = 'Neutral'
    'not installed'                          = 'Neutral'
    'not checked'                            = 'Neutral'
    'not loaded'                             = 'Neutral'
    'unloaded'                               = 'Neutral'
    'sleeping'                               = 'Neutral'
    'on demand'                              = 'Neutral'
    'paused'                                 = 'Neutral'
    'deleted'                                = 'Neutral'
    'local db present; not probed'           = 'Neutral'
    'installed; on demand'                   = 'Neutral'
    'installed; not probed'                  = 'Neutral'
    'external / not running'                 = 'Neutral'
    'absent'                                 = 'Neutral'
    'external / verified'                    = 'Info'
    'router ready / no model loaded'         = 'Info'
    'completed'                              = 'Info'
    'unknown'                                = 'Info'
    'unverified'                             = 'Info'
}

function Get-PaiestaStatusColor([string]$text) {
    if ([string]::IsNullOrWhiteSpace($text)) { return $script:Pal.TextDim }
    $key = $text.Trim().ToLowerInvariant()
    $name = $script:StatusColorTable[$key]
    if ($name -and $script:Pal.ContainsKey($name)) { return $script:Pal[$name] }
    return $script:Pal.Neutral
}

function Set-PaiestaButtonStyle($btn) {
    $btn.FlatStyle = 'Flat'
    $btn.FlatAppearance.BorderSize = 0
    $btn.Font = $script:PaiestaFontBold
    $btn.Cursor = 'Hand'
    $btn.Padding = New-Object Windows.Forms.Padding(10,4,10,4)
    $btn.Margin = New-Object Windows.Forms.Padding(4)
    if ($script:PrimaryButtonNames -contains $btn.Text) {
        $btn.BackColor = $script:Pal.Accent
        $btn.ForeColor = [Drawing.Color]::FromArgb(6,12,18)
        $btn.FlatAppearance.MouseOverBackColor = $script:Pal.AccentOver
        $btn.FlatAppearance.MouseDownBackColor = $script:Pal.AccentDark
    } else {
        $btn.BackColor = $script:Pal.Bg2
        $btn.ForeColor = $script:Pal.Text
        $btn.FlatAppearance.MouseOverBackColor = $script:Pal.Border
        $btn.FlatAppearance.MouseDownBackColor = $script:Pal.Bg1
    }
}

function Add-PaiestaGridStatusColoring($grid) {
    $hasStatus = $false
    for ($i = 0; $i -lt $grid.Columns.Count; $i++) {
        if ($grid.Columns[$i].HeaderText -in @('Status','State')) { $hasStatus = $true; break }
    }
    if (-not $hasStatus) { return }
    # No GetNewClosure(): a closure gets its own script scope, so $script:Pal and
    # script-scope helpers would be empty inside the handler.
    $grid.Add_CellFormatting({
        param($sender,$e)
        if ($null -eq $e.Value) { return }
        $col = -1
        for ($i = 0; $i -lt $sender.Columns.Count; $i++) {
            if ($sender.Columns[$i].HeaderText -in @('Status','State')) { $col = $i; break }
        }
        if ($e.ColumnIndex -ne $col) { return }
        $e.CellStyle.ForeColor = Get-PaiestaStatusColor ([string]$e.Value)
        $e.CellStyle.Font = $script:PaiestaFontBold
    })
}

function Style-PaiestaGrid($grid) {
    $grid.BackgroundColor = $script:Pal.Bg1
    $grid.BorderStyle = 'None'
    $grid.GridColor = $script:Pal.Border
    $grid.EnableHeadersVisualStyles = $false
    $grid.ColumnHeadersBorderStyle = 'None'
    $grid.CellBorderStyle = 'SingleHorizontal'
    $grid.RowHeadersBorderStyle = 'None'
    $grid.ColumnHeadersDefaultCellStyle.BackColor = $script:Pal.Bg2
    $grid.ColumnHeadersDefaultCellStyle.ForeColor = $script:Pal.TextDim
    $grid.ColumnHeadersDefaultCellStyle.Font = $script:PaiestaFontBold
    $grid.ColumnHeadersDefaultCellStyle.SelectionBackColor = $script:Pal.Bg2
    $grid.ColumnHeadersHeight = 32
    $grid.DefaultCellStyle.BackColor = $script:Pal.Bg1
    $grid.DefaultCellStyle.ForeColor = $script:Pal.Text
    $grid.DefaultCellStyle.SelectionBackColor = $script:Pal.AccentDark
    $grid.DefaultCellStyle.SelectionForeColor = [Drawing.Color]::White
    $grid.AlternatingRowsDefaultCellStyle.BackColor = $script:Pal.Bg2
    $grid.AlternatingRowsDefaultCellStyle.ForeColor = $script:Pal.Text
    $grid.AlternatingRowsDefaultCellStyle.SelectionBackColor = $script:Pal.AccentDark
    $grid.RowTemplate.Height = 26
    foreach ($r in $grid.Rows) { $r.Height = 26 }
    Add-PaiestaGridStatusColoring $grid
}

# Turns the plain TabControl into a left-hand sidebar, à la Magnitude's
# Discover / Catalog / My Models / Connections / Status rail. No tab,
# selection, or event-wiring logic changes — only alignment and drawing.
function Initialize-PaiestaSidebar($tabs) {
    $tabs.Alignment = 'Left'
    $tabs.Multiline = $true
    $tabs.SizeMode = 'Fixed'
    $tabs.ItemSize = New-Object Drawing.Size(46,176)
    $tabs.Padding = New-Object Drawing.Point(16,10)
    $tabs.DrawMode = 'OwnerDrawFixed'
    $tabs.Add_DrawItem({
        param($sender,$e)
        $tc = $sender
        $page = $tc.TabPages[$e.Index]
        $selected = ($e.Index -eq $tc.SelectedIndex)
        $bg = if ($selected) { $script:Pal.Bg1 } else { $script:Pal.Bg0 }
        $fg = if ($selected) { $script:Pal.Accent } else { $script:Pal.TextDim }
        $e.Graphics.SmoothingMode = 'AntiAlias'
        $brush = New-Object Drawing.SolidBrush($bg)
        $e.Graphics.FillRectangle($brush,$e.Bounds)
        $brush.Dispose()
        if ($selected) {
            $barBrush = New-Object Drawing.SolidBrush($script:Pal.Accent)
            $barRect = New-Object Drawing.Rectangle($e.Bounds.X,$e.Bounds.Y,3,$e.Bounds.Height)
            $e.Graphics.FillRectangle($barBrush,$barRect)
            $barBrush.Dispose()
        }
        $fmt = New-Object Drawing.StringFormat
        $fmt.Alignment = 'Center'; $fmt.LineAlignment = 'Center'
        $textBrush = New-Object Drawing.SolidBrush($fg)
        $font = if ($selected) { $script:PaiestaFontBold } else { $script:PaiestaFont }
        $e.Graphics.DrawString($page.Text,$font,$textBrush,[Drawing.RectangleF]$e.Bounds,$fmt)
        $textBrush.Dispose()
    })
}

# Colors a native ProgressBar's fill via the same Win32 message WinForms
# itself uses for the "error"/"paused" states (no custom control needed).
if (-not ('PaiestaProgressNative' -as [type])) {
    Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public static class PaiestaProgressNative { [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, int m, IntPtr w, IntPtr l); }'
}
function Set-PaiestaProgressColor($bar,[double]$percent) {
    $state = if ($percent -ge 90) { 2 } elseif ($percent -ge 75) { 3 } else { 1 }
    try { [void][PaiestaProgressNative]::SendMessage($bar.Handle,1040,[IntPtr]$state,[IntPtr]::Zero) } catch {}
}

# Recursively applies the palette/fonts to every control already built by
# Control.ps1 / Resources.ps1 / Tasks.ps1 / Manager.ps1. Call this once,
# after every tab has been initialized, and (separately) on any dialog
# built later, such as the New Task form.
function Invoke-PaiestaTheme($ctrl) {
    $type = $ctrl.GetType().Name
    switch ($type) {
        'Form' {
            $ctrl.BackColor = $script:Pal.Bg0
            $ctrl.ForeColor = $script:Pal.Text
            $ctrl.Font = $script:PaiestaFont
        }
        { $_ -in 'Panel','TabPage' } {
            $ctrl.BackColor = $script:Pal.Bg0
            $ctrl.ForeColor = $script:Pal.Text
        }
        'GroupBox' {
            $ctrl.BackColor = $script:Pal.Bg0
            $ctrl.ForeColor = $script:Pal.Accent
            $ctrl.Font = $script:PaiestaFontBold
        }
        'FlowLayoutPanel' {
            $ctrl.BackColor = $script:Pal.Bg0
        }
        'TableLayoutPanel' {
            $ctrl.BackColor = $script:Pal.Bg0
        }
        'Label' {
            $ctrl.BackColor = [Drawing.Color]::Transparent
            if ($ctrl.Font.Bold -or $ctrl.Font.Size -ge 14) { $ctrl.ForeColor = $script:Pal.Text }
            else { $ctrl.ForeColor = $script:Pal.TextDim }
        }
        'LinkLabel' {
            $ctrl.BackColor = [Drawing.Color]::Transparent
            $ctrl.LinkColor = $script:Pal.Accent
            $ctrl.ActiveLinkColor = $script:Pal.AccentOver
            $ctrl.VisitedLinkColor = $script:Pal.Accent
        }
        'Button' { Set-PaiestaButtonStyle $ctrl }
        { $_ -in 'TextBox','RichTextBox' } {
            $ctrl.BackColor = $script:Pal.Bg1
            $ctrl.ForeColor = $script:Pal.Text
            $ctrl.BorderStyle = 'FixedSingle'
        }
        'ComboBox' {
            $ctrl.BackColor = $script:Pal.Bg1
            $ctrl.ForeColor = $script:Pal.Text
            $ctrl.FlatStyle = 'Flat'
        }
        'NumericUpDown' {
            $ctrl.BackColor = $script:Pal.Bg1
            $ctrl.ForeColor = $script:Pal.Text
            $ctrl.BorderStyle = 'FixedSingle'
        }
        'DataGridView' { Style-PaiestaGrid $ctrl }
        'ProgressBar' {
            Set-PaiestaProgressColor $ctrl 0
        }
        'TabControl' { Initialize-PaiestaSidebar $ctrl }
        default { }
    }
    foreach ($child in @($ctrl.Controls)) { Invoke-PaiestaTheme $child }
}
