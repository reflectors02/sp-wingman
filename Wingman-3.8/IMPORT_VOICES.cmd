@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "FOLDER="
if not "%~1"=="" set "FOLDER=%~f1"
cd /d "%~dp0" || exit /b 1
set "PY=..\.venv\Scripts\python.exe"
set "FLAGS="
if exist "%PY%" goto run
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto run
where py.exe >nul 2>nul
if errorlevel 1 goto missing
set "PY=py.exe"
set "FLAGS=-3"
:run
if defined FOLDER goto folder
"%PY%" %FLAGS% -E -s -B "app\import_voices.py"
goto done
:folder
"%PY%" %FLAGS% -E -s -B "app\import_voices.py" "%FOLDER%"
goto done
:missing
echo Wingman requires Python 3.10+ or a shared .venv beside the Wingman folder.
pause
exit /b 1
:done
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
