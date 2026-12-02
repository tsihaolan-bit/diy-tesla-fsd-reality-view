@echo off
setlocal
set "PRIVATE=%~dp0..\..\..\f-private"
"%PRIVATE%\kitti-v75\env\Scripts\python.exe" -B "%~dp0kitti0009_open_fixed.py" "%PRIVATE%" --stage repaired-static --mode native
exit /b %ERRORLEVEL%
