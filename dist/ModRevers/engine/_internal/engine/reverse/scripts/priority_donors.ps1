# priority_donors.ps1 - shiza-beta + m1nt-aegis VF decompile in PARALLEL, 4g each, then postprocess
$ErrorActionPreference = "Continue"
$javaBin = "D:\All\M.Visual\tools\jdk-21.0.13.1+2\bin\java.exe"
$vfJar   = "D:\All\M.Visual\tools\vineflower-1.12.0.jar"
$fapi    = "C:\Users\Admin\.gradle\caches\modules-2\files-2.1\net.fabricmc.fabric-api\fabric-api\0.141.6+1.21.11\c98467cbbaf4d197377266795ae015f4130d65b6\fabric-api-0.141.6+1.21.11.jar"
$mc11    = "D:\All\M.Visual\tools\mc-1.21.11-intermediary-widened.jar"
$pyDir   = "D:\All\M.Visual\OtherVisual\Decompiled\SuwClient_decompiled\vf_tools_compile"
$razbor  = "D:\All\M.Visual\Razbor"

$targets = @(
    @{ name = "shiza-beta"; jar = "$razbor\shiza-beta.jar";       out = "$razbor\out\shiza-beta\vf_full" },
    @{ name = "m1nt-aegis"; jar = "$razbor\m1nt-aegis.jar";       out = "$razbor\out\m1nt-aegis\vf_full" }
)
$procs = @()
foreach ($t in $targets) {
    New-Item -ItemType Directory -Force (Split-Path $t.out) | Out-Null
    $logF = (Split-Path $t.out) + "\vf.log"
    $args = @("-Xmx4g", "-jar", $vfJar, "--folder", "-e=$mc11", "-e=$fapi", $t.jar, $t.out)
    $p = Start-Process -FilePath $javaBin -ArgumentList $args -PassThru -NoNewWindow -RedirectStandardOutput $logF -RedirectStandardError "$logF.err"
    try { $p.PriorityClass = "BelowNormal" } catch {}
    $procs += @{ p = $p; t = $t }
    Write-Output "LAUNCHED $($t.name) PID $($p.Id)"
}
foreach ($x in $procs) { $x.p.WaitForExit(); Write-Output "VF EXIT $($x.t.name): $($x.p.ExitCode)" }
foreach ($t in $targets) {
    if (Test-Path $t.out) {
        Write-Output ("  records " + $t.name + ": " + (& python -X utf8 (Join-Path $pyDir "transform_records_vf.py") $t.out 2>&1 | Select-Object -Last 1))
        Write-Output ("  keywords " + $t.name + ": " + (& python -X utf8 (Join-Path $pyDir "fix_keywords.py") $t.out 2>&1 | Select-Object -Last 1))
        $n = (Get-ChildItem $t.out -Recurse -Filter *.java -ErrorAction SilentlyContinue | Measure-Object).Count
        Write-Output "DONE $($t.name): java=$n -> $($t.out)"
        if ($n -gt 0) { Remove-Item $t.jar -Force; Write-Output "jar deleted: $($t.jar)" }
    } else {
        Write-Output "FAIL $($t.name): no vf_out, jar kept"
    }
}
Write-Output "PRIORITY DONORS COMPLETE"
