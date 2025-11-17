# Excel-SQLite Web Application - Windows PowerShell Launcher
# Auto-detects and installs dependencies

Write-Host ""
Write-Host "==========================================" -ForegroundColor Green
Write-Host "   Excel-SQLite Web Application" -ForegroundColor Green
Write-Host "   Windows PowerShell Launcher" -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green
Write-Host ""

# Set location to script directory
Set-Location $PSScriptRoot

# Check Python 3
Write-Host "[1/5] Checking Python 3..." -ForegroundColor Cyan
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Host "ERROR: Python 3 not found!" -ForegroundColor Red
    Write-Host "Please install Python 3.7+ from https://www.python.org/downloads/" -ForegroundColor Yellow
    Write-Host "Make sure to check 'Add Python to PATH' during installation" -ForegroundColor Yellow
    Write-Host ""
    Read-Host "Press Enter to exit"
    exit 1
}

$pythonVersion = & python --version 2>&1
Write-Host "OK - $pythonVersion" -ForegroundColor Green

# Check pip
Write-Host "[2/5] Checking pip..." -ForegroundColor Cyan
$pipCheck = & python -m pip --version 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing pip..." -ForegroundColor Yellow
    & python -m ensurepip --upgrade
}
Write-Host "OK - pip ready" -ForegroundColor Green

# Install dependencies
Write-Host "[3/5] Installing dependencies..." -ForegroundColor Cyan
$packages = @("flask", "pandas", "openpyxl", "xlrd")

foreach ($package in $packages) {
    $check = & python -c "import $package" 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  Installing $package..." -ForegroundColor Yellow
        & python -m pip install $package --quiet
        if ($LASTEXITCODE -ne 0) {
            Write-Host ""
            Write-Host "ERROR: Failed to install $package" -ForegroundColor Red
            Write-Host ""
            Read-Host "Press Enter to exit"
            exit 1
        }
        Write-Host "  OK - $package installed" -ForegroundColor Green
    } else {
        Write-Host "  OK - $package already installed" -ForegroundColor Green
    }
}

# Create required directories
Write-Host "[4/5] Setting up directories..." -ForegroundColor Cyan
if (-not (Test-Path "databases")) {
    New-Item -ItemType Directory -Path "databases" -Force | Out-Null
}
if (-not (Test-Path "uploads")) {
    New-Item -ItemType Directory -Path "uploads" -Force | Out-Null
}
Write-Host "OK - Directories ready" -ForegroundColor Green

# Start application
Write-Host "[5/5] Starting application..." -ForegroundColor Cyan
Write-Host ""
Write-Host "==========================================" -ForegroundColor Green
Write-Host "   Application is running!" -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Open your browser and visit:" -ForegroundColor Yellow
Write-Host "http://127.0.0.1:5001" -ForegroundColor Cyan
Write-Host ""
Write-Host "Press Ctrl+C to stop the server" -ForegroundColor Yellow
Write-Host "==========================================" -ForegroundColor Green
Write-Host ""

# Start Flask app in background
$app = Start-Process python -ArgumentList "app.py" -PassThru -NoNewWindow

# Wait for application to be ready
Write-Host "Waiting for application to start..." -ForegroundColor Cyan
$maxWait = 30
$waitCount = 0
$appUrl = "http://127.0.0.1:5001"

while ($waitCount -lt $maxWait) {
    try {
        $response = Invoke-WebRequest -Uri $appUrl -TimeoutSec 1 -UseBasicParsing -ErrorAction SilentlyContinue
        if ($response.StatusCode -in @(200, 302, 404)) {
            Write-Host "OK - Application started successfully" -ForegroundColor Green
            Start-Sleep -Seconds 1
            Write-Host "Opening browser..." -ForegroundColor Cyan
            Start-Process $appUrl
            break
        }
    } catch {
        # Connection failed, continue waiting
    }
    
    Start-Sleep -Seconds 1
    $waitCount++
}

if ($waitCount -ge $maxWait) {
    Write-Host "WARNING: Application may not have started properly" -ForegroundColor Yellow
    Write-Host "Please check http://127.0.0.1:5001 manually" -ForegroundColor Yellow
}

# Wait for the Flask app process
Write-Host ""
Write-Host "Application is running. Press Ctrl+C to stop." -ForegroundColor Yellow
Write-Host ""

Wait-Process -Id $app.Id

if ($app.ExitCode -ne 0) {
    Write-Host ""
    Write-Host "ERROR: Application stopped with error" -ForegroundColor Red
    Write-Host "Please check the error messages above" -ForegroundColor Yellow
    Write-Host ""
    Read-Host "Press Enter to exit"
    exit 1
}
