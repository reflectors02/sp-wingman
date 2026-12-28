@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "FOLDER="
if not "%~1"=="" set "FOLDER=%~f1"
cd /d "%~dp0" || exit /b 1
set "PY=%USERPROFILE%\Desktop\Wingman-3080\.venv\Scripts\python.exe"
if exist "..\..\.venv\Scripts\python.exe" set "PY=..\..\.venv\Scripts\python.exe"
if exist "..\.venv\Scripts\python.exe" set "PY=..\.venv\Scripts\python.exe"
set "PYOPT="
if exist "%PY%" goto run
where py.exe >nul 2>nul
if errorlevel 1 goto missing
set "PY=py.exe"
set "PYOPT=-3"
:run
if defined FOLDER goto folder
"%PY%" %PYOPT% -E -s -B "launch.py" --live
goto end
:folder
"%PY%" %PYOPT% -E -s -B "launch.py" --live --pairing "%FOLDER%\."
goto end
:missing
echo Extract Wingman-3.3-Turns into Wingman-3080 beside the .venv folder.
pause
exit /b 1
:end
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
