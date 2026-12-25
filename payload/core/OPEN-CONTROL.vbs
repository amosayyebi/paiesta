Option Explicit
Dim shell, fs, root, qt, cmd
Set shell = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
root = fs.GetParentFolderName(WScript.ScriptFullName)
qt = root & "\qt-control\paiesta-control.exe"
If fs.FileExists(qt) Then
  cmd = Chr(34) & qt & Chr(34) & " --root " & Chr(34) & root & Chr(34)
  shell.Run cmd, 1, False
Else
  cmd = "powershell.exe -NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File " & Chr(34) & root & "\control\Launch-Control.ps1" & Chr(34)
  shell.Run cmd, 0, False
End If
