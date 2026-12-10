@echo off
rem iCloud Photo Cleaner - starter. Plain text on purpose: you can read exactly what it does.
rem 1. copies the program files (the "app" folder) to %LOCALAPPDATA%\iCloudPhotoCleaner
rem 2. first time only: downloads the official embeddable Python from python.org and checks its SHA-256
rem 3. starts launcher.py, which installs the packages (first time) and shows the menu
chcp 65001 >nul
setlocal
title iCloud Photo Cleaner
set "PYVER=3.12.10"
set "PYSHA=__PY_EMBED_SHA256__"
set "BASE=%LOCALAPPDATA%\iCloudPhotoCleaner"
if defined PC_HOME_DIR set "BASE=%PC_HOME_DIR%"
set "RT=%BASE%\runtime"
set "DL=%BASE%\downloads"
set "PYZIP=%DL%\python-%PYVER%-embed-amd64.zip"

if not exist "%~dp0app\launcher.py" (
  echo The "app" folder is missing. Extract the whole zip first, then run this file again.
  echo "app" klasoru eksik. Once zip'in tamamini cikart, sonra bu dosyayi tekrar calistir.
  goto fail
)
if not exist "%BASE%\app" mkdir "%BASE%\app"
xcopy /y /q "%~dp0app\*" "%BASE%\app\" >nul || goto fail

if exist "%RT%\python.exe" goto run
echo.
echo [1/4] Python %PYVER% (python.org)
if not exist "%DL%" mkdir "%DL%"
if not exist "%PYZIP%" (
  curl.exe -L --fail --progress-bar -o "%PYZIP%.part" "https://www.python.org/ftp/python/%PYVER%/python-%PYVER%-embed-amd64.zip" || goto fail
  move /y "%PYZIP%.part" "%PYZIP%" >nul
)
if "%PYSHA%"=="__PY_EMBED_SHA256__" goto unpack
set "GOT="
for /f "skip=1 delims=" %%h in ('certutil -hashfile "%PYZIP%" SHA256') do if not defined GOT set "GOT=%%h"
set "GOT=%GOT: =%"
if /i not "%GOT%"=="%PYSHA%" goto badhash
:unpack
if not exist "%RT%" mkdir "%RT%"
tar -xf "%PYZIP%" -C "%RT%" || goto fail
rem let the embeddable Python use site-packages and find the program files
(echo python312.zip& echo .& echo Lib\site-packages& echo ..\app& echo import site)> "%RT%\python312._pth"

:run
"%RT%\python.exe" "%BASE%\app\launcher.py" %*
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" if "%~1"=="" set /p _="Press Enter to close / Kapatmak icin Enter..."
endlocal & exit /b %CODE%

:badhash
del "%PYZIP%" 2>nul
echo The downloaded Python does not match the expected checksum, so it was deleted.
echo Indirilen Python dosyasi beklenen saglama degeriyle eslesmedi, silindi.
:fail
echo.
echo Setup failed. Check your internet connection and run this file again.
echo Kurulum basarisiz. Internet baglantini kontrol edip bu dosyayi tekrar calistir.
if "%~1"=="" set /p _="Press Enter to close / Kapatmak icin Enter..."
endlocal & exit /b 1
