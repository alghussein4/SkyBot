' Silent wrapper so no console window flashes when launching SkyBot.
' Resolves its own folder, so it works from any clone location.
Dim fso, here
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
CreateObject("Wscript.Shell").Run _
  "powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & here & "\SkyBot.ps1""", 0, False
