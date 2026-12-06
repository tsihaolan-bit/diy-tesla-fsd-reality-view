@echo off
setlocal
for %%I in ("%~dp0..\..\..\..\..\..\..") do set "workspace=%%~fI"
set "trial=%workspace%\f-private\welding\live-nvs\user-%RANDOM%-%RANDOM%"
"%workspace%\f-private\kitti-v75\env\Scripts\python.exe" -Bu "%workspace%\agent-f\cfsd\neural-graphics\welding_mvsplat.py" "%workspace%\f-private" --record follow --out "%trial%"
if errorlevel 1 pause
