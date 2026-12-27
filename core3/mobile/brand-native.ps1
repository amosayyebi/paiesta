$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$root = $PSScriptRoot

function Paint-Asset([string] $File, [string] $Kind) {
    $template = [System.Drawing.Image]::FromFile($File)
    $width = $template.Width
    $height = $template.Height
    $template.Dispose()
    $bitmap = New-Object System.Drawing.Bitmap($width, $height, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
    try {
        $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
        $background = if ($Kind -eq 'foreground') { [System.Drawing.Color]::Transparent } else { [System.Drawing.ColorTranslator]::FromHtml('#171e30') }
        if ($Kind -eq 'splash') { $background = [System.Drawing.ColorTranslator]::FromHtml('#101522') }
        $graphics.Clear($background)
        $size = if ($Kind -eq 'foreground') { [math]::Min($width, $height) * .66 } elseif ($Kind -eq 'splash') { [math]::Min($width, $height) * .21 } else { [math]::Min($width, $height) * .94 }
        $scale = $size / 128.0
        $offsetX = ($width - $size) / 2
        $offsetY = ($height - $size) / 2
        $diamonds = @(
            @{ Color = '#b6a7ff'; Points = @(64,20,88,45,64,70,40,45) },
            @{ Color = '#7bdfce'; Points = @(40,50,60,71,40,92,20,71) },
            @{ Color = '#7464da'; Points = @(88,50,108,71,88,92,68,71) },
            @{ Color = '#b6a7ff'; Points = @(64,76,80,92,64,108,48,92) }
        )
        foreach ($diamond in $diamonds) {
            $points = @()
            for ($index = 0; $index -lt $diamond.Points.Length; $index += 2) {
                $points += [System.Drawing.PointF]::new(($offsetX + $diamond.Points[$index] * $scale), ($offsetY + $diamond.Points[$index + 1] * $scale))
            }
            $brush = [System.Drawing.SolidBrush]::new([System.Drawing.ColorTranslator]::FromHtml($diamond.Color))
            try { $graphics.FillPolygon($brush, [System.Drawing.PointF[]]$points) } finally { $brush.Dispose() }
        }
        $bitmap.Save($File, [System.Drawing.Imaging.ImageFormat]::Png)
    } finally { $graphics.Dispose(); $bitmap.Dispose() }
}

$resources = Join-Path $root 'android/app/src/main/res'
Get-ChildItem -LiteralPath $resources -Recurse -File -Filter 'ic_launcher*.png' | ForEach-Object {
    $kind = if ($_.Name -eq 'ic_launcher_foreground.png') { 'foreground' } else { 'icon' }
    Paint-Asset $_.FullName $kind
}
Get-ChildItem -LiteralPath $resources -Recurse -File -Filter 'splash.png' | ForEach-Object { Paint-Asset $_.FullName 'splash' }
$ios = Join-Path $root 'ios/App/App/Assets.xcassets'
Get-ChildItem -LiteralPath (Join-Path $ios 'AppIcon.appiconset') -File -Filter '*.png' | ForEach-Object { Paint-Asset $_.FullName 'icon' }
Get-ChildItem -LiteralPath (Join-Path $ios 'Splash.imageset') -File -Filter '*.png' | ForEach-Object { Paint-Asset $_.FullName 'splash' }
Write-Host 'Paiesta native icons and splash screens generated.'
