# ScriptReel Setup Script (Windows PowerShell)
$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RepoRoot

Write-Host "=== ScriptReel Setup (Windows) ===" -ForegroundColor Cyan

# 1. Check required system tools (Node 22+, Python 3.11+, ffmpeg, git-lfs)
$Missing = @()

# Node.js 22+
$NodeCmd = Get-Command node -ErrorAction SilentlyContinue
if (-not $NodeCmd) {
    $Missing += "Node.js 22+ -> https://nodejs.org/en/download (or: winget install OpenJS.NodeJS.LTS)"
} else {
    $NodeVer = (& node -v).Trim().TrimStart("v")
    $NodeMajor = [int]($NodeVer.Split(".")[0])
    if ($NodeMajor -lt 22) {
        $Missing += "Node.js 22+ (found v$NodeVer) -> https://nodejs.org/en/download"
    } else {
        Write-Host "  [OK] Node.js v$NodeVer" -ForegroundColor Green
    }
}

# Python 3.11+
$PythonExe = $null
foreach ($cand in @("python", "py")) {
    $cmd = Get-Command $cand -ErrorAction SilentlyContinue
    if (-not $cmd) { continue }
    try {
        if ($cand -eq "py") {
            $verText = (& py -3 --version 2>&1 | Out-String).Trim()
        } else {
            $verText = (& $cand --version 2>&1 | Out-String).Trim()
        }
        if ($verText -match "Python\s+(\d+)\.(\d+)") {
            $maj = [int]$Matches[1]
            $min = [int]$Matches[2]
            if (($maj -gt 3) -or ($maj -eq 3 -and $min -ge 11)) {
                $PythonExe = if ($cand -eq "py") { "py -3" } else { "python" }
                Write-Host "  [OK] $verText" -ForegroundColor Green
                break
            }
        }
    } catch {}
}
if (-not $PythonExe) {
    $Missing += "Python 3.11+ -> https://www.python.org/downloads/ (or: winget install Python.Python.3.12)"
}

# FFmpeg
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue) -or -not (Get-Command ffprobe -ErrorAction SilentlyContinue)) {
    $Missing += "FFmpeg & FFprobe -> https://www.gyan.dev/ffmpeg/builds/ (or: winget install Gyan.FFmpeg)"
} else {
    Write-Host "  [OK] FFmpeg & FFprobe" -ForegroundColor Green
}

# Git LFS
if (-not (Get-Command git-lfs -ErrorAction SilentlyContinue)) {
    $Missing += "Git LFS -> https://git-lfs.com/ (or: winget install GitHub.GitLFS)"
} else {
    Write-Host "  [OK] Git LFS" -ForegroundColor Green
}

if ($Missing.Count -gt 0) {
    Write-Host "`nMissing required dependencies:" -ForegroundColor Red
    foreach ($item in $Missing) {
        Write-Host "  - $item" -ForegroundColor Yellow
    }
    Write-Host "`nInstall the missing tools above, open a NEW terminal, and re-run .\setup.ps1" -ForegroundColor Red
    exit 1
}

# 2. Create Python venv and install requirements
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "`n[1/5] Creating Python virtual environment (.venv)..." -ForegroundColor Cyan
    if ($PythonExe -eq "py -3") {
        & py -3 -m venv .venv
    } else {
        & python -m venv .venv
    }
} else {
    Write-Host "`n[1/5] Using existing .venv" -ForegroundColor Cyan
}

Write-Host "Installing Python dependencies from requirements.txt..."
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r requirements.txt

# 3. Install HyperFrames and its skills
Write-Host "`n[2/5] Installing HyperFrames CLI (node_modules) and skills..." -ForegroundColor Cyan
$NpmBin = if (Get-Command npm.cmd -ErrorAction SilentlyContinue) { "npm.cmd" } else { "npm" }
& $NpmBin install

$HfBin = Join-Path $RepoRoot "node_modules\hyperframes\bin\hyperframes.mjs"
& node $HfBin skills update

