"""Runtime configuration read from SHOTSIFT_* environment variables."""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


def _positive_int(env: Mapping[str, str], key: str, default: int) -> int:
    raw = env.get(key, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{key} must be a positive integer, got {raw!r}") from None
    if value <= 0:
        raise ValueError(f"{key} must be a positive integer, got {raw!r}")
    return value


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("data")
    max_upload_mb: int = 40
    max_files: int = 500
    access_token: str | None = None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "shotsift.db"

    @property
    def tmp_dir(self) -> Path:
        return self.data_dir / "tmp"

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        token = env.get("SHOTSIFT_ACCESS_TOKEN", "").strip() or None
        return cls(
            data_dir=Path(env.get("SHOTSIFT_DATA_DIR", "").strip() or "data"),
            max_upload_mb=_positive_int(env, "SHOTSIFT_MAX_UPLOAD_MB", 40),
            max_files=_positive_int(env, "SHOTSIFT_MAX_FILES", 500),
            access_token=token,
        )
