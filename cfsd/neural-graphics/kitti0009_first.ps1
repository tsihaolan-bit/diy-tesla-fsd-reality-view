param([Parameter(Mandatory)][string]$Work, [string]$Mode='recipe')
$ErrorActionPreference='Stop'
$r=(Resolve-Path -LiteralPath $Work).Path
$env:PYTHONUTF8='1'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:HF_HOME="$r\hf"
$env:HF_HUB_OFFLINE='1'
$env:MPLCONFIGDIR="$r\mpl"
$env:YOLO_CONFIG_DIR="$r\yolocfg"
$env:TORCH_HOME="$r\torch"
$env:TORCH_EXTENSIONS_DIR="$r\torch-extensions"
$env:OMP_NUM_THREADS='4'
$env:TEMP="$r\temp"
$env:TMP="$r\temp"
$static='gs'; $live='objects'
if ($Mode -eq 'bundle') { $static='points'; $live='none' }
Set-Location -LiteralPath $r
$watch=[Diagnostics.Stopwatch]::StartNew()
& "$r\env\Scripts\python.exe" -B -u "$r\diy\run.py" rig --rig training-win --model L --depth-w 1024 --max-depth 35 --device cuda --fuse-device cuda --static $static --memory fuse --segment 1 --seg-model yolo11x-seg.pt --live $live --voxel 0.08 --views none --cache "$r\cache" --bundle bundle --out out *> "$r\fuse-$Mode.log"
$code=$LASTEXITCODE
$watch.Stop()
[IO.File]::WriteAllText("$r\elapsed-$Mode.txt", $watch.Elapsed.TotalSeconds.ToString([cultureinfo]::InvariantCulture))
Get-Content "$r\fuse-$Mode.log" -Tail 12
exit $code
