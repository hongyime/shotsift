"""Static regressions for the T60 Windows clean-clone smoke script (SPEC T60)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SMOKE = ROOT / "scripts" / "windows_setup_smoke.ps1"
CI = ROOT / ".github" / "workflows" / "ci.yml"


def test_t60_smoke_clones_setup_launches_and_cleans_up_in_finally():
    script = SMOKE.read_text(encoding="utf-8")

    # Clean temp clone of the checked revision, disposable card, real setup.
    assert "git clone --quiet $SourceRepo $CloneDir" in script
    assert "rev-parse HEAD" in script
    assert "100SMOKE" in script
    assert 'scripts\\setup.ps1' in script or "scripts/setup.ps1" in script.replace("\\", "/")

    # Launcher run headless-user-data Edge + health, token never printed.
    assert "--no-browser" in script
    assert "--headless=new" in script
    assert "--user-data-dir" in script
    assert "/api/health" in script
    assert "X-Shotsift-Token" in script
    assert "Write-Host $Url" not in script
    assert "Write-Host \"$Url\"" not in script
    assert "function Redact" in script
    assert "if ($Content)" in script
    assert "[regex]::Match($Content," in script
    assert "ShotDeadline" in script
    assert "produced no screenshot" in script
    assert "CleanupErrors" in script
    assert '$ArtifactDir -notlike "$Work*"' in script

    # Cleanup lives in finally and only removes clone-targeted shortcuts.
    finally_block = script[script.index("finally {"):]
    assert "Remove-Item -LiteralPath $Dir0 -Recurse -Force" in finally_block
    assert '$Target -like "$CloneDir*"' in finally_block
    assert "PriorShortcuts" in finally_block


def test_t60_ci_step_is_named_and_uploads_redacted_diagnostics_only_on_failure():
    ci = CI.read_text(encoding="utf-8")

    assert "T60 Windows clean-clone smoke" in ci
    assert "windows_setup_smoke.ps1" in ci
    assert "t60-windows-smoke" in ci
    # Failure diagnostics upload is gated on failure, unlike the always() report upload.
    t60_upload = ci.index("name: t60-windows-smoke")
    assert "failure()" in ci[max(0, t60_upload - 300):t60_upload]
