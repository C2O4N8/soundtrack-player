@echo off
chcp 65001 >nul
set "PATH=%~dp0tools\bin;%PATH%"
cd /d "%~dp0webplayer"
"%~dp0.venv\Scripts\python.exe" -X utf8 "%~dp0webplayer\app.py" %*
