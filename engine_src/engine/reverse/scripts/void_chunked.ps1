# void_chunked.ps1 - Void VF decompilation in 5 chunks (OOM-safe), sequential, BelowNormal
$ErrorActionPreference = "Continue"
try { (Get-Process -Id $PID).PriorityClass = "BelowNormal" } catch {}
$java = "D:\All\M.Visual\tools\jdk-21.0.13.1+2\bin\java.exe"
$vf   = "D:\All\M.Visual\tools\vineflower-1.12.0.jar"
$dec  = "D:\All\M.Visual\OtherVisual\Decompiled\void_decompiled"
$srcJar = "$dec\input-reference\void.jar"
$mc   = "D:\All\M.Visual\tools\mc-1.21.11-intermediary-widened.jar"
$fapi = "C:\Users\Admin\.gradle\caches\modules-2\files-2.1\net.fabricmc.fabric-api\fabric-api\0.141.6+1.21.11\c98467cbbaf4d197377266795ae015f4130d65b6\fabric-api-0.141.6+1.21.11.jar"
$out  = "$dec\vf_full"
$chunks = @(
    "polaris/a,polaris/b,polaris/c,polaris/d,polaris/e",
    "polaris/f,polaris/g,polaris/h,polaris/i,polaris/j",
    "polaris/k,polaris/l,polaris/m,polaris/n,polaris/o",
    "polaris/p,polaris/q,polaris/r,polaris/s,polaris/t",
    "polaris/u,polaris/v,polaris/w,polaris/x,polaris/y,polaris/z"
)
$i = 0
foreach ($c in $chunks) {
    $i++
    $log = "$dec\vf_chunk$i.log"
    Write-Output "=== CHUNK $i ($c) -> $out"
    $args = @("-Xmx4g", "-jar", $vf, "--folder", "--only=$c", "-e=$mc", "-e=$fapi", $srcJar, $out)
    $p = Start-Process -FilePath $java -ArgumentList $args -PassThru -NoNewWindow -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    try { $p.PriorityClass = "BelowNormal" } catch {}
    $p.WaitForExit()
    $n = (Get-ChildItem $out -Recurse -Filter *.java -ErrorAction SilentlyContinue | Measure-Object).Count
    Write-Output "=== chunk $i done, total java in out: $n"
}
Write-Output "VOID CHUNKS COMPLETE"
