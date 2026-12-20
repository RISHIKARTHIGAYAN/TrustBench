<#
.SYNOPSIS
    Unified local launcher for TrustBench (FastAPI backend + Vite React frontend).
.DESCRIPTION
    Starts the backend from trustbench\backend\.venv and the frontend from
    trustbench-dashboard, checks for port conflicts (8000 and 5173), displays
    service URLs, and cleanly stops both process trees on Ctrl+C.
#>

$ErrorActionPreference = "Stop"

$RootDir = $PSScriptRoot
$BackendDir = Join-Path $RootDir "trustbench\backend"
$FrontendDir = Join-Path $RootDir "trustbench-dashboard"
$BackendPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$FrontendNodeModules = Join-Path $FrontendDir "node_modules"

$BackendPort = 8000
$FrontendPort = 5173

function Test-PortInUse {
    param([int]$Port)
    $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    return $null -ne $listener
}

function Stop-ProcessTree {
    param([int]$ProcessId)
    if ($ProcessId -gt 0) {
        $proc = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
        if ($null -ne $proc) {
            & taskkill /PID $ProcessId /T /F 2>$null | Out-Null
        }
    }
}

# Pre-flight checks
if (-not (Test-Path $BackendPython)) {
    Write-Error "Backend virtual environment not found at: $BackendPython`nPlease create it and install backend dependencies first."
    exit 1
}

if (-not (Test-Path $FrontendNodeModules)) {
    Write-Error "Frontend node_modules not found at: $FrontendNodeModules`nPlease run 'npm install' in trustbench-dashboard first."
    exit 1
}

$conflicts = @()
if (Test-PortInUse -Port $BackendPort) {
    $conflicts += "Port $BackendPort (Backend)"
}
if (Test-PortInUse -Port $FrontendPort) {
    $conflicts += "Port $FrontendPort (Frontend)"
}
if ($conflicts.Count -gt 0) {
    Write-Error "Port conflict detected: $($conflicts -join ', ') already in use. Stop existing services before running TrustBench."
    exit 1
}

$backendProc = $null
$frontendProc = $null

try {
    Write-Host "Starting TrustBench Backend (FastAPI)..." -ForegroundColor Cyan
    $backendProc = Start-Process -FilePath $BackendPython `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--reload", "--host", "127.0.0.1", "--port", "$BackendPort" `
        -WorkingDirectory $BackendDir `
        -NoNewWindow -PassThru

    Write-Host "Starting TrustBench Frontend (Vite)..." -ForegroundColor Cyan
    $frontendProc = Start-Process -FilePath "npm.cmd" `
        -ArgumentList "run", "dev", "--", "--port", "$FrontendPort", "--strictPort" `
        -WorkingDirectory $FrontendDir `
        -NoNewWindow -PassThru

    Start-Sleep -Seconds 2

    if ($backendProc.HasExited) {
        throw "Backend process exited unexpectedly with code $($backendProc.ExitCode)."
    }
    if ($frontendProc.HasExited) {
        throw "Frontend process exited unexpectedly with code $($frontendProc.ExitCode)."
    }

    Write-Host ""
    Write-Host "TrustBench is running:" -ForegroundColor Green
    Write-Host "  Backend API : http://127.0.0.1:$BackendPort"
    Write-Host "  Health Check: http://127.0.0.1:$BackendPort/health"
    Write-Host "  Frontend UI : http://localhost:$FrontendPort"
    Write-Host ""
    Write-Host "Press Ctrl+C to stop both services." -ForegroundColor Yellow

    while ($true) {
        if ($backendProc.HasExited) {
            Write-Warning "Backend process exited with code $($backendProc.ExitCode). Stopping frontend..."
            break
        }
        if ($frontendProc.HasExited) {
            Write-Warning "Frontend process exited with code $($frontendProc.ExitCode). Stopping backend..."
            break
        }
        Start-Sleep -Seconds 1
    }
}
finally {
    Write-Host "`nStopping TrustBench services..." -ForegroundColor Yellow
    if ($null -ne $frontendProc) { Stop-ProcessTree -ProcessId $frontendProc.Id }
    if ($null -ne $backendProc) { Stop-ProcessTree -ProcessId $backendProc.Id }
    Write-Host "All TrustBench services stopped." -ForegroundColor Green
}
