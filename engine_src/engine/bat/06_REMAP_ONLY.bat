@echo off
setlocal
chcp 65001 >nul
set "JAVA_HOME=D:\All\M.Visual\VisualVault\reverse\jdk-21.0.13.1+2"
set "PATH=%JAVA_HOME%\bin;%PATH%"
set "TOOL=D:\All\M.Visual\VisualVault\tools\ai-mod-toolkit"

rem Remap only, no decompile. Usage: 06_REMAP_ONLY.bat <in.jar> <out.jar> [mc_version]
if "%~2"=="" (
  echo Usage: %~nx0 in.jar out.jar [mc_version]
  echo Removes intermediary obfuscation: class_329 -^> net/minecraft/... readable names.
  set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
  exit /b 2
)
if "%~3"=="" (set "MC=") else (set "MC= --mc %~3")
python -X utf8 "%TOOL%\scripts\remap_mod.py" "%~1" "%~2"%MC%
set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
