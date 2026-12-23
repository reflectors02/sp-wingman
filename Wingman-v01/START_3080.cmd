@echo off
setlocal
cd /d "%~dp0"
echo Wingman - local CUDA training
if exist ".venv\Scripts\python.exe" goto deps
for %%V in (3.12 3.11 3.10 3.13) do (
    py -%%V -c "import sys; assert sys.maxsize > 2**32" >nul 2>&1
    if not errorlevel 1 (
        py -%%V -m venv .venv
        goto deps
    )
)
python -c "import sys; assert (3,10) <= sys.version_info[:2] <= (3,13) and sys.maxsize > 2**32" >nul 2>&1
if errorlevel 1 goto missing
python -m venv .venv
:deps
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto missing
"%PY%" -c "import torch; assert torch.__version__.startswith('2.7.1+cu126')" >nul 2>&1
if not errorlevel 1 goto run
echo First run downloads PyTorch CUDA 12.6 into a private virtual environment.
"%PY%" -m pip install --no-cache-dir torch==2.7.1 --index-url https://download.pytorch.org/whl/cu126
if errorlevel 1 goto fail
:run
"%PY%" -u train.py --device cuda --resume --open
if errorlevel 1 goto fail
echo Open run\dashboard.html or refresh your browser to see final results.
pause
exit /b 0
:missing
echo Install 64-bit Python 3.12 from https://www.python.org/downloads/windows/
echo Include the Python launcher. Extract the ZIP to a writable folder before starting.
:fail
echo Training stopped. See the message above. You can rerun this launcher to resume.
pause
exit /b 1
