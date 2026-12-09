"""Acceptance harness (SPEC T24): runs every automated check in the acceptance
protocol and writes reports/acceptance-<date>-<os>.md (+ JSON).
Exit code non-zero on any FAIL. Manual protocol steps stay manual.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable


def run_step(name: str, cmd: list[str]) -> dict:
    started = time.time()
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    tail = "\n".join((proc.stdout + proc.stderr).splitlines()[-25:])
    return {
        "name": name,
        "cmd": " ".join(cmd),
        "exit_code": proc.returncode,
        "ok": proc.returncode == 0,
        "seconds": round(time.time() - started, 1),
        "output_tail": tail,
    }


def raw_matrix() -> list[dict]:
    """Compatibility matrix from the fetched corpus (SPEC acceptance §4)."""
    corpus = ROOT / "tests" / "fixtures" / "raw"
    rows: list[dict] = []
    if not corpus.exists():
        return [{"error": "corpus not fetched (run scripts/fetch_raw_samples.py)"}]
    sys.path.insert(0, str(ROOT))
    import tempfile

    from shotsift.core.discover import discover
    from shotsift.core.metadata import read_metadata
    from shotsift.core.preview import preview_image
    from shotsift.export.resolve_support import is_supported
    from shotsift.export.tiff import make_tiff

    photos = discover(corpus)
    for photo in photos:
        meta = read_metadata(photo.primary_path)
        img = preview_image(photo.primary_path, max_px=800)
        tiff_ok = False
        with tempfile.TemporaryDirectory() as td:
            try:
                out = make_tiff(photo.primary_path, Path(td) / "x.tiff")
                from PIL import Image

                with Image.open(out) as img:
                    tiff_ok = img is not None and out.exists() and out.stat().st_size > 0
            except Exception:
                tiff_ok = False
        from pathlib import Path as P

        rows.append(
            {
                "file": photo.name,
                "kind": photo.kind,
                "listed": True,
                "preview": img is not None,
                "capture_time": meta.captured_at.isoformat() if meta.captured_at else None,
                "capture_source": meta.source,
                "tiff": tiff_ok,
                "resolve_supported": is_supported(meta.make, meta.model, P(photo.primary_path).suffix),
            }
        )
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ShotSift acceptance harness")
    ap.add_argument("--skip-raw", action="store_true", help="skip the RAW corpus gate")
    ap.add_argument("--report-dir", default=str(ROOT / "reports"))
    args = ap.parse_args(argv)

    steps = [
        run_step("lint", [PY, "-m", "ruff", "check", "shotsift", "scripts", "tests"]),
        run_step("unit+integration", [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider"]),
        run_step("e2e", [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-m", "e2e", "--no-cov"]),
        run_step("perf", [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-m", "perf", "--no-cov"]),
    ]
    matrix: list[dict] = []
    raw_step = {"name": "raw", "ok": True, "exit_code": 0, "output_tail": "skipped (--skip-raw)"}
    if not args.skip_raw:
        corpus = ROOT / "tests" / "fixtures" / "raw"
        if corpus.exists() and any(corpus.iterdir()):
            raw_step = run_step(
                "raw", [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-m", "raw", "--no-cov"]
            )
            matrix = raw_matrix()
        else:
            raw_step = {
                "name": "raw",
                "ok": False,
                "exit_code": 1,
                "output_tail": "corpus missing: run scripts/fetch_raw_samples.py",
            }
    steps.append(raw_step)

    verdict = "PASS" if all(s["ok"] for s in steps) else "FAIL"
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    os_name = "windows" if os.name == "nt" else "linux"
    report_dir = Path(args.report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    md_path = report_dir / f"acceptance-{today}-{os_name}.md"
    json_path = report_dir / f"acceptance-{today}-{os_name}.json"

    import rawpy

    lines = [
        f"# ShotSift v0.3 acceptance — {today} ({os_name})",
        f"Verdict: {verdict}",
        f"Python {platform.python_version()} · rawpy {rawpy.__version__} "
        f"(LibRaw {'.'.join(str(x) for x in rawpy.libraw_version)}) · "
        f"Machine: {platform.node()}",
        "",
        "## Automated gate",
    ]
    for s in steps:
        lines.append(
            f"- {s['name']}: {'ok' if s['ok'] else 'FAIL'} "
            f"({s.get('seconds', '?')}s, exit {s.get('exit_code')})"
        )
    lines += [
        "",
        "## RAW compatibility matrix",
        "",
        "| file | listed | preview | capture time | tiff | resolve |",
        "|---|---|---|---|---|---|",
    ]
    for row in matrix:
        if "error" in row:
            lines.append(f"| {row['error']} | | | | | |")
        else:
            lines.append(
                f"| {row['file']} | {row['listed']} | {row['preview']} | "
                f"{row['capture_time']} ({row['capture_source']}) | {row['tiff']} | "
                f"{row['resolve_supported']} |"
            )
    lines += ["", "## Output tails"]
    for s in steps:
        lines += [f"### {s['name']}", "```", s.get("output_tail", ""), "```"]
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    json_path.write_text(
        json.dumps(
            {"verdict": verdict, "date": today, "os": os_name, "steps": steps, "matrix": matrix}, indent=2
        ),
        encoding="utf-8",
    )
    print(f"verdict: {verdict}\nreport: {md_path}\ndata: {json_path}")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
