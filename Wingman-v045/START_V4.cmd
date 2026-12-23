@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PY=..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=..\..\.venv\Scripts\python.exe"
if not exist "%PY%" goto missing
echo Using %PY%
if /i "%~1"=="test" goto test
if /i "%~1"=="live" goto live
if /i "%~1"=="right" goto right
if /i "%~1"=="left" goto left
"%PY%" -E -s -u pilot.py
goto end
:left
"%PY%" -E -s -u pilot.py --live --turn left
goto end
:right
"%PY%" -E -s -u pilot.py --live --turn right
goto end
:live
"%PY%" -E -s -u pilot.py --live
goto end
:test
"%PY%" -E -s -u check.py
goto end
:missing
echo Put Wingman-v045 beside Wingman-v03 in Wingman-3080 with its shared .venv.
:end
pause
