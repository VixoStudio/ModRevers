@echo off
setlocal
chcp 65001 >nul
set "TOOL=D:\All\M.Visual\VisualVault\tools\ai-mod-toolkit"

rem Build VibeVisual and install JAR into project + AstralRinth profile.
rem Usage: 08_BUILD_VIBEVISUAL.bat [--no-install]
python -X utf8 "%TOOL%\scripts\build_vibevisual.py" %~1
set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
