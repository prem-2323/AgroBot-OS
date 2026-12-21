@echo off
title AgroBot OS 2.1 — Evaluator Simulation Launcher
echo Starting AgroBot OS 2.1 in local simulation mode (127.0.0.1:8000)...
echo No physical hardware or internet connection required.
start "" cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:8000"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"
if errorlevel 1 (
  echo.
  echo Launch failed. If this is the first run, try: powershell -ExecutionPolicy Bypass -File "%~dp0start.ps1" -Install
  pause
)
