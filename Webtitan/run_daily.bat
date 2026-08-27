@echo off
REM ============================================================================
REM Script de Ejecución Diaria de Sincronización WebTitan a PostgreSQL
REM ============================================================================
cd /d "%~dp0"
echo [%date% %time%] Iniciando sincronizacion diaria de WebTitan... >> logs\task_scheduler.log
".venv\Scripts\python.exe" main.py --yesterday >> logs\task_scheduler.log 2>&1
echo [%date% %time%] Sincronizacion finalizada con codigo de salida %errorlevel% >> logs\task_scheduler.log

