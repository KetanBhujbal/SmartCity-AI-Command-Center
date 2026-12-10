<#
.SYNOPSIS
    Starts the local Pothole Detection Backend (port 8000) and Admin Dashboard (port 5173)
    in separate PowerShell windows after checking prerequisites.
#>

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Join-Path $root "backend"
$adminDir   = Join-Path $root "admin"
$venvPython = Join-Path $backendDir ".venv\Scripts\python.exe"

Write-Host "=== Pothole Detection Local Runner ===" -ForegroundColor Cyan

# 1. Check backend venv
if (-not (Test-Path $venvPython)) {
    Write-Host "ERROR: Backend virtual environment not found at $venvPython" -ForegroundColor Red
    Write-Host "See LOCAL_SETUP_GUIDE.md section 3." -ForegroundColor Yellow
    exit 1
}

# 2. Check PostgreSQL port 5432
$pgCheck = Test-NetConnection -ComputerName localhost -Port 5432 -WarningAction SilentlyContinue
if (-not $pgCheck.TcpTestSucceeded) {
    Write-Host "WARNING: Nothing is listening on localhost:5432 (PostgreSQL)." -ForegroundColor Yellow
    Write-Host "The backend will fail to connect until PostgreSQL is installed and running." -ForegroundColor Yellow
    Write-Host "See LOCAL_SETUP_GUIDE.md section 2." -ForegroundColor Yellow
}

# 3. Prefer Node.js v22+ in Program Files if present, and check version for Vite 8
if (Test-Path "C:\Program Files\nodejs\node.exe") {
    $env:Path = "C:\Program Files\nodejs;" + $env:Path
}
$nodeVerRaw = (& node -v 2>$null)
if ($nodeVerRaw) {
    $ver = [version]($nodeVerRaw.TrimStart('v'))
    if ($ver -lt [version]"20.19.0") {
        Write-Host "WARNING: Node.js $nodeVerRaw detected. Vite 8 requires Node >=20.19.0 or >=22.12.0." -ForegroundColor Yellow
    }
}

# 4. Launch Backend
Write-Host "Starting FastAPI backend on http://localhost:8000 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "cd '$backendDir'; & '$venvPython' -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
)

# 5. Launch Admin Dashboard
Write-Host "Starting Admin dashboard on http://localhost:5173 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "`$env:Path = 'C:\Program Files\nodejs;' + `$env:Path; cd '$adminDir'; npm.cmd run dev"
)

Write-Host ""
Write-Host "Windows launched. Verify:" -ForegroundColor Cyan
Write-Host "  Backend Docs : http://localhost:8000/docs"
Write-Host "  Backend Health: http://localhost:8000/health"
Write-Host "  Admin UI     : http://localhost:5173"
