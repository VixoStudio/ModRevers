# other_pipeline.ps1 — razbor OtherVisual: decompile class-only projects (VF) + postprocess
# Targets: Or\EvelHack (classes), Or\Rockstar (classes). Sources-exist projects are skipped.
$ErrorActionPreference = "Continue"
try { (Get-Process -Id $PID).PriorityClass = "BelowNormal" } catch {}
$javaBin = "D:\All\M.Visual\tools\jdk-21.0.13.1+2\bin\java.exe"
$vfJar   = "D:\All\M.Visual\tools\vineflower-1.12.0.jar"
$fapi    = "C:\Users\Admin\.gradle\caches\modules-2\files-2.1\net.fabricmc.fabric-api\fabric-api\0.141.6+1.21.11\c98467cbbaf4d197377266795ae015f4130d65b6\fabric-api-0.141.6+1.21.11.jar"
$mc11    = "D:\All\M.Visual\tools\mc-1.21.11-intermediary-widened.jar"
$pyDir   = "D:\All\M.Visual\OtherVisual\Decompiled\SuwClient_decompiled\vf_tools_compile"
$or      = "D:\All\M.Visual\OtherVisual\Or"

function Log($m) { Write-Output ("{0}  {1}" -f (Get-Date -Format "HH:mm:ss"), $m) }

function Process-Classes($projName, $classesDir) {
    $vfOut = Join-Path $or "$projName\vf_full"
    if (Test-Path $vfOut) { Log "SKIP $projName (vf_full exists)"; return }
    Log "START $projName"
    $vfArgs = @("-Xmx3g", "-jar", $vfJar, "--folder", "-e=$mc11", "-e=$fapi", $classesDir, $vfOut)
    $logF = Join-Path $or "$projName\vf.log"
    New-Item -ItemType Directory -Force (Join-Path $or $projName) | Out-Null
    $p = Start-Process -FilePath $javaBin -ArgumentList $vfArgs -PassThru -NoNewWindow -RedirectStandardOutput $logF -RedirectStandardError "$logF.err"
    try { $p.PriorityClass = "BelowNormal" } catch {}
    $p.WaitForExit()
    if (Test-Path $vfOut) {
        Log ("  records: " + (& python -X utf8 (Join-Path $pyDir "transform_records_vf.py") $vfOut 2>&1 | Select-Object -Last 1))
        Log ("  keywords: " + (& python -X utf8 (Join-Path $pyDir "fix_keywords.py") $vfOut 2>&1 | Select-Object -Last 1))
    }
    $n = 0
    if (Test-Path $vfOut) { $n = (Get-ChildItem $vfOut -Recurse -Filter *.java -ErrorAction SilentlyContinue | Measure-Object).Count }
    Log "DONE $projName (java=$n)"
}

# class-only projects
Process-Classes "EvelHack" (Join-Path $or "EvelHack")
Process-Classes "Rockstar" (Join-Path $or "Rockstar")
Log "other_pipeline complete"
