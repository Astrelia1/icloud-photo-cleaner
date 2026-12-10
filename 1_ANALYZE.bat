@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title iCloud Photo Cleaner - Analyze

rem ---- Find Python (PyTorch supports 3.10 - 3.13)
set "PY="
for %%V in (3.12 3.11 3.13 3.10) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>nul && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import sys; assert (3,10)<=sys.version_info[:2]<=(3,13)" >nul 2>nul && set "PY=python"
)
if not defined PY goto nopython

rem ---- First run: install everything into .venv (once, ~10-15 min, ~5 GB)
if not exist ".venv\Scripts\python.exe" (
  echo [Setup] Creating virtual environment...
  %PY% -m venv .venv || goto fail
  ".venv\Scripts\python.exe" -m pip install --upgrade pip || goto fail
  echo [Setup] Installing PyTorch with CUDA 12.8 - this takes a while...
  ".venv\Scripts\python.exe" -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128 || goto fail
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
  ".venv\Scripts\python.exe" -m pip install facenet-pytorch --no-deps || goto fail
  echo [Setup] Done.
)

echo.
echo   1 = Trial run (first 200 photos, a few minutes)
echo   2 = Analyze everything (leave it running)
set /p CHOICE="Your choice (1/2): "
if "%CHOICE%"=="1" (
  ".venv\Scripts\python.exe" analyze.py --test 200 %*
) else (
  ".venv\Scripts\python.exe" analyze.py %*
)
goto end

:nopython
echo.
echo Python 3.10-3.13 was not found.
echo Install Python 3.12 from python.org/downloads
echo (tick "Add python.exe to PATH" during setup), then run this file again.
goto end

:fail
echo.
echo Setup failed. Please open an issue on GitHub with the message above.
if exist ".venv" echo (Delete the .venv folder here before trying again.)

:end
echo.
set /p _="Press Enter to close this window..."
