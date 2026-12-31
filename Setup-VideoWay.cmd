@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "VW_ROOT=%CD%"
set "PYTHONUTF8=1"
set "MISSING="
python -c "import sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1 || set "MISSING=Python.Python.3.14"
where npx.cmd >nul 2>&1 || set "MISSING=%MISSING% OpenJS.NodeJS.LTS"
set "NEEDFF="
where ffmpeg.exe >nul 2>&1 || set "NEEDFF=1"
where ffprobe.exe >nul 2>&1 || set "NEEDFF=1"
if defined NEEDFF set "MISSING=%MISSING% Gyan.FFmpeg"
if not defined MISSING goto setup
echo Missing tools: %MISSING%
if /i "%~1"=="--test" exit /b 2
where winget >nul 2>&1 || goto failed
choice /m "Install the listed tools via Windows Package Manager"
if errorlevel 2 exit /b 2
for %%P in (%MISSING%) do (
  winget install --source winget --exact --id %%P || goto failed
)
echo Reopen Setup-VideoWay.cmd after Windows refreshes PATH.
pause
exit /b 0
:setup
if not exist ".venv\Scripts\python.exe" python -m venv .venv
set "PY=.venv\Scripts\python.exe"
if /i "%~1"=="--test" goto verify
"%PY%" -m pip install -r requirements.txt || goto failed
"%PY%" -m playwright install chromium || goto failed
:verify
"%PY%" -c "import numpy,PIL,onnxruntime,playwright" || goto failed
"%PY%" -X utf8 app.py --selftest || goto failed
if /i "%~1"=="--test" exit /b 0
powershell.exe -NoProfile -Command "$d=[Environment]::GetFolderPath('DesktopDirectory'); $p=Join-Path $d 'VideoWay Editor.lnk'; if(Test-Path -LiteralPath $p){Write-Warning 'Shortcut already exists. Use Launch-VideoWay.cmd here.';exit 0};$s=(New-Object -ComObject WScript.Shell).CreateShortcut($p);$s.TargetPath=Join-Path $env:VW_ROOT '.venv\Scripts\pythonw.exe';$s.Arguments='-X utf8 app.py --app';$s.WorkingDirectory=$env:VW_ROOT;$s.IconLocation=Join-Path $env:VW_ROOT 'assets\brand\videoway.ico';$s.Save()" || goto failed
call Launch-VideoWay.cmd
exit /b %errorlevel%
:failed
echo Setup failed. See the error above and README.md.
if /i "%~1"=="--test" exit /b 1
pause
exit /b 1
