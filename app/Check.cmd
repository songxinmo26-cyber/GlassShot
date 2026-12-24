@echo off
call "%~dp0Start.cmd" --test
if errorlevel 1 exit /b 1
pause
