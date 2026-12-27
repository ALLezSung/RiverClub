@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
 call scripts\setup.bat
 if errorlevel 1 exit /b 1
)
if not exist frontend\node_modules\.bin\vite.cmd (
 pushd frontend
 call npm.cmd ci --no-audit --no-fund
 if errorlevel 1 exit /b 1
 popd
)
".venv\Scripts\python.exe" scripts\launch.py --dev
