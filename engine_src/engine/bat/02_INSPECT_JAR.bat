@echo off
setlocal
chcp 65001 >nul
set "TOOL=D:\All\M.Visual\VisualVault\tools\ai-mod-toolkit"

rem Usage: 02_INSPECT_JAR.bat <path\to\mod.jar>   (drag and drop works too)
if "%~1"=="" (
  echo Usage: %~nx0 path\to\mod.jar
  echo Shows what is inside the jar and whether it needs remapping.
  set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
  exit /b 2
)
python -X utf8 "%TOOL%\scripts\inspect_jar.py" "%~1" --extract-libs
set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
