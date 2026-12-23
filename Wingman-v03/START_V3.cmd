@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PY=..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=..\..\.venv\Scripts\python.exe"
if not exist "%PY%" goto missing
if /i "%~1"=="build" goto build
if /i "%~1"=="test" goto test
if /i "%~1"=="neth" goto neth
"%PY%" -I -u receive.py
goto done
:neth
"%PY%" -I -u receive.py --neth
goto done
:build
"%PY%" -I -u setup_probe.py
goto done
:test
"%PY%" -I -u receive.py --test
goto done
:missing
echo Extract Wingman-v03 beside Wingman-v02, under Wingman-3080 with its shared .venv.
:done
pause
