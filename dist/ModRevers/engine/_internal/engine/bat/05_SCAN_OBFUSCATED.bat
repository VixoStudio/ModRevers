@echo off
setlocal
chcp 65001 >nul
set "TOOL=D:\All\M.Visual\VisualVault\tools\ai-mod-toolkit"

rem Usage: 05_SCAN_OBFUSCATED.bat <sources-folder> [mc_version]
rem Finds leftover class_NNN/method_NNN/field_NNN and translates them.
if "%~1"=="" (
  echo Usage: %~nx0 sources-folder [mc_version]
  set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
  exit /b 2
)
if "%~2"=="" (set "MC=") else (set "MC= --mc %~2")
python -X utf8 "%TOOL%\scripts\unobf_scan.py" "%~1"%MC%
set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
