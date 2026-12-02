@echo off
setlocal
set "PRIVATE=%~1"
if not defined PRIVATE set "PRIVATE=%CD%\f-private"
if not exist "%PRIVATE%\kitti-v75\env\Scripts\python.exe" (
  echo Run from the CFSD project root or pass the full f-private directory.
  exit /b 1
)
if "%~2"=="" goto standard
"%PRIVATE%\kitti-v75\env\Scripts\python.exe" -B -u "%~dp0train_export.py" --private "%PRIVATE%" --sky-map "%~2" --repair-only --open
exit /b %errorlevel%
:standard
"%PRIVATE%\kitti-v75\env\Scripts\python.exe" -B -u "%~dp0train_export.py" --private "%PRIVATE%" --repair-only --open
exit /b %errorlevel%
