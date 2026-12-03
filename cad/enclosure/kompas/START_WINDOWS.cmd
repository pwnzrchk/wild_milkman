@echo off
chcp 65001 >nul
pushd "%~dp0"
if not exist "runtime\python.exe" (
    echo Extract the ENTIRE archive, then run START_WINDOWS.cmd again.
    pause
    popd
    exit /b 1
)
"%~dp0runtime\python.exe" -X utf8 "%~dp0start_windows.py"
if errorlevel 1 (
    echo.
    echo Build was not completed. See results folder and SEND_THIS_LOG.zip.
)
echo.
pause
popd
