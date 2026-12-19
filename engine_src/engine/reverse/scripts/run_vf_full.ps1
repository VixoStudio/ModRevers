# run_vf_full.ps1 — полная декомпиляция Void (Polaris) через Vineflower 1.12.0
# Декомпилирует только пакет polaris (клиентский код) из input-reference\void.jar
# во вложенную папку vf_full\polaris\*.java. Внешние библиотеки: MC 1.21.11 intermediary + Fabric API.
# Лог: vf_full_decompile.log в корне void_decompiled.
$ErrorActionPreference = "Continue"
$java    = "D:\All\M.Visual\tools\jdk-21.0.13.1+2\bin\java.exe"
$vf      = "D:\All\M.Visual\tools\vineflower-1.12.0.jar"
$srcJar  = "D:\All\M.Visual\OtherVisual\Decompiled\void_decompiled\input-reference\void.jar"
$mcInt   = "C:\Users\Admin\.gradle\caches\fabric-loom\minecraftMaven\net\minecraft\minecraft-merged\1.21.11-net.fabricmc.intermediary.1_21_11.1.21.11-v2\minecraft-merged-1.21.11-net.fabricmc.intermediary.1_21_11.1.21.11-v2.jar"
$fapi    = "C:\Users\Admin\.gradle\caches\modules-2\files-2.1\net.fabricmc.fabric-api\fabric-api\0.141.6+1.21.11\c98467cbbaf4d197377266795ae015f4130d65b6\fabric-api-0.141.6+1.21.11.jar"
$outDir  = "D:\All\M.Visual\OtherVisual\Decompiled\void_decompiled\vf_full"
$log     = "D:\All\M.Visual\OtherVisual\Decompiled\void_decompiled\vf_full_decompile.log"

& $java -Xmx6g -jar $vf `
  --folder `
  "--only=polaris" `
  "-e=$mcInt" `
  "-e=$fapi" `
  $srcJar $outDir *> $log
Write-Output "EXIT: $LASTEXITCODE"
