<#
.SYNOPSIS
T60 Windows clean-clone smoke (SPEC T60): clone the checked revision into a
temp dir, run scripts\setup.ps1 there, launch the generated launcher against
a disposable card fixture, verify local health and a rendered page in
headless Edge with a fresh profile, then remove clone/card/data/cache/
profile/logs and only the shortcuts pointing at the temporary clone.
The per-launch token is never printed, logged, or uploaded.
#>
[CmdletBinding()]
param(
    [string]$SourceRepo = (Join-Path $PSScriptRoot ".."),
    [string]$WorkRoot = "",
    [string]$ArtifactDir = ""
)

$ErrorActionPreference = "Stop"
$Results = [System.Collections.Generic.List[object]]::new()
$Token = ""

function Add-Result([string]$Phase, [bool]$Ok, [string]$Detail) {
    $Results.Add([pscustomobject]@{ Phase = $Phase; Ok = $Ok; Detail = $Detail })
    $mark = if ($Ok) { "PASS" } else { "FAIL" }
    Write-Host "[$mark] $Phase - $Detail"
}

function Redact([string]$Text) {
    if ($Token) { $Text = $Text.Replace($Token, "<redacted>") }
    return [regex]::Replace($Text, "([?&]t=)[^&\s""]+", '$1<redacted>')
}

function Save-Redacted([string]$Src, [string]$Dst) {
    if (Test-Path -LiteralPath $Src -PathType Leaf) {
        (Redact (Get-Content -LiteralPath $Src -Raw -ErrorAction SilentlyContinue)) |
            Set-Content -LiteralPath $Dst -Encoding utf8
    }
}

