@echo off
rem Double-click this file to start VoiceDesk AI on Windows.
cd /d "%~dp0"
python run.py %*
if errorlevel 1 (
  echo.
  echo VoiceDesk AI did not start. Python 3.10 or newer is needed: https://www.python.org/downloads/
  pause
)
