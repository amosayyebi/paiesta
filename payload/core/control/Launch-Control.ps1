$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
try{
 [void](New-Item -ItemType Directory -Force (Join-Path $root 'logs'))
 & (Join-Path $PSScriptRoot 'Control.ps1') *>> (Join-Path $root 'logs\control-console.log')
}catch{
 Add-Content (Join-Path $root 'logs\control-console.log') ($_|Out-String)
 Add-Type -AssemblyName System.Windows.Forms
 [void][Windows.Forms.MessageBox]::Show(('Control Center failed. See logs\control-console.log. '+$_.Exception.Message),'Payesta')
}