$SourceRepo = (Resolve-Path -LiteralPath $SourceRepo).Path
$Sha = (& git -C $SourceRepo rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or -not $Sha) { throw "Cannot resolve HEAD in $SourceRepo" }
if (-not $WorkRoot) {
    $WorkRoot = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { [IO.Path]::GetTempPath() }
}
$Work = Join-Path $WorkRoot ("shotsift-t60-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
$CloneDir = Join-Path $Work "clone"
$CardDir = Join-Path $Work "card\DCIM\100SMOKE"
$DataDir = Join-Path $Work "data"
$CacheDir = Join-Path $Work "cache"
$ProfileDir = Join-Path $Work "edge-profile"
$LogDir = Join-Path $Work "logs"
if (-not $ArtifactDir) { $ArtifactDir = Join-Path $Work "artifacts" }
New-Item -ItemType Directory -Force $ArtifactDir, $LogDir, $CardDir | Out-Null

$ShortcutPaths = @(
    (Join-Path ([Environment]::GetFolderPath("Desktop")) "ShotSift.lnk"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "ShotSift\ShotSift.lnk")
)
$Shell = New-Object -ComObject WScript.Shell
$PriorShortcuts = @{}
foreach ($Path0 in $ShortcutPaths) {
    if (Test-Path -LiteralPath $Path0 -PathType Leaf) {
        $Sc = $Shell.CreateShortcut($Path0)
        $PriorShortcuts[$Path0] = @{ Target = $Sc.TargetPath; WorkDir = $Sc.WorkingDirectory }
    }
}

$Proc = $null
$Failed = $false
try {
    & git clone --quiet $SourceRepo $CloneDir
    if ($LASTEXITCODE -ne 0) { throw "git clone failed" }
    & git -C $CloneDir checkout --quiet $Sha
    if ($LASTEXITCODE -ne 0) { throw "git checkout $Sha failed" }
    Add-Result "clone" $true "checked revision $Sha cloned to temp dir"

    $Samples = Get-ChildItem -LiteralPath (Join-Path $CloneDir "samples") -Filter *.jpg |
        Select-Object -First 2
    if ($Samples.Count -lt 1) { throw "no sample images in clone for card fixture" }
    foreach ($Sample in $Samples) { Copy-Item -LiteralPath $Sample.FullName -Destination $CardDir }
    Add-Result "card-fixture" $true "disposable DCIM\100SMOKE with $($Samples.Count) copied photo(s)"

    & pwsh -NoProfile -File (Join-Path $CloneDir "scripts\setup.ps1") *> (Join-Path $LogDir "setup.log")
    if ($LASTEXITCODE -ne 0) { throw "setup.ps1 failed (see artifacts/setup.log)" }
    $Launcher = Join-Path $CloneDir "scripts\launch_shotsift.bat"
    if (-not (Test-Path -LiteralPath $Launcher -PathType Leaf)) { throw "launcher not created by setup.ps1" }
    Add-Result "setup.ps1" $true "venv, dependencies and launcher created in clone"

    $env:SHOTSIFT_DATA_DIR = $DataDir
    $env:SHOTSIFT_CACHE_DIR = $CacheDir
    $AppLog = Join-Path $LogDir "app.log"
    $Proc = Start-Process -FilePath $Launcher -ArgumentList "--no-browser", "--folder", "`"$CardDir`"" `
        -RedirectStandardOutput $AppLog -RedirectStandardError (Join-Path $LogDir "app.err.log") `
        -PassThru -WindowStyle Hidden

    $Url = $null
    $Deadline = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $Deadline -and -not $Url) {
        if ($Proc.HasExited) { throw "app exited before printing its URL (see artifacts/app.log)" }
        if (Test-Path -LiteralPath $AppLog -PathType Leaf) {
            $Content = Get-Content -LiteralPath $AppLog -Raw -ErrorAction SilentlyContinue
            if ($Content) {
                $Match = [regex]::Match($Content, "http://127\.0\.0\.1:\d+/\?t=[^&\s""]+")
                if ($Match.Success) { $Url = $Match.Value }
            }
        }
        if (-not $Url) { Start-Sleep -Milliseconds 500 }
    }
    if (-not $Url) { throw "app URL not seen within 90s (see artifacts/app.log)" }
    $Token = [regex]::Match($Url, "[?&]t=([^&\s""]+)").Groups[1].Value
    $Base = $Url.Split("?")[0].TrimEnd("/")
    Add-Result "launch" $true "launcher started with --no-browser against disposable card"

    $Health = Invoke-WebRequest -Uri "$Base/api/health" -Headers @{ "X-Shotsift-Token" = $Token } -TimeoutSec 15
    if ($Health.StatusCode -ne 200) { throw "health returned HTTP $($Health.StatusCode)" }
    Add-Result "health" $true "GET /api/health responded 200 (token not logged)"

    $Edge = @(
        (Join-Path ${env:ProgramFiles(x86)} "Microsoft\Edge\Application\msedge.exe"),
        (Join-Path $env:ProgramFiles "Microsoft\Edge\Application\msedge.exe")
    ) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $Edge) { $Cmd = Get-Command msedge -ErrorAction SilentlyContinue; if ($Cmd) { $Edge = $Cmd.Source } }
    if (-not $Edge) { throw "Edge not found for headless render check" }
    $Shot = Join-Path $ArtifactDir "landing-1400x900.png"
    & $Edge --headless=new --disable-gpu --no-first-run --hide-scrollbars `
        "--user-data-dir=$ProfileDir" "--screenshot=$Shot" --window-size=1400,900 `
        --virtual-time-budget=20000 $Url *> (Join-Path $LogDir "edge.log")
    $ShotDeadline = (Get-Date).AddSeconds(30)
    while ((Get-Date) -lt $ShotDeadline -and -not (Test-Path -LiteralPath $Shot -PathType Leaf)) {
        Start-Sleep -Milliseconds 500
    }
    if (-not (Test-Path -LiteralPath $Shot -PathType Leaf)) {
        throw "headless Edge produced no screenshot within 30s (see artifacts/edge.log)"
    }
    if ((Get-Item -LiteralPath $Shot).Length -lt 5000) { throw "landing screenshot suspiciously small" }
    Add-Result "render" $true "headless Edge rendered landing page (screenshot captured)"
}
catch {
    $Failed = $true
    Add-Result "smoke" $false (Redact $_.Exception.Message)
}
finally {
    if ($Proc -and -not $Proc.HasExited) {
        & taskkill.exe /PID $Proc.Id /T /F *> $null
        $Proc.WaitForExit(15000) | Out-Null
    }
    foreach ($Name in @("setup.log", "app.log", "app.err.log", "edge.log")) {
        Save-Redacted (Join-Path $LogDir $Name) (Join-Path $ArtifactDir $Name)
    }
    # Remove only shortcuts whose target is the temp clone; restore any prior one.
    foreach ($Path0 in $ShortcutPaths) {
        if (Test-Path -LiteralPath $Path0 -PathType Leaf) {
            $Target = $Shell.CreateShortcut($Path0).TargetPath
            if ($Target -like "$CloneDir*") {
                Remove-Item -LiteralPath $Path0 -Force
                if ($PriorShortcuts.ContainsKey($Path0)) {
                    $Sc = $Shell.CreateShortcut($Path0)
                    $Sc.TargetPath = $PriorShortcuts[$Path0].Target
                    $Sc.WorkingDirectory = $PriorShortcuts[$Path0].WorkDir
                    $Sc.Save()
                }
            }
        }
    }
    Get-CimInstance Win32_Process -Filter "Name='msedge.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*$ProfileDir*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Milliseconds 500
    $CleanupErrors = 0
    foreach ($Dir0 in @($CloneDir, (Join-Path $Work "card"), $DataDir, $CacheDir, $ProfileDir, $LogDir)) {
        for ($Attempt = 1; $Attempt -le 3; $Attempt++) {
            try {
                if (Test-Path -LiteralPath $Dir0) {
                    Remove-Item -LiteralPath $Dir0 -Recurse -Force -ErrorAction Stop
                }
                break
            }
            catch {
                if ($Attempt -eq 3) { $CleanupErrors++ } else { Start-Sleep -Seconds 1 }
            }
        }
    }
    $CleanupOk = ($CleanupErrors -eq 0) -and -not (Test-Path -LiteralPath $CloneDir) -and -not (Test-Path -LiteralPath $CardDir)
    if ($ArtifactDir -notlike "$Work*") {
        Remove-Item -LiteralPath $Work -Recurse -Force -ErrorAction SilentlyContinue
    }
    Add-Result "cleanup" $CleanupOk "temp clone, card, data, cache, profile and logs removed"

    $Lines = @("T60 Windows setup smoke", "Source: $SourceRepo @ $Sha", "")
    foreach ($R in $Results) {
        $Lines += "[{0}] {1} - {2}" -f ($(if ($R.Ok) { "PASS" } else { "FAIL" })), $R.Phase, (Redact $R.Detail)
    }
    $Lines | Set-Content -LiteralPath (Join-Path $ArtifactDir "smoke-summary.txt") -Encoding utf8
}

if ($Failed -or -not $CleanupOk) { exit 1 }
Write-Host "T60 smoke PASS ($Sha). Artifacts: $ArtifactDir"
exit 0
