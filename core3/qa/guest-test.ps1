$ErrorActionPreference = 'Stop'
$root = 'C:\PaiestaQA'
$log = 'C:\PaiestaQAResults\windows-sandbox.txt'
try {
    $env:PYTHONUTF8 = '1'
    & "$root\python\python.exe" "$root\package_qa.py" "$root\paiesta-3.0.0-preview-windows.zip" 2>&1 |
        Out-File -LiteralPath $log -Encoding utf8
    "Exit code: $LASTEXITCODE" | Add-Content -LiteralPath $log
} catch {
    "Guest QA failed: $($_.Exception.Message)" | Add-Content -LiteralPath $log
}
