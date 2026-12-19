@echo off
setlocal
chcp 65001 >nul
set "JAVA_HOME=D:\All\M.Visual\VisualVault\reverse\jdk-21.0.13.1+2"
set "PATH=%JAVA_HOME%\bin;%PATH%"
set "TOOL=D:\All\M.Visual\VisualVault\tools\ai-mod-toolkit"

rem Downloads decompiler, remapper and mappings. Arg: MC version (default 1.21.11)
if "%~1"=="" (set "MC=1.21.11") else (set "MC=%~1")
python -X utf8 "%TOOL%\scripts\setup_download.py" %MC%
set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
