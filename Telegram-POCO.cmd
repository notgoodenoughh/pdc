@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -B ops\telegram_setup.py
if errorlevel 1 pause
