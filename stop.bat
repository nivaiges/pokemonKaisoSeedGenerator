@echo off
cd /d "%~dp0"
echo Requesting graceful shutdown...
type nul > STOP
echo Done. The scanner will exit after its in-flight seeds finish.
echo (Closing the UI server window is on you.)
timeout /t 3 >nul
