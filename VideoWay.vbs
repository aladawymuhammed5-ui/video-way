' فيديو واي — مشغّل سطح المكتب.
' كل المنطق في app.py: لو فيه نسخة شغّالة بيفتح نافذة عليها، وإلا بيقوم واحدة.
' pythonw عشان ما يفتحش شباك أسود.
Option Explicit
Dim fso, sh, here, py
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")
here = fso.GetParentFolderName(WScript.ScriptFullName)

py = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%") & _
     "\Python\pythoncore-3.14-64\pythonw.exe"
If Not fso.FileExists(py) Then py = "pythonw.exe"

sh.CurrentDirectory = here
sh.Run """" & py & """ """ & here & "\app.py"" --app", 0, False
