# ShotSift one-time setup (Windows): venv + deps + Start-menu/desktop shortcuts (SPEC T21).
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$Root = (Get-Location).Path

if (Get-Command py -ErrorAction SilentlyContinue) { $Py = "py -3" } else { $Py = "python" }
Write-Host "==> creating venv (.venv)"
Invoke-Expression "$Py -m venv .venv"
& ".venv\Scripts\python.exe" -m pip install --upgrade pip
Write-Host "==> installing dependencies"
& ".venv\Scripts\pip.exe" install -q -r requirements.txt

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
