@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
 call scripts\setup.bat
 if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -m uvicorn backend.poker.web:app --host 127.0.0.1 --port 8765 --reload --reload-dir backend
