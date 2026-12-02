param([Parameter(Mandatory)][string]$PrivateDirectory,[switch]$Capture)
$ErrorActionPreference='Stop'
$privateRoot=(Resolve-Path -LiteralPath $PrivateDirectory).Path
$old=Join-Path $privateRoot 'kitti-v75'
$root=Join-Path $privateRoot 'kitti-v77/film-repair'
$prepareArgs=@()
if($Capture){
    $root=Join-Path $privateRoot 'kitti-v77/film-temporal'
    $prepareArgs=@('--capture')
}
$t="$old/toolchain"
$vc="$t/private/VC/Tools/MSVC/14.44.35207"
$sdk="$t/private/microsoft.windows.sdk.cpp/c/Include/10.0.26100.0"
$libs="$t/private/microsoft.windows.sdk.cpp.x64/c"
$env:PATH="$vc/bin/Hostx64/x64;$t/private/microsoft.windows.sdk.buildtools/bin/10.0.26100.0/x64;$old/env/Scripts;$env:PATH"
$env:INCLUDE="$vc/include;$sdk/ucrt;$sdk/shared;$sdk/um;$sdk/winrt"
$env:LIB="$vc/lib/x64;$libs/um/x64;$libs/ucrt/x64"
$env:VULKAN_SDK="$t/vulkan"
$env:VSLANG='1033'
$env:TEMP="$old/temp"
$env:TMP=$env:TEMP
$env:CC='cl.exe'
$env:CXX='cl.exe'
if(!(Test-Path "$root/renderer")){
    & "$old/env/Scripts/python.exe" -B "$PSScriptRoot/kitti0009_prepare_film_renderer.py" $privateRoot @prepareArgs
    if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
}
& cmake -S "$root/renderer" -B "$root/build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_TRY_COMPILE_CONFIGURATION=Release -DDISABLE_DEFAULT_SCENE=ON -DUSE_DLSS=ON "-DDLSS_ROOT_OVERRIDE=$t/ngx" "-DSlang_ROOT=$old/sr-native/_deps/Slang-windows-x86_64-2026.8" "-DCMAKE_CXX_LINKER_LAUNCHER=$old/env/Scripts/python.exe;$t/link-launch.py"
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
& cmake --build "$root/build" --target vk_gaussian_splatting --parallel 6
exit $LASTEXITCODE
