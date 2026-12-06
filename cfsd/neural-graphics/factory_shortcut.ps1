param([Parameter(Mandatory=$true)][string]$Workspace,[string]$NewArea)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $Workspace).Path
$exe = (Resolve-Path -LiteralPath (Join-Path $root 'f-private/kitti-v77/film-temporal/renderer/_bin/Release/FactoryMap.exe')).Path
$projectPath = 'f-private/factory/viewer/Factory.vkgs'
$label = 'Factory Map.lnk'
if ($NewArea) {
    $projectPath = Join-Path $NewArea 'Factory.vkgs'
    $label = 'Factory Map - New Area.lnk'
}
$project = (Resolve-Path -LiteralPath (Join-Path $root $projectPath)).Path
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut((Join-Path $root $label))
$shortcut.TargetPath = $exe
$shortcut.WorkingDirectory = Split-Path -LiteralPath $project
$shortcut.Arguments = '--inputProject Factory.vkgs --diyReplay 1 --replaySR 0 --vsync 1 --size 1280 720'
$shortcut.Description = 'Factory Reality View - orbit, follow, side, top and DLSS Quality'
$shortcut.IconLocation = "$exe,0"
$shortcut.Save()
