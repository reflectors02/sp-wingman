@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
echo Wingman v0.2 - Shared environment
if not exist "train.py" goto wrongfolder
if not exist "check.py" goto wrongfolder
if not exist "viewer.html" goto wrongfolder
for %%I in ("..\.venv\Scripts\python.exe") do set "PY=%%~fI"
if not exist "%PY%" goto missing
echo Using "%PY%"
if /i "%~1"=="check" goto check
"%PY%" -u train.py --device cuda --resume --open
if errorlevel 1 goto fail
echo Refresh run_v2\dashboard.html for the latest replay.
:check
"%PY%" -u check.py
if errorlevel 1 goto fail
pause
exit /b 0
:wrongfolder
echo Place this file inside Wingman-v02 next to train.py, check.py and viewer.html.
goto fail
:missing
echo Expected the shared interpreter at "%PY%".
:fail
echo Stopped. No packages were installed or removed.
pause
exit /b 1
