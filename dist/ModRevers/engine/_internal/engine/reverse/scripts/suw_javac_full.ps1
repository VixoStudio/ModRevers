# suw_javac_full.ps1 — первая пробная компиляция VF-сурсов SuwClient (1.21.11 intermediary)
# Classpath: intermediary MC + Fabric API 0.141.6 + извлечённые классы (javac-classpath-extracted)
$ErrorActionPreference = "Continue"
$jdk   = "D:\All\M.Visual\tools\jdk-21.0.13.1+2\bin"
$d     = "D:\All\M.Visual\OtherVisual\Decompiled\SuwClient_decompiled"
# WIDENED: все private/protected -> public (оригинал собирался против патченого MC)
$mc    = "D:\All\M.Visual\tools\mc-1.21.11-intermediary-widened.jar"
$fapi  = "C:\Users\Admin\.gradle\caches\modules-2\files-2.1\net.fabricmc.fabric-api\fabric-api\0.141.6+1.21.11\c98467cbbaf4d197377266795ae015f4130d65b6\fabric-api-0.141.6+1.21.11.jar"
$ext   = "$d\javac-classpath-extracted"
$origJar = "$d\input-reference\SuwClient.jar"
$outD  = "$d\vf_compile_classes"
$log   = "$d\vf_compile_full.log"

New-Item -ItemType Directory -Force $outD | Out-Null
$sources = Get-ChildItem "$d\vf_full" -Recurse -Filter *.java | Where-Object { $_.FullName -notmatch "\\assets\\" } | ForEach-Object { $_.FullName }
$sources | Set-Content "$d\vf_compile_sources.txt" -Encoding UTF8
Write-Output "sources: $($sources.Count)"

# --- libs: последние версии артефактов из Gradle-кэша (gson/lwjgl/joml/netty/guava/...) ---
$groups = "com.google.code.gson","com.google.guava","com.google.errorprone","it.unimi.dsi","io.netty","org.joml","org.lwjgl","org.slf4j","org.apache.commons","org.apache.logging.log4j","commons-codec","commons-io","commons-logging","com.mojang","net.java.dev.jna","org.ow2.asm","oshi-project","com.ibm.icu","org.jline","io.github.llamalad7","org.projectlombok","org.jetbrains"
$best = @{}
foreach ($g in $groups) {
    $p = "C:\Users\Admin\.gradle\caches\modules-2\files-2.1\$g"
    if (-not (Test-Path $p)) { continue }
    foreach ($j in (Get-ChildItem $p -Recurse -Filter *.jar -ErrorAction SilentlyContinue)) {
        if ($j.Name -match "sources|javadoc|natives") { continue }
        # modules-2\<group>\<artifact>\<version>\<hash>\<file>
        $parts = $j.FullName.Substring("C:\Users\Admin\.gradle\caches\modules-2\files-2.1\".Length).Split("\")
        $artifact = $parts[1]; $version = $parts[2]
        $key = "$g|$artifact"
        $old = $best[$key]
        if ($null -eq $old -or ($version -replace "[^\d\.]", "" ) -ge ($old.Version -replace "[^\d\.]", "")) { $best[$key] = @{ Version = $version; Path = $j.FullName } }
    }
}
# sponge-mixin (артефакт "mixin") + fabric-loader (последние)
foreach ($g in @("org.spongepowered\mixin", "net.fabricmc\fabric-loader")) {
    $p = "C:\Users\Admin\.gradle\caches\modules-2\files-2.1\$g"
    if (Test-Path $p) {
        $j = Get-ChildItem $p -Recurse -Filter *.jar | Where-Object { $_.Name -notmatch "sources|javadoc" } | Sort-Object FullName -Descending | Select-Object -First 1
        if ($j) { $best[$g] = @{ Version = ""; Path = $j.FullName } }
    }
}
# fabric-api: все модули (последняя версия каждого)
$fapiRoot = "C:\Users\Admin\.gradle\caches\modules-2\files-2.1\net.fabricmc.fabric-api"
Get-ChildItem $fapiRoot -Directory | Where-Object { $_.Name -ne "fabric-api" } | ForEach-Object {
    $j = Get-ChildItem $_.FullName -Recurse -Filter *.jar -ErrorAction SilentlyContinue | Where-Object { $_.Name -notmatch "sources|javadoc" } | Sort-Object FullName -Descending | Select-Object -First 1
    if ($j) { $best["fapi|" + $_.Name] = @{ Version = ""; Path = $j.FullName } }
}
# вложенные jar SuwClient (jsvg, javassist, netty-модули, NoteBlockLib, ...)
$bundled = (Get-ChildItem "$d\bytecode-input\META-INF\jars" -Filter *.jar -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }) -join ";"
Write-Output "libs: $(($best.Keys | Measure-Object).Count) artifacts + bundled"
$libCp = (($best.Values | ForEach-Object { $_.Path }) -join ";")
$cp = "$mc;$fapi;$libCp;$bundled;$ext;$origJar"
$argsF = "$d\vf_compile_args.txt"
$lines = @(
  "--release", "21",
  "-Xmaxerrs", "300",
  "-encoding", "UTF-8",
  "-nowarn",
  "-proc:none",
  "-cp", $cp,
  "-d", $outD,
  "-sourcepath", "$d\vf_full"
) + $sources
# ВАЖНО: БЕЗ кавычек и БЕЗ BOM. В javac-argfile backslash внутри кавычек съедается
# как escape ("D:\All\..." -> "D:AllM.Visual..."); пути у нас без пробелов.
[IO.File]::WriteAllLines($argsF, $lines)

& "$jdk\javac.exe" -J-Xmx1500m "@$argsF" *> $log
Write-Output "javac EXIT: $LASTEXITCODE"
$errLines = (Select-String -Path $log -Pattern "error:" | Measure-Object).Count
Write-Output "error lines: $errLines"
