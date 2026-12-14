@echo off
REM Serve the Siterip v2 build locally.
REM Usage: double-click this file, or run `serve.bat` from a terminal.
cd /d "%~dp0dist"
echo Siterip v2 - http://127.0.0.1:8081
echo Press Ctrl+C to stop.
python -m http.server 8081 --bind 127.0.0.1
