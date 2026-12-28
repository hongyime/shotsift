"""Static regressions for the Windows bootstrap script."""

from __future__ import annotations

from pathlib import Path

SETUP = Path(__file__).resolve().parents[2] / "scripts" / "setup.ps1"


def test_windows_setup_uses_argument_arrays_and_checks_venv_pip():
    script = SETUP.read_text(encoding="utf-8")

    assert "Invoke-Expression" not in script
    assert '$PythonCommand = "py"' in script
    assert '$PythonArgs = @("-3")' in script
    assert "& $PythonCommand @PythonArgs -m venv .venv" in script
    assert "Test-Path -LiteralPath $VenvPip -PathType Leaf" in script
    assert script.index("Test-Path -LiteralPath $VenvPip -PathType Leaf") < script.index(
        "& $VenvPip install -q -r requirements.txt"
    )
