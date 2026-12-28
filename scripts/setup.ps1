# ShotSift one-time setup (Windows): venv + deps + Start-menu/desktop shortcuts (SPEC T21).
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$Root = (Get-Location).Path

if (Get-Command py -ErrorAction SilentlyContinue) {
    $PythonCommand = "py"
    $PythonArgs = @("-3")
} else {
    $PythonCommand = "python"
    $PythonArgs = @()
}
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
$VenvPip = Join-Path $Root ".venv\Scripts\pip.exe"
Write-Host "==> creating venv (.venv)"
& $PythonCommand @PythonArgs -m venv .venv
if ($LASTEXITCODE -ne 0) { throw "Failed to create the virtual environment." }
if (!(Test-Path -LiteralPath $VenvPip -PathType Leaf)) {
    throw "Virtual environment has no pip executable: $VenvPip. Remove .venv and rerun setup."
}
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Failed to upgrade pip." }
Write-Host "==> installing dependencies"
& $VenvPip install -q -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Failed to install dependencies." }

$Launcher = Join-Path $Root "scripts\launch_shotsift.bat"
@"
@echo off
cd /d "$Root"
".venv\Scripts\python.exe" -m shotsift %*
"@ | Set-Content -Encoding ascii $Launcher

$Shell = New-Object -ComObject WScript.Shell
foreach ($Dir in @(
    [Environment]::GetFolderPath("Desktop"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "ShotSift")
)) {
    New-Item -ItemType Directory -Force $Dir | Out-Null
    $Shortcut = $Shell.CreateShortcut((Join-Path $Dir "ShotSift.lnk"))
    $Shortcut.TargetPath = $Launcher
    $Shortcut.WorkingDirectory = $Root
    $Shortcut.Description = "ShotSift local culling app"
    $Shortcut.Save()
}
Write-Host "Done. Start ShotSift from the desktop or Start menu."
