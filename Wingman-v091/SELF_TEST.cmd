@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PY=..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=..\..\.venv\Scripts\python.exe"
if not exist "%PY%" goto missing
"%PY%" -I -u identify.py --test
goto done
:missing
echo Extract Wingman-v091 alongside Wingman-v09 under Wingman-3080 with its shared .venv.
:done
pause
