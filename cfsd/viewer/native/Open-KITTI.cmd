@echo off
setlocal
where py.exe >nul 2>&1
if errorlevel 1 goto python
py -3 -B "%~dp0vk_sr\play.py" %*
goto done
:python
python -B "%~dp0vk_sr\play.py" %*
:done
if not errorlevel 1 exit /b 0
pause
exit /b 1
