@echo off
chcp 65001 >nul
rem فيديو واي — تشغيل للتيم على الشبكة المحلية.
rem الشباك ده لازم يفضل مفتوح، وفيه اللينك اللي تبعته للتيم.
cd /d "%~dp0"
set PY=%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe
if not exist "%PY%" set PY=python
"%PY%" -X utf8 app.py --lan --no-open
pause
