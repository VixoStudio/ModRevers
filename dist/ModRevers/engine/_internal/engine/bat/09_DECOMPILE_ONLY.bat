@echo off
setlocal
chcp 65001 >nul
set "JAVA_HOME=D:\All\M.Visual\VisualVault\reverse\jdk-21.0.13.1+2"
set "PATH=%JAVA_HOME%\bin;%PATH%"
set "TOOL=D:\All\M.Visual\VisualVault\tools\ai-mod-toolkit"

rem Raw decompile without remap. Usage: 09_DECOMPILE_ONLY.bat <jar> <out-dir>
if "%~2"=="" (
  echo Usage: %~nx0 in.jar out-dir
  echo Use 03_GET_SOURCES.bat instead if the jar is a Fabric mod (it remaps first).
  set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
  exit /b 2
)
python -X utf8 "%TOOL%\scripts\decompile.py" "%~1" "%~2"
set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
