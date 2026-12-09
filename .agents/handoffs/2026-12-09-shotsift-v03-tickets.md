# ShotSift v0.3 — build tickets T1–T24

> Read order: `SPEC.md` (repo root) is authoritative — §G goals, §C contracts,
> §I invariants (V1–V13), §T task table. This file expands §T into one session
> per ticket. Final evaluation (a different agent) follows
> `.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md`.

Rules for every ticket: test-first (red → green, logged in `PLAN.md`); update
`.agents/STATE.md` with the commit; mark the §T status cell `done` in SPEC.md only
after verification; never hand-transcribe numbers — read them back.

**Decisions baked in (Bryan, 2026-12-09):** local app on the laptop with the card
(Windows + Debian), reading in place; RAW / RAW+JPEG / JPEG, **all camera models**;
grid/loupe/compare, AI suggests only; Finish moves rejects to `_rejected/`; export to a
picked folder for DaVinci Resolve 21, with a 16-bit TIFF for bodies Resolve can't open;
test bodies Canon first, then Sony, Nikon, Fuji, phone/drone DNG. Bryan supplies real
Canon RAW files in `tests/fixtures/raw/local/` (optional, gitignored) when he can.

---

## T1 — Reorganise into the `shotsift/` package; archive Stage I; strip server/Docker

- **Depends on:** — (start here)
- **Files:** `shotsift/**` (new package skeleton: `core/ library/ export/ app/ cli.py __main__.py`), `archive/stage1-submission/**`, `tests/**`, `pyproject.toml`, `requirements*.txt`
- **Do:**
  - Move reusable engine code (`src/vision`, `src/scoring`, `src/pipeline.py`, `src/output.render_xmp`, `src/web/files.py`, `src/web/export._unique`+HOW_TO) into the `shotsift/` layout in SPEC.md; keep behaviour identical (this is a move, not a rewrite).
  - Move Stage I material (`deck/`, `demo/`, `SUBMISSION_STATUS.md`, `docs/*` submission docs) to `archive/stage1-submission/`.
  - Delete Docker/compose/`deploy.sh`/token-auth/upload flow and the LAN server entry points; the running L390 container is untouched until T23.
  - Update imports in `tests/**`, README run instructions, and CI paths; add LFS guard + size guard so RAW files can never be committed (see T5).
- **Acceptance:** `pytest` green with the same test count as v0.2 (116); no `src/`, `Dockerfile`, `compose.yaml`, `scripts/deploy.sh` in the tree; `git log` shows the moves as renames where possible.
- **Done when:** tests pass from the new layout and `grep -rn "src.web" shotsift tests` is empty.

## T2 — Formats, discovery, RAW+JPEG pairing

- **Depends on:** T1
- **Files:** `shotsift/core/formats.py`, `shotsift/core/discover.py`, `tests/unit/`
- **Do:**
  - Extension tables for RAW (CR2, CR3, NEF, ARW, RAF, RW2, ORF, DNG…), JPEG, and other stills; case-insensitive.
  - Recursive discovery under the chosen folder (DCIM convention): skip `_rejected/`, hidden files/dirs, and non-image files; never follow into `_rejected`.
  - Pairing (V2): same directory + same stem (case-insensitive) RAW+JPEG = one photo; RAW-only and JPEG-only are singletons. Badge kind `RAW` / `JPG` / `RAW+JPG`.
  - Pure functions over `pathlib.Path`; Windows-style paths (drive letters, UNC) handled by tests using `PureWindowsPath` inputs (V11).
- **Acceptance:** unit tests prove V2 (pair merge, case-insensitive stem, different-dir stems do *not* pair) and V3 (every known extension listed, unknown files skipped, `_rejected` skipped).
- **Done when:** discovery returns one record per photo with both pair paths, sorted by path.

## T3 — Metadata: pyexiv2 + Pillow fallback + mtime/sequence

