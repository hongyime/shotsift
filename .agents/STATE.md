# Current State

- App: ShotSift web app (FastAPI + SQLite + vanilla JS) on top of the culling engine. Plan,
  epics, stories and red/green log in `PLAN.md`.
- Runs on demand on L390 (dev box) via `scripts/deploy.sh` (container `shotsift`, Tailscale-only
  bind, access token in the gitignored `.env` on L390). Not on 3410 (Bryan 2026-12-09: no
  production server needed). Stop with `docker stop shotsift`; start with `docker start shotsift`.
- Features: upload → burst grouping and best-of-burst → keyboard culling (1–5, 0/X, arrows) →
  export original photos in rating folders + `resolve_metadata.csv` for DaVinci Resolve, or XMP
  sidecars for Lightroom → delete event.
- Tests: `pytest` 116 pass (93 % coverage, gate 85 %); `-m e2e` 6; `-m perf` 1; `-m smoke` 4
  against the container; ruff clean. CI: `.github/workflows/ci.yml`.
- v0.3 decided 2026-12-09 (see `PLAN.md` top): local app on the laptop (Windows + Debian) reading
  the SD card in place, RAW support, grid/loupe/compare views, AI suggests only, Finish moves rejects
  to `_rejected/`, export to a picked folder for Resolve 21, L390 server to be removed, Stage I
  material to `archive/`. Not built yet; waiting on Bryan's go and his camera bodies (RAW formats).
- Was next (v0.2): Bryan to try the Resolve import on a real event. If Resolve rejects the CSV headers,
  export a metadata CSV from Resolve and match its headers in `src/web/export.py`.
- Open: keyboard culling works on the focused card only; no undo history.
