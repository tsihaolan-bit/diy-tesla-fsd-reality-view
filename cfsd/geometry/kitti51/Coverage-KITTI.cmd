@echo off
setlocal
set "PRIVATE=%~1"
if not defined PRIVATE set "PRIVATE=%CD%\f-private"
set "MODE=--open"
if /I "%~2"=="--film" set "MODE=--film"
"%PRIVATE%\kitti-v75\env\Scripts\python.exe" -B -u "%~dp0coverage_export.py" "%PRIVATE%" %MODE%
exit /b %errorlevel%
