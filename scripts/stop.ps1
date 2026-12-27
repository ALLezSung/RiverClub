# Stops only a River Club launch from this project. Save the game first.
$ErrorActionPreference = 'Stop'
$directory = (Get-Item -LiteralPath (Join-Path $PSScriptRoot '..')).FullName
$interpreters = @(
  (Join-Path $directory '.venv\Scripts\python.exe')
  (Join-Path $directory 'runtime\python.exe')
)
$listener = Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $listener) { Write-Host 'River Club is not running.'; exit 0 }
$owner = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
$parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($owner.ParentProcessId)"
$known = @($owner, $parent) | Where-Object { $_.ExecutablePath -in $interpreters -and $_.CommandLine -match 'scripts[\\/]launch\.py' }
if (-not $known -or $owner.Name -ne 'python.exe') {throw 'Port 8765 belongs to another process.'}
if ((Invoke-RestMethod -Uri 'http://127.0.0.1:8765/api/health' -TimeoutSec 2).name -ne 'river-club') { throw 'Unexpected server' }
$answer = Read-Host 'Unsaved progress will be lost. Stop River Club? [y/N]'
if ($answer -eq 'y') {Stop-Process -Id $owner.ProcessId}
