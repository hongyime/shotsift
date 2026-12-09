# ShotSift

**Local photo culling for event photographers.** ShotSift opens the SD card in your
laptop in place — RAW, RAW+JPEG, or JPEG, any camera — scores every frame on the
laptop CPU (face detection, focus, exposure, blink), groups bursts, and waits for
your call: AI suggests (Best/Soft/Blink/Dark/Bright), you rate. Finish moves rejects
to `_rejected/` beside the originals (reversible, never deletes). Export copies
keepers to a folder you pick, sorted into rating folders for DaVinci Resolve 21's
Photo page — with a 16-bit TIFF beside the RAW for bodies Resolve can't open.

The authoritative spec is [`SPEC.md`](SPEC.md) (Apache-2.0; Stage I competition
material is archived under `archive/stage1-submission/`).

## Run it (Windows + Debian)

One-time setup creates a venv, installs dependencies, and installs a desktop /
Start-menu launcher:

```powershell
# Windows
./scripts/setup.ps1
```

```bash
# Debian/Linux
./scripts/setup.sh
```

Then start ShotSift from the launcher (or `.venv/bin/python -m shotsift` /
`.venv/Scripts/python -m shotsift`). It listens on 127.0.0.1 only, on a free port,
and opens your browser with a per-launch token. Point it at the card folder —
ratings are saved in your user data dir, never on the card, so reopening the card
resumes the cull.

## Cull fast

1. **Open a card** — folder browser lists removable drives first. Thumbnails appear
   in seconds; scoring continues in the background with progress.
2. **Grid / Loupe / Compare** (`G`/`L`/`C`): `1`–`5` rate, `0`/`X` reject, `U` clear,
   `Ctrl+Z` undo, `?` shows every key. `Z` zooms the loupe to 100 %.
3. **Accept AI picks** applies the suggested ratings in bulk — nothing is rated
   until you do it.
4. **Finish** moves rejects (both halves of RAW+JPEG pairs) into `_rejected/`;
   **Restore rejects** moves them back. Originals are never modified or deleted.
5. **Export** keepers (min rating, RAW/JPEG/both) to a folder you pick.

## Tests

| Command | Layer |
|---|---|
| `pytest` | unit + integration, coverage gate 85 % on `shotsift/` |
| `pytest -m e2e --no-cov` | Playwright browser journeys against a real server |
| `pytest -m perf --no-cov` | performance budget (real-size 24 MP fixtures) |
| `python scripts/fetch_raw_samples.py && pytest -m raw --no-cov` | RAW compatibility matrix over the CC0 corpus |
| `python scripts/acceptance.py` | full automated gate + `reports/acceptance-<date>-<os>.md` |

CI runs the suite on `ubuntu-latest` + `windows-latest`, e2e on Linux, and the
RAW corpus weekly.

## Project structure

```
shotsift/
├── core/     formats, discovery, metadata, preview, vision, scoring, pipeline
├── library/  user paths, SQLite sessions, derivative cache, Finish/Restore moves
├── export/   selection, verified copy, Resolve TIFF fallback, docs, XMP
├── app/      local server (127.0.0.1 + token), routes, static UI
├── cli.py    `shotsift [--folder] [--no-browser] [--port] [--version]`
scripts/      setup.sh / setup.ps1, fetch_raw_samples.py, acceptance.py
tests/        unit/ integration/ e2e/ perf/ raw/
archive/      Stage I submission material (deck, demo, docs)
models/       YuNet face-detection model
```

## What's real vs. deferred

| Component | Status |
|---|---|
| Face detection (YuNet), focus/exposure scoring, blink heuristic | Working |
| Burst grouping (EXIF time, sequence+dHash fallback) | Working |
| RAW previews (rawpy/LibRaw + embedded-JPEG scan fallback) | Working |
| XMP sidecars (optional export) | Working |
| Taste model / Hailo port | Deferred (no personal rating history to train on) |

## Exports

```
Exports — what's in the folder
==============================

Rating folders ("5 stars", "4 stars", ...): your keepers, sorted by the star
rating you gave them in ShotSift. Import the event folder into DaVinci
Resolve 21's Photo page (Media Storage: add the folder) and each rating
folder becomes an album/bin. Resolve keeps its own stars inside the project,
so these folders are how the cull travels.

File kinds (choose per export):
- RAW only: the original camera RAW files, untouched.
- JPEG only: the camera JPEGs (or JPEG+other stills) as shot.
- RAW + JPEG: both halves of each RAW+JPEG pair.

16-bit TIFFs (_resolve_tiff/): Resolve 21 cannot open every camera's RAW
(e.g. older Sony ARW bodies). For those files the export also contains a
flat 16-bit TIFF developed from the RAW, in _resolve_tiff/ mirroring the
rating folders. The original RAW is still included.

manifest.csv lists every exported file: name, kind, rating, AI hint,
capture time, camera, and whether Resolve 21 supports that RAW natively.

Optional XMP sidecars (for darktable / Capture One / digiKam) carry the
ratings for those apps. DaVinci Resolve ignores XMP sidecars.

Nothing is ever deleted or overwritten by an export: name clashes get a
"-2", "-3" suffix, and every copy is size-verified.
```

## License

Apache-2.0. See `LICENSE`/`NOTICE`.
