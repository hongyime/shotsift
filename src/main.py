"""ShotSift CLI: discover -> score -> XMP + gallery.

Usage: python -m src.main <input_dir> <output_dir>
Web app: uvicorn --factory src.web.app:create_app
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from src.ingest import discover
from src.output import write_gallery, write_xmp
from src.pipeline import score_frames
from src.scoring import ScoredFrame


def process_directory(input_dir: str, output_dir: str) -> list[ScoredFrame]:
    input_root = Path(input_dir)
    output_root = Path(output_dir)
    output_root.mkdir(parents=True, exist_ok=True)
    frames = discover(str(input_root))
    print("discovered %d frames in %s" % (len(frames), input_dir))
    result = score_frames(frames)
    for path in result.unreadable:
        print("  skip (unreadable): %s" % path)
    print("grouped into %d bursts" % len(result.bursts))
    for s in result.scored:
        write_xmp(s, input_root, output_root)
    gallery = write_gallery(result.scored, output_root / "gallery.html", input_root=input_root)
    (output_root / "summary.json").write_text(json.dumps(result.summary(), indent=2) + "\n", encoding="utf-8")
    print("wrote %d XMP sidecars; gallery: %s" % (len(result.scored), gallery))
    best = [s for s in result.scored if s.is_burst_best]
    print("burst-best picks: %d" % len(best))
    for s in sorted(best, key=lambda x: x.keeper_score, reverse=True)[:10]:
        print("  [%d stars] %s score=%.2f faces=%d blink=%s"
              % (s.star_rating, os.path.basename(s.frame.path), s.keeper_score, len(s.faces), s.blink))
    return result.scored


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print("usage: python -m src.main <input_dir> <output_dir>")
        return 1
    process_directory(args[0], args[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
