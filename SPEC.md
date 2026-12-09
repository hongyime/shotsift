# SPEC: ShotSift v0.3 — local culling app

Status: **APPROVED** (Bryan, 2026-12-09). Build agents execute §T with `build --next`.

> Read order: this file is authoritative. Per-ticket detail:
> `.agents/handoffs/2026-12-09-shotsift-v03-tickets.md`. Final evaluation by a
> *different* agent: `.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md`.
> Human summary of decisions: `PLAN.md` (v0.3 section).

## Context

ShotSift v0.2 is a LAN web app on L390, but it doesn't fit how Bryan works. Measured
on his real 24 MP samples, scoring took 3.66 s/photo (≈ 2 h for 2,000). The grid would
load ≈ 580 MB of previews. There is no RAW support. Photos must be uploaded, yet he
culls straight off the SD card. v0.3 is therefore a **local app on the laptop with the
card** (Windows + Debian), reading the card in place. The L390 server/Docker/token/deploy
code is removed; Stage I material goes to `archive/`.

Research facts (verified 2026-12-09):

- `rawpy` 0.28.0 (LibRaw) has cp313 wheels for win_amd64 and manylinux x86_64. Use
  `extract_thumb()` for the embedded JPEG and `postprocess(output_bps=16)` for TIFF.
- `pyexiv2` 2.16.1 has cp313 wheels for Windows and Linux and reads CR3/NEF/ARW/RAF/DNG
  metadata. **It is not thread-safe**, so use one instance per worker process.
- Universal fallback for bodies LibRaw doesn't know yet: scan the file for the largest
  embedded JPEG (SOI…EOI).
- Resolve 21 Photo page: CR3, NEF, RAF, RW2 and ProRAW natively. Sony ARW only on newer
  bodies. Its stars stay in the project, and XMP is not confirmed, so rating folders
  carry the cull.
- RAW test corpus: raw.pixls.us (CC0), downloaded on demand and never committed
  (LFS guard, size).
- Reference hardware: L390 i7-8565U, 4 cores / 8 threads, 15 GB.

Target layout:

```
shotsift/            core/     formats.py discover.py metadata.py preview.py vision.py scoring.py pipeline.py
                     library/  paths.py session.py cache.py moves.py
                     export/   select.py copy.py tiff.py resolve_support.py (+ data/resolve21_raw_support.toml) docs.py xmp.py
                     app/      server.py routes/ static/ (index.html, css, js/ api grid loupe compare keys browse export)
                     cli.py  __main__.py
scripts/             setup.ps1  setup.sh  fetch_raw_samples.py (+ raw_samples.toml with sha256)
tests/               unit/ integration/ e2e/ perf/ raw/ (raw = -m raw, needs fetched corpus)
archive/stage1-submission/   deck/ demo/ SUBMISSION_STATUS.md docs/*
```

Reuse rather than rewrite: `src/vision/__init__.py` (FaceDetector, laplacian_focus,
exposure_clipping, _likely_blink), `src/scoring/__init__.py` (group_bursts, score_keeper,
rate_burst_best → becomes the AI suggestion), `src/pipeline.py` (PipelineResult/summary),
`src/web/files.py` (display_name/safe_filename), `src/output.render_xmp`,
`src/web/export._unique` + `HOW_TO` text, `tests/helpers.py` photo factories, and the e2e
server fixture pattern in `tests/e2e/conftest.py`.

