$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$runtime = Join-Path $HOME ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if (Test-Path -LiteralPath ".venv\Scripts\python.exe") {
    $runtime = ".venv\Scripts\python.exe"
} elseif ((Test-Path -LiteralPath $runtime) -and (Test-Path -LiteralPath ".deps\fastapi")) {
    $env:PYTHONPATH = Join-Path $PSScriptRoot ".deps"
} else {
    throw "Install Python 3.12 and create .venv as described in README.md."
}
if (-not (Test-Path -LiteralPath "dist\index.html")) {
    npm.cmd ci --no-audit --no-fund
    if ($LASTEXITCODE) { throw "npm ci failed" }
    npm.cmd run build
    if ($LASTEXITCODE) { throw "Build failed" }
}
$env:PYTHONUTF8 = "1"
$env:ATLAS_MODE = "evaluation"
if (-not $env:ATLAS_HOME) { $env:ATLAS_HOME = Join-Path $env:LOCALAPPDATA "ASRAtlas" }
& $runtime -m server.launch
