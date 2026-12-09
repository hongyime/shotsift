"""shotsift CLI (SPEC C1): free port, browser open, 127.0.0.1 only."""

from __future__ import annotations

import argparse
import secrets
import socket
import sys
import threading
import webbrowser

from . import __version__
from .app.server import Settings, create_app
from .library.paths import cache_dir as default_cache_dir
from .library.paths import data_dir as default_data_dir


def _free_port(preferred: int | None) -> int:
    if preferred:
        return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="shotsift", description="ShotSift local culling app")
    p.add_argument("--folder", default=None, help="folder to open on launch")
    p.add_argument("--no-browser", action="store_true", help="do not open the browser")
    p.add_argument("--port", type=int, default=None, help="port (default: free port)")
    p.add_argument("--version", action="version", version=f"shotsift {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    import uvicorn

    port = _free_port(args.port)
    token = secrets.token_urlsafe(24)
    settings = Settings(token=token, data_dir=default_data_dir(), cache_dir=default_cache_dir())
    app = create_app(settings)
    url = f"http://127.0.0.1:{port}/?t={token}"
    if args.folder:
        url += f"&folder={args.folder}"
    print(f"ShotSift  {url}  (Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
