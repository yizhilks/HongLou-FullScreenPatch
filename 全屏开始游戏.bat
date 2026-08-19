@echo off
rem ============================================================
rem  HongLou Fullscreen Launcher
rem  Double-click this file to launch the game in fullscreen
rem  (4:3 aspect ratio + black side bars).
rem  Window and config are auto-restored after the game closes.
rem  NOTE: keep this file ASCII-only so it works on any codepage.
rem ============================================================
cd /d "%~dp0"

rem --- locate a working Python (avoid %errorlevel% inside blocks) ---
set "PYEXE="
where python >nul 2>nul && python -c "import sys" >nul 2>nul && set "PYEXE=python"
if not defined PYEXE (
    if exist "C:\Python314\python.exe" set "PYEXE=C:\Python314\python.exe"
)
if not defined PYEXE (
    echo [ERROR] Python not found. Please install Python 3 and retry.
    pause
    exit /b 1
)

rem --- run the launcher ---
%PYEXE% fullscreen_launcher.py %*
if errorlevel 1 (
    echo.
    echo [ERROR] Launcher failed. Please read the log above.
    pause
)
