@echo off
setlocal
for %%I in ("%~dp0..\..\..\..\..\..\..") do set "workspace=%%~fI"
"%workspace%\f-private\kitti-v75\env\Scripts\python.exe" -B "%workspace%\agent-f\cfsd\neural-graphics\welding_mvsplat.py" "%workspace%\f-private" --review %*
if errorlevel 1 pause
