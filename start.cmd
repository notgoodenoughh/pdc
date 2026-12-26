@echo off
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
"%PY%" app\manage.py migrate --noinput || goto fail
"%PY%" app\manage.py owner || goto fail
"%PY%" app\manage.py serve || goto fail
exit /b
:fail
pause
exit /b 1
