@echo off
setlocal
chcp 65001 >nul
set "JAVA_HOME=D:\All\M.Visual\VisualVault\reverse\jdk-21.0.13.1+2"
set "PATH=%JAVA_HOME%\bin;%PATH%"
set "TOOL=D:\All\M.Visual\VisualVault\tools\ai-mod-toolkit"

echo === AI MOD TOOLKIT: ENV CHECK ===
java -version 2>&1 | findstr /i version
python -X utf8 --version
echo.
echo --- lib\ ---
dir /b "%TOOL%\lib" 2>nul
echo --- mappings ---
dir /b "%TOOL%\mappings" 2>nul
dir /b "%TOOL%\mappings\1.21.11" 2>nul
echo.
echo If java or python is missing, fix paths in this file.
echo If mappings are empty, run: bat\01_SETUP.bat 1.21.11
set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
