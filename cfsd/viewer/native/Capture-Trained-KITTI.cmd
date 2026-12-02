@echo off
setlocal
chcp 65001 >nul
if not defined CFSD_F_PRIVATE set "CFSD_F_PRIVATE=D:\挑战杯CFSD\f-private"
set "PYTHONUTF8=1"
if exist "%CFSD_F_PRIVATE%\kitti-v75\env\Scripts\python.exe" (
  "%CFSD_F_PRIVATE%\kitti-v75\env\Scripts\python.exe" -B "%~dp0vk_sr\capture\trained.py" %*
) else (
  py -3 -B "%~dp0vk_sr\capture\trained.py" %*
)
if not errorlevel 1 exit /b 0
pause
exit /b 1
