# ShotSift audit hardening — specced items T34–T53 and execution plan

> Source: whole-repo ponytail audit, 2026-12-11 (20 findings, numbered A1–A20 below).
> `SPEC.md` is authoritative — new invariants V24–V38, task rows T34–T53 (§T),
> bugs B2–B8 (§B), goal G11. This file expands each ticket for one build session.
> Status of the whole batch: **built 2026-12-11** in this session (all four
> delegated subagents died on the known insufficient-balance pool error, so the
> session built directly, test-first per ticket). Commits `96f72ff`..`2b22523`
> (T34+T35 combined); builder-run acceptance PASS, report in `reports/`.
>
> Rules for every ticket (same as T1–T33): test-first (red → green, logged in
> `PLAN.md` build log); update `.agents/STATE.md` with the commit; flip the SPEC
> §T status cell to `done` only after verification; never hand-transcribe
> numbers — read them back. Final evaluation is by a different agent (the VG1
> independent-evaluator gap stays open; building T34–T53 does not close it).

Audit reproductions already on record (do not re-derive, reuse as red tests):
truncated-TIFF resume and 5★→3★ manifest mismatch (T34); 10-byte truncated JPG
left beside its `-2` rerun twin (T35); duplicate-pid undo staying at 5★ and
invalid-rate redo loss (T36); forced per-photo raise aborting the scan (T37);
metadata losing make/model without datetime (T44); 2,000-frame burst grouping
at 2.0 s (T48); 20-file export state at 2,072 bytes final (T46 extrapolation).

## Mapping: audit finding → ticket

| Audit | Bug | Ticket | Invariant | Size | Wave |
|---|---|---|---|---|---|
| A1 truncated/stale-folder resume | B2 | T34 | V24 | M | 1 |
| A2 partial output left behind | B3 | T35 | V25 | S | 1 |
| A3 bulk-action atomicity | B4 | T36 | V26 | S | 1 |
| A4 one bad photo kills scan | B5 | T37 | V27 | S | 1 |
| A5 frozen session / duplicate scans / pid | B6 | T38 | V28 | L | 2 |
| A6 missing files marked moved/restored | B7 | T39 | V29 | S | 1 |
| A7 concurrent jobs overwrite | B8 | T40 | V30 | M | 2 |
| A8 loupe filmstrip unbounded | — | T41 | V31 | S | 3 |
| A9 giant chained burst + Compare | — | T42 | V32 | M | 3 |
| A10 RAW orientation dropped | — | T43 | V33 | M | 3 |
| A11 camera lost without datetime | — | T44 | V34 | S | 3 |
| A12 any-face blink | — | T45 | V35 | M | 3 |
| A13 per-item commits/rewrites | — | T46 | V36 | M | 3 |
| A14 cache write race + 1 s key | — | T47 | V37 | S | 3 |
| A15 quadratic burst partition | — | T48 | (V13) | S | 4 |
| A16 TOML re-read per file | — | T49 | (V19) | S | 4 |
| A17 token in URLs/storage | — | T50 | V38 | M | 4 |
| A18 CLI URL quoting + port race | — | T51 | (C1) | S | 4 |
| A19 dead code | — | T52 | — | S | 5 |
| A20 duplicates + stale config | — | T53 | — | M | 5 |

## Execution plan

Build by file owner on shared main — one owner per file at a time. Suggested
order (dependencies are hard; wave-internal order is flexible):

- **Wave 1 — Must integrity, parallel by owner:** T37 (pipeline), T36 (session),
  T39 (moves), T34 → T35 (export, same owner sequentially).
- **Wave 2 — Must, after wave 1:** T38 (after T36; session owner), T40
  (after T34/T35/T39; export + finish locks).
- **Wave 3 — Should:** T44 (metadata), T43 (preview; cache files shared with
  T47 — sequence T43 → T47), T45 (after T37, pipeline owner), T41 (loupe JS),
  T42 (scoring part after T48 if T48 is pulled forward; JS part independent),
  T46 (after T34; touches session/score-cache/pipeline/export — schedule last
  in the wave).
