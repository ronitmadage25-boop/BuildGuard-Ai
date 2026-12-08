[CmdletBinding()]
param(
    [switch]$SkipFrontend,
    [switch]$SkipWorkers,
    [int]$HealthWaitSeconds = 35
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "admin_web"
$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"
$LogDir = Join-Path $env:TEMP "buildguard_dev_logs"

New-Item -ItemType Directory -Path $LogDir -Force | Out-Null

function Test-TcpPort {
    param(
        [string]$HostName = "127.0.0.1",
        [int]$Port,
        [int]$TimeoutMs = 700
    )
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($HostName, $Port, $null, $null)
        $connected = $iar.AsyncWaitHandle.WaitOne($TimeoutMs, $false)
        if ($connected -and $client.Connected) {
            $client.EndConnect($iar) | Out-Null
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Get-MatchingPythonProcess {
    param([string]$Pattern)
    try {
        return Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -and $_.CommandLine -like "*$Pattern*" }
    } catch {
        return @()
    }
}

Write-Host ""
Write-Host "=== BuildGuard AI Local Development Startup ===" -ForegroundColor Cyan
Write-Host "Repo Root : $RepoRoot"
Write-Host "Log Dir   : $LogDir"

# 1. Verify Virtualenv & Env Presence (without reading secret values)
if (-not (Test-Path $PythonExe)) {
    throw "Backend Python virtual environment not found at $PythonExe"
}
if (-not (Test-Path (Join-Path $BackendDir ".env"))) {
    Write-Warning "backend\.env not found. Copy backend\.env.example to backend\.env and configure local secrets first."
}

# 2. Check PostgreSQL (default local port 5432)
$pgReady = Test-TcpPort -HostName "127.0.0.1" -Port 5432
if ($pgReady) {
    Write-Host "[OK] PostgreSQL TCP reachable on 127.0.0.1:5432" -ForegroundColor Green
} else {
    Write-Warning "PostgreSQL does not appear reachable on 127.0.0.1:5432. Ensure the PostgreSQL Windows service is running."
}

# 3. Check Ollama (http://127.0.0.1:11434)
$ollamaReady = $false
try {
    $resp = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -Method Get -TimeoutSec 3
    $modelNames = @($resp.models | ForEach-Object { $_.name })
    $hasQwen = $modelNames | Where-Object { $_ -like "qwen3:4b*" -or $_ -like "qwen3*" }
    $ollamaReady = $true
    if ($hasQwen) {
        Write-Host "[OK] Ollama active at http://127.0.0.1:11434 (Qwen3 model available)" -ForegroundColor Green
    } else {
        Write-Warning "Ollama is active at http://127.0.0.1:11434, but qwen3:4b was not listed. Run: ollama pull qwen3:4b"
    }
} catch {
    Write-Warning "Ollama is not responding on http://127.0.0.1:11434. Local LLM analysis requires 'ollama serve' with qwen3:4b."
}

# 4. Ensure FastAPI Backend (:8000) without starting duplicates
$backendRunning = Test-TcpPort -HostName "127.0.0.1" -Port 8000
if ($backendRunning) {
    Write-Host "[SKIP] FastAPI backend already listening on port 8000" -ForegroundColor Yellow
} else {
    Write-Host "[START] Launching FastAPI backend (uvicorn app.main:app --port 8000)..." -ForegroundColor Cyan
    Start-Process -FilePath $PythonExe `
        -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000") `
        -WorkingDirectory $BackendDir `
        -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $LogDir "backend_uvicorn.out.log") `
        -RedirectStandardError (Join-Path $LogDir "backend_uvicorn.err.log") | Out-Null
}

# 5. Ensure Sequential Local AI Workers without duplicates
if (-not $SkipWorkers) {
    $workers = @(
        @{ Name = "Transcription Worker"; Module = "app.workers.transcription_worker"; Log = "worker_transcription" },
        @{ Name = "Diarization Worker";   Module = "app.workers.diarization_worker";   Log = "worker_diarization" },
        @{ Name = "Analysis Worker";      Module = "app.workers.analysis_worker";      Log = "worker_analysis" }
    )
    foreach ($w in $workers) {
        $existing = @(Get-MatchingPythonProcess -Pattern $w.Module)
        if ($existing.Count -gt 0) {
            Write-Host "[SKIP] $($w.Name) already running (PID: $($existing[0].ProcessId))" -ForegroundColor Yellow
        } else {
            Write-Host "[START] Launching $($w.Name) ($($w.Module))..." -ForegroundColor Cyan
            Start-Process -FilePath $PythonExe `
                -ArgumentList @("-m", $w.Module) `
                -WorkingDirectory $BackendDir `
                -WindowStyle Hidden `
                -RedirectStandardOutput (Join-Path $LogDir "$($w.Log).out.log") `
                -RedirectStandardError (Join-Path $LogDir "$($w.Log).err.log") | Out-Null
        }
    }
}

# 6. Ensure Admin Web Vite Dev Server (:5173) without duplicates
if (-not $SkipFrontend) {
    $frontendRunning = Test-TcpPort -HostName "127.0.0.1" -Port 5173
    if ($frontendRunning) {
        Write-Host "[SKIP] Admin Web Vite server already listening on port 5173" -ForegroundColor Yellow
    } else {
        if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
            Write-Warning "admin_web\node_modules not found. Run 'npm install' inside admin_web first."
        } else {
            Write-Host "[START] Launching Admin Web Portal (Vite port 5173)..." -ForegroundColor Cyan
            Start-Process -FilePath "npm.cmd" `
                -ArgumentList @("run", "dev", "--", "--host", "0.0.0.0", "--port", "5173") `
                -WorkingDirectory $FrontendDir `
                -WindowStyle Hidden `
                -RedirectStandardOutput (Join-Path $LogDir "admin_web.out.log") `
                -RedirectStandardError (Join-Path $LogDir "admin_web.err.log") | Out-Null
        }
    }
}

# 7. Wait briefly for HTTP readiness checks
$deadline = (Get-Date).AddSeconds($HealthWaitSeconds)
$apiHealthy = $false
while ((Get-Date) -lt $deadline) {
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/health" -Method Get -TimeoutSec 2
        if ($health) {
            $apiHealthy = $true
            break
        }
    } catch {
        Start-Sleep -Milliseconds 750
    }
}

$webHealthy = $false
if (-not $SkipFrontend) {
    $webDeadline = (Get-Date).AddSeconds(15)
    while ((Get-Date) -lt $webDeadline) {
        if (Test-TcpPort -HostName "127.0.0.1" -Port 5173) {
            $webHealthy = $true
            break
        }
        Start-Sleep -Milliseconds 500
    }
}

Write-Host ""
Write-Host "=== Service Readiness Summary ===" -ForegroundColor Cyan
Write-Host ("PostgreSQL (5432) : {0}" -f ($(if ($pgReady) { "READY" } else { "CHECK SERVICE" })))
Write-Host ("Ollama (11434)    : {0}" -f ($(if ($ollamaReady) { "READY" } else { "NOT REACHABLE" })))
Write-Host ("FastAPI (8000)    : {0}" -f ($(if ($apiHealthy) { "HEALTHY -> http://127.0.0.1:8000/api/v1/health" } else { "NOT READY (see $LogDir)" })))
if (-not $SkipWorkers) {
    foreach ($m in @("app.workers.transcription_worker", "app.workers.diarization_worker", "app.workers.analysis_worker")) {
        $procs = @(Get-MatchingPythonProcess -Pattern $m)
        Write-Host ("Worker {0,-32} : {1}" -f $m, $(if ($procs.Count -gt 0) { "RUNNING (PID $($procs[0].ProcessId))" } else { "NOT RUNNING" }))
    }
}
if (-not $SkipFrontend) {
    Write-Host ("Admin Web (5173)  : {0}" -f ($(if ($webHealthy) { "READY -> http://localhost:5173" } else { "NOT READY (see $LogDir)" })))
}
Write-Host ""
Write-Host "Android Emulator Flutter Launch Command:" -ForegroundColor DarkGray
Write-Host "  cd mobile_app; C:\src\flutter\bin\flutter.bat run -d emulator-5554 --dart-define=API_BASE_URL=http://10.0.2.2:8000"
Write-Host ""
