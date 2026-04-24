#Requires -Version 5.1
<#
.SYNOPSIS
    One-click setup and launcher for Smart Document Analyzer on Windows.

.DESCRIPTION
    Automates virtual environment creation, dependency installation,
    environment configuration, and Streamlit app launch.

.PARAMETER Docker
    Launch via Docker Compose instead of local Python.

.PARAMETER Reset
    Wipe all data (uploads, processed, vectorstore, logs) and restart fresh.

.PARAMETER Check
    Check all dependencies without launching the app.

.PARAMETER Port
    Port number for the Streamlit server (default: 8501).

.EXAMPLE
    .\scripts\run.ps1
    .\scripts\run.ps1 -Port 8502
    .\scripts\run.ps1 -Docker
    .\scripts\run.ps1 -Reset
    .\scripts\run.ps1 -Check

.NOTES
    Run from the project root directory (where app.py lives).
    On first run you may need to allow execution:
        Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
#>

[CmdletBinding()]
param(
    [switch]$Docker,
    [switch]$Reset,
    [switch]$Check,
    [int]$Port = 8501
)

# ── Stop on any unhandled error ───────────────────────────────────────────────
$ErrorActionPreference = "Stop"

# ─────────────────────────────────────────────────────────────────────────────
#  Colour helpers  (work in Windows Terminal, PowerShell 5.1+, and VS Code)
# ─────────────────────────────────────────────────────────────────────────────
function Log   { param([string]$Msg) Write-Host "[OK] $Msg"   -ForegroundColor Green  }
function Warn  { param([string]$Msg) Write-Host "[!]  $Msg"   -ForegroundColor Yellow }
function Err   { param([string]$Msg) Write-Host "[X]  $Msg"   -ForegroundColor Red; exit 1 }
function Info  { param([string]$Msg) Write-Host "[i]  $Msg"   -ForegroundColor Cyan  }
function Banner{ param([string]$Msg) Write-Host $Msg          -ForegroundColor White  }

# ─────────────────────────────────────────────────────────────────────────────
#  Make sure we are running from the project root
# ─────────────────────────────────────────────────────────────────────────────
$ScriptDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir          # one level up from scripts\

if (-not (Test-Path (Join-Path $ProjectRoot "app.py"))) {
    # Fallback: maybe the user ran it from the project root directly
    if (Test-Path "app.py") {
        $ProjectRoot = (Get-Location).Path
    } else {
        Err "Cannot find app.py. Please run this script from the project root directory."
    }
}

Set-Location $ProjectRoot

# ─────────────────────────────────────────────────────────────────────────────
#  Banner
# ─────────────────────────────────────────────────────────────────────────────
Write-Host ""
Banner "=================================================="
Banner "   Smart Document Analyzer  -  Windows Setup     "
Banner "=================================================="
Write-Host ""

# ─────────────────────────────────────────────────────────────────────────────
#  DOCKER MODE
# ─────────────────────────────────────────────────────────────────────────────
if ($Docker) {
    Info "Docker mode selected."

    if (-not (Get-Command "docker" -ErrorAction SilentlyContinue)) {
        Err "Docker not found. Install Docker Desktop from https://www.docker.com/products/docker-desktop"
    }

    if (-not (Test-Path ".env")) {
        Copy-Item ".env.template" ".env"
        Warn "Created .env from template. Please add your API keys before using the app."
    }

    Info "Building and starting containers..."
    docker compose up --build -d

    if ($LASTEXITCODE -ne 0) { Err "Docker Compose failed. Check the output above." }

    Log "App is running at: http://localhost:$Port"
    exit 0
}

# ─────────────────────────────────────────────────────────────────────────────
#  RESET MODE
# ─────────────────────────────────────────────────────────────────────────────
if ($Reset) {
    Warn "This will DELETE all uploads, processed files, vector store, and logs."
    $Confirm = Read-Host "  Are you sure? Type YES to confirm"
    if ($Confirm -ne "YES") {
        Info "Reset aborted."
        exit 0
    }

    $DirsToWipe = @(
        "data\uploads",
        "data\processed",
        "data\vectorstore",
        "logs"
    )
    foreach ($Dir in $DirsToWipe) {
        if (Test-Path $Dir) {
            Get-ChildItem -Path $Dir -Recurse -Force |
                Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
            Log "Cleared: $Dir"
        }
    }
    Log "Data reset complete."
}

