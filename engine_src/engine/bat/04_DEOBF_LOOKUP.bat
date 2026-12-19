@echo off
setlocal
chcp 65001 >nul
set "TOOL=D:\All\M.Visual\VisualVault\tools\ai-mod-toolkit"

rem DEOBFUSCATION LOOKUP. Usage: 04_DEOBF_LOOKUP.bat <name> [mc_version]
rem Examples: 04_DEOBF_LOOKUP.bat class_329
rem           04_DEOBF_LOOKUP.bat method_1753
rem           04_DEOBF_LOOKUP.bat net.minecraft.client.gui.hud.InGameHud
rem           04_DEOBF_LOOKUP.bat class_329#method_1753
if "%~1"=="" (
  echo Usage: %~nx0 class_329 ^| method_1753 ^| InGameHud ^| class_329#method_1753 [mc_version]
  set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
  exit /b 2
)
if "%~2"=="" (set "MC=") else (set "MC= --mc %~2")
python -X utf8 "%TOOL%\scripts\deobf_lookup.py" "%~1"%MC%
set "RC=%ERRORLEVEL%"& ping -n 6 127.0.0.1 >nul& exit /b %RC%
