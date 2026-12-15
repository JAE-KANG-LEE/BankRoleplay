@echo off
setlocal
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto deps
where py >nul 2>&1
if not errorlevel 1 (
  py -3 -m venv .venv
) else (
  python -m venv .venv
)
if errorlevel 1 goto failed
:deps
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
.venv\Scripts\python.exe manage.py migrate
if errorlevel 1 goto failed
echo Open http://127.0.0.1:8000 in your browser.
.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
exit /b
:failed
echo Setup failed. Check Python 3.11+ and your internet connection.
pause
