@echo off
REM ============================================================================
REM Registro de Tarea en Programador de Tareas de Windows (Task Scheduler)
REM ============================================================================

set TASK_NAME=WebTitan_Daily_Sync
set SCRIPT_PATH=%~dp0run_daily.bat

echo ================================================================
echo Configurando Tarea Programada de Windows: %TASK_NAME%
echo Script a ejecutar: %SCRIPT_PATH%
echo Hora de ejecucion diaria: 02:00 AM
echo ================================================================

schtasks /create /tn "%TASK_NAME%" /tr "\"%SCRIPT_PATH%\"" /sc daily /st 02:00 /f

if %errorlevel% equ 0 (
    echo.
    echo [OK] Tarea programada '%TASK_NAME%' creada exitosamente.
    echo Se ejecutara todos los dias a las 02:00 AM.
) else (
    echo.
    echo [ERROR] No se pudo crear la tarea programada. Asegurese de ejecutar este archivo como Administrador.
)

pause