- **Wave 4 — Nice:** T48, T49, T51, T50.
- **Wave 5 — Lean, last:** T52, then T53 (merges are only safe once the
  behaviour fixes above have tests: T36 atomicity before the `_apply_batch`
  refactor, T43 transpose before the preview-decode merge).

Shared-file sequences to respect: `session.py` T36 → T38 → T46 → T53;
`pipeline.py` T37 → T43 → T45 → T46 → T53; `copy.py` T34 → T35 → T46 → T49 → T53;
`preview.py`/`cache.py` T43 → T47 → T53.

Batch gate: `scripts/acceptance.py` green (lint, unit/integration at the 85%
coverage gate, e2e, perf, RAW matrix), independent evaluator verdict recorded
separately (VG1 protocol), PLAN.md build-log rows per ticket.

---

## T34 — Export resume verifies size and folder (A1/B2, V24)

- **Depends on:** — (Wave 1)
- **Files:** `shotsift/export/copy.py`, `tests/unit/test_export_engine.py`, `tests/unit/test_improvements_backend.py`
- **Do:**
  - TIFF resume: compare the on-disk TIFF size against the **recorded TIFF size** in export state; never against the RAW source size. Delete/regenerate on mismatch (see T35 for the cleanup).
  - Resume key/destination must include the current rating folder; a file recorded under another folder is re-copied to the current folder, not resumed in place.
- **Acceptance:** Truncate a resumed TIFF to 100 bytes → rerun regenerates a full-size TIFF and the manifest row is true. Export at 5★, re-rate to 3★, rerun into the same dest/event → file lands in `3 stars/`, manifest folder matches the tree, no copy remains misfiled under `5 stars/`.
- **Done when:** V24 tests above pass and the existing V20 resume tests stay green unchanged.

## T35 — Failed copies leave no output file (A2/B3, V25)

- **Depends on:** T34 (same file)
- **Files:** `shotsift/export/copy.py`, `tests/unit/test_export_engine.py`
- **Do:**
  - On copy size-mismatch/failure and on `TiffError`, unlink the destination created for that file before recording the failure.
  - Apply the same rule to a TIFF dest allocated by `_unique` before `make_tiff` runs.
- **Acceptance:** Forced short copy and forced TIFF failure leave zero files in the rating and `_resolve_tiff` folders; a clean rerun then produces exactly one good file per photo (no `-2` twin beside a broken original).
- **Done when:** V25 tests pass; failure entries in the result/manifest are unchanged in shape.

## T36 — Bulk actions are atomic; undo newest-first (A3/B4, V26)

- **Depends on:** — (Wave 1)
- **Files:** `shotsift/library/session.py`, `tests/unit/test_session_store.py`, `tests/unit/test_improvements_backend.py`
- **Do:**
  - Validate action name and rate value before the redo-clearing `DELETE` and before any insert/update.
  - Dedupe `pids` preserving order (`dict.fromkeys`) at store entry.
  - Wrap the batch in try/except with rollback so a failure commits nothing.
  - Undo (and redo) apply prev-state rows newest-first.
- **Acceptance:** Rate value 9 via API → 400, photos unchanged, redo history intact after a later unrelated commit. `[pid, pid]` rate 5 then one undo → rating back to `None`. V17/V21 tests green.
- **Done when:** V26 tests pass; `accept_ai` keeps its single-batch semantics.

## T37 — One bad photo cannot abort a scan (A4/B5, V27)

- **Depends on:** — (Wave 1)
- **Files:** `shotsift/core/pipeline.py`, `shotsift/app/server.py`, `tests/unit/test_improvements_backend.py`, `tests/perf/test_throughput.py`
- **Do:**
  - Wrap the `_score_one` body so any per-photo exception returns the `preview_ok=False` record (same shape as the no-preview branch) instead of propagating.
  - In pool mode, a worker failure for one item must not discard completed results; keep the sequential fallback only for pool start-up failure.
- **Acceptance:** Force photo 2 of 3 to raise (monkeypatch, both sequential and workers=2 pool paths) → scan completes, photos 1 and 3 scored and cached, photo 2 listed with `preview_ok=False`, session status `done`.
- **Done when:** V27 tests pass; perf budget test unchanged.

