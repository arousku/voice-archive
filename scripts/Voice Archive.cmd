@echo off
cd /d "%SystemRoot%"
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0voice-archive-gui.ps1"
if errorlevel 1 pause
