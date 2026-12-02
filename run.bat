@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

if exist STOP del STOP

echo.
echo ===============================================
echo   Kaizo Seed Scanner
echo ===============================================
echo.

set "WORKERS=6"
set /p WORKERS_INPUT=How many parallel workers? [%WORKERS%]:
if not "!WORKERS_INPUT!"=="" set "WORKERS=!WORKERS_INPUT!"

set "MAXSEEDS="
set /p MAXSEEDS=Max seeds to scan (blank = run forever):

set "MAXSEEDS_ARG="
if not "!MAXSEEDS!"=="" set "MAXSEEDS_ARG=--max-seeds !MAXSEEDS!"

echo.
echo Starting UI server at http://localhost:8000
echo Starting scanner with !WORKERS! workers...
echo.
echo Stop:  press Ctrl+C, or double-click stop.bat
echo.

start "Kaizo UI Server" /MIN cmd /c "set PYTHONPATH=. && python -m src.server"

set PYTHONPATH=.
python -m src.scan --workers !WORKERS! !MAXSEEDS_ARG!

echo.
echo Scanner exited. The UI server window is still open;
echo close it manually or run stop.bat.
echo.
pause
