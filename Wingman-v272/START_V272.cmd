@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PY=..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=..\..\.venv\Scripts\python.exe"
if not exist "%PY%" goto missing
echo Using %PY%
if /i "%~1"=="setup" goto setup
if /i "%~1"=="pair" goto pair
if /i "%~1"=="test" goto test
if /i "%~1"=="live" goto live
"%PY%" -E -s -u pilot.py --roster
goto end
:live
"%PY%" -E -s -u pilot.py --live --roster
goto end
:setup
"%PY%" -E -s -u setup_roster.py
goto end
:pair
"%PY%" -E -s -u pilot.py --live
goto end
:test
"%PY%" -E -s -u check.py
goto end
:missing
echo Put Wingman-v272 beside Wingman-v271 in Wingman-3080 with its shared .venv.
:end
pause
