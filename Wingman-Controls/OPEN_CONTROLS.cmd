@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PY=..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=..\..\.venv\Scripts\python.exe"
if not exist "%PY%" (
  start "" "Wingman-Controls.html"
  exit /b 0
)
"%PY%" -E -s launch.py
if errorlevel 1 pause
