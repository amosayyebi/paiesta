# About.ps1 — read-only project info tab. Everything shown here is read
# from files already shipped with the install (VERSION, LICENSE.md,
# THIRD-PARTY-NOTICES.md, logs\runtime-version.txt); nothing is invented.

function Get-PaiestaVersion {
    $f = Join-Path $root 'VERSION'
    if (Test-Path -LiteralPath $f) { return (Get-Content -LiteralPath $f -Raw -Encoding UTF8).Trim() }
    return 'نامشخص'
}

function Open-PaiestaDoc([string]$fileName,[string]$missingMessage) {
    $path = Join-Path $root $fileName
    if (Test-Path -LiteralPath $path) { Start-Process -FilePath $path }
    else { [void][Windows.Forms.MessageBox]::Show($missingMessage,'Paiesta',  'OK','Information') }
}

function Initialize-PaiestaAbout($page) {
    $page.AutoScroll = $true
    $wrap = New-Object Windows.Forms.TableLayoutPanel
    $wrap.Dock = 'Top'; $wrap.ColumnCount = 1; $wrap.AutoSize = $true; $wrap.Padding = New-Object Windows.Forms.Padding(18)

    $title = New-Object Windows.Forms.Label; $title.AutoSize = $true; $title.Text = 'پایستا — Paiesta Core'
    $title.Font = $script:PaiestaFontTitle

    $version = Get-PaiestaVersion
    $subtitle = New-Object Windows.Forms.Label; $subtitle.AutoSize = $true; $subtitle.Text = "نسخهٔ نصب‌شده: $version"
    $subtitle.Font = $script:PaiestaFontBold; $subtitle.Margin = New-Object Windows.Forms.Padding(0,4,0,14)

    $desc = New-Object Windows.Forms.Label; $desc.AutoSize = $true; $desc.MaximumSize = New-Object Drawing.Size(760,0)
    $desc.Text = 'پایستا یک پلتفرم عامل هوش مصنوعی محلی و اولویت‌دار با ویندوز است: OpenCode Desktop لایهٔ تعامل، llama.cpp میزبان مدل‌های GGUF، و مجموعه‌ای از ابزارهای MCP برای سند، فایل، حافظهٔ QAD، جست‌وجو و زمان‌بندی تسک را فراهم می‌کنند. Control Center سرویس‌ها، مدل‌ها، منابع و تسک‌ها را مدیریت می‌کند.'
    $desc.Margin = New-Object Windows.Forms.Padding(0,0,0,14)

    $siteRow = New-Object Windows.Forms.FlowLayoutPanel; $siteRow.AutoSize = $true; $siteRow.Margin = New-Object Windows.Forms.Padding(0,0,0,6)
    $siteLabel = New-Object Windows.Forms.Label; $siteLabel.AutoSize = $true; $siteLabel.Text = 'وب‌سایت پروژه:'; $siteLabel.Padding = New-Object Windows.Forms.Padding(0,4,6,0)
    $siteLink = New-Object Windows.Forms.LinkLabel; $siteLink.AutoSize = $true; $siteLink.Text = 'paiesta.com'
    $siteLink.Add_Click({ try { Start-Process 'https://paiesta.com' } catch { Log $_.Exception.Message } })
    $siteRow.Controls.AddRange(@($siteLabel,$siteLink))

    $pathRow = New-Object Windows.Forms.Label; $pathRow.AutoSize = $true; $pathRow.Text = "مسیر نصب: $root"; $pathRow.Margin = New-Object Windows.Forms.Padding(0,0,0,6)

    $runtimeInfo = ''
    $runtimeFile = Join-Path $root 'logs\runtime-version.txt'
    if (Test-Path -LiteralPath $runtimeFile) {
        $firstLine = (Get-Content -LiteralPath $runtimeFile -TotalCount 1 -ErrorAction SilentlyContinue)
        if ($firstLine) { $runtimeInfo = "نسخهٔ موتور llama.cpp: $firstLine" }
    }
    $runtimeRow = New-Object Windows.Forms.Label; $runtimeRow.AutoSize = $true; $runtimeRow.Text = $(if ($runtimeInfo) { $runtimeInfo } else { 'نسخهٔ موتور llama.cpp: بررسی نشده' }); $runtimeRow.Margin = New-Object Windows.Forms.Padding(0,0,0,14)

    $licenseHeader = New-Object Windows.Forms.Label; $licenseHeader.AutoSize = $true; $licenseHeader.Text = 'مجوز'; $licenseHeader.Font = $script:PaiestaFontBold; $licenseHeader.Margin = New-Object Windows.Forms.Padding(0,6,0,4)
    $licenseText = New-Object Windows.Forms.Label; $licenseText.AutoSize = $true; $licenseText.MaximumSize = New-Object Drawing.Size(760,0)
    $licenseText.Text = 'کد اختصاصی پایستا تحت مجوز PolyForm Internal Use License 1.0.0 (بدون تغییر) منتشر شده است. اجزای شخص ثالث از این مجوز مستثنا هستند و مجوز/اعلان خودشان را دارند.'
    $licenseText.Margin = New-Object Windows.Forms.Padding(0,0,0,8)

    $licenseButtons = New-Object Windows.Forms.FlowLayoutPanel; $licenseButtons.AutoSize = $true; $licenseButtons.Margin = New-Object Windows.Forms.Padding(0,0,0,18)
    $viewLicense = New-Object Windows.Forms.Button; $viewLicense.Text = 'مشاهدهٔ متن کامل مجوز (LICENSE.md)'; $viewLicense.AutoSize = $true
    $viewLicense.Add_Click({ Open-PaiestaDoc 'LICENSE.md' 'LICENSE.md در این نصب یافت نشد؛ نصب را به‌روزرسانی کنید.' })
    $viewThirdParty = New-Object Windows.Forms.Button; $viewThirdParty.Text = 'اعلان‌های شخص ثالث (THIRD-PARTY-NOTICES.md)'; $viewThirdParty.AutoSize = $true
    $viewThirdParty.Add_Click({ Open-PaiestaDoc 'THIRD-PARTY-NOTICES.md' 'THIRD-PARTY-NOTICES.md در این نصب یافت نشد؛ نصب را به‌روزرسانی کنید.' })
    $licenseButtons.Controls.AddRange(@($viewLicense,$viewThirdParty))

    $updateHeader = New-Object Windows.Forms.Label; $updateHeader.AutoSize = $true; $updateHeader.Text = 'به‌روزرسانی'; $updateHeader.Font = $script:PaiestaFontBold; $updateHeader.Margin = New-Object Windows.Forms.Padding(0,6,0,4)
    $updateNote = New-Object Windows.Forms.Label; $updateNote.AutoSize = $true; $updateNote.MaximumSize = New-Object Drawing.Size(760,0)
    $updateNote.Text = "بررسی خودکار نسخهٔ جدید هنوز پیاده‌سازی نشده است (پایستا سروری برای این کار اعلام نکرده). این دکمه صفحهٔ پروژه را باز می‌کند تا به‌صورت دستی نسخهٔ جدید را بررسی کنید."
    $updateNote.Margin = New-Object Windows.Forms.Padding(0,0,0,8)
    $checkUpdate = New-Object Windows.Forms.Button; $checkUpdate.Text = 'بررسی به‌روزرسانی (باز کردن وب‌سایت)'; $checkUpdate.AutoSize = $true
    $checkUpdate.Add_Click({ try { Start-Process 'https://paiesta.com'; Log 'Opened project website to check for updates manually.' } catch { Log $_.Exception.Message } })

    foreach ($c in @($title,$subtitle,$desc,$siteRow,$pathRow,$runtimeRow,$licenseHeader,$licenseText,$licenseButtons,$updateHeader,$updateNote,$checkUpdate)) {
        $wrap.Controls.Add($c)
    }
    $page.Controls.Add($wrap)
}
