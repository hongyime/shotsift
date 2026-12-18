"""shotsift CLI (SPEC C1): free port, browser open, 127.0.0.1 only."""

from __future__ import annotations

import argparse
import secrets
import socket
import sys
import threading
import webbrowser
from urllib.parse import urlencode

from . import __version__
from .app.server import Settings, create_app
from .library.paths import cache_dir as default_cache_dir
from .library.paths import data_dir as default_data_dir


def _bind_port(preferred: int | None) -> tuple[socket.socket, int]:
    """Bind 127.0.0.1 now and keep the socket (V51: no free-port race before serve)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", preferred or 0))
    return sock, int(sock.getsockname()[1])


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

    try:
        sock, port = _bind_port(args.port)
    except OSError as exc:
        print(f"shotsift: cannot bind 127.0.0.1:{args.port}: {exc}", file=sys.stderr)
        return 2
    token = secrets.token_urlsafe(24)
    settings = Settings(token=token, data_dir=default_data_dir(), cache_dir=default_cache_dir())
    app = create_app(settings)
    params = {"t": token}
    if args.folder:
        params["folder"] = args.folder
    url = f"http://127.0.0.1:{port}/?" + urlencode(params)
    print(f"ShotSift  {url}  (Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    # sockets= keeps the pre-bound socket (no free-port race) and works on Windows too.
    uvicorn.Server(uvicorn.Config(app, log_level="warning")).run(sockets=[sock])
    return 0


if __name__ == "__main__":
    sys.exit(main())