- **Depends on:** T2 (corpus from T5 for the `-m raw` acceptance run)
- **Files:** `shotsift/core/metadata.py`, `tests/raw/`, `tests/unit/`
- **Do:**
  - Per-worker-process pyexiv2 reader (not thread-safe — one instance per process, V-compatible with T6's ProcessPool): capture datetime + subsec, make/model, dimensions, EXIF orientation.
  - Fallback chain: pyexiv2 → Pillow EXIF → file mtime, with a `capture_time_source` flag recording which rung answered.
  - Sequence number parsed from filename tail (e.g. `IMG_0123`) for the T7 fallback.
  - Metadata failure never drops the photo (V3): defaults + flag.
- **Acceptance:** `-m raw` on the fetched corpus reads capture time, subsecond time, and make/model for every body (Canon CR2/CR3, Sony ARW, Nikon NEF, Fuji RAF, DNG); unit tests mock a broken pyexiv2 and assert the Pillow/mtime fallbacks.
- **Done when:** corpus test is green and every record carries `capture_time_source`.

## T4 — Preview extraction: draft decode, rawpy thumb, embedded-JPEG scan

- **Depends on:** T2
- **Files:** `shotsift/core/preview.py`, `tests/unit/`, `tests/raw/`
- **Do:**
  - JPEG: Pillow draft-mode decode at thumbnail/preview size (never full-res for grid).
  - RAW: `rawpy` `extract_thumb()` for the embedded JPEG preview.
  - Fallback (bodies LibRaw doesn't know yet): scan bytes for JPEG SOI…EOI markers, pick the largest embedded JPEG, decode it.
  - Apply EXIF orientation; failures return `None` (caller shows "no preview", photo still listed — V3).
- **Acceptance:** `-m raw` produces a preview for 100 % of the corpus files (all T5 bodies); unit tests cover the scanner on synthetic byte strings with decoy/truncated JPEGs; orientation applied (a rotated sample previews upright).
- **Done when:** every corpus file yields a preview or an explicit `None` recorded in the compatibility matrix.

## T5 — RAW corpus fetcher (raw.pixls.us, sha256 manifest)

- **Depends on:** — (independent; run in parallel with T1)
- **Files:** `scripts/fetch_raw_samples.py`, `scripts/raw_samples.toml`, `.gitignore`
- **Do:**
  - Manifest of CC0 sample URLs from raw.pixls.us with expected sha256 + body/format labels: Canon CR2 and CR3 incl. a C-RAW file; Sony ARW incl. a compressed-ARW file; Nikon NEF incl. an HE file; Fuji compressed RAF; iPhone ProRAW; Android DNG; DJI DNG.
  - Fetcher downloads into `tests/fixtures/raw/` (gitignored), verifies sha256, skips already-correct files (idempotent), refuses to proceed on checksum mismatch.
  - `.gitignore` + pre-commit/size guard: RAW files and the fetched corpus are never committed.
- **Acceptance:** running the fetcher twice downloads nothing the second time; corrupting one file's checksum makes it fail loudly and re-fetch; `git status` stays clean after a fetch.
- **Done when:** corpus present locally and `tests/fixtures/raw/` is ignored by git.

## T6 — Fast pipeline: ≤1,280 px vision, ProcessPool, progress; real-size perf fixtures

- **Depends on:** T4
- **Files:** `shotsift/core/pipeline.py`, `shotsift/core/vision.py`, `shotsift/core/scoring.py` (wiring), `tests/perf/`
- **Do:**
  - Score from previews/draft decodes at ≤1,280 px, never the 24 MP original (the measured 3.66 s/photo full-res path goes away).
  - `ProcessPoolExecutor` with `cores − 1` workers; one pyexiv2 instance per worker (T3); YuNet detector loaded per worker.
  - Progress callback `(phase, done, total)` consumed by T10.
  - Perf fixtures: generated 24 MP JPEGs (real-size), not 1080p synthetics.
- **Acceptance:** V13 on L390 — 2,000 × 24 MP scored in ≤ 5 min, first thumbnails ≤ 5 s (extrapolated from a real-size measured run, numbers in `PLAN.md`); results identical to single-process scoring on the unit fixtures.
- **Done when:** `pytest -m perf` passes on L390 and the timings are logged.

## T7 — Burst fallback when capture time is missing

- **Depends on:** T6
- **Files:** `shotsift/core/scoring.py`, `tests/unit/`
- **Do:**
  - Keep EXIF-time grouping (≤3 s, same camera) when capture times exist.
  - Fallback when missing/unreliable: file-sequence adjacency (T3 sequence numbers) + dHash visual similarity between neighbours.
  - `rate_burst_best` becomes the AI *suggestion* (`ai_best`/`ai_hint`), never a rating (feeds V6).
- **Acceptance:** on Bryan's 10 extension-stripped samples, photos are no longer all singletons or all "Best" (the v0.2 symptom); unit tests for time-based, sequence-based, and mixed groups.
- **Done when:** burst groups match the hand-checked grouping on the sample folder.

## T8 — Session store + thumbnail/preview cache

- **Depends on:** T2
- **Files:** `shotsift/library/paths.py`, `shotsift/library/session.py`, `shotsift/library/cache.py`, `tests/unit/`, `tests/integration/`
- **Do:**
  - User-data-dir resolution (C3): `%LOCALAPPDATA%\ShotSift` on Windows, `~/.local/share/shotsift` on Linux; cache under the user cache dir. Nothing written to the card.
  - SQLite schema per C3: sessions, photos (pair paths, metadata, scores, `ai_hint`, `ai_best`, `rating` NULL default, `rejected`, `moved`), actions (undo log), moves.
  - Cache: 400 px thumbs / 2,048 px previews keyed by (path, size, mtime); stale entries invalidated on change.
  - Re-opening the same folder re-attaches ratings/rejects by pair path (V7).
- **Acceptance:** V7 test — rate/reject, restart the store, reopen folder, state identical; cache test — touch a file (size/mtime change) and its preview regenerates, untouched files stay cached.
- **Done when:** store round-trips a full session across process restarts.

## T9 — Local server + CLI: free port, token, Host check, folder browser

- **Depends on:** T1
- **Files:** `shotsift/app/server.py`, `shotsift/cli.py`, `shotsift/__main__.py`, `shotsift/app/routes/browse.py`, `tests/integration/`
- **Do:**
  - Bind `127.0.0.1` only; pick a free port; per-launch token generated at start; CLI opens the browser at `http://127.0.0.1:<port>/?t=<token>` (C1: `--folder`, `--no-browser`, `--port`, `--version`).
  - Middleware: reject wrong `Host` header (DNS rebinding) and any API call without/with wrong token (V4).
  - `GET /api/browse?path=`: removable drives first (Windows drive letters; `/media/$USER`, `/run/media/$USER` on Linux), then subfolders; paths outside roots are listed, never mutated.
- **Acceptance:** V4 tests — request with foreign Host refused, request without token refused, server socket bound to 127.0.0.1 only; launch smoke test starts the CLI and hits `/api/health`.
- **Done when:** `shotsift --no-browser` serves a token-gated health endpoint locally.

## T10 — Sessions API: background scan/score, paged photos, thumb/preview

- **Depends on:** T6, T8, T9
- **Files:** `shotsift/app/routes/sessions.py`, `tests/integration/`
- **Do:**
  - `POST /api/sessions {folder}` → background job: discover (T2) → metadata (T3) → previews (T4) → score (T6/T7), persisting via T8 and reporting `phase/done/total` (C2).
  - `GET /api/sessions[/{id}]` status + progress; `GET …/photos?offset&limit` paged; `…/photos/{pid}/thumb|preview` serve cached derivatives (400 px / 2,048 px), 404-free "no preview" placeholder for V3 failures.
  - Job failure leaves a readable error state, never a hung spinner.
- **Acceptance:** integration test opens a fixture folder, polls progress to `done`, pages all photos, fetches a thumb and a preview; a corpus RAW photo previews via the T4 path.
- **Done when:** a folder of mixed RAW+JPEG+JPEG fixtures flows pick → scored → paged with zero per-photo requests beyond thumb/preview.

## T11 — Actions API: rate/reject/clear, undo, accept-ai, AI hints

- **Depends on:** T10
- **Files:** `shotsift/app/routes/actions.py`, `tests/integration/`
- **Do:**
  - `POST …/actions {photo_ids, action: rate|reject|clear, value}` (multi-select); every action appended to the undo log with prior state.
  - `POST …/undo` restores the last action's prior state; `POST …/accept-ai` bulk-applies `ai_best` suggestions as ratings — the *only* non-click path that sets ratings (V6).
  - Responses carry the updated photo records (rating, rejected, ai_hint) for instant UI feedback.
- **Acceptance:** V6 test — scoring a session sets no `rating` anywhere; only a user action or accept-ai does. Undo round-trip test: rate → undo → original NULL rating restored.
- **Done when:** full action/undo/accept-ai cycle passes against the API with no file on disk touched (V1).

## T12 — UI shell: folder picker, recent sessions, progress, event name

- **Depends on:** T9, T10
- **Files:** `shotsift/app/static/index.html`, `shotsift/app/static/css/**`, `shotsift/app/static/js/api.js`, `shotsift/app/static/js/browse.js`
- **Do:**
  - Landing view: in-app folder browser (removable drives first, from T9 browse), recent sessions list from T8, event-name field, open → scan progress bar (`n / N`, phase label).
  - Token handling: read `?t=` once, store in `sessionStorage`, strip from URL; all API calls carry it.
  - All untrusted names rendered via `textContent` only (V12); labelled controls, visible focus, alt text on images.
- **Acceptance:** e2e (Playwright): pick folder → progress advances → grid view appears; a folder named `<img src=x onerror=…>` renders as literal text.
- **Done when:** cold start to first grid screen works with keyboard only.

## T13 — Virtualised grid + keyboard

- **Depends on:** T12
- **Files:** `shotsift/app/static/js/grid.js`, `shotsift/app/static/js/keys.js`, `tests/e2e/`
- **Do:**
  - Windowed grid: at most ~300 cards in the DOM regardless of photo count (V8); lazy-load thumbs via IntersectionObserver; badges `RAW`/`JPG`/`RAW+JPG`, AI hint chips, rating stars, rejected styling.
  - Keyboard (C6): `1`–`5` rate, `0`/`X` reject, `U` clear, arrows move, `Ctrl+Z` undo — wired to T11; multi-select with shift-click/range.
  - Scroll position + selection survive view switches and reloads within the session (V7 surface).
- **Acceptance:** V8 — e2e with 2,000 synthetic photos asserts DOM card count ≤ ~300 while scrolling end-to-end; keyboard-only rate/reject/undo flow passes.
- **Done when:** 2,000-photo grid scrolls without loading 580 MB of previews (network log in e2e shows thumb-sized transfers only).

## T14 — Loupe view: filmstrip, 100 % zoom, auto-advance

- **Depends on:** T13
- **Files:** `shotsift/app/static/js/loupe.js`, `shotsift/app/static/js/keys.js`
- **Do:**
  - `L`/`Space` opens loupe: 2,048 px preview, filmstrip of neighbours, current photo's hint/rating state always visible.
  - `A` toggles auto-advance after rating; `Z` toggles 100 % zoom (pan by drag/keys) for checking eyes/focus; arrows step filmstrip.
- **Acceptance:** e2e key flow — open loupe, rate ×3 with auto-advance, zoom to 100 %, back to grid with ratings intact.
- **Done when:** full cull of a burst is possible without leaving the loupe.

## T15 — Compare view for bursts

- **Depends on:** T13
- **Files:** `shotsift/app/static/js/compare.js`, `tests/e2e/`
- **Do:**
  - `C` opens the current burst side by side (2–6 frames, previews at loupe size); arrows move highlight; `1`–`5` rate the highlighted frame; AI `ai_best` marked but not applied (V6).
  - Bursts of 1 fall back to loupe.
- **Acceptance:** e2e: open a multi-frame burst, pick a winner with keys, winner rated, others untouched.
- **Done when:** burst culling is faster in Compare than in Grid on a 5-frame burst (manual timing noted in PLAN.md).

## T16 — AI suggestion UX: hint chips, filters, Accept AI picks, `?` cheat sheet

- **Depends on:** T11, T13
- **Files:** `shotsift/app/static/**` (`grid.js`, `loupe.js`, `compare.js`, cheat-sheet partial)
- **Do:**
  - Hint chips on every photo (Best / Soft / Blink / Dark / Bright from T7 hints); filter bar by hint and by rating; "Accept AI picks" button with count + confirm, calling T11 accept-ai.
  - `?` cheat sheet listing every C6 key; reachable by keyboard alone; focus returns to the photo after closing.
  - AI state visually distinct from user rating everywhere (V6 never violated in UI).
- **Acceptance:** e2e — filter to "Soft", accept AI picks, ratings appear only after the confirm; `?` opens/closes cheat sheet via keyboard.
- **Done when:** a photo's AI hint vs user rating is unambiguous in grid, loupe, and compare.

## T17 — Finish/Restore backend + confirmation UI

- **Depends on:** T8, T11, T12
- **Files:** `shotsift/library/moves.py`, `shotsift/app/routes/finish.py`, `shotsift/app/static/js/export.js` (shared confirm UI), `tests/integration/test_file_safety.py`
- **Do:**
  - `POST …/finish`: move each rejected photo (both pair halves, V2) into `<source dir>/_rejected/` (C5), write `_rejected/SHOTSIFT-REJECTED.txt` with original paths; record moves in T8 `moves` table for reversal.
  - Name clashes in `_rejected/` get suffixes, never overwrites (V5 spirit); read-only/write-locked card detected up front → clean error, no half-move (rollback anything already moved).
  - `POST …/restore`: move everything back to original paths; idempotent (running twice = no-op second time).
  - Confirmation UI shows counts (photos, files, pairs) before Finish; Restore offered after.
- **Acceptance:** V1/V2 file-safety tests — Finish never deletes, pairs move together, clash suffixing, read-only dir → error + byte-identical folder, Finish→Restore→folder sha256-identical to before.
- **Done when:** a full reject→finish→restore cycle on a fixture card is byte-identical.

## T18 — Export engine: selection, copy+verify, no-overwrite, manifest

- **Depends on:** T8, T11
- **Files:** `shotsift/export/select.py`, `shotsift/export/copy.py`, `shotsift/app/routes/exports.py`, `tests/integration/`
- **Do:**
  - `POST …/exports {dest, event_name, min_rating, kinds, resolve_mode, xmp}` per C2: select photos with `rating ≥ min_rating` (and rejected only if explicitly requested), copy per `kinds` (raw|jpeg|both) into C4 layout with per-file progress (long-running job like T10, `GET /api/exports/{eid}` polls).
  - Never overwrite: suffix on clash (V5); verify each copy by file size; per-file failures reported, export continues.
  - Write `manifest.csv` (file, kind, rating, ai_hint, capture time, camera, resolve_supported) — `resolve_supported` filled by T19.
- **Acceptance:** V5 tests — clash suffixing, size-verify catches a truncated copy (mock), layout matches C4 exactly on a fixture export; originals' mtimes/hashes unchanged (V1).
- **Done when:** fixture export to a temp dir matches C4 byte-for-byte in structure.

## T19 — Resolve 21 support table + 16-bit TIFF fallback

- **Depends on:** T4, T18
- **Files:** `shotsift/export/resolve_support.py`, `shotsift/export/tiff.py`, `shotsift/export/data/resolve21_raw_support.toml`, `tests/raw/`, `tests/integration/`
- **Do:**
  - `resolve21_raw_support.toml`: per-body/format Resolve 21 support, citing the Blackmagic support list (URL + verified date in-file). CR3/NEF/RAF/RW2/ProRAW native; Sony ARW only listed newer bodies; unknown = unsupported.
  - `resolve_mode=auto`: unsupported/unknown exported RAWs also get a flat 16-bit TIFF in `_resolve_tiff/` mirrored per rating (V10): LibRaw `postprocess(output_bps=16)`, camera WB, no auto-bright, Rec.709/sRGB primaries. `always`/`never` override for all/none.
  - Size estimate + per-file progress in the export panel (TIFFs are ~70–140 MB each).
- **Acceptance:** V10 test — fixture RAW from an unsupported body yields RAW + 16-bit TIFF; a CR3 fixture yields RAW only; `-m raw` opens every corpus TIFF and asserts bit depth 16.
- **Done when:** compatibility matrix column "TIFF" is green for the whole corpus.

## T20 — Single-source export docs + optional XMP

- **Depends on:** T18, T19
- **Files:** `shotsift/export/docs.py`, `shotsift/export/xmp.py`, `README.md` (Exports section), `tests/unit/`
- **Do:**
  - One canonical export-docs text (per export type: what lands where, Resolve/Photo-page notes, TIFF fallback explanation) rendered to all three surfaces: in-app panel (`GET /api/export-docs`), `SHOTSIFT-EXPORT.txt` in every export folder, README "Exports" section.
  - Optional XMP sidecars on export (`xmp: true`) via the reused v0.2 `render_xmp` (darktable/Capture One/digiKam; Resolve ignores them — docs say so).
- **Acceptance:** V9 test — the three surfaces are byte-identical for the same export type; XMP fixture validates against the v0.2 output shape.
- **Done when:** changing the source text changes all three surfaces in the same commit (by construction).

## T21 — Setup + launcher (Windows + Debian)

- **Depends on:** T9
- **Files:** `scripts/setup.ps1`, `scripts/setup.sh`, `scripts/launch/` (shortcut helpers), `tests/integration/`
- **Do:**
  - `setup.ps1`: create venv, install deps, create Start-menu + desktop shortcuts to a launcher that runs `shotsift` (T9 CLI) — double-click opens the browser.
  - `setup.sh`: same on Debian — venv + `.desktop` entry.
  - Both idempotent (re-running upgrades in place) and safe to run from a fresh clone.
- **Acceptance:** fresh-clone run works on L390 (Debian) and on a Windows CI run (T22): setup → launcher starts app → `/api/health` answers.
- **Done when:** a second machine with only Python reaches a working grid via the shortcut.

## T22 — CI: ubuntu + windows matrix; weekly RAW job; drop container job

- **Depends on:** T21
- **Files:** `.github/workflows/ci.yml`
- **Do:**
  - Matrix `ubuntu-latest` + `windows-latest` (V11): lint → unit/integration (coverage ≥ 85 % on `shotsift/`) → e2e on Linux; Windows job runs the suite + `setup.ps1` smoke (T21).
  - Weekly scheduled `-m raw` job with the corpus cached (T5 fetcher + cache key on manifest hash), producing the compatibility matrix; failures open the §B backprop path.
  - Remove the container build/smoke job (Docker is gone in v0.3).
- **Acceptance:** CI green on both OSes on the T21 commit; weekly job produces a matrix artifact.
- **Done when:** a PR touching only docs still shows the full matrix green.

## T23 — Final QA pass + retire the L390 v0.2 container

- **Depends on:** T20, T21, T22
- **Files:** — (evidence recorded in `PLAN.md` red/green log; screenshots under `reports/` during the pass)
- **Do:**
  - Real-photo pass: Bryan's sample folder + any `tests/fixtures/raw/local/` Canon files; screenshots of grid/loupe/compare/export at 1400×900 and 1280×720 reviewed by eye.
  - 2,000-photo perf run on L390 recorded against V13 (first thumbs ≤ 5 s, scoring ≤ 5 min).
  - Docs pass: README paths/commands match the shipped app; STATE/JOURNAL current.
  - Stop and remove the L390 `shotsift` container and images (v0.2 deployment retired per Bryan's decision).
- **Acceptance:** evidence in PLAN log; `docker ps` on L390 shows no `shotsift`; no temp dirs left behind.
- **Done when:** Bryan confirms the local app replaces the L390 server for his workflow.

## T24 — Acceptance harness (`scripts/acceptance.py`)

- **Depends on:** T23
- **Files:** `scripts/acceptance.py`, `tests/**` (wiring only)
- **Do:**
  - Single entry point running every automated check in `.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md`: lint, unit+integration with coverage, `-m e2e`, `-m perf`, `-m raw` (fetching corpus via T5 first).
  - Writes `reports/acceptance-<date>-<os>.md` (+ JSON): per-check results, V13 timings, RAW compatibility matrix, exit code non-zero on any FAIL.
  - Runnable on L390 and in Windows CI (T22) with identical output shape.
- **Acceptance:** harness runs green on a known-good tree on both OSes and produces the report; deliberately breaking a test makes it exit non-zero with FAIL in the report.
- **Done when:** the evaluator agent can produce the acceptance verdict by running one command (plus the manual protocol steps).

---

## Specced improvements T25–T33 (added 2026-12-09; detail in verification backlog)

Source: SPEC.md G9–G10, C7–C11, V15–V23 and `.agents/handoffs/2026-12-09-v03-verification-backlog.md`
(priority/owner/order). One session each, test-first as before.

### T25 — Score cache keyed by (path, size, mtime)

- **Depends on:** — (T6 pipeline)
- **Files:** `shotsift/library/score_cache.py` (new), `shotsift/core/pipeline.py`, `tests/unit/`, `tests/integration/`
- **Do:** SQLite or JSONL cache in the user data dir keyed by (absolute path, size, mtime_ns) storing meta + scores + dhash; `_score_one` checks it before decode/detect; burst grouping/suggest still run over the full set (cache stores per-photo inputs, not burst outcomes). Eviction: none (scores are small); offer via T32 later.
- **Acceptance:** V15 tests — spy counts decode/detect calls: unchanged folder second scan = 0 calls, identical ScoredPhotos; touch one file (size or mtime) → exactly that photo rescored.
- **Done when:** rescan of the 10-photo samples folder completes without launching the detector pool work.

### T26 — True resume (session UI state, C8)

- **Depends on:** T27 (selection model it persists)
- **Files:** `shotsift/library/session.py` (state columns), `shotsift/app/routes/sessions.py`, `shotsift/app/static/js/app.js`, `tests/integration/`, `tests/e2e/`
- **Do:** `POST /api/sessions/{id}/state {current_pid, view, selected_pids}` on every navigation/selection change (debounced); GET session echoes them; UI applies on load. Server-side wins over localStorage (multi-machine safe within the laptop).
- **Acceptance:** V16 — set state, restart app/store, reopen: same current photo, view, selection; e2e navigates loupe → reload → still loupe at same photo.
- **Done when:** kill -9 mid-cull, relaunch, resume exactly.

### T27 — Range multi-select + bulk actions (one undo batch)

- **Depends on:** —
- **Files:** `shotsift/app/static/js/grid.js`, `shotsift/app/static/js/keys.js`, `shotsift/app/static/js/app.js`, `tests/e2e/`
- **Do:** click = current; shift-click = range from anchor; keyboard shift+arrows extend; Space toggles individual selection in grid. Bulk rate/reject/clear send one `photo_ids` action (existing API) so undo is one batch (V17). Selection count shown in toolbar. AI never rates through this path except accept-ai (V6).
- **Acceptance:** e2e — select 5 by keyboard, rate 4★, one Ctrl+Z restores all five; selection survives view switch.
- **Done when:** a burst-range reject is two chords, not five keypresses.

### T28 — Review queue: sort modes + hint presets (C11)

- **Depends on:** —
- **Files:** `shotsift/app/routes/sessions.py` (`?sort=`), `shotsift/app/static/js/grid.js`, `shotsift/app/static/js/loupe.js`, `shotsift/app/static/js/compare.js`, `tests/integration/`, `tests/e2e/`
- **Do:** server-side ordering capture|keeper_asc|keeper_desc (pid tie-break); UI toggle + presets (Worst first, Best only, Soft/Blink/Dark/Bright) composing with the hint filter; loupe/compare step in queue order; compare burst membership unchanged (burst_id), order within follows queue.
- **Acceptance:** V18 tests — deterministic order incl. ties, filters compose; e2e worst-first opens lowest keeper first and loupe-next follows.
- **Done when:** triaging likely-rejects takes one click + repeated reject key.

### T29 — Export preflight estimate (C7)

- **Depends on:** —
- **Files:** `shotsift/export/copy.py` (`estimate_export` sharing selection+support logic with `run_export`), `shotsift/app/routes/exports.py`, `shotsift/app/static/js/export.js`, `tests/unit/`
- **Do:** one shared `plan_export(photos, min_rating, kinds, resolve_mode)` returning work list; estimate = counts by kind, source bytes, TIFF count + `tiff_estimate_bytes` sum. Panel updates live on any option change.
- **Acceptance:** V19 test — estimate numbers equal the realized export's on fixtures (incl. auto-TIFF decisions); panel shows GB + TIFF count before Start.
- **Done when:** no export starts without showing its size.

### T30 — Resumable export (export state file)

- **Depends on:** T29 (shared `plan_export`)
- **Files:** `shotsift/export/copy.py`, `shotsift/app/routes/exports.py`, `tests/integration/`
- **Do:** write `SHOTSIFT-EXPORT-STATE.json` in the event dir, updated (atomic replace) after each verified file/TIFF: dest relpath, kind, size, sha256-of-source-size at copy time. On rerun, planned items present in state with matching size and dest size are skipped (reported as resumed), the rest copied; manifest always regenerated from the full plan. Foreign files (not in state) still suffix per V5.
- **Acceptance:** V20 test — inject failure (monkeypatch copy to raise after 2 files), rerun: final tree + manifest byte-identical to uninterrupted run, verified files not recopied (mtime/content spy), foreign clash still `-2`.
- **Done when:** killing the app mid-TIFF-export and pressing Export again finishes the job.

### T31 — Undo history panel + redo (C9)

- **Depends on:** —
- **Files:** `shotsift/library/session.py` (redo stack semantics), `shotsift/app/routes/actions.py`, `shotsift/app/static/js/app.js`, `tests/integration/`, `tests/e2e/`
- **Do:** history endpoint lists batches (action, photo count, time); panel lists them newest-first with Undo-to-here (= repeated undo) and Redo button; new action clears redo stack (V21). Keyboard: Ctrl+Z undo, Ctrl+Shift+Z redo.
- **Acceptance:** V21 tests — rate A, rate B, undo, redo, undo×2, new action → redo empty; e2e panel flow.
- **Done when:** a mis-rate three actions ago is fixable without re-culling.

### T32 — Cache management: stats + clear (C10)

- **Depends on:** —
- **Files:** `shotsift/library/cache.py` (`stats()`, `clear(kind)`), `shotsift/app/routes/cache.py` (new), `shotsift/app/static/index.html` (Settings section), `tests/integration/`
- **Do:** stats walks thumbs/previews dirs counting files+bytes; clear deletes only that derivative subtree; UI shows MB per kind + clear buttons with confirm. Never touches data dir DB or originals (V22).
- **Acceptance:** V22 tests — stats bytes == actual disk bytes; clear previews leaves thumbs + DB + a sample original intact and session still loads.
- **Done when:** Settings shows real cache sizes and clearing is safe by construction.

### T33 — Bounded neighbour preview prefetch

- **Depends on:** T28 (queue order)
- **Files:** `shotsift/app/static/js/loupe.js`, `shotsift/app/static/js/grid.js`, `shotsift/app/static/js/api.js`, `tests/e2e/`
- **Do:** after rendering loupe current, prefetch previews for ±3 queue neighbours via `Image()` (HTTP cache); grid prefetches next viewport row's previews at low priority when idle. Bounded window only; no DOM changes (V23/V8).
- **Acceptance:** e2e network log shows prefetch requests for neighbours and none beyond ±3; stepping loupe is instant from cache; V8 card cap still verified at 2,000 photos.
- **Done when:** loupe advance stops waiting on preview downloads in the common case.