# ─────────────────────────────────────────────────────────────────────────────
#  PYTHON CHECK
# ─────────────────────────────────────────────────────────────────────────────
Info "Checking for Python 3.10+..."

$PythonExe = $null
$PythonCandidates = @("python", "python3", "py")

foreach ($Candidate in $PythonCandidates) {
    try {
        $VerOutput = & $Candidate --version 2>&1
        # Output is e.g. "Python 3.11.4"
        if ($VerOutput -match "Python (\d+)\.(\d+)") {
            $Major = [int]$Matches[1]
            $Minor = [int]$Matches[2]
            if ($Major -ge 3 -and $Minor -ge 10) {
                $PythonExe = $Candidate
                Log "Python $Major.$Minor found  ($Candidate)"
                break
            } else {
                Warn "Found Python $Major.$Minor via '$Candidate' — need 3.10 or higher."
            }
        }
    } catch {
        # Command not found — try next candidate
    }
}

# Also try the Python Launcher (py -3.11, py -3.10) which ships with the
# official Windows installer
if (-not $PythonExe) {
    foreach ($Ver in @("3.11", "3.10", "3.12")) {
        try {
            $VerOutput = & py "-$Ver" --version 2>&1
            if ($VerOutput -match "Python (\d+)\.(\d+)") {
                $PythonExe = "py -$Ver"
                Log "Python $($Matches[1]).$($Matches[2]) found via Python Launcher (py -$Ver)"
                break
            }
        } catch { }
    }
}

if (-not $PythonExe) {
    Err "Python 3.10+ not found.`n  Install from https://python.org (tick 'Add Python to PATH' during install)"
}

# ─────────────────────────────────────────────────────────────────────────────
#  SYSTEM DEPENDENCY CHECKS  (Tesseract, Ghostscript, Poppler)
# ─────────────────────────────────────────────────────────────────────────────
Info "Checking optional system dependencies..."

$MissingDeps = @()

# Tesseract OCR
if (Get-Command "tesseract" -ErrorAction SilentlyContinue) {
    Log "Tesseract OCR : found"
} else {
    $MissingDeps += "Tesseract"
    Warn "Tesseract OCR not found — OCR for scanned PDFs will be disabled."
    Warn "  Install: https://github.com/UB-Mannheim/tesseract/wiki"
}

# Ghostscript
if (Get-Command "gswin64c" -ErrorAction SilentlyContinue) {
    Log "Ghostscript   : found (gswin64c)"
} elseif (Get-Command "gs" -ErrorAction SilentlyContinue) {
    Log "Ghostscript   : found (gs)"
} else {
    Warn "Ghostscript not found (optional)."
    Warn "  Install: https://www.ghostscript.com/releases/gsdnld.html"
}

# Poppler (pdfinfo)
if (Get-Command "pdfinfo" -ErrorAction SilentlyContinue) {
    Log "Poppler       : found"
} else {
    $MissingDeps += "Poppler"
    Warn "Poppler not found — some PDF features may be limited."
    Warn "  Install: https://github.com/oschwartz10612/poppler-windows/releases"
    Warn "  After install, add the bin\ folder to your PATH."
}

if ($MissingDeps.Count -gt 0) {
    Warn "Missing optional deps: $($MissingDeps -join ', ')"
    Warn "The app will still run but those features will be reduced."
}

# Stop here if --check was passed
if ($Check) {
    Write-Host ""
    Info "Dependency check complete. All required tools verified."
    exit 0
}

# ─────────────────────────────────────────────────────────────────────────────
#  VIRTUAL ENVIRONMENT
# ─────────────────────────────────────────────────────────────────────────────
$VenvPath       = Join-Path $ProjectRoot ".venv"
$VenvActivate   = Join-Path $VenvPath "Scripts\Activate.ps1"
$VenvPython     = Join-Path $VenvPath "Scripts\python.exe"
$VenvPip        = Join-Path $VenvPath "Scripts\pip.exe"
$VenvStreamlit  = Join-Path $VenvPath "Scripts\streamlit.exe"

