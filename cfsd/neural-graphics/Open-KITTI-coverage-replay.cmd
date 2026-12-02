@echo off
setlocal
set "WORK=%~dp0..\..\..\f-private\kitti-v77\film-repair"
set "SCENE=drive-base"
if /I "%~1"=="repair" set "SCENE=..\film-temporal\drive-new"
set "SR=1"
if /I "%~2"=="native" set "SR=0"
pushd "%WORK%\%SCENE%" || exit /b 1
"%WORK%\..\film-temporal\renderer\_bin\Release\vk_gaussian_splatting.exe" --diyReplay 1 --inputProject drive.vkgs --replaySR %SR%
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
