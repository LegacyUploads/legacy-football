@echo off
title Yahoo Fantasy Stats
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (py -3 yff_app.py) else (python yff_app.py)
if errorlevel 1 (
  echo.
  echo Python was not found or the app hit an error. Install Python from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
)
pause
