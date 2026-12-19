@echo off
rem ============================================================
rem  modport — запуск портера Fabric-модов под Windows
rem  Использование: run_modport.bat <mod.jar> --mc 1.21.11 [--build]
rem ============================================================
setlocal
set SCRIPT_DIR=%~dp0

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%SCRIPT_DIR%modport.py" %*
    goto :eof
)

where python >nul 2>nul
if %errorlevel%==0 (
    python "%SCRIPT_DIR%modport.py" %*
    goto :eof
)

echo [modport] Python 3 не найден. Установите с https://www.python.org/downloads/
echo           (при установке отметьте "Add Python to PATH").
exit /b 1
