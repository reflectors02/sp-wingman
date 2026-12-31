@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "REF="
if not "%~1"=="" set "REF=%~f1"
pushd "%~dp0" || exit /b 1
set "FLAGS="
set "PY=%USERPROFILE%\Desktop\Wingman-3080\.venv\Scripts\python.exe"
if exist "%PY%" goto run
set "PY=%USERPROFILE%\Desktop\Wingman-3080\Wingman\.venv\Scripts\python.exe"
if exist "%PY%" goto run
set "PY=..\.venv\Scripts\python.exe"
if exist "%PY%" goto run
set "PY=..\..\.venv\Scripts\python.exe"
if exist "%PY%" goto run
where py.exe >nul 2>nul
if errorlevel 1 goto python
set "PY=py.exe"
set "FLAGS=-3"
goto run
:python
where python.exe >nul 2>nul
if errorlevel 1 goto missing
set "PY=python.exe"
:run
echo FUBUKI  /  Wingman 3.7  /  30 Japanese radio takes
if defined REF goto withref
"%PY%" %FLAGS% -B -X utf8 "fubuki.py" --open
goto done
:withref
"%PY%" %FLAGS% -B -X utf8 "fubuki.py" --reference "%REF%" --open
goto done
:missing
echo Python 3.10+ is needed. You can also use Wingman's Python environment.
popd
pause
exit /b 1
:done
set "RC=%ERRORLEVEL%"
popd
pause
exit /b %RC%