## T38 — Reopen always re-discovers; stable pid; one scan per session (A5/B6, V28)

- **Depends on:** T36 (session owner)
- **Files:** `shotsift/app/routes/sessions.py`, `shotsift/app/server.py`, `shotsift/core/discover.py`, `shotsift/library/session.py`, `tests/integration/`, `tests/e2e/`
- **Do:**
  - Open handler: if a scan thread for the session is alive, return the current payload without starting another; otherwise always scan (score-cache hits keep unchanged folders cheap).
  - Stable pid: relative path without suffix (duplicate-kind extras get a `#2`… suffix in discovery order), so losing the RAW or JPG half keeps the pid.
  - After upsert, prune photo rows not in the discovered set, together with their `actions`/`moves` rows and any `current_pid`/`selected_pids` references. **No migration (Bryan, 2026-12-11):** pre-T38 DB rows carry old-format pids, so the first rescan prunes them all — ratings/history in old-format rows are wiped fresh by design; the score-cache DB (keyed by file path) is unaffected. Say so in the commit/PLAN log.
  - `scan_threads` entries are removed when their thread finishes.
- **Acceptance:** Add/remove files between opens → grid reflects the folder, ratings on surviving photos intact. Delete RAW, keep JPG → same pid, rating kept. Double POST while scanning → one thread only (assert via `scan_threads`/progress monotonicity). Pre-seeded old-format DB → first rescan prunes photos/actions/moves cleanly, no dangling selected/current pids, no crash.
- **Done when:** V28 tests pass; V7/V15 resume tests updated and green; UI reopen flow unchanged for the user.

## T39 — Finish/Restore honesty for missing files (A6/B7, V29)

- **Depends on:** — (Wave 1; moves owner)
- **Files:** `shotsift/library/moves.py`, `tests/integration/test_file_safety.py`, `tests/integration/test_api_errors.py`
- **Do:**
  - Finish: a missing source file is a per-file error in the result (file, pid, reason); the photo is marked `moved` only if at least one of its files moved, and the error is surfaced by the API response.
  - Restore: a missing destination stays pending (`restored=0`), is reported as an error, and does not clear `moved`.
  - Keep the existing rollback behaviour for mid-Finish failures.
- **Acceptance:** Pair with RAW deleted before Finish → JPG moves, error lists the RAW, photo `moved` reflects reality and a later Finish retries only what is missing. Restore with dest deleted → error returned, state unchanged, recreating the dest and restoring again succeeds. Existing round-trip/clash/read-only tests green.
- **Done when:** V29 tests pass; API result shape gains an `errors` list (additive).

## T40 — One Finish/export job per destination at a time (A7/B8, V30)

- **Depends on:** T34, T35, T39
- **Files:** `shotsift/app/routes/exports.py`, `shotsift/app/routes/finish.py`, `shotsift/app/server.py`, `shotsift/app/static/js/app.js`, `shotsift/app/static/js/export.js`, `tests/integration/`
- **Do:**
  - Server-side non-blocking lock per export destination (dest+event) and per session for Finish; second concurrent request → 409 with a clear error. Hold the export lock for the whole background job, the Finish lock for the synchronous move.
  - UI: disable Finish/Restore/Export buttons while their job runs, re-enable on completion/error.
- **Acceptance:** Two parallel export POSTs to the same dest/event → one runs, one 409; sentinel pre-existing files byte-identical afterwards (Linux + Windows CI). Two parallel Finish POSTs → one 409, no half-moved pairs.
- **Done when:** V30 tests pass; V5 no-overwrite tests green with the lock in place.

## T41 — Windowed loupe filmstrip (A8, V31)

- **Depends on:** — (Wave 3, JS owner)
- **Files:** `shotsift/app/static/js/loupe.js`, `tests/e2e/test_browser_journeys.py`
- **Do:** Render filmstrip thumbnails only for `current ± 30`; rebuild the strip only when the current photo leaves the rendered window. Click and keyboard behaviour unchanged.
- **Acceptance:** e2e with 2,000 synthetic photos: after entering loupe and moving several times, `#filmstrip img` count ≤ 61; clicking a visible thumb still jumps to that photo.
- **Done when:** V31 e2e passes; loupe prefetch test (T33) still green.