if (-not (Test-Path $VenvPath)) {
    Info "Creating virtual environment at .venv ..."

    # Invoke the right python executable (handles both "python" and "py -3.11")
    if ($PythonExe -like "py *") {
        $PyArgs = $PythonExe -split " "
        & $PyArgs[0] $PyArgs[1] -m venv .venv
    } else {
        & $PythonExe -m venv .venv
    }

    if (-not (Test-Path $VenvActivate)) {
        Err "Virtual environment creation failed. Check that Python has the 'venv' module."
    }
    Log "Virtual environment created."
}

# Activate
Info "Activating virtual environment..."
try {
    & $VenvActivate
    Log "Virtual environment activated."
} catch {
    Err "Could not activate virtual environment.`n  Try running: Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`n  Then re-run this script."
}

# ─────────────────────────────────────────────────────────────────────────────
#  DEPENDENCY INSTALLATION  (hash-based cache — skips reinstall if unchanged)
# ─────────────────────────────────────────────────────────────────────────────
$StampFile    = Join-Path $VenvPath ".last_install"
$RequirementsFile = "requirements.txt"

# Compute a hash of requirements.txt using built-in PowerShell (no md5sum needed)
$ReqHash = ""
if (Test-Path $RequirementsFile) {
    $ReqHash = (Get-FileHash -Path $RequirementsFile -Algorithm MD5).Hash
}

$CachedHash = ""
if (Test-Path $StampFile) {
    $CachedHash = (Get-Content $StampFile -Raw).Trim()
}

if ($ReqHash -ne $CachedHash) {
    Info "Installing / updating Python dependencies (this may take a few minutes on first run)..."

    & $VenvPip install --quiet --upgrade pip
    if ($LASTEXITCODE -ne 0) { Warn "pip upgrade failed — continuing anyway." }

    & $VenvPip install --quiet -r $RequirementsFile
    if ($LASTEXITCODE -ne 0) { Err "Dependency installation failed. Check the output above for errors." }

    # Save hash stamp
    Set-Content -Path $StampFile -Value $ReqHash -NoNewline
    Log "Dependencies installed successfully."
} else {
    Log "Dependencies are up to date.  (Delete .venv\.last_install to force reinstall)"
}

# ─────────────────────────────────────────────────────────────────────────────
#  .ENV FILE SETUP
# ─────────────────────────────────────────────────────────────────────────────
if (-not (Test-Path ".env")) {
    if (Test-Path ".env.template") {
        Copy-Item ".env.template" ".env"
        Warn ".env file created from template."
        Warn "  >> Open .env in Notepad and add your GROQ_API_KEY before using the chat."
        Warn "     notepad .env"
    } else {
        Warn ".env.template not found — skipping .env creation."
    }
}

# Check if placeholder API keys are still present
if (Test-Path ".env") {
    $EnvContent = Get-Content ".env" -Raw

    $GroqPlaceholder  = $EnvContent -match "GROQ_API_KEY=your_"
    $OpenAIPlaceholder = $EnvContent -match "OPENAI_API_KEY=your_"

    if ($GroqPlaceholder -and $OpenAIPlaceholder) {
        Warn "No LLM API key detected in .env"
        Warn "  Get a free Groq key at: https://console.groq.com"
        Warn "  Set GROQ_API_KEY in .env to enable the chat feature."
    }
}

# ─────────────────────────────────────────────────────────────────────────────
#  DATA DIRECTORIES
# ─────────────────────────────────────────────────────────────────────────────
$DataDirs = @(
    "data\uploads",
    "data\processed",
    "data\vectorstore",
    "logs"
)

foreach ($Dir in $DataDirs) {
    if (-not (Test-Path $Dir)) {
        New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    }
}
Log "Data directories are ready."

# ─────────────────────────────────────────────────────────────────────────────
#  LAUNCH STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────
Write-Host ""
Banner "=================================================="
Log   "Launching Smart Document Analyzer"
Banner "   --> http://localhost:$Port"
Banner "   Press Ctrl+C to stop the server"
Banner "=================================================="
Write-Host ""

if (-not (Test-Path $VenvStreamlit)) {
    Err "streamlit not found in .venv\Scripts\.`n  Try running: $VenvPip install streamlit"
}

& $VenvStreamlit run app.py `
    --server.port $Port `
    --server.headless $false `
    --browser.gatherUsageStats $false `
    --theme.base dark

if ($LASTEXITCODE -ne 0) {
    Err "Streamlit exited with an error (code $LASTEXITCODE)."
}
