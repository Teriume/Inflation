@echo off
setlocal
pushd "%~dp0" || exit /b 1
python -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>nul
if errorlevel 1 (
    py -3 start.py %*
) else (
    python start.py %*
)
set "result=%errorlevel%"
popd
if not "%result%"=="0" if "%~1"=="" pause
exit /b %result%
