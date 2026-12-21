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
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) { Write-Ok "NVIDIA GPU detected -> render_pov3d.py will use Hardware WebGL + h264_nvenc" }
else { Write-Ok "Dedicated GPU (AMD/Intel/Other) -> render_pov3d.py will auto-detect Hardware WebGL + h264_amf / h264_qsv / libx264" }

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

# Local GPU voices (Piper ONNX, run by gpu_tts.py on DirectML / CUDA). Models are not in git (assets/tts/ is ignored).
$ttsDir = Join-Path $Root "assets\tts"
New-Item -ItemType Directory -Force $ttsDir | Out-Null
$hf = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US"
foreach ($m in @(@("amy","medium"), @("ryan","high"))) {
    foreach ($ext in @(".onnx", ".onnx.json")) {
        $name = "en_US-$($m[0])-$($m[1])$ext"
        $dst = Join-Path $ttsDir $name
        if (-not (Test-Path $dst)) {
            Write-Host "    downloading voice $name ..."
            Invoke-WebRequest -UseBasicParsing -Uri "$hf/$($m[0])/$($m[1])/$name" -OutFile $dst
        }
    }
}
# Japanese voices: VOICEVOX core (DirectML / CUDA). ~1.8 GB into assets\voicevox (ignored by git).
# The downloader shows the VOICEVOX terms and asks you to agree (type y). Posting needs a credit line,
# e.g. "VOICEVOX:冥鳴ひまり" (render_pov3d.py prints the exact credit after each render).
$vvDir = Join-Path $Root "assets\voicevox"
if (-not (Test-Path (Join-Path $vvDir "models\vvms"))) {
    $dl = Join-Path $env:TEMP "voicevox-download-windows-x64.exe"
    Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/VOICEVOX/voicevox_core/releases/download/0.17.1/download-windows-x64.exe" -OutFile $dl
    $dev = "directml"; if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) { $dev = "cuda" }
    & $dl --exclude c-api --devices $dev -o $vvDir
    if ($LASTEXITCODE -ne 0) { Write-Warn2 "VOICEVOX download failed or terms not accepted: Japanese NPC voices will not render." }
} else { Write-Ok "VOICEVOX voices present" }
& $venvPy -c "import onnxruntime as o; p=o.get_available_providers(); print('    OK  GPU TTS providers:', p); raise SystemExit(0 if ('DmlExecutionProvider' in p or 'CUDAExecutionProvider' in p) else 1)"
if ($LASTEXITCODE -ne 0) { Write-Warn2 "No GPU ONNX provider: gpu_tts.py will refuse to run (install onnxruntime-directml or onnxruntime-gpu)." }

# ---------------------------------------------------------------- 4. Fonts / Chrome + Playwright GPU Browser
Write-Step "4/6 Fonts and GPU Browser (Chrome / Playwright Chromium)"
foreach ($f in @("YuGothB.ttc", "segoeuib.ttf", "segoeui.ttf")) {
    $p = Join-Path $env:WINDIR "Fonts\$f"
    if (Test-Path $p) { Write-Ok "font $f" }
    else { Write-Warn2 "Missing font $p. Install the Japanese supplemental fonts (Settings > Apps > Optional features > 'Japanese Supplemental Fonts'), or Japanese will render as boxes." }
}
$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"
if (Test-Path $chrome) {
    Write-Ok "Google Chrome found -> Hardware WebGL 3D rendering ready"
} else {
    Write-Host "    Google Chrome not found -> installing Playwright Chromium for 3D WebGL rendering..."
    & $venvPy -m playwright install chromium
    if ($LASTEXITCODE -ne 0) { Write-Warn2 "Playwright Chromium install failed. Install Google Chrome or run: .\.venv\Scripts\python.exe -m playwright install chromium" }
    else { Write-Ok "Playwright Chromium installed" }
}

# ---------------------------------------------------------------- 5. SFX
Write-Step "5/6 SFX / BGM wav files (assets/sfx)"
& $venvPy -c "from sfx_gen import ensure_all_sfx; ensure_all_sfx('assets/sfx')"
if ($LASTEXITCODE -ne 0) { throw "SFX generation failed" }
Write-Ok ("assets/sfx: " + ((Get-ChildItem assets\sfx -Filter *.wav | ForEach-Object { $_.Name }) -join ", "))

# ---------------------------------------------------------------- 6. Smoke test
Write-Step "6/6 Smoke test (Style 3 3D POV)"
if ($SkipSmokeTest) {
    Write-Host "    skipped (-SkipSmokeTest)"
} else {
    Write-Host "    Rendering scripts/ep01_pull_push.json on local GPU (Full HD 1080x1920 @ 30fps)..."
    & $venvPy render_pov3d.py scripts/ep01_pull_push.json
    if ($LASTEXITCODE -ne 0) { throw "Smoke test render failed (see the error above)" }
    $out = Join-Path $Root "output\ep01_pull_push_pov3d.mp4"
    $dur = [double](ffprobe -v error -show_entries format=duration -of csv=p=0 $out)
    if ($dur -lt 15) { throw "Smoke test video is too short ($dur s)" }
    Write-Ok ("output\ep01_pull_push_pov3d.mp4 = {0:N2}s" -f $dur)
}

Write-Host ""
if ($script:Problems.Count -gt 0) {
    Write-Host "SETUP DONE WITH WARNINGS:" -ForegroundColor Yellow
    $script:Problems | ForEach-Object { Write-Host " - $_" -ForegroundColor Yellow }
} else {
    Write-Host "SETUP COMPLETE! Render any episode on your local GPU with:" -ForegroundColor Green
    Write-Host "  .\.venv\Scripts\python.exe render_pov3d.py scripts\ep01_pull_push.json"
}
