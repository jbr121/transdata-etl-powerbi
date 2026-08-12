@echo off
REM Inicia o painel web interno da Transdata.
REM Ver docs\PAINEL_WEB_INTERNO.md antes do primeiro uso.

cd /d "%~dp0.."

if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" dashboard.py
) else (
  python dashboard.py
)

pause
