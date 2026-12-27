@echo off
setlocal
cd /d "%~dp0"
if not exist "runtime\python.exe" if not exist ".venv\Scripts\python.exe" (
  call scripts\setup.bat
  if errorlevel 1 goto fail
)
if not exist "frontend\dist\index.html" (
  echo Building the front end...
  pushd frontend
  call npm.cmd ci --no-audit --no-fund
  if errorlevel 1 goto fail
  call npm.cmd run build
  if errorlevel 1 goto fail
  popd
)
if exist "runtime\python.exe" (
  "runtime\python.exe" -I -B scripts\launch.py %*
) else (
  ".venv\Scripts\python.exe" -B scripts\launch.py %*
)
if not errorlevel 1 exit /b 0
:fail
echo Launch failed. Check the error above.
pause
exit /b 1
