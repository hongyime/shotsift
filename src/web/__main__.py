"""Run the web app: python -m src.web  (SHOTSIFT_HOST / SHOTSIFT_PORT, default 127.0.0.1:8080)."""
from __future__ import annotations

import os

import uvicorn


def main() -> None:
    uvicorn.run(
        "src.web.app:create_app",
        factory=True,
        host=os.environ.get("SHOTSIFT_HOST", "127.0.0.1"),
        port=int(os.environ.get("SHOTSIFT_PORT", "8080")),
        proxy_headers=True,
        log_level=os.environ.get("SHOTSIFT_LOG_LEVEL", "info"),
    )


if __name__ == "__main__":
    main()
