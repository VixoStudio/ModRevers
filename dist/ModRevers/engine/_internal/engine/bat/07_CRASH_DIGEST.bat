@echo off
setlocal
chcp 65001 >nul
set "TOOL=D:\All\M.Visual\VisualVault\tools\ai-mod-toolkit"

rem Usage: 07_CRASH_DIGEST.bat [profile_dir]
rem Default profile: AstralRinthApp profiles\VanilaSuper+
rem Extracts the newest crash report + log tail and adds fix hints.
if "%~1"=="" (set "P=") else (set "P= %~1")
python -X utf8 "%TOOL%\scripts\crash_digest.py"%P%
set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
