@echo off
rem ============================================================
rem  deobf — снятие обфускации валидного байткода под Windows
rem  Использование: run_deobf.bat <obfuscated.jar> [--out DIR] [--apply]
rem ============================================================
setlocal
set SCRIPT_DIR=%~dp0

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%SCRIPT_DIR%deobf.py" %*
    goto :eof
)

where python >nul 2>nul
if %errorlevel%==0 (
    python "%SCRIPT_DIR%deobf.py" %*
    goto :eof
)

echo [deobf] Python 3 не найден. Установите с https://www.python.org/downloads/
echo           (при установке отметьте "Add Python to PATH").
exit /b 1
