@echo off
rem Dashboard launcher for Windows (double-click to run).
rem Flow: find Python -> check_env.py -> build_dashboard.py -> open dashboard.html
rem Messages are ASCII only to avoid console encoding problems.
setlocal
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo [NG] Python was not found. Install Python 3.9 or later.
  pause
  exit /b 1
)

echo Using: %PY%
%PY% check_env.py
if errorlevel 1 (
  echo [NG] Environment check failed. See the messages above.
  pause
  exit /b 1
)

if not exist build_dashboard.py (
  echo [NG] build_dashboard.py was not found in this folder.
  pause
  exit /b 1
)

%PY% build_dashboard.py
if errorlevel 1 (
  echo [NG] Dashboard build failed. See the messages above.
  pause
  exit /b 1
)

if not exist dashboard.html (
  echo [NG] dashboard.html was not generated.
  pause
  exit /b 1
)

start "" "%~dp0dashboard.html"
endlocal
