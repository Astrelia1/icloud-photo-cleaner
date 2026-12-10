@echo off
chcp 65001 >nul
cd /d "%~dp0"
title iCloud Photo Cleaner - Review
if not exist ".venv\Scripts\python.exe" (
  echo Run 1_ANALYZE.bat first.
) else (
  ".venv\Scripts\python.exe" review.py %*
)
echo.
set /p _="Press Enter to close this window..."
