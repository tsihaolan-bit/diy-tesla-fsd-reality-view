@echo off
setlocal
for %%I in ("%~dp0..\..\..\..\..\..\..") do set "workspace=%%~fI"
set "dest=%workspace%\f-private\welding\explore\user-%RANDOM%-%RANDOM%"
echo Map folder: "%dest%\map"
"%workspace%\f-private\kitti-v75\env\Scripts\python.exe" -Bu "%workspace%\agent-f\cfsd\neural-graphics\welding_explore.py" "%workspace%\f-private" "%dest%" %*
if errorlevel 1 (
  if "%~1"=="" pause
  exit /b 1
)
