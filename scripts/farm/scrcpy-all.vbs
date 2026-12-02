Set WshShell = CreateObject("WScript.Shell")
Dim scrpy, W
Dim fso, here
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
scrpy = fso.BuildPath(here, "..\..\vendor\scrcpy\scrcpy.exe")
If Not fso.FileExists(scrpy) Then scrpy = "scrcpy.exe"
W = 220

WshShell.Run chr(34) & scrpy & chr(34) & " --stay-awake --window-width=" & W & " --window-x=0   --window-y=0   -s 0J52719I3510012B", 0, False
WScript.Sleep 2500

WshShell.Run chr(34) & scrpy & chr(34) & " --stay-awake --window-width=" & W & " --window-x=260 --window-y=0   -s 0J52719I35100309", 0, False
WScript.Sleep 2500

WshShell.Run chr(34) & scrpy & chr(34) & " --stay-awake --window-width=" & W & " --window-x=520 --window-y=0   -s 0J52719I3510037C", 0, False
WScript.Sleep 2500

WshShell.Run chr(34) & scrpy & chr(34) & " --stay-awake --window-width=" & W & " --window-x=780 --window-y=0   -s 0J52719I351003F1", 0, False
WScript.Sleep 2500

WshShell.Run chr(34) & scrpy & chr(34) & " --stay-awake --window-width=" & W & " --window-x=0   --window-y=570 -s 0J52719I35100405", 0, False
WScript.Sleep 2500

WshShell.Run chr(34) & scrpy & chr(34) & " --stay-awake --window-width=" & W & " --window-x=260 --window-y=570 -s 0J52719I3510062B", 0, False
WScript.Sleep 2500

WshShell.Run chr(34) & scrpy & chr(34) & " --stay-awake --window-width=" & W & " --window-x=520 --window-y=570 -s 0J52719I351008D5", 0, False
WScript.Sleep 2500

WshShell.Run chr(34) & scrpy & chr(34) & " --stay-awake --window-width=" & W & " --window-x=780 --window-y=570 -s 0J52719I35100CA0", 0, False
