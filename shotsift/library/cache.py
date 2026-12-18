"""Thumbnail/preview cache (SPEC T8): keyed by path+size+mtime, in user cache dir."""

from __future__ import annotations

import hashlib
import secrets
import shutil
import time
from pathlib import Path

from ..core.preview import preview_jpeg_bytes

THUMB_PX = 400
PREVIEW_PX = 2048


def cache_key(path: str | Path, max_px: int, orientation: int | None = None) -> str:
    p = Path(path)
    orient = orientation if orientation is not None else "auto"
    try:
        st = p.stat()
        stamp = f"{p}|{st.st_size}|{int(st.st_mtime_ns)}|{max_px}|{orient}"
    except OSError:
        stamp = f"{p}|missing|{max_px}|{orient}"
    return hashlib.sha256(stamp.encode("utf-8", "surrogatepass")).hexdigest()


class DerivativeCache:
    def __init__(self, cache_root: str | Path) -> None:
        self.root = Path(cache_root)

    def _path(self, source: str | Path, max_px: int, kind: str, orientation: int | None = None) -> Path:
        return self.root / kind / f"{cache_key(source, max_px, orientation)}.jpg"

    def get(self, source: str | Path, max_px: int, orientation: int | None = None):
        """Cached JPEG path for source at max_px, generating if stale/missing. None on failure."""
        kind = "thumbs" if max_px <= THUMB_PX else "previews"
        dest = self._path(source, max_px, kind, orientation)
        if dest.exists():
            return dest
        data = preview_jpeg_bytes(source, max_px=max_px, orientation=orientation)
        if data is None:
            return None
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(f"{dest.name}.{secrets.token_hex(4)}.tmp")  # atomic publish (V37)
        tmp.write_bytes(data)
        for _ in range(20):
            try:
                tmp.replace(dest)
                return dest
            except PermissionError:
                # Windows: replace fails while a reader has dest open; dest is already complete.
                if dest.exists():
                    break
                time.sleep(0.05)
        tmp.unlink(missing_ok=True)
        if dest.exists():
            return dest
        raise OSError(f"could not publish {dest}")

    def stats(self) -> dict:
        out = {}
        for kind in ("thumbs", "previews"):
            d = self.root / kind
            files = [f for f in d.rglob("*") if f.is_file()] if d.exists() else []
            out[kind] = {"files": len(files), "bytes": sum(f.stat().st_size for f in files)}
        return out

    def clear(self, kind: str) -> dict:
        kinds = ("thumbs", "previews") if kind == "all" else (kind,)
        removed = {}
        for k in kinds:
            before = self.stats()[k]
            d = self.root / k
            if d.exists():
                shutil.rmtree(d)
            removed[k] = before
        return {"cleared": removed}
