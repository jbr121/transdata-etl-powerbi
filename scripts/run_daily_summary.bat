@echo off
cd /d "%~dp0.."
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" scripts\daily_summary.py
) else (
  python scripts\daily_summary.py
)
exit /b %ERRORLEVEL%
