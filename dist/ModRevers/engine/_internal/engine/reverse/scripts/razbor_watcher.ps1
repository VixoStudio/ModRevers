# razbor_watcher.ps1 v3 (ASCII only - PS 5.1 reads no-BOM files as ANSI!)
# Auto-process *.jar from D:\All\M.Visual\Razbor: VF decompile -> records -> keywords
# -> if java>0: log DONE + DELETE jar. Otherwise jar stays.
$ErrorActionPreference = "Continue"
try { (Get-Process -Id $PID).PriorityClass = "BelowNormal" } catch {}
$razbor = "D:\All\M.Visual\Razbor"
$outRoot = Join-Path $razbor "out"
$status  = Join-Path $razbor "_status.log"
$javaBin = "D:\All\M.Visual\tools\jdk-21.0.13.1+2\bin\java.exe"
$vfJar   = "D:\All\M.Visual\tools\vineflower-1.12.0.jar"
$fapi    = "C:\Users\Admin\.gradle\caches\modules-2\files-2.1\net.fabricmc.fabric-api\fabric-api\0.141.6+1.21.11\c98467cbbaf4d197377266795ae015f4130d65b6\fabric-api-0.141.6+1.21.11.jar"
$pyDir   = "D:\All\M.Visual\OtherVisual\Decompiled\SuwClient_decompiled\vf_tools_compile"
New-Item -ItemType Directory -Force $outRoot | Out-Null
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Log($msg) {
    $line = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg
    Write-Output $line
    Add-Content -LiteralPath $status -Value $line -Encoding UTF8
}

function Process-Jar($jar) {
    $name = $jar.BaseName
    $outdir = Join-Path $outRoot $name
    $vfOut = Join-Path $outdir "vf_full"
    if (Test-Path $vfOut) {
        $n0 = (Get-ChildItem $vfOut -Recurse -Filter *.java -ErrorAction SilentlyContinue | Measure-Object).Count
        if ($n0 -gt 0) { Log "SKIP-DONE $name (already processed)"; Remove-Item $jar.FullName -Force; Log "jar deleted: $($jar.Name)"; return }
    }
    Log "START $name"
    New-Item -ItemType Directory -Force $outdir | Out-Null
    $bc = Join-Path $outdir "bytecode-input"
    if (Test-Path $bc) { Remove-Item $bc -Recurse -Force }
    [IO.Compression.ZipFile]::ExtractToDirectory($jar.FullName, $bc)
    $mcver = ""
    $fmj = Join-Path $bc "fabric.mod.json"
    if (Test-Path $fmj) {
        try { $j = Get-Content $fmj -Raw -Encoding UTF8 | ConvertFrom-Json; $mcver = "$($j.depends.minecraft)".Trim("~", " ") } catch {}
    }
    $mcJar = $null
    if ($mcver) {
        $mcJar = Get-ChildItem "C:\Users\Admin\.gradle\caches\fabric-loom\minecraftMaven" -Recurse -Filter "*intermediary*$mcver*.jar" -ErrorAction SilentlyContinue | Where-Object { $_.Name -notmatch "layered|null" } | Sort-Object FullName -Descending | Select-Object -First 1
    }
    $mcName = "none"
    if ($mcJar) { $mcName = $mcJar.Name }
    Log "MC=$mcver mcjar=$mcName"
    $vfArgs = @("-Xmx3g", "-jar", $vfJar, "--folder")
    if ($mcJar) { $vfArgs += "-e=$($mcJar.FullName)" }
    $vfArgs += @("-e=$fapi", $jar.FullName, $vfOut)
    $logF = Join-Path $outdir "vf.log"
    $p = Start-Process -FilePath $javaBin -ArgumentList $vfArgs -PassThru -NoNewWindow -RedirectStandardOutput $logF -RedirectStandardError "$logF.err"
    try { $p.PriorityClass = "BelowNormal" } catch {}
    $p.WaitForExit()
    if (Test-Path $vfOut) {
        Log ("  records: " + (& python -X utf8 (Join-Path $pyDir "transform_records_vf.py") $vfOut 2>&1 | Select-Object -Last 1))
        Log ("  keywords: " + (& python -X utf8 (Join-Path $pyDir "fix_keywords.py") $vfOut 2>&1 | Select-Object -Last 1))
    }
    $n = 0
    if (Test-Path $vfOut) { $n = (Get-ChildItem $vfOut -Recurse -Filter *.java -ErrorAction SilentlyContinue | Measure-Object).Count }
    if ($n -gt 0) {
        Log "OK`tDONE $name (java=$n) -> $vfOut"
        Remove-Item $jar.FullName -Force
        Log "jar deleted: $($jar.Name)"
    } else {
        Log "FAIL $name (java=0) - jar kept"
    }
}

Log "watcher v3 started"
while ($true) {
    $jars = @(Get-ChildItem $razbor -Filter *.jar -File -ErrorAction SilentlyContinue)
    foreach ($jar in $jars) {
        try { Process-Jar $jar } catch { Log "FAIL $($jar.Name): $($_.Exception.Message)" }
    }
    Start-Sleep -Seconds 60
}
