@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python launchpad.py --open
) else (
  py -3 launchpad.py --open
)
if errorlevel 1 pause
