@echo off
chcp 65001 >nul
set "PATH=%~dp0tools\bin;%PATH%"
cd /d "%~dp0webplayer"
start "" "%~dp0.venv\Scripts\pythonw.exe" -X utf8 "%~dp0webplayer\desktop.py" %*
