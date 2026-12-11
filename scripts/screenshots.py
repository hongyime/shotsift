"""Regenerate UI screenshots for visual QA (backlog VG5).

Starts the local app on a free port with a throwaway data dir, opens a folder
(samples/ by default), and captures grid/loupe/compare/export at 1400x900 plus
the grid at 1280x720 into reports/screenshots/.
"""
from __future__ import annotations

import argparse
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "shots"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Capture ShotSift UI screenshots")
    ap.add_argument("--folder", default=str(ROOT / "samples"))
    ap.add_argument("--out", default=str(ROOT / "reports" / "screenshots"))
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    port = _free_port()
    tmp = Path(tempfile.mkdtemp(prefix="shotsift-shots-"))
    runner = tmp / "run.py"
    runner.write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "from pathlib import Path\n"
        "from shotsift.app.server import Settings, create_app\n"
        "import uvicorn\n"
        f"s = Settings(token={TOKEN!r}, data_dir=Path({str(tmp / 'data')!r}), "
        f"cache_dir=Path({str(tmp / 'cache')!r}), workers=2)\n"
        f"uvicorn.run(create_app(s), host='127.0.0.1', port={port})\n"
    )
    proc = subprocess.Popen([sys.executable, str(runner)], cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                req = urllib.request.Request(base + "/api/health", headers={"X-Shotsift-Token": TOKEN})
                with urllib.request.urlopen(req, timeout=2) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.3)
        from playwright.sync_api import sync_playwright

        folder = str(Path(args.folder).resolve())
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            page.goto(f"{base}/?t={TOKEN}&folder={folder}")
            page.wait_for_selector(".card", timeout=120_000)
            page.wait_for_timeout(2500)
            page.screenshot(path=str(out / "grid-1400x900.png"))
            page.keyboard.press("l")
            page.wait_for_selector("#loupeView:not([hidden])")
            page.wait_for_timeout(1800)
            page.screenshot(path=str(out / "loupe-1400x900.png"))
            page.keyboard.press("c")
            page.wait_for_selector("#compareView:not([hidden])")
            page.wait_for_timeout(1800)
            page.screenshot(path=str(out / "compare-1400x900.png"))
            page.keyboard.press("g")
            page.click("#exportBtn")
            page.wait_for_selector("#exportModal:not([hidden])")
            page.wait_for_timeout(1200)
            page.screenshot(path=str(out / "export-1400x900.png"))
            page2 = browser.new_page(viewport={"width": 1280, "height": 720})
            page2.goto(f"{base}/?t={TOKEN}&folder={folder}")
            page2.wait_for_selector(".card", timeout=120_000)
            page2.wait_for_timeout(2000)
            page2.screenshot(path=str(out / "grid-1280x720.png"))
            browser.close()
        print(f"screenshots written to {out}")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
