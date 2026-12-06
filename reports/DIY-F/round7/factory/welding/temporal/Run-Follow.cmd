@echo off
setlocal
for %%I in ("%~dp0..\..\..\..\..\..\..") do set "workspace=%%~fI"
set "dest=%workspace%\f-private\welding\temporal\user-%RANDOM%-%RANDOM%"
"%workspace%\f-private\kitti-v75\env\Scripts\python.exe" -Bu "%workspace%\agent-f\cfsd\neural-graphics\welding_temporal.py" "%workspace%\f-private" "%dest%" --kind depth
if errorlevel 1 pause
