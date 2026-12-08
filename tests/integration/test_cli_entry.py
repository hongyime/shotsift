"""S0.2 — the CLI entry point still works on top of the shared pipeline."""
from __future__ import annotations

from pathlib import Path

from src.main import main
from tests.helpers import write_burst


def test_cli_usage_error() -> None:
    assert main([]) == 1


def test_cli_writes_outputs(tmp_path: Path) -> None:
    write_burst(tmp_path / "in")
    assert main([str(tmp_path / "in"), str(tmp_path / "out")]) == 0
    assert (tmp_path / "out" / "summary.json").exists()
    assert (tmp_path / "out" / "gallery.html").exists()
    assert len(list((tmp_path / "out").glob("*.xmp"))) == 4
