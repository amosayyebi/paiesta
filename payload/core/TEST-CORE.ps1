$ErrorActionPreference='Stop'
$root=$PSScriptRoot
if (Test-Path (Join-Path $root 'INSTALL-INCOMPLETE')) { throw 'Installation incomplete' }
& (Join-Path $root '.venv-mcp1\Scripts\python.exe') (Join-Path $root 'scripts\core_smoke.py')
if ($LASTEXITCODE -ne 0) { throw 'MCP catalog checks failed' }
try { $r=Invoke-RestMethod 'http://127.0.0.1:9931/v1/models' -TimeoutSec 10; $r.data | Select-Object id | Format-Table } catch { Write-Warning 'llama.cpp API unavailable; start llama-start.bat and retry' }
try { $r=Invoke-RestMethod 'http://127.0.0.1:8888/search?q=payesta&format=json' -TimeoutSec 35; Write-Host ('Search API responded; results: '+@($r.results).Count) } catch { Write-Warning 'SearXNG query failed or service is not started' }
try { $w=New-Object -ComObject Word.Application; try { Write-Host ('Microsoft Word version: '+$w.Version) } finally { $w.Quit(); [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($w) } } catch { Write-Warning 'Word COM unavailable; Persian PDF generation needs desktop Word' }
Write-Host 'Interactive Word/PDF, model tool-use and Mizito tests are still required.'
