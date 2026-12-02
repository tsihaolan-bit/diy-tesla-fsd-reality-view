param([Parameter(Mandatory)][string]$Work, [ValidateSet('four','lidar')][string]$Mode='four')
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $Work).Path
$env:HF_HOME="$root\hf"
$env:HF_HUB_OFFLINE='1'
$env:TORCH_HOME="$root\torch"
$env:MPLCONFIGDIR="$root\mpl"
$env:YOLO_CONFIG_DIR="$root\yolocfg"
$env:PYTHONDONTWRITEBYTECODE='1'
$env:OMP_NUM_THREADS='4'
$env:PYTHONUTF8='1'
Push-Location $root
try {
    $watch=[Diagnostics.Stopwatch]::StartNew()
    & env\Scripts\python.exe -B -u diy\run.py rig --rig four-rig --model L --depth-w 1024 --max-depth 35 --device cuda --fuse-device cuda --memory fuse --voxel 0.08 --segment 1 --seg-model yolo11x-seg.pt --static points --live none --views none --cache "cache-$Mode" --bundle "bundle-$Mode" --out "out-$Mode" *> "fuse-$Mode.log"
    if ($LASTEXITCODE -ne 0) {Get-Content "fuse-$Mode.log" -Tail 12;throw "Fusion failed"}
    & env\Scripts\python.exe -B diy\tools\export_web3d.py "bundle-$Mode" "site/$Mode" *> "export-$Mode.log"
    if ($LASTEXITCODE -ne 0) {throw "Export failed"}
    $watch.Stop()
    [IO.File]::WriteAllText("$root\elapsed-$Mode.txt",$watch.Elapsed.TotalSeconds.ToString([cultureinfo]::InvariantCulture))
    Get-Content "export-$Mode.log" -Tail 4
} finally {Pop-Location}
