@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  call scripts\setup.bat
  if errorlevel 1 goto fail
)
if not exist "frontend\dist\index.html" (
  echo Building the front end...
  call npm.cmd --prefix frontend ci --no-audit --no-fund
  if errorlevel 1 goto fail
  call npm.cmd --prefix frontend run build
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -B scripts\launch.py %*
if not errorlevel 1 exit /b 0
:fail
echo Launch failed. Check the error above.
pause
exit /b 1
