# SPEC: ShotSift v0.3 — local culling app

Status: **APPROVED** (Bryan, 2026-12-09). Build agents execute §T with `build --next`.
Audit hardening batch T34–T53 **BUILT 2026-12-11** (commits `96f72ff`..`2b22523`,
builder-run `scripts/acceptance.py` verdict PASS; independent evaluator VG1 still open):
twenty findings from the 2026-12-11 whole-repo ponytail audit, mapped 1:1 to
T34–T53, invariants V24–V38, bugs B2–B8. Detail + execution order:
`.agents/handoffs/2026-12-11-audit-spec-plan.md`.

> Read order: this file is authoritative. Per-ticket detail:
> `.agents/handoffs/2026-12-09-shotsift-v03-tickets.md` (T1–T24),
> `.agents/handoffs/2026-12-11-audit-spec-plan.md` (T34–T53). Final evaluation by a
> *different* agent: `.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md`.
> Human summary of decisions: `PLAN.md` (v0.3 section + audit-hardening section).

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
- G11: failure paths are as safe as the happy path: a failed copy, move, scan, or resume never corrupts, overwrites, or silently mis-reports files (audit batch T34–T53, V24–V38).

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
- V24: a resumed export file is skipped only when its recorded destination, rating folder, and size all match what the current plan would produce; a TIFF resumes only when the file on disk matches the recorded TIFF size (never the RAW size). A rating change between runs therefore re-files the photo instead of leaving it in the old folder while the manifest claims the new one (T34).
- V25: a failed copy or TIFF leaves no output file behind: the half-made destination is removed before the failure is recorded, and no partial file ever sits unlisted in a rating folder (T35, strengthens V5).
- V26: a bulk action is atomic and idempotent: the action and value are validated before any row is written or deleted, duplicate pids in one batch count once, a failed batch changes nothing (redo history included), and undo applies a batch newest-first so every photo returns to its pre-batch rating/rejected state (T36, strengthens V17/V21).
- V27: one unscorable photo never fails a scan: per-photo scoring errors become `preview_ok=False` records (still listed, V3) and the remaining photos are scored, cached, and saved (T37).
- V28: opening a folder always re-discovers it (score-cache hits make this cheap): new files appear, vanished files' rows are pruned (with their actions/moves rows and any persisted selection/current pointers to them), and a photo id stays stable when a RAW+JPEG pair gains or loses a half. Existing pre-T38 databases are wiped fresh on first rescan under the new pid format (Bryan, 2026-12-11: no migration — ratings in old-format rows are discarded, the score cache is unaffected). At most one scan per session runs at a time (T38, strengthens V7/V15).
- V29: `moved` and `restored` are only ever recorded for files that actually moved: a missing source or destination is reported as a per-file error and stays pending/retryable, never silently marked done (T39, strengthens V1).
- V30: at most one Finish and one export write to a given destination at a time; a concurrent request is rejected (409) instead of racing output names, and the UI disables the triggering button while a job runs (T40, strengthens V1/V5).
- V31: the loupe filmstrip is windowed like the grid: at most ~61 thumbnail elements exist in the DOM regardless of photo count, rebuilt only when the current photo leaves the window (T41, extends V8/V23 to the loupe).
- V32: a burst has a bounded span and Compare a bounded DOM: bursts split when their total time span exceeds the cap, and Compare loads previews lazily/windowed instead of one full preview per burst member (T42).
- V33: previews are upright for every format: the stored EXIF orientation is applied in the JPEG, RAW-thumb, embedded-scan, and develop branches alike, and orientation is part of the derivative cache key (T43, extends V3).
- V34: metadata keeps make/model even when no capture datetime exists (the lower rungs fill datetime from mtime); a RAW with a camera identity but no datetime never loses its `camera_key` (T44).
- V35: the Blink hint requires most detected faces to be closed and each judged face to be large enough to judge; one blinking face in a group, or a tiny smooth face, never marks the whole photo Blink (T45).
- V36: bookkeeping writes are batched: scan progress, score-cache puts, and export-state writes commit O(1) times per batch rather than once per photo/file, with no change to the data they record (T46).
- V37: derivative cache entries are written atomically (temp file + rename, the export-state pattern) and keyed by size + `mtime_ns`, so concurrent readers never see a torn JPEG and a same-second same-size replacement never serves a stale thumb (T47, strengthens T8/V15 keying).
- V38: the per-launch token is exchanged once at bootstrap for an HttpOnly cookie; mutating API calls require the header or cookie (a token in the query string alone is not enough for POST), thumbnail/preview URLs rely on the cookie instead of carrying `?t=`, and no token is kept in `sessionStorage` (T50, strengthens V4).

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
| T25 | Score cache: persist per-file scores keyed by (path, size, mtime) in the user data dir; pipeline consults it before decode/detect | shotsift/library/score_cache.py, shotsift/core/pipeline.py, tests/** | V15 tests: unchanged file → no decode/detect (spy), changed size/mtime → rescored; second scan of same folder is near-instant | done25
| T26 | True resume: persist current photo, view, and multi-selection per session (C8) | shotsift/library/session.py, shotsift/app/routes/sessions.py, shotsift/app/static/js/app.js | V16 integration+e2e: set state, restart store/server, reopen → same photo/view/selection | done26
| T27 | Range multi-select in grid: shift-click range, keyboard extend, bulk rate/reject/clear as one undo batch | shotsift/app/static/js/grid.js, shotsift/app/static/js/keys.js, shotsift/app/static/js/app.js | V17 e2e: select range → rate 4★ → all rated → one Ctrl+Z restores all; V6 holds | done27
| T28 | Review queue: sort modes (capture / keeper_asc / keeper_desc, C11) + hint-filter presets; loupe/compare follow queue order | shotsift/app/routes/sessions.py, shotsift/app/static/js/grid.js, shotsift/app/static/js/loupe.js, shotsift/app/static/js/compare.js | V18 tests: deterministic order with ties; e2e: worst-first queue shows lowest keeper first, loupe steps in queue order | done28
| T29 | Export preflight estimate endpoint + panel (counts, bytes, TIFF count/estimate) before starting | shotsift/export/copy.py, shotsift/app/routes/exports.py, shotsift/app/static/js/export.js | V19 test: estimate equals actual export selection/counts/bytes on fixtures; panel shows it live | done29
| T30 | Resumable export: per-file state recorded as copies verify; rerun skips verified files, regenerates identical manifest | shotsift/export/copy.py, shotsift/app/routes/exports.py, tests/** | V20 test: inject failure mid-export → rerun → final tree+manifest identical to uninterrupted run; foreign clash still suffixes (V5) | done30
| T31 | Undo history panel + redo (C9) | shotsift/library/session.py, shotsift/app/routes/actions.py, shotsift/app/static/js/app.js | V21 tests: history lists batches, undo/redo walk, new action clears redo; e2e panel flow | done31
| T32 | Cache management: stats + clear per kind (C10) in a Settings section | shotsift/library/cache.py, shotsift/app/routes/cache.py, shotsift/app/static/index.html | V22 tests: stats bytes match disk; clear removes only derivatives, DB+originals intact | done32
| T33 | Preview prefetch: bounded neighbour prefetch around loupe current and grid viewport | shotsift/app/static/js/loupe.js, shotsift/app/static/js/grid.js | e2e: network log shows ±N preview prefetches; V8 DOM card cap still holds with 2,000 photos | done33
| T34 | Audit 1 (B2): resumable export verifies recorded size + folder; rating change re-files instead of misreporting | shotsift/export/copy.py | V24 tests: truncated TIFF is regenerated (not resumed); 5★→3★ rerun files the photo under 3 stars and the manifest matches the tree | done |
| T35 | Audit 2 (B3): failed copy/TIFF deletes its half-made output before recording the failure | shotsift/export/copy.py | V25 tests: size-mismatch copy and failing TIFF leave no file in the rating/`_resolve_tiff` folders; rerun produces exactly one good file | done |
| T36 | Audit 3 (B4): bulk action atomicity — validate before mutating, dedupe pids, undo newest-first | shotsift/library/session.py | V26 tests: invalid value leaves photos + redo history untouched; `[pid,pid]` rate then one undo restores the pre-batch state; existing V17/V21 tests green | done |
| T37 | Audit 4 (B5): one bad photo yields a `preview_ok=False` record instead of aborting the scan | shotsift/core/pipeline.py, shotsift/app/server.py | V27 tests: a photo forced to raise mid-pool and sequentially still completes the scan; all other scores saved; progress reaches done | done |
| T38 | Audit 5 (B6): reopen always re-discovers (prune gone, add new), one scan per session, stable pid; pre-T38 DBs wiped fresh (no migration, Bryan 2026-12-11) | shotsift/app/routes/sessions.py, shotsift/app/server.py, shotsift/core/discover.py, shotsift/library/session.py | V28 tests: files added/removed between opens appear/vanish with ratings intact; RAW deleted keeps rating via stable pid; second concurrent open starts no second scan; old-format rows are pruned cleanly (photos/actions/moves/state) on first rescan | done |
| T39 | Audit 6 (B7): Finish/Restore report missing files as errors; moved/restored flags only on real moves | shotsift/library/moves.py | V29 tests: finish with missing pair half reports it and does not mark moved; restore with missing dest stays pending and retryable; happy-path round-trip tests green | done |
| T40 | Audit 7 (B8): single Finish/export job per destination (server 409 + UI disable) | shotsift/app/routes/exports.py, shotsift/app/routes/finish.py, shotsift/library/moves.py, shotsift/export/copy.py, shotsift/app/static/js/app.js, shotsift/app/static/js/export.js | V30 tests: parallel export POSTs to same dest and parallel Finish calls — second is 409, sentinel files byte-identical, no overwrite on Linux or Windows | done |
| T41 | Audit 8: windowed loupe filmstrip (~±30 around current) | shotsift/app/static/js/loupe.js | V31 e2e: with 2,000 photos the loupe DOM holds ≤~61 thumbnails after several arrow moves; filmstrip click still jumps correctly | done |
| T42 | Audit 9: burst span cap + lazy/windowed Compare previews | shotsift/core/scoring.py, shotsift/app/static/js/compare.js | V32 tests: frames every 2s for 30 min split into multiple bursts; e2e Compare on a large burst issues bounded preview requests | done |
| T43 | Audit 10: apply stored orientation in all preview branches; orientation in cache key | shotsift/core/preview.py, shotsift/core/pipeline.py, shotsift/library/cache.py, shotsift/app/routes/sessions.py | V33 tests: portrait RAW fixture (orientation 6) previews upright in scoring and derivatives; JPEG transpose test stays green; cache key differs by orientation | done |
| T44 | Audit 11: keep pyexiv2 make/model when datetime is missing; lower rungs fill the rest | shotsift/core/metadata.py | V34 tests: mocked pyexiv2 with make/model but no datetime on a `.CR3` path returns camera_key intact with mtime-filled capture | done |
| T45 | Audit 12: Blink only when most judgeable faces are closed | shotsift/core/pipeline.py, shotsift/core/vision.py, shotsift/core/scoring.py | V35 tests: multi-face case with one closed eye is not Blink; tiny-face case is not Blink; single-face blink still hints Blink; fixture photo exercised | done |
| T46 | Audit 13: batch progress, score-cache, and export-state writes (no per-item commits/rewrites) | shotsift/library/session.py, shotsift/library/score_cache.py, shotsift/core/pipeline.py, shotsift/export/copy.py | V36 tests: progress writes throttled (counted), score cache batch-commits, export state flushes every N files + at end; V20 resume tests still green; counted state-write volume for 200 files down ≥100× | done |
| T47 | Audit 14: atomic derivative-cache writes (temp + rename) and `mtime_ns` cache key | shotsift/library/cache.py | V37 tests: concurrent `get()` never observes a partial file; same-size same-second replacement regenerates; stats/clear still agree with disk (V22) | done |
| T48 | Audit 15: linear burst partitioning (no `s not in timed` quadratic scan) | shotsift/core/scoring.py | Grouping results identical on existing burst tests; measured 2,000-frame grouping < 0.2 s (was ~2.0 s) | done |
| T49 | Audit 16: load the Resolve support table once, reuse the plan's supported flag | shotsift/export/resolve_support.py, shotsift/export/copy.py | Table file opened once per process (counted in test); estimate/export decisions unchanged (V19 tests green) | done |
| T50 | Audit 17: token bootstrap → HttpOnly cookie; POST requires header/cookie, not `?t=`; drop sessionStorage token | shotsift/app/server.py, shotsift/app/static/js/api.js, shotsift/cli.py | V38 tests: bootstrap sets cookie; POST with query token only → 401; img URLs carry no token; stale-token tab recovers via fresh bootstrap; V4 Host/token tests updated and green | done |
| T51 | Audit 18: quote the `--folder` launch URL; keep the bound socket (or retry ports) instead of the free-port race | shotsift/cli.py | Launch with a folder containing spaces/`#`/`&` opens the right folder; an occupied preferred port fails clearly or falls through to a free one, per the documented behaviour | done |
| T52 | Audit 19: delete verified-dead code (burst_of, rate_burst_best, test-only pair_key/is_known_image, select.py shim, FaceResult.focus_score, MetadataReader._local, void-el import) | shotsift/core/scoring.py, shotsift/core/formats.py, shotsift/core/vision.py, shotsift/core/metadata.py, shotsift/export/select.py, shotsift/app/static/js/export.js, tests/unit/test_formats_discover.py | Whole-tree grep (incl. tests/scripts/config) shows no callers; suite + coverage gate green with the dead tests removed | done |
| T53 | Audit 20: merge duplicate helpers (unique-name, batch-apply loop, JPEG decode, shift-select) and single-source the dependency list + `.env.example` | shotsift/library/moves.py, shotsift/export/copy.py, shotsift/library/session.py, shotsift/core/preview.py, shotsift/app/static/js/app.js, pyproject.toml, requirements.txt, .env.example | One `_unique`, one batch-apply path, one decode path, one shift-select helper; dependencies in exactly one file and setup/CI still install cleanly; `.env.example` lists only variables the code reads; full suite green | done |

### Release tranche — deck polish and release gate (T54–T61)

**Status: planned; docs only.** This tranche adds no API, storage, dependency, cloud
service, analytics, or secret. Deck presentation state is client-only; the local app
continues to bind to `127.0.0.1` under V4/V38. Each new automated check names its
ticket (`test_t54_…` etc.); manual evidence is recorded against the ticket in the
acceptance report, never with token-bearing URLs or private card paths.

Additional release invariants:

- V39: presentation controls never issue API calls or change ratings, selection, Finish,
  Restore, Export, C6 key meanings, V8's grid cap, or V31's filmstrip cap. A collapsed
  rail has no reachable descendants; its toggle remains reachable and reports state.
- V40: the visual demo is static and isolated: no `/api` requests, no local-app module
  imports, token, card path, upload, analytics, or customer image data. Any Vercel use
  is only this static artifact, never the local app or a proxy for it.
- V41: release verification never moves a non-sacrificial card file. Token values are
  redacted from browser/CI evidence; push and deploy require their own explicit release
  decision after the independent audit.

| ID | Scope and files | Acceptance | Invariants | Verification / requirement trace |
|---|---|---|---|---|
| T54 | Screenshot-led visual hill-climb at 1400×900 and 390×844: `shotsift/app/static/{index.html,css/app.css,js/app.js}`, `tests/e2e/test_browser_journeys.py`, `reports/screenshots/`, `.github/workflows/ci.yml`. | Capture deterministic Grid, Loupe, Compare, safety-sheet, and export views at both widths before and after each accepted polish iteration; fix only observed readability, hierarchy, clipping, focus, or overflow defects. Narrow view has no horizontal overflow; desktop retains a usable canvas. | V8, V31, V39. | `test_t54_visual_hillclimb_*` opens the normal fixture, captures named desktop/narrow artifacts and asserts deck/overflow/card/filmstrip bounds. Human review compares paired images and records the finding and disposition; CI uploads artifacts. |
| T55 | User-controlled accessible collapse for the left `#rail` and right `#inspector`: `index.html`, `css/app.css`, `js/app.js`, `js/keys.js`, `tests/e2e/test_browser_journeys.py`, `tests/unit/test_frontend_markup.py`. | Give each rail a labelled button with `aria-controls`/accurate `aria-expanded`; it works with pointer, Enter, and Space; collapse removes hidden descendants from tab order and restores focus predictably. Default remains expanded and narrow layout remains usable. Add **no** single-key shortcut or changed C6 binding. | C6, V8, V31, V39. | `test_t55_*` exercises both rails at both widths, keyboard focus and all C6 keys while toggles are present; markup test locks unique IDs and ARIA wiring. |
| T56 | Lights Out / chrome-dim mode: `index.html`, `css/app.css`, `js/app.js`, `tests/e2e/test_browser_journeys.py`, `tests/unit/test_frontend_markup.py`. | One labelled, user-operated control dims non-canvas chrome without hiding the active image, current focus, controls, error/status, modal safety sheet, or focus outline; toggle is reversible and defaults off. It is visual only and introduces no API/persistence/configuration. | C6, V4, V8, V31, V39. | `test_t56_*` checks default, on/off state, contrast/focus-visible selectors and unchanged Grid/Loupe/Compare keyboard flow at both widths; screenshot pair is part of T54 evidence. |
| T57 | Metadata overlay toggle for the active Loupe/Compare photo: `index.html`, `css/app.css`, `js/app.js`, `js/{loupe,compare}.js`, `tests/e2e/test_browser_journeys.py`, `tests/unit/test_frontend_markup.py`. | Default off; a labelled toggle shows the existing current-photo metadata as an overlay without duplicating a source of truth, obscuring essential controls, or changing the inspector. It updates when focus/compare highlight changes and is hidden/inert when off or the view cannot show it. | C6, V8, V31, V39. | `test_t57_*` switches photos and views, asserts overlay content follows the current photo and keyboard actions still rate/navigate; markup test locks accessible control/region IDs. |
| T58 | Compact command palette decision gate — **deferred and disabled by default; no app files change unless the threshold is met.** Files now: `SPEC.md`, T54 evidence and acceptance report; contingent files: `index.html`, `css/app.css`, `js/app.js`, `js/keys.js`, existing e2e/markup tests. | Do not implement a palette merely for parity. Implement only after two recorded, reproducible observations (one desktop, one narrow, using the normal fixture) show at least three frequent user commands cannot be found or completed via visible controls/C6 within 10 seconds, and a smaller label/layout/control fix has been rejected in the T54 review. If triggered, it is a compact, labelled modal, opens only from an explicit button (no C6 interception), is off/absent otherwise, has focus trap/escape/return focus, and invokes existing handlers only. | C6, V4, V8, V31, V39. | Release audit verifies the threshold record; absent it, asserts no palette control, listener, dependency, or network path exists. If triggered, `test_t58_*` traces open/search/execute/close and every C6 regression. |
| T59 | Distinct static visual demo page: `demo/index.html`, `demo/demo.css` (and only static demo assets), `tests/unit/test_visual_demo_markup.py`, optional screenshot fixture/CI artifact. It is not served from `/static/` and does not import the local app. | Page visibly states “visual demo — non-functional”; it contains no folder picker, action controls, API call, token, local-app script/module, card path, or real customer image. It may show synthetic placeholders only and is separately addressable from the local app. | V4, V38, V40. | Static test checks wording, isolation, and banned `/api`/app-module/token strings; browser test fails on any request outside demo assets. T54 produces desktop/narrow screenshots of it separately. |
| T60 | Windows temporary-clone `setup.ps1` and browser smoke (T14/T21): `scripts/windows_setup_smoke.ps1`, `scripts/setup.ps1`, `.github/workflows/ci.yml`, and only necessary test helpers. | On `windows-latest`, clone the checked revision into `%RUNNER_TEMP%`, create a disposable card fixture, run `setup.ps1`, launch the generated launcher with `--no-browser`, and use headless installed Edge with a fresh profile to load the local landing/Loupe path. Assert a page is rendered and local health is reachable without logging its token. In `finally`, stop child processes and remove clone, card, data/cache/profile/logs and only shortcuts whose target is the temporary clone. | C6, V4, V11, V38, V41. | CI names this T60 step separately from Linux e2e and uploads redacted failure diagnostics only. A PowerShell self-check proves cleanup and leaves the checkout and any non-test shortcut untouched. |
| T61 | Independent final audit and release decision: clean clone plus `scripts/acceptance.py`, `.github/workflows/ci.yml`, `README.md`, `reports/`, and (only if approved) Vercel configuration/static-demo artifact. | A reviewer who did not implement the tranche reviews the diff and T54–T60 trace, runs the full automated gate on clean Linux and Windows, and records PASS/FAIL plus unresolved risks. Only after PASS may the release owner explicitly push the reviewed SHA and require GitHub lint, both OS test jobs, e2e, perf, and applicable RAW job green. Make and record a Vercel decision: default is no deploy; if retained, it hosts only the V40 demo/static preview. Finally, run a real removable-SD workflow with disposable files: scan/cull, verify ratings/navigation, Finish then Restore, export locally, and import the export into Resolve 21 (including TIFF fallback where applicable). | V1–V5, V8, V10–V11, V31, V38, V40–V41. | Independent report links commands, commit SHA, CI run, screenshots, Vercel decision, and manual SD/Resolve results. No push, deploy, card mutation, or Resolve claim is made before this ticket is executed. |

## §B Bugs (backprop)

Filed via `backprop` after root-cause confirmation. Defects found by the evaluator
(see `.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md`) land here, each with a
new invariant in §I. None filed yet.

| ID | Bug | Root cause | New invariant |
|---|---|---|---|
| B1 | Nikon Z9 HE (.NEF) TIFF development fails: LibRaw identifies the file but postprocess raises "Unsupported file format" (verified 2026-12-09 on the raw.pixls.us Z9 HE sample; preview thumb still extracts) | LibRaw 0.22.2 (rawpy 0.28.0) does not decode Nikon High-Efficiency NEF | V14 |
| B2 | Resumed export accepts a truncated TIFF as good and files a re-rated photo in its old folder while the manifest claims the new one (audit 2026-12-11, reproduced) | TIFF resume falls back to existence-only; resume key ignores rating folder (copy.py:181-243) | V24 (T34) |
| B3 | Failed export copy/TIFF leaves the half-made file in the rating folder; rerun adds a `-2` twin beside the broken original (audit 2026-12-11, reproduced) | Failure path records the error but never removes the destination it created (copy.py:204-211) | V25 (T35) |
| B4 | Duplicate pid in one bulk action survives undo; an invalid rate value deletes the redo stack before raising (audit 2026-12-11, reproduced) | Undo replays prev-state oldest-first; redo rows are deleted before validation with no rollback (session.py:290-354) | V26 (T36) |
| B5 | One photo that raises in scoring aborts the whole scan; all scores and cache writes are lost (audit 2026-12-11, reproduced) | `_score_one` has no per-photo guard; pool failure discards finished results; save happens once at the end (pipeline.py:39-175) | V27 (T37) |
| B6 | A `done` session never re-discovers its folder (new files invisible, gone files linger); double-open starts duplicate scans; pid changes when a pair loses its RAW half, orphaning the rating (audit 2026-12-11) | Open handler gates on `status == done`; no running-scan guard; pid is the first filename alphabetically; upsert never prunes (sessions.py:36-41, discover.py:69-72) | V28 (T38) |
| B7 | Finish marks photos moved when their files are already missing; Restore marks missing destinations restored while `moved` stays true (audit 2026-12-11) | Missing files are skipped, then flags are set unconditionally (moves.py:42-53, 82-92) | V29 (T39) |
| B8 | Two concurrent Finish/export jobs race output names and can overwrite each other's files (audit 2026-12-11) | Check-then-write name picking with per-job state only; no server lock; UI buttons stay enabled (moves.py:18-49, copy.py:98-212) | V30 (T40) |
