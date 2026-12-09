"""RAW corpus fetcher (SPEC T5): download CC0 samples from raw.pixls.us,
verify sha256, idempotent. Corpus lives in tests/fixtures/raw/ (gitignored).
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = Path(__file__).resolve().parent / "raw_samples.toml"
DEFAULT_DEST = ROOT / "tests" / "fixtures" / "raw"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(path: Path = MANIFEST) -> list[dict]:
    with path.open("rb") as fh:
        return list(tomllib.load(fh).get("samples", []))


def fetch_one(entry: dict, dest_dir: Path, opener=None) -> str:
    """Returns 'cached' | 'downloaded'. Raises ValueError on checksum mismatch."""
    dest = dest_dir / entry["name"]
    expected = (entry.get("sha256") or "").lower()
    if dest.exists() and expected and sha256_file(dest) == expected:
        return "cached"
    dest_dir.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    open_fn = opener or urllib.request.urlopen
    with open_fn(entry["url"]) as resp, tmp.open("wb") as out:
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
    actual = sha256_file(tmp)
    if expected and actual != expected:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"sha256 mismatch for {entry['name']}: expected {expected}, got {actual}")
    tmp.replace(dest)
    return "downloaded"


def fetch_all(dest_dir: Path = DEFAULT_DEST, manifest: Path = MANIFEST, opener=None) -> dict[str, str]:
    results: dict[str, str] = {}
    for entry in load_manifest(manifest):
        results[entry["name"]] = fetch_one(entry, dest_dir, opener=opener)
    return results


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fetch the CC0 RAW corpus (raw.pixls.us)")
    ap.add_argument("--dest", default=str(DEFAULT_DEST))
    ap.add_argument("--manifest", default=str(MANIFEST))
    args = ap.parse_args(argv)
    dest = Path(args.dest)
    try:
        results = fetch_all(dest, Path(args.manifest))
    except (ValueError, OSError) as exc:
        print(f"fetch failed: {exc}", file=sys.stderr)
        return 1
    for name, status in results.items():
        print(f"{status:10} {name}")
    print(f"{len(results)} sample(s) in {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
