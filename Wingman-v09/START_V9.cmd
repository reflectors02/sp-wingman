@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PY=..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=..\..\.venv\Scripts\python.exe"
if not exist "%PY%" goto missing
if /i "%~1"=="build" goto build
if /i "%~1"=="test" goto test
"%PY%" -I -u pair.py
goto done
:build
"%PY%" -I -u setup_pair.py
goto done
:test
"%PY%" -I -u pair.py --test
goto done
:missing
echo Extract Wingman-v09 beside Wingman-v08, under Wingman-3080 with its shared .venv.
:done
pause
