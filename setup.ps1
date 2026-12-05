# One-shot environment setup for kanji-video-studio (Windows 10/11, PowerShell 5.1+).
# Run from the repo root:
#   powershell -ExecutionPolicy Bypass -File setup.ps1
# Options:
#   -SkipSmokeTest   do not render the test video at the end
#
# What it does (safe to run again; it only installs what is missing):
#   1. Python 3.10+  (installs Python 3.12 per-user with winget if missing)
#   2. FFmpeg        (installs Gyan.FFmpeg with winget if missing)
#   3. .venv + pip install -r requirements.txt
#   4. Checks the Windows fonts the engines use (Yu Gothic Bold, Segoe UI Bold)
#   5. Generates the SFX/BGM wav files (assets/sfx, not in git)
#   6. Smoke test: renders scripts/day06_buy_sell_v4.json and checks the length

param([switch]$SkipSmokeTest)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$script:Problems = @()
function Write-Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "    OK  $msg" -ForegroundColor Green }
function Write-Warn2($msg){ Write-Host "    !!  $msg" -ForegroundColor Yellow; $script:Problems += $msg }

function Update-SessionPath {
    $machine = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $user = [Environment]::GetEnvironmentVariable("Path", "User")
    $links = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links"
    $env:Path = "$machine;$user;$links"
}

function Test-Winget {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "winget is not available. Install 'App Installer' from the Microsoft Store, then run setup.ps1 again."
    }
}

function Get-PythonCmd {
    # Returns @(exe, args...) for a real Python >= 3.10, or $null.
    # The Microsoft Store stub (WindowsApps\python.exe) prints nothing useful, so the version is checked.
    $candidates = @(@("py", "-3"), @("python"), @("python3"))
    foreach ($c in $candidates) {
        $exe = $c[0]
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        try {
            $rest = @(); if ($c.Count -gt 1) { $rest = $c[1..($c.Count - 1)] }
            $out = & $exe @rest -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
            if ($LASTEXITCODE -eq 0 -and $out -match '^(\d+)\.(\d+)$') {
                if ([int]$Matches[1] -eq 3 -and [int]$Matches[2] -ge 10) { return $c }
            }
        } catch { }
    }
    return $null
}

# ---------------------------------------------------------------- 1. Python
Write-Step "1/6 Python"
$py = Get-PythonCmd
if (-not $py) {
    Test-Winget
    Write-Host "    Python 3.10+ not found -> installing Python 3.12 (per-user) with winget..."
    winget install --id Python.Python.3.12 -e --scope user --silent --accept-package-agreements --accept-source-agreements | Out-Host
    Update-SessionPath
    $py = Get-PythonCmd
    if (-not $py) { throw "Python install finished but python is still not on PATH. Open a NEW terminal and run setup.ps1 again." }
}
$pyRest = @(); if ($py.Count -gt 1) { $pyRest = $py[1..($py.Count - 1)] }
Write-Ok ((& $py[0] @pyRest --version) + "  (" + ($py -join " ") + ")")

# ---------------------------------------------------------------- 2. FFmpeg
Write-Step "2/6 FFmpeg"
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue) -or -not (Get-Command ffprobe -ErrorAction SilentlyContinue)) {
    Test-Winget
    Write-Host "    FFmpeg not found -> installing Gyan.FFmpeg with winget..."
    winget install --id Gyan.FFmpeg -e --silent --accept-package-agreements --accept-source-agreements | Out-Host
    Update-SessionPath
}
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    throw "FFmpeg install finished but ffmpeg is still not on PATH. Open a NEW terminal and run setup.ps1 again."
}
Write-Ok ((ffmpeg -hide_banner -version | Select-Object -First 1))
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) { Write-Ok "NVIDIA GPU found -> engines will use h264_nvenc" }
else { Write-Ok "No NVIDIA GPU -> engines will use CPU libx264 (automatic, slower but fine)" }

# ---------------------------------------------------------------- 3. venv + packages
Write-Step "3/6 Virtual environment (.venv) + requirements.txt"
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
    & $py[0] @pyRest -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create .venv" }
}
& $venvPy -m pip install --upgrade pip --quiet --disable-pip-version-check
& $venvPy -m pip install -r requirements.txt --quiet --disable-pip-version-check
if ($LASTEXITCODE -ne 0) { throw "pip install -r requirements.txt failed" }
& $venvPy -c "import PIL, numpy, edge_tts, playwright; print('    OK  imports: pillow', PIL.__version__, '| numpy', numpy.__version__)"
if ($LASTEXITCODE -ne 0) { throw "Python packages did not import correctly" }

# ---------------------------------------------------------------- 4. Fonts / Chrome
Write-Step "4/6 Fonts and Chrome"
foreach ($f in @("YuGothB.ttc", "segoeuib.ttf", "segoeui.ttf")) {
    $p = Join-Path $env:WINDIR "Fonts\$f"
    if (Test-Path $p) { Write-Ok "font $f" }
    else { Write-Warn2 "Missing font $p. Install the Japanese supplemental fonts (Settings > Apps > Optional features > 'Japanese Supplemental Fonts'), or Japanese will render as boxes." }
}
$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"
if (Test-Path $chrome) { Write-Ok "Google Chrome (needed only by kanjio_pr_studio.py)" }
else { Write-Warn2 "Google Chrome not found at $chrome. Only kanjio_pr_studio.py needs it; the video engines do not." }

# ---------------------------------------------------------------- 5. SFX
Write-Step "5/6 SFX / BGM wav files (assets/sfx)"
& $venvPy -c "from sfx_gen import ensure_all_sfx; ensure_all_sfx('assets/sfx')"
if ($LASTEXITCODE -ne 0) { throw "SFX generation failed" }
Write-Ok ("assets/sfx: " + ((Get-ChildItem assets\sfx -Filter *.wav | ForEach-Object { $_.Name }) -join ", "))

# ---------------------------------------------------------------- 6. Smoke test
Write-Step "6/6 Smoke test"
if ($SkipSmokeTest) {
    Write-Host "    skipped (-SkipSmokeTest)"
} else {
    Write-Host "    Rendering scripts/day06_buy_sell_v4.json (needs internet for the edge-tts voice; 1-3 minutes)..."
    & $venvPy engine_v4.py scripts/day06_buy_sell_v4.json
    if ($LASTEXITCODE -ne 0) { throw "Smoke test render failed (see the error above)" }
    $out = Join-Path $Root "output\day06_en_buy_sell_v4.mp4"
    $dur = [double](ffprobe -v error -show_entries format=duration -of csv=p=0 $out)
    if ($dur -lt 14) { throw "Smoke test video is too short ($dur s)" }
    Write-Ok ("output\day06_en_buy_sell_v4.mp4 = {0:N2}s" -f $dur)
}

Write-Host ""
if ($script:Problems.Count -gt 0) {
    Write-Host "SETUP DONE WITH WARNINGS:" -ForegroundColor Yellow
    $script:Problems | ForEach-Object { Write-Host " - $_" -ForegroundColor Yellow }
} else {
    Write-Host "SETUP COMPLETE. Render a video with:" -ForegroundColor Green
    Write-Host "  .\.venv\Scripts\python.exe engine_v4.py scripts\<script>.json   (KanjiCrack)"
    Write-Host "  .\.venv\Scripts\python.exe engine_pov.py scripts\<script>.json  (Japan Playbook)"
}
