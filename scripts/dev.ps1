param([switch]$NoBrowser, [switch]$SetupOnly)

$ErrorActionPreference = 'Stop'
$projectDirectory = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectDirectory
$localUrl = 'http://127.0.0.1:8080'

# Reopening the launcher must not start a competing server on the same port.
if (-not $SetupOnly) {
    $existing = $null
    try { $existing = Invoke-RestMethod -Uri "$localUrl/api/config" -TimeoutSec 2 } catch { }
    if ($null -ne $existing -and $existing.PSObject.Properties.Name -contains 'demo_accounts') {
        Write-Host "OmniOps is already running: $localUrl"
        if (-not $NoBrowser) { Start-Process $localUrl }
        exit 0
    }
}

$environmentPython = Join-Path $projectDirectory '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $environmentPython)) {
    # Python can be installed without being on PATH (as on the machine used for this project).
    $candidates = @()
    foreach ($commandName in @('python', 'python3', 'py')) {
        $command = Get-Command $commandName -ErrorAction SilentlyContinue
        if ($command -and $command.Source -notlike '*Microsoft\WindowsApps*') { $candidates += $command.Source }
    }
    $installRoots = @($env:ProgramFiles, (Join-Path $env:LOCALAPPDATA 'Programs/Python'))
    foreach ($installRoot in $installRoots) {
        if (Test-Path -LiteralPath $installRoot) {
            $candidates += Get-ChildItem -LiteralPath $installRoot -Directory -Filter 'Python3*' |
                Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName 'python.exe' }
        }
    }
    $basePython = $null
    foreach ($candidate in ($candidates | Select-Object -Unique)) {
        if (-not (Test-Path -LiteralPath $candidate)) { continue }
        try {
            $resolved = & $candidate -c "import sys; assert sys.version_info >= (3, 11); print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0) { $basePython = ($resolved | Select-Object -Last 1); break }
        } catch { }
    }
    if (-not $basePython) { throw 'Python 3.11 or newer is required. Install Python from python.org, then reopen this launcher.' }
    Write-Host 'Creating the local Python environment...'
    & $basePython -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Unable to create the Python environment.' }
}

# An interrupted first install must be repaired even when .venv already exists.
$sha256 = [System.Security.Cryptography.SHA256]::Create()
try {
    $requirementsBytes = [System.IO.File]::ReadAllBytes((Join-Path $projectDirectory 'requirements.lock'))
    $requirementsHash = [System.BitConverter]::ToString($sha256.ComputeHash($requirementsBytes)).Replace('-', '')
} finally {
    $sha256.Dispose()
}
$marker = Join-Path $projectDirectory '.venv/omniops-requirements.sha256'
$installedHash = if (Test-Path -LiteralPath $marker) { (Get-Content -LiteralPath $marker -Raw).Trim() } else { '' }
$dependenciesAvailable = $false
try {
    & $environmentPython -c "import fastapi, uvicorn, sqlalchemy, google.adk, pgvector, jwt, pwdlib, psycopg" 2>$null
    $dependenciesAvailable = $LASTEXITCODE -eq 0
} catch { }
if (-not $dependenciesAvailable -or $installedHash -ne $requirementsHash) {
    Write-Host 'Installing dependencies. The first launch can take a few minutes...'
    & $environmentPython -m pip install --disable-pip-version-check -r requirements.lock
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check your internet connection and reopen the launcher to retry.' }
    Set-Content -LiteralPath $marker -Value $requirementsHash
}
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath '.env.example' -Destination '.env' }
if ($SetupOnly) { Write-Host 'OmniOps setup complete.'; exit 0 }

Write-Host "OmniOps local workspace: $localUrl"
Write-Host 'Keep this window open while using the app. Press Ctrl+C to stop it.'
if (-not $NoBrowser) {
    # Open the page only after readiness, using a bounded background check.
    $browserJob = Start-Job -ArgumentList $localUrl -ScriptBlock {
        param($url)
        for ($attempt = 0; $attempt -lt 45; $attempt++) {
            try {
                $ready = Invoke-RestMethod -Uri "$url/ready" -TimeoutSec 2
                if ($ready.status -eq 'ready') { Start-Process $url; return }
            } catch { }
            Start-Sleep -Seconds 1
        }
    }
}
try {
    & $environmentPython -m uvicorn app.main:app --host 127.0.0.1 --port 8080
    if ($LASTEXITCODE -ne 0) { throw 'The server could not start. Read the error above; another program may be using port 8080.' }
} finally {
    if ($browserJob) { Stop-Job $browserJob -ErrorAction SilentlyContinue; Remove-Job $browserJob -Force -ErrorAction SilentlyContinue }
}
