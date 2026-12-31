@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\pythonw.exe" (
 echo Run Setup-VideoWay.cmd first.
 pause
 exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -X utf8 app.py --app