## T42 — Bounded bursts and Compare (A9, V32)

- **Depends on:** — (scoring part may follow T48)
- **Files:** `shotsift/core/scoring.py`, `shotsift/app/static/js/compare.js`, `tests/unit/test_scoring.py`, `tests/e2e/test_browser_journeys.py`
- **Do:**
  - Split a timed burst when its span from the first frame exceeds `BURST_MAX_SPAN` (10 s constant next to `BURST_WINDOW`); the 3 s neighbour rule still applies inside a burst.
  - Compare: previews load lazily and the rendered frames are capped/windowed around the highlight so initial network requests stay bounded on a large burst; note text says when frames are truncated.
- **Acceptance:** Frames every 2 s for 30 min → multiple bursts, none spanning >10 s (unit). Existing grouping tests updated deliberately (chain-of-3s case still one burst). e2e: Compare on the largest fixture burst issues fewer preview requests than burst size on first render.
- **Done when:** V32 tests pass; `suggest()` behaviour per burst unchanged.

## T43 — Orientation applied to RAW previews (A10, V33)

- **Depends on:** — (Wave 3; sequence before T47)
- **Files:** `shotsift/core/preview.py`, `shotsift/core/pipeline.py`, `shotsift/library/cache.py`, `shotsift/app/routes/sessions.py`, `tests/unit/test_metadata_preview.py`, `tests/raw/`
- **Do:**
  - `preview_image` gains one clear path: transpose with the caller's orientation when given, else the file's own EXIF; apply in JPEG, RAW-thumb, embedded-scan, and develop branches. Remove the inverted conditional at preview.py:128-132.
  - Pipeline passes `meta.orientation` (read before preview at pipeline.py:45); the derivative route passes the DB row's orientation through `DerivativeCache.get`.
  - Cache key includes orientation.
- **Acceptance:** Portrait RAW fixture/synthetic (orientation 6) previews upright (size swapped) via both scoring and derivative routes; existing JPEG transpose test (test_coverage_boost) green; cache key differs across orientations.
- **Done when:** V33 tests pass; `-m raw` previews still 10/10.

## T44 — Metadata keeps camera identity without datetime (A11, V34)

- **Depends on:** — (Wave 3)
- **Files:** `shotsift/core/metadata.py`, `tests/unit/test_metadata_preview.py`, `tests/raw/test_raw_compatibility.py`
- **Do:** `_pyexiv2_meta` returns the meta (make/model/dimensions/orientation) with `captured_at=None` instead of `None` when no datetime parses; `read()` already fills capture time from mtime and must not let the Pillow rung overwrite a good pyexiv2 camera identity.
- **Acceptance:** Mocked pyexiv2 (make/model, no datetime) on a `.CR3` path → `camera_key` intact, capture time from mtime, source recorded. Corpus matrix still reads make/model on all bodies.
- **Done when:** V34 tests pass; Resolve-support decisions for ARW fixtures unchanged.

## T45 — Blink requires most judgeable faces closed (A12, V35)

- **Depends on:** T37 (pipeline owner)
- **Files:** `shotsift/core/pipeline.py`, `shotsift/core/vision.py`, `shotsift/core/scoring.py`, `tests/unit/test_scoring.py`, `tests/unit/test_coverage_boost.py`
- **Do:**
  - Face becomes *judgeable* at/above a named minimum height at scoring size (start: `MIN_BLINK_FACE_PX = 40` on the ≤960px scoring image; tune only with fixture evidence).
  - Photo blink := judgeable faces exist and at least half of judgeable faces are closed. Unjudgeable faces never count either way.
- **Acceptance:** Synthetic multi-face cases: 1 of 4 closed → not Blink; all judgeable closed → Blink; only tiny faces → not Blink. Single-face blink still hints Blink. Exercise `tests/fixtures/face_test.jpg` through the detector path.
- **Done when:** V35 tests pass; keeper-score/hint thresholds otherwise unchanged.

