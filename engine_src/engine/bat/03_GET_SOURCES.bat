@echo off
setlocal
chcp 65001 >nul
set "TOOL=D:\All\M.Visual\VisualVault\tools\ai-mod-toolkit"

rem MAIN COMMAND. Usage: 03_GET_SOURCES.bat <path\to\mod.jar> [mc_version]
rem Produces readable .java sources in workspace\<jarname>\sources
if "%~1"=="" (
  echo Usage: %~nx0 path\to\mod.jar [mc_version]
  echo Steps: inspect -^> remap to yarn -^> decompile -^> obfuscation scan
  set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
  exit /b 2
)
if "%~2"=="" (set "MC=") else (set "MC= --mc %~2")
python -X utf8 "%TOOL%\scripts\pipeline.py" "%~1"%MC%
set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