Non-goals: tethering or live ingest; multi-user or sharing; any network/server mode;
editing or developing beyond the TIFF fallback; video files; writing ratings into RAW
files; macOS packaging (it may work, but isn't tested); a taste model or Hailo port; a
self-contained .exe.

## §G Goals

- G1: open an SD-card folder (any camera, RAW/RAW+JPEG/JPEG) and see thumbnails in < 5 s.
- G2: 2,000 × 24 MP photos are fully scored in ≤ 5 min on L390.
- G3: cull fast in Grid / Loupe / Compare views, keyboard-first, with smooth scrolling at 2,000 photos.
- G4: AI suggests (Best of burst / Soft / Blink / Dark / Bright); nothing is rated without Bryan.
- G5: Finish moves rejects to `_rejected/` (pairs together), and it is reversible.
- G6: export keepers to a chosen folder, by min rating, as RAW / JPEG / both, in rating folders. Bodies Resolve can't open also get a 16-bit TIFF. Each export type is documented identically in the app, in the folder and in the README.
- G7: one-time setup plus a desktop launcher on Windows and Debian; the app listens only on 127.0.0.1.
- G8: tidy codebase: `shotsift/` package, Stage I material archived, server/Docker code removed.
- G9: re-culling unchanged photos reuses prior scores — no re-decode, no re-detect — and reopening a session resumes at the same photo, view, and selection.
- G10: bulk triage is keyboard-fast at 2,000 photos (range multi-select, worst-first queue), and a large export can be preflight-estimated and resumed instead of restarted.

## §C Contracts

| ID | Contract |
|---|---|
| C1 | CLI: `shotsift [--folder PATH] [--no-browser] [--port N] [--version]`. Picks a free port, opens the browser to a URL carrying the per-launch token. |
| C2 | HTTP API (JSON, all under the token): `GET /api/health`; `GET /api/browse?path=` (roots list removable drives first); `POST /api/sessions {folder}`, `GET /api/sessions[/{id}]` (status + progress phase/done/total); `GET …/photos?offset&limit`, `…/photos/{pid}/thumb\|preview`; `POST …/actions {photo_ids, action: rate\|reject\|clear, value}`, `POST …/undo`, `POST …/accept-ai`; `POST …/finish`, `POST …/restore`; `POST …/exports {dest, event_name, min_rating, kinds: raw\|jpeg\|both, resolve_mode: auto\|always\|never, xmp}`, `GET /api/exports/{eid}`, `GET /api/export-docs`. |
| C3 | Session DB: SQLite in the user data dir (`%LOCALAPPDATA%\ShotSift`, `~/.local/share/shotsift`), never on the card. Tables: sessions, photos (pair paths, metadata, scores, ai_hint, ai_best, rating NULL, rejected, moved), actions (undo log), moves. |
| C4 | Export layout: `<dest>/<event>/<N stars\|Rejected>/<files>`, plus `_resolve_tiff/` mirrored per rating, `SHOTSIFT-EXPORT.txt` and `manifest.csv` (file, kind, rating, ai_hint, capture time, camera, resolve_supported). |
| C5 | Reject layout: `<source dir>/_rejected/<files>` plus `_rejected/SHOTSIFT-REJECTED.txt` listing original paths. |
| C6 | Keys: `1`–`5` rate, `0`/`X` reject, `U` clear, arrows move, `G`/`L`/`C` switch views, `Space` loupe, `Z` 100 % zoom, `A` toggles auto-advance, `Ctrl+Z` undo, `?` shows the cheat sheet. |
| C7 | Export estimate: `GET /api/export-estimate?session_id&min_rating&kinds&resolve_mode` -> `{photos, files_by_kind, source_bytes, tiff_count, tiff_estimated_bytes}` using the same selection rules as the real export (V19). |
| C8 | Session UI state: `POST /api/sessions/{id}/state {current_pid, view, selected_pids}`; `GET /api/sessions/{id}` echoes `current_pid`, `view`, `selected_pids` (V16). |
| C9 | Undo history: `GET /api/sessions/{id}/actions/history` (batches newest-first with action, count, time), `POST /api/sessions/{id}/redo`. A new action clears the redo stack (V21). |
| C10 | Cache admin: `GET /api/cache/stats` -> per-kind `{files, bytes}` for thumbs/previews; `POST /api/cache/clear {kind: thumbs\|previews\|all}` (V22). |
| C11 | Photo ordering: `GET …/photos` gains `sort=capture\|keeper_asc\|keeper_desc` (default capture = current pid order); ties break by pid ascending; composes with existing hint/min_rating filters (V18). |

## §I Invariants

- V1: originals are never modified or deleted. Only Finish/Restore move them; export only copies.
- V2: a RAW+JPEG pair (same dir, same stem, case-insensitive) is one photo and moves together.
- V3: every file with a known image/RAW extension is listed. If no preview can be made, it shows "no preview"; it is never dropped.
- V4: the server binds 127.0.0.1 only, rejects a wrong Host header (DNS rebinding) and requires the per-launch token on every API call (CSRF from other sites).
- V5: export never overwrites (a suffix is added instead), verifies each copy by size, and reports failures per file.
- V6: AI never sets `rating`; only a user action or the explicit "Accept AI picks" does.
- V7: ratings survive restarts and are re-attached when the same folder is reopened.
- V8: at most ~300 grid cards exist in the DOM at any time, regardless of photo count.
- V9: in-app export docs, `SHOTSIFT-EXPORT.txt` and the README "Exports" section come from one source (test compares them).
- V10: with `resolve_mode=auto`, every exported RAW whose body is unsupported or unknown in the support table also gets a 16-bit TIFF (camera WB, no auto-bright, Rec.709/sRGB primaries to match Resolve's default timeline).
- V11: paths work on Windows (drive letters, UNC, long paths) and Linux. CI runs the suite on both.
- V12: untrusted file and folder names are rendered as text only.
- V13: perf on L390: 2,000 × 24 MP scored in ≤ 5 min; first thumbnails in ≤ 5 s.
- V14: a RAW LibRaw cannot decode (e.g. Nikon HE on LibRaw 0.22.2) still lists and previews via its embedded thumb (V3), and its export records a per-file TIFF failure instead of silently succeeding or dropping the file (V5).
- V15: scores are reused across sessions for a file whose (path, size, mtime) is unchanged; any change to those three fields forces a rescore. Cached scores are indistinguishable from fresh ones (same ai_hint/ai_best/burst inputs).
- V16: reopening a session (including after an app restart) restores the last current photo, view, and multi-selection persisted via C8.
- V17: a bulk action applies the user's explicit rating/reject/clear to every selected photo as ONE undo batch; bulk paths never set ratings except the user's own action or Accept AI picks (V6).
- V18: queue ordering is deterministic: `keeper_asc`/`keeper_desc` sort by keeper_score with pid-ascending tie-break, and loupe/compare follow the same order the grid shows.
- V19: the export estimate (C7) uses the identical selection and Resolve-support decisions as the export itself: file counts by kind, summed source bytes, TIFF count, and estimated TIFF bytes all match what the subsequent export produces.
- V20: re-running an interrupted export into the same dest/event skips files recorded as copied-and-verified in the export state, and the final tree including manifest.csv is identical to an uninterrupted run. Foreign pre-existing files are still never overwritten (V5).
- V21: undo/redo walk the action-batch history (C9) step by step; any new action clears the redo stack. History reflects only user actions and accept-ai.
- V22: cache clear deletes only derivative files under the cache dir (thumbs/previews), never originals or the session DB; reported stats bytes equal the actual on-disk sizes of those dirs.
- V23: preview prefetch (loupe/grid neighbours) never breaks V8: at most ~300 grid cards exist in the DOM, prefetched previews live only in the browser HTTP cache, and prefetch is bounded (neighbours within a small fixed window).

Risks → mitigations: a new body unknown to LibRaw → embedded-JPEG scan fallback (V3),
plus weekly corpus CI; pyexiv2 isn't thread-safe → one per worker process; SD card
write-locked or FAT/exFAT → Finish detects read-only and explains, never half-moves
(rolls back); Resolve support table inaccurate → `auto` treats unknown as unsupported
(gets a TIFF), `always`/`never` overrides in the export panel; TIFF exports large/slow →
per-file progress plus a size estimate before export starts; other local websites hitting
localhost → token + Host check (V4).

## §T Tasks

| ID | Task | Files | Acceptance | Status |
|---|---|---|---|---|
| T1 | Reorganise into the `shotsift/` package; archive Stage I; remove Docker/compose/deploy/auth/upload | shotsift/**, archive/**, tests/** | `pytest` green; no `src/`, Dockerfile, compose, deploy.sh | done |
| T2 | Formats, discovery (DCIM recursion, skip `_rejected`/hidden), RAW+JPEG pairing | shotsift/core/formats.py, shotsift/core/discover.py | unit tests for V2, V3, Windows-style paths | done |
| T3 | Metadata via pyexiv2 per process + Pillow fallback + mtime/sequence fallback | shotsift/core/metadata.py | `-m raw` reads capture time, subsec, make/model on corpus | done |
| T4 | Preview extraction: JPEG draft decode, rawpy thumb, embedded-JPEG scan fallback, EXIF orientation | shotsift/core/preview.py | `-m raw` gives a preview for 100 % of the corpus; unit tests for the scanner | done |
| T5 | RAW corpus fetcher (raw.pixls.us, sha256 manifest): Canon CR2/CR3 incl. C-RAW; Sony ARW incl. compressed; Nikon NEF incl. HE; Fuji compressed RAF; iPhone ProRAW; Android and DJI DNG | scripts/fetch_raw_samples.py, scripts/raw_samples.toml | fetch is idempotent; checksums verified | done |
| T6 | Fast pipeline: ≤ 1,280 px vision, ProcessPool (cores − 1), progress callback; real-size perf fixtures | shotsift/core/pipeline.py, shotsift/core/vision.py, tests/perf | V13 on L390 | done |
| T7 | Burst fallback when capture time is missing: dHash similarity + file-sequence adjacency | shotsift/core/scoring.py | the 10 samples are no longer all singletons or all "Best"; unit tests | done |
| T8 | Session store + thumbnail/preview cache (400 px / 2,048 px, keyed by path + size + mtime) | shotsift/library/session.py, shotsift/library/cache.py, shotsift/library/paths.py | V7 test; cache invalidates on change | done |
| T9 | Local server + CLI: free port, browser open, Host check, token, folder browser with removable drives | shotsift/app/server.py, shotsift/cli.py, shotsift/app/routes/browse.py | V4 tests; launch smoke test | done |
| T10 | Sessions API: background scan/score with progress, paged photos, thumb/preview | shotsift/app/routes/sessions.py | integration: open a fixture folder, progress reaches done | done |
| T11 | Actions API: rate/reject/clear (multi-select), undo log, accept-ai, AI hints | shotsift/app/routes/actions.py | V6 test; undo round-trip | done |
| T12 | UI shell: folder picker, recent sessions, scan progress, event name | shotsift/app/static/** | e2e: pick folder → progress → grid | done |
| T13 | Virtualised grid view + keyboard | shotsift/app/static/js/grid.js, shotsift/app/static/js/keys.js | V8; e2e with 2,000 synthetic photos | done |
| T14 | Loupe view: filmstrip, 100 % zoom, auto-advance | shotsift/app/static/js/loupe.js | e2e key flow | done |
| T15 | Compare view for bursts | shotsift/app/static/js/compare.js | e2e: pick a winner | done |
| T16 | AI suggestion UX: hint chips, filters, Accept AI picks, `?` cheat sheet | shotsift/app/static/** | e2e; V6 in the UI | done |
| T17 | Finish/Restore backend + confirmation UI (pairs together, name clashes, read-only card error) | shotsift/library/moves.py, shotsift/app/routes/finish.py | V1, V2 tests; restore is idempotent | done |
| T18 | Export engine: selection, copy with progress, verify, no-overwrite, manifest | shotsift/export/select.py, shotsift/export/copy.py, shotsift/app/routes/exports.py | V5 tests; layout matches C4 | done |
| T19 | Resolve 21 support table (cite Blackmagic list) + 16-bit TIFF fallback | shotsift/export/resolve_support.py, shotsift/export/tiff.py, shotsift/export/data/resolve21_raw_support.toml | V10; `-m raw` TIFF opens and is 16-bit | done |
| T20 | Single-source export docs: in-app panel, folder README, README section; optional XMP | shotsift/export/docs.py, shotsift/export/xmp.py, README.md | V9 test | done |
| T21 | Setup + launcher: `setup.ps1` (venv, Start-menu/desktop shortcut), `setup.sh` (venv, `.desktop`) | scripts/setup.ps1, scripts/setup.sh | a fresh-clone run works on Windows CI and L390 | done |
| T22 | CI: ubuntu + windows matrix; e2e on Linux; weekly `-m raw` job with cached corpus; drop the container job | .github/workflows/ci.yml | CI green on both OSes | done |
| T23 | Final QA: screenshots with real samples, 2,000-photo perf run, docs pass; stop and remove the L390 `shotsift` container and images | — | evidence in the PLAN red/green log; `docker ps` shows no shotsift | done |
| T24 | Acceptance harness: `scripts/acceptance.py` runs every automated check in the acceptance protocol and writes `reports/acceptance-<date>-<os>.md` (+ JSON) | scripts/acceptance.py, tests/** | the harness runs on L390 and Windows CI and produces the report; exits non-zero on any FAIL | done |
| T25 | Score cache: persist per-file scores keyed by (path, size, mtime) in the user data dir; pipeline consults it before decode/detect | shotsift/library/score_cache.py, shotsift/core/pipeline.py, tests/** | V15 tests: unchanged file → no decode/detect (spy), changed size/mtime → rescored; second scan of same folder is near-instant | pending |
| T26 | True resume: persist current photo, view, and multi-selection per session (C8) | shotsift/library/session.py, shotsift/app/routes/sessions.py, shotsift/app/static/js/app.js | V16 integration+e2e: set state, restart store/server, reopen → same photo/view/selection | pending |
| T27 | Range multi-select in grid: shift-click range, keyboard extend, bulk rate/reject/clear as one undo batch | shotsift/app/static/js/grid.js, shotsift/app/static/js/keys.js, shotsift/app/static/js/app.js | V17 e2e: select range → rate 4★ → all rated → one Ctrl+Z restores all; V6 holds | pending |
| T28 | Review queue: sort modes (capture / keeper_asc / keeper_desc, C11) + hint-filter presets; loupe/compare follow queue order | shotsift/app/routes/sessions.py, shotsift/app/static/js/grid.js, shotsift/app/static/js/loupe.js, shotsift/app/static/js/compare.js | V18 tests: deterministic order with ties; e2e: worst-first queue shows lowest keeper first, loupe steps in queue order | pending |
| T29 | Export preflight estimate endpoint + panel (counts, bytes, TIFF count/estimate) before starting | shotsift/export/copy.py, shotsift/app/routes/exports.py, shotsift/app/static/js/export.js | V19 test: estimate equals actual export selection/counts/bytes on fixtures; panel shows it live | pending |
| T30 | Resumable export: per-file state recorded as copies verify; rerun skips verified files, regenerates identical manifest | shotsift/export/copy.py, shotsift/app/routes/exports.py, tests/** | V20 test: inject failure mid-export → rerun → final tree+manifest identical to uninterrupted run; foreign clash still suffixes (V5) | pending |
| T31 | Undo history panel + redo (C9) | shotsift/library/session.py, shotsift/app/routes/actions.py, shotsift/app/static/js/app.js | V21 tests: history lists batches, undo/redo walk, new action clears redo; e2e panel flow | pending |
| T32 | Cache management: stats + clear per kind (C10) in a Settings section | shotsift/library/cache.py, shotsift/app/routes/cache.py, shotsift/app/static/index.html | V22 tests: stats bytes match disk; clear removes only derivatives, DB+originals intact | pending |
| T33 | Preview prefetch: bounded neighbour prefetch around loupe current and grid viewport | shotsift/app/static/js/loupe.js, shotsift/app/static/js/grid.js | e2e: network log shows ±N preview prefetches; V8 DOM card cap still holds with 2,000 photos | pending |

## §B Bugs (backprop)

Filed via `backprop` after root-cause confirmation. Defects found by the evaluator
(see `.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md`) land here, each with a
new invariant in §I. None filed yet.

| ID | Bug | Root cause | New invariant |
|---|---|---|---|
| B1 | Nikon Z9 HE (.NEF) TIFF development fails: LibRaw identifies the file but postprocess raises "Unsupported file format" (verified 2026-12-09 on the raw.pixls.us Z9 HE sample; preview thumb still extracts) | LibRaw 0.22.2 (rawpy 0.28.0) does not decode Nikon High-Efficiency NEF | V14 |