# 4. Install local whisper-cli.exe if missing, then warm up Kokoro + Whisper models
Write-Host "`n[3/5] Checking Whisper binary and downloading Kokoro + Whisper models..." -ForegroundColor Cyan
$WhisperExe = Join-Path $RepoRoot ".tools\whisper\Release\whisper-cli.exe"
$WhisperOnPath = Get-Command whisper-cli -ErrorAction SilentlyContinue
if (-not $WhisperOnPath -and -not (Test-Path $WhisperExe)) {
    $WhisperDir = Join-Path $RepoRoot ".tools\whisper"
    $ZipPath = Join-Path $env:TEMP "whisper-bin-x64.zip"
    $WhisperUrl = "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip"
    Write-Host "Downloading whisper.cpp Windows binary into .tools\whisper\..."
    New-Item -ItemType Directory -Force -Path $WhisperDir | Out-Null
    Invoke-WebRequest -Uri $WhisperUrl -OutFile $ZipPath -UseBasicParsing
    Expand-Archive -Path $ZipPath -DestinationPath $WhisperDir -Force
    Remove-Item $ZipPath -Force -ErrorAction SilentlyContinue
    # Locate whisper-cli.exe if archive extracted directly or under Release/
    if (-not (Test-Path $WhisperExe)) {
        $FoundWh = Get-ChildItem -Path $WhisperDir -Recurse -Filter "whisper-cli.exe" | Select-Object -First 1
        if ($FoundWh) { $WhisperExe = $FoundWh.FullName }
    }
}

$env:HYPERFRAMES_PYTHON = $VenvPython
if (Test-Path $WhisperExe) {
    $env:HYPERFRAMES_WHISPER_PATH = $WhisperExe
}

$TmpWav = Join-Path $env:TEMP "hf-setup-warmup.wav"
$TmpJson = Join-Path $env:TEMP "hf-setup-warmup.json"
try {
    Write-Host "Downloading / verifying Kokoro TTS model and voices..."
    & node $HfBin tts "Setup check." --voice bm_george --output $TmpWav
    if ($LASTEXITCODE -ne 0) { throw "Kokoro TTS warmup failed." }

    Write-Host "Downloading / verifying Whisper small.en model..."
    & node $HfBin transcribe $TmpWav --engine whisper --model small.en --json | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Whisper model warmup failed." }
} finally {
    Remove-Item $TmpWav, $TmpJson -Force -ErrorAction SilentlyContinue
}

# 5. Copy .env.example to .env if missing
Write-Host "`n[4/5] Checking .env configuration..." -ForegroundColor Cyan
$EnvFile = Join-Path $RepoRoot ".env"
if (-not (Test-Path $EnvFile)) {
    Copy-Item (Join-Path $RepoRoot ".env.example") $EnvFile
    Write-Host "Created .env from .env.example." -ForegroundColor Yellow
    Write-Host "To enable AI image generation and focal-point detection:" -ForegroundColor Yellow
    Write-Host "  1. Get a key at https://aistudio.google.com/apikey" -ForegroundColor Yellow
    Write-Host "  2. Open .env and set GEMINI_API_KEY=your_key_here" -ForegroundColor Yellow
} else {
    Write-Host ".env already exists." -ForegroundColor Green
}

# 6. Run engine doctor
Write-Host "`n[5/5] Running engine doctor..." -ForegroundColor Cyan
& $VenvPython engine/run.py doctor
$DocExit = $LASTEXITCODE

Write-Host "`n=== Setup Complete ===" -ForegroundColor Cyan
if ($DocExit -ne 0) {
    Write-Host "Review any [FAIL] lines above (for example, adding GEMINI_API_KEY to .env), then try:" -ForegroundColor Yellow
} else {
    Write-Host "Everything passed! Try the demo film:" -ForegroundColor Green
}
Write-Host "  .venv\Scripts\python.exe engine/run.py demo" -ForegroundColor White
exit 0
