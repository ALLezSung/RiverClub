@echo off
setlocal
cd /d "%~dp0.."
where uv >nul 2>&1
if errorlevel 1 goto fallback
if not exist ".venv\Scripts\python.exe" (
  uv venv --python 3.14 .venv
  if errorlevel 1 exit /b 1
)
uv pip install --python ".venv\Scripts\python.exe" -r requirements.txt
exit /b %errorlevel%
:fallback
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
exit /b %errorlevel%