## T46 — Batched bookkeeping writes (A13, V36)

- **Depends on:** T34 (resume must verify sizes before writes get lazier)
- **Files:** `shotsift/library/session.py`, `shotsift/library/score_cache.py`, `shotsift/core/pipeline.py`, `shotsift/export/copy.py`, `shotsift/app/server.py`
- **Do:**
  - Progress: throttle the scan progress callback to ~4 writes/sec (server closure), final state always written.
  - Score cache: add `put_many` (single transaction/commit) and use it in the pipeline; keep single `put` for tests/callers.
  - Export state: flush every 25 recorded files and at completion; resume correctness relies on T34's size checks, not flush frequency.
- **Acceptance:** Counted-writes tests: ≤ ~20 progress commits for a 2,000-photo scan; one score-cache commit per batch; counted export-state bytes for 200 files reduced ≥100× vs per-file rewriting. V15/V20 tests green.
- **Done when:** V36 tests pass; perf suite still within budget.

## T47 — Atomic cache writes, nanosecond keys (A14, V37)

- **Depends on:** T43 (cache key/format touch)
- **Files:** `shotsift/library/cache.py`, `tests/unit/test_session_store.py`
- **Do:** Write derivatives to a temp sibling then `replace` (export-state pattern); key with `st_mtime_ns`. Existing cache files under old keys are orphaned (not migrated) — stats/clear keep reporting actual disk state.
- **Acceptance:** Concurrent `get()` for one source returns complete JPEGs only (no torn reads); same-size replacement within the same second regenerates. Cache invalidation test updated for ns keys.
- **Done when:** V37 tests pass; V22 stats/clear tests green.

## T48 — Linear burst partitioning (A15)

- **Depends on:** — (Wave 4; may pull forward before T42 scoring edits)
- **Files:** `shotsift/core/scoring.py`, `tests/unit/test_scoring.py`
- **Do:** Replace `s not in timed` with a one-pass partition or an `id()` set; grouping output must be identical for every existing case.
- **Acceptance:** All burst tests green unchanged; timing check at 2,000 frames < 0.2 s (audit baseline ~2.0 s).
- **Done when:** Measured before/after recorded in the PLAN build log.

## T49 — Load the Resolve table once (A16)

- **Depends on:** — (Wave 4)
- **Files:** `shotsift/export/resolve_support.py`, `shotsift/export/copy.py`
- **Do:** Cache the parsed table per path (module-level cache); thread the plan's supported flag into the run loop instead of re-checking per file.
- **Acceptance:** Open-count test shows one table read per process; V10/V19 estimate-vs-actual tests green unchanged.
- **Done when:** Decisions byte-identical on fixtures; estimate latency measurably down on a 2,000-file plan.

## T50 — Token cookie bootstrap (A17, V38)

- **Depends on:** — (Wave 4; touches API contract in SPEC C2/V4 — update both texts in the same commit)
- **Files:** `shotsift/app/server.py`, `shotsift/app/static/js/api.js`, `shotsift/cli.py`, `tests/integration/`, `tests/e2e/`, `scripts/acceptance.py`, `scripts/screenshots.py`
- **Do:**
  - Bootstrap: a request to `/` (or any GET) carrying a valid `?t=` sets `shotsift_token` HttpOnly, `SameSite=Strict`, Path=/ cookie; JS keeps stripping `t` from the URL.
  - Guard: mutating methods require header or cookie (query token alone → 401); GETs accept header, cookie, or query token during transition. Header auth keeps working for scripts/tests.
  - JS: no `sessionStorage` token; img/preview URLs drop `?t=` and rely on the cookie; `fetch` uses same-origin credentials by default.
- **Acceptance:** Bootstrap sets the cookie; POST with only `?t=` → 401, with cookie/header → 200; no token appears in any img URL in e2e; a reload/restart with a fresh bootstrap URL recovers instead of 401-looping. V4 tests rewritten for the new transport, Host checks unchanged.
- **Done when:** V38 tests pass; CLI printed URL and README launch text still accurate.

