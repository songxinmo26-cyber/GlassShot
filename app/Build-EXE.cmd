@echo off
call "%~dp0Start.cmd" --build
if errorlevel 1 exit /b 1
pause
