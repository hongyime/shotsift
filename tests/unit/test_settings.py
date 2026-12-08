"""S4.2 / S5.2 — configuration comes from the environment with safe defaults."""
from __future__ import annotations

from pathlib import Path

import pytest

from src.web.settings import Settings


def test_defaults() -> None:
    s = Settings.from_env({})
    assert s.data_dir == Path("data")
    assert s.max_upload_mb == 40
    assert s.max_files == 500
    assert s.access_token is None


def test_reads_environment() -> None:
    s = Settings.from_env({
        "SHOTSIFT_DATA_DIR": "/srv/shotsift",
        "SHOTSIFT_MAX_UPLOAD_MB": "5",
        "SHOTSIFT_MAX_FILES": "12",
        "SHOTSIFT_ACCESS_TOKEN": "  tok  ",
    })
    assert s.data_dir == Path("/srv/shotsift")
    assert (s.max_upload_mb, s.max_files, s.access_token) == (5, 12, "tok")


def test_blank_token_means_no_auth() -> None:
    assert Settings.from_env({"SHOTSIFT_ACCESS_TOKEN": "   "}).access_token is None


@pytest.mark.parametrize("value", ["abc", "0", "-3"])
def test_rejects_bad_integers(value: str) -> None:
    with pytest.raises(ValueError, match="SHOTSIFT_MAX_FILES"):
        Settings.from_env({"SHOTSIFT_MAX_FILES": value})
