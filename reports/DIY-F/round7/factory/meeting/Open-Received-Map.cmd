@echo off
setlocal
for %%I in ("%~dp0..\..\..\..\..\..") do set "workspace=%%~fI"
set "mode=--open"
if /i "%~1"=="--check" set "mode=--open-check"
"%workspace%\f-private\kitti-v75\env\Scripts\python.exe" -Bu "%workspace%\agent-f\cfsd\neural-graphics\welding_explore.py" "%workspace%\f-private" "%workspace%\f-private\factory\network-meeting\delay\map" %mode%
if errorlevel 1 (
  if /i not "%~1"=="--check" pause
  exit /b 1
)
