@echo off
setlocal
cd /d "%~dp0"
echo CD=%CD%
if not exist "orchestrator\receiver.py" (
  echo ERROR: orchestrator\receiver.py not found here.
  echo Put this .bat in the repository root, next to orchestrator folder.
  pause
  exit /b 1
)
python orchestrator\receiver.py
echo.
echo === receiver finished, exit code %ERRORLEVEL% ===
pause