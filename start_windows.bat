@echo off
REM Excel-SQLite Web Application - Windows Batch Launcher
REM Auto-detects and installs dependencies

setlocal enabledelayedexpansion
cd /d "%~dp0"

cls
echo.
echo ==========================================
echo    Excel-SQLite Web Application
echo    Windows Batch Launcher
echo ==========================================
echo.

REM Check Python 3
echo [1/5] Checking Python 3...
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python 3 not found!
    echo Please install Python 3.7+ from https://www.python.org/downloads/
    echo Make sure to check 'Add Python to PATH' during installation
    echo.
    pause
    exit /b 1
)

for /f "tokens=2" %%i in ('python --version 2^>^&1') do set PYTHON_VERSION=%%i
echo OK - Python %PYTHON_VERSION%

REM Check pip
echo [2/5] Checking pip...
python -m pip --version >nul 2>&1
if errorlevel 1 (
    echo Installing pip...
    python -m ensurepip --upgrade
)
echo OK - pip ready

REM Install production dependencies
echo [3/5] Installing production dependencies...
setlocal enabledelayedexpansion
for %%p in (flask pandas openpyxl xlrd requests) do (
    python -c "import %%p" >nul 2>&1
    if errorlevel 1 (
        echo   Installing %%p...
        python -m pip install %%p --quiet
        if errorlevel 1 (
            echo.
            echo ERROR: Failed to install %%p
            echo.
            pause
            exit /b 1
        )
        echo   OK - %%p installed
    ) else (
        echo   OK - %%p already installed
    )
)

REM Create required directories
echo [4/5] Setting up directories...
if not exist "databases" mkdir databases
if not exist "uploads" mkdir uploads
echo OK - Directories ready

REM Start application
echo [5/5] Starting application...
echo.
echo ==========================================
echo    Application is running!
echo ==========================================
echo.
echo Open your browser and visit:
echo http://127.0.0.1:5001
echo.
echo Press Ctrl+C to stop the server
echo ==========================================
echo.

REM Start Flask app in background
start /B python app.py

REM Wait for application to be ready
echo Waiting for application to start...
set MAX_WAIT=30
set WAIT_COUNT=0
set APP_URL=http://127.0.0.1:5001

:wait_loop
if %WAIT_COUNT% GEQ %MAX_WAIT% goto wait_timeout

REM Try to connect to the application
curl -s -o nul -w "%%{http_code}" %APP_URL% 2>nul | findstr /r "200 302 404" >nul
if %errorlevel% EQU 0 (
    echo OK - Application started successfully
    timeout /t 2 /nobreak >nul
    echo Opening browser...
    start "" %APP_URL%
    goto app_running
)

timeout /t 1 /nobreak >nul
set /a WAIT_COUNT+=1
goto wait_loop

:wait_timeout
echo WARNING: Application may not have started properly
echo Please check http://127.0.0.1:5001 manually

:app_running
REM Keep the window open while app is running
echo.
echo Application is running. Press Ctrl+C to stop.
echo.
pause
