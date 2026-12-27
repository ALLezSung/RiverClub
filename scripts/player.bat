@echo off
setlocal
cd /d "%~dp0"
if not exist "game\runtime\python.exe" goto incomplete
if not exist "game\frontend\dist\index.html" goto incomplete
"game\runtime\python.exe" -I -B "game\launch.py" %*
if not errorlevel 1 exit /b 0
echo River Club could not start. Check the error above.
goto fail
:incomplete
echo Extract the entire River Club ZIP to a writable folder, then run Start.bat.
:fail
pause
exit /b 1
