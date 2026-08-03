@echo off
REM Agenda este ficheiro no Agendador de Tarefas do Windows (1x/dia).
REM Ver docs\AGENDAR_WINDOWS.md

cd /d "%~dp0.."

if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" main.py
) else (
  python main.py
)

set EXITCODE=%ERRORLEVEL%
echo.
echo Exit code: %EXITCODE%
exit /b %EXITCODE%
