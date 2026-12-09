"""T5: corpus fetcher idempotence + checksum guard (local fake opener)."""

import hashlib
import io

import pytest

from scripts.fetch_raw_samples import fetch_one


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_fetch_downloads_then_idempotent(tmp_path):
    payload = b"fake-raw-bytes" * 100
    entry = {
        "name": "x.cr2",
        "url": "https://example.invalid/x.cr2",
        "sha256": hashlib.sha256(payload).hexdigest(),
    }
    opener = lambda url: FakeResp(payload)  # noqa: E731
    assert fetch_one(entry, tmp_path, opener=opener) == "downloaded"
    assert (tmp_path / "x.cr2").read_bytes() == payload

    # Second run: cached, opener must not be consulted for bytes.
    def boom(url):
        raise AssertionError("should not download again")

    assert fetch_one(entry, tmp_path, opener=boom) == "cached"


def test_fetch_checksum_mismatch_fails_loud(tmp_path):
    entry = {"name": "y.cr2", "url": "https://example.invalid/y.cr2", "sha256": "0" * 64}
    with pytest.raises(ValueError, match="sha256 mismatch"):
        fetch_one(entry, tmp_path, opener=lambda url: FakeResp(b"nope"))
    assert not (tmp_path / "y.cr2").exists()
    assert not list(tmp_path.glob("*.part"))