## T51 — CLI launch quoting and port race (A18)

- **Depends on:** — (Wave 4)
- **Files:** `shotsift/cli.py`, `tests/unit/` (new CLI test module if none fits)
- **Do:**
  - URL-quote the `folder` query value (spaces, `#`, `&` survive).
  - Bind the chosen port in the CLI and hand the live socket to the server (verify the installed uvicorn `sock=` API at build time; fallback: retry loop, auto mode only). The printed URL is built from the socket's actual port.
- **Acceptance:** `--folder` with spaces/`#`/`&` opens that folder's session in e2e-style test. Occupied explicit port → clear error, no browser opened to a dead URL; auto mode never dies from a port taken between check and bind (race window closed by construction).
- **Done when:** Tests pass on Linux; Windows paths in the URL survive quoting test.

## T52 — Delete dead code (A19)

- **Depends on:** — (Wave 5, before T53)
- **Files:** `shotsift/core/scoring.py`, `shotsift/core/formats.py`, `shotsift/core/vision.py`, `shotsift/core/metadata.py`, `shotsift/export/select.py`, `shotsift/app/static/js/export.js`, `tests/unit/test_formats_discover.py`
- **Do:** Delete `burst_of`, `rate_burst_best`, `pair_key`/`is_known_image` (decide pairing lives in `discover.py` only), the whole `select.py` shim (importers use `copy.py` already), `FaceResult.focus_score`, `MetadataReader._local` (and fix the docstring claim), and the `void el` import hack. Before deleting, re-run the whole-tree grep (code, tests, scripts, config, string references) and paste the empty-result evidence into the commit message.
- **Acceptance:** Suite and coverage gate green with the dead tests removed; `git diff --stat` shows pure deletions in these files.
- **Done when:** Grep evidence recorded; no behaviour change.

## T53 — Merge duplicates; single-source config (A20)

- **Depends on:** T36, T43, T47, T52 (Wave 5)
- **Files:** `shotsift/library/moves.py`, `shotsift/export/copy.py`, `shotsift/library/session.py`, `shotsift/core/preview.py`, `shotsift/app/static/js/app.js`, `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `.env.example`, `scripts/setup.sh`, `scripts/setup.ps1`, `.github/workflows/ci.yml`
- **Do:**
  - One `_unique(dest, taken=None)` helper used by moves and export copy.
  - One batch-apply core in `session.py` shared by `apply_action` and `accept_ai` (one undo batch preserved).
  - One JPEG-decode helper in `preview.py` for the stills branch and `_decode_jpeg_bytes`.
  - One shift-select helper for the duplicated arrow-key blocks in `app.js`.
  - Dependencies in exactly one file: keep `requirements.txt` (setup scripts and CI already consume it) and drop the copy from `pyproject.toml` `[project] dependencies` (keep name/scripts); `requirements-dev.txt` keeps `-r requirements.txt` plus dev tools. Rewrite `.env.example` to list only variables the code reads (`SHOTSIFT_DATA_DIR`, `SHOTSIFT_CACHE_DIR`) with correct local-app wording.
- **Acceptance:** Full suite green; fresh-venv `setup.sh` and CI `setup.ps1` smoke install cleanly from the single list; grep shows one `_unique` definition and no second dependency list.
- **Done when:** Net deletion recorded in PLAN build log (audit estimate ≈80 lines across T52+T53); no behaviour change beyond the merges.

---

## Batch acceptance (after T34–T53 land)

1. `pytest` green at the 85% coverage gate, `-m e2e`, `-m perf`, `-m raw` green or with only the known B1 Nikon HE gap.
2. `scripts/acceptance.py` report written; independent evaluator (not the builder) runs the acceptance protocol — VG1 rules still apply.
3. Regression spot-checks from the audit reproductions: truncated TIFF resume, duplicate-pid undo, one-bad-photo scan, missing-file Finish, double Finish/export — each now behaves per V24–V30.
4. SPEC §T status cells flipped to done per ticket with commit references; PLAN build log and STATE.md current.
