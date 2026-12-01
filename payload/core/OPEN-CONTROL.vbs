Option Explicit
Dim shell, fs, root, cmd
Set shell = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
root = fs.GetParentFolderName(WScript.ScriptFullName)
cmd = "powershell.exe -NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File " & Chr(34) & root & "\control\Launch-Control.ps1" & Chr(34)
shell.Run cmd, 0, False
