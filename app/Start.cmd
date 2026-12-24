@echo off
setlocal
pushd "%~dp0"
if not exist "bootstrap.py" goto :extract
if not exist "glassshot.py" goto :extract
where py.exe >nul 2>&1
if errorlevel 1 goto :fallback
py -3 -c "import sys;sys.exit(0 if sys.version_info>=(3,10) and sys.maxsize>2**32 else 1)" >nul 2>&1
if errorlevel 1 goto :fallback
py -3 bootstrap.py %*
goto :result
:fallback
where python.exe >nul 2>&1
if errorlevel 1 goto :missing
python -c "import sys;sys.exit(0 if sys.version_info>=(3,10) and sys.maxsize>2**32 else 1)" >nul 2>&1
if errorlevel 1 goto :missing
python bootstrap.py %*
:result
if errorlevel 1 goto :failed
popd
exit /b 0
:extract
echo Extract the entire ZIP before running Start.cmd.
goto :failed
:missing
echo Python 3.10+ x64 is required. Recommended: Python 3.12 or 3.13.
echo https://www.python.org/downloads/windows/
:failed
popd
pause
exit /b 1
