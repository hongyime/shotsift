# ShotSift — Delivery Plan

## v0.3 — Local culling app (decided 2026-12-09, not built yet)

### Why v0.3: measured problems in v0.2 (real 24 MP samples, L390)

| Problem | Measured | Cause |
|---|---|---|
| Scoring too slow | 3.66 s/photo, so ≈ 2 h for 2,000 photos | full-resolution decode + YuNet on the full 24 MP frame, single core; the perf test used 1080p synthetics and hid it |
| Grid too heavy | 291 KB preview per card, ≈ 580 MB for 2,000, all loaded at once | one 1280 px preview size, no thumbnails, no virtualised grid |
| Wrong place to run | cards sit in the laptop; 2,000 RAWs ≈ 50 GB to upload | browser upload to a server |
| No RAW | JPEG/PNG/TIFF/WebP only | no RAW decoder or embedded-preview extraction |
| Upload all-or-nothing | one multipart request | no resumable upload (moot once local) |
| Export docs uneven | how-to only in the Resolve zip | no per-export documentation standard |
| Cluttered repo | Stage I deck, demo, submission notes at root; generic `src` package | prototype history |

### Decisions (Bryan, 2026-12-09)

| Topic | Decision |
|---|---|
| Source files | RAW only, RAW + JPEG, or JPEG only. A RAW+JPEG pair with the same base name is one photo |
| Batch size | 500–2,000 photos per event |
| Workflow | Bryan alone, after the event, straight off the SD card |
| Where it runs | Locally on the laptop with the card reader, on **Windows and Debian**, served at `127.0.0.1` |
| Launch | Launcher script + Python: a one-time setup script, then a desktop shortcut/launcher opens the browser |
| AI behaviour | Suggest, I decide: photos start unrated; AI shows hints (best of burst, soft, blink, dark, bright); "Accept AI picks" applies them in bulk |
| Reject | Marks only while culling; **Finish** moves rejected files (both halves of a pair) into `_rejected/` beside them; reversible |
| Review views | Grid, Loupe (big photo + filmstrip) and burst Compare, switchable with `G` / `L` / `C` |
| Export | Choose RAW / JPEG / both per export and a minimum rating; the destination folder is picked each time; copies into `<dest>/<event>/<N stars>/`; no zip. Bodies Resolve can't open also get a flat **16-bit TIFF** (LibRaw) beside the RAW (Bryan, 2026-12-09) |
| Grading target | DaVinci Resolve 21 Photo page (opens CR3, NEF, RAF, RW2; Sony ARW only on newer bodies). Its stars live in the Resolve project and XMP is not confirmed, so rating folders carry the cull |
| RAW test bodies | All LibRaw-supported models must work. Automated compatibility tests cover Canon first (CR2/CR3 incl. C-RAW), then Sony ARW, Nikon NEF, Fujifilm RAF, and phone/drone DNG (Bryan, 2026-12-09) |
| L390 upload server | **Removed**: Docker, compose, token auth, `deploy.sh`, upload flow. The running container stays until v0.3 ships, then it is stopped |
| Stage I material | Moved to `archive/stage1-submission/` |

### Defaults chosen by Claude (override any of them)

- Folder picker: an in-app folder browser served by the local app, with removable drives listed first (Windows drive letters, `/media/$USER`, `/run/media/$USER`).
- Session memory: ratings are saved per card folder in a local SQLite file under the user data dir (`%LOCALAPPDATA%\ShotSift`, `~/.local/share/shotsift`), never on the card. Re-opening the card resumes the cull.
- Thumbnails and previews are cached in the user cache dir, not on the card. Grid thumbnails are about 400 px / 30 KB; loupe previews are about 2,048 px, loaded on demand.
- RAW previews come from the embedded JPEG (`rawpy`/LibRaw). Supported: CR2, CR3, NEF, ARW, RAF, RW2, ORF, DNG.
- XMP sidecars: optional checkbox on export, for darktable / Capture One / digiKam; Resolve ignores them.
- `Finish` also offers "Restore rejects", which moves files back out of `_rejected/`.

### Authoritative build documents (2026-12-09)

**Status: spec written, not built.** Bryan's go-ahead to start building (ticket T1) is the gate.

| File | Reader | Purpose |
|---|---|---|
| `SPEC.md` | builder agent | Authoritative v0.3 spec (§G/§C/§I/§T/§B), status APPROVED; `build --next` executes §T |
| `.agents/handoffs/2026-12-09-shotsift-v03-tickets.md` | builder agent | T1–T24 detail: Depends on / Files / Do / Acceptance / Done when |
| `.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md` | evaluator agent (not the builder) | Final evaluation/test protocol, evidence to capture, PASS/FAIL/BLOCKED rules |

The L1–L6 epics/stories and test additions that stood here are superseded by `SPEC.md`
(§G goals, §I invariants V1–V13, §T tasks T1–T24) and the acceptance protocol above.
The earlier open question (which camera bodies) is resolved: all LibRaw-supported
models; test corpus Canon, Sony, Nikon, Fujifilm, phone/drone DNG — see Decisions.

---

## v0.2 history — LAN web app (2026-12-06, superseded by v0.3)

Baseline at the 2026-12-06 audit: not deployed, CLI only, 13/13 unittest tests, no test CI.

### Method

1. **TDD red → green → refactor.** Every story starts with failing tests
   (red), then the minimum code to pass (green), then cleanup with tests still
   green. The red/green log is at the bottom.
2. **Red/green deployment gate.** A release candidate is started beside the
   live one, the smoke suite runs against it, and it is promoted only if smoke
   is green. If live smoke fails after the swap, the previous image is restored
   (`scripts/deploy.sh`).
3. **Definition of Done** for every story: acceptance tests pass, lint is clean,
   coverage holds (≥ 85 %), and the story is reachable from the UI or API.

### Architecture

```
Browser (vanilla JS SPA, no build step)
   │  fetch / multipart upload
   ▼
FastAPI app  (src/web/app.py, create_app(settings))
   ├── auth        optional shared access token → HttpOnly session cookie
   ├── jobs        save uploads → run pipeline in background → persist
   ├── store       SQLite (jobs, frames, rating overrides)
   └── static      index.html, app.js, app.css
   ▼
Culling engine (unchanged core, now a library: src/pipeline.py)
   ingest → vision (YuNet, focus, exposure, blink) → scoring (bursts, keeper)
   ▼
DATA_DIR/  shotsift.db · jobs/<id>/originals · jobs/<id>/previews
```

The CLI (`python -m src.main`) and the web app share `src/pipeline.py`.

### Epics and user stories

#### E0 — Foundation
| ID | Story | Acceptance criteria |
|---|---|---|
| S0.1 | As a developer I can run every test layer with one command. | `pytest` runs unit + integration; markers `e2e`, `smoke`, `perf` select layers; coverage ≥ 85 % enforced. |
| S0.2 | As a developer the culling pipeline is a library shared by CLI and web. | `score_paths(paths)` returns scored, burst-rated frames; CLI output unchanged (existing tests stay green). |

#### E1 — Upload and process an event
| ID | Story | Acceptance criteria |
|---|---|---|
| S1.1 | As a photographer I upload a batch of photos for an event from my browser. | `POST /api/jobs` (multipart) returns 202 with a job id; files stored under the job; UI has drag-and-drop and a file picker. |
| S1.2 | As a photographer I see processing status until results are ready. | Job moves `queued → processing → done` (or `failed` with an error); UI polls and then shows the gallery. |
| S1.3 | As a photographer I get a clear message for a bad upload. | Non-images → 415; too large → 413; too many files or none → 400/422; nothing is stored for a rejected job. |
| S1.4 | As an operator, jobs interrupted by a restart don't hang forever. | On startup, jobs left `queued`/`processing` become `failed` with a reason. |

#### E2 — Review picks
| ID | Story | Acceptance criteria |
|---|---|---|
| S2.1 | As a photographer I review frames grouped by burst with the best frame highlighted. | `GET /api/jobs/{id}/frames` returns frames with burst id, scores, stars, best flag; UI groups by burst and marks "Best". |
| S2.2 | As a photographer I can show only picks or all frames. | UI toggle filters to burst-best frames. |
| S2.3 | As a photographer I override a star rating and it sticks. | `PATCH …/frames/{fid}` with `rating` 0–5 (or `null` to reset); persisted; UI stars clickable; survives reload. |
| S2.4 | As a photographer I see recent events. | `GET /api/jobs` lists jobs newest first; UI list links to each. |
| S2.5 | As a photographer I cull fast from the keyboard and reject bad frames. | Focused photo: `1`–`5` rate, `0`/`X` reject, arrows move; Reject button toggles; rejected frames greyed out; single shots share one grid. |

#### E3 — Export
| ID | Story | Acceptance criteria |
|---|---|---|
| S3.1 | As a photographer I download XMP sidecars for Lightroom/Capture One. | `GET /api/jobs/{id}/export.zip` contains `<original>.xmp` per frame using the effective (overridden) rating, plus `summary.json`. |
| S3.2 | As a photographer I save out my keepers and import them into DaVinci Resolve. | `GET /api/jobs/{id}/export-photos.zip?min_rating=N` (default 3) holds the original photos in `<event>/<N stars>/` folders (Resolve turns them into bins), plus `resolve_metadata.csv` (File Name, Keywords, Comments) and `HOW-TO-IMPORT.txt`; 409 if nothing matches. Resolve does not read XMP ratings, so this is the Resolve path. |

#### E4 — Privacy and access
| ID | Story | Acceptance criteria |
|---|---|---|
| S4.1 | As a photographer I delete an event and all its files. | `DELETE /api/jobs/{id}` → 204; DB rows and files removed; subsequent GET → 404. |
| S4.2 | As an operator I can protect the app with an access token. | If `SHOTSIFT_ACCESS_TOKEN` is set, `/api/*` needs the session cookie or a bearer token, otherwise 401; `/healthz` stays open; UI shows a sign-in form. |
| S4.3 | As an operator I trust the app with untrusted filenames and input. | Path-traversal names are neutralised; filenames are never rendered as HTML; bad job ids → 404; security headers (CSP, nosniff, frame-deny, referrer policy) on every response. |

#### E5 — Operability and deployment
| ID | Story | Acceptance criteria |
|---|---|---|
| S5.1 | As an operator I can probe liveness and readiness. | `/healthz` → 200 `{status: ok}`; `/readyz` checks DB and data dir, 503 if not ready. |
| S5.2 | As an operator I run the app as a container. | Dockerfile (non-root, HEALTHCHECK), `compose.yaml` with a data volume, `.env.example`. |
| S5.3 | As a maintainer every push is verified. | `.github/workflows/ci.yml`: lint → unit+integration (coverage gate) → e2e (Playwright) → docker build → container smoke. |
| S5.4 | As an operator a deploy is gated and reversible. | `scripts/deploy.sh`: candidate on a staging port → smoke → promote → live smoke → automatic rollback on failure. |

#### E6 — Stage II roadmap (out of scope here)
Taste model from the photographer's own ratings, Hailo-10H port, FTP tethered
ingest, CLIP search, captions. Tracked in `docs/architecture.md`.

### Test strategy

| Layer | Where | What it proves | Runs in |
|---|---|---|---|
| Unit | `tests/unit/` | Scoring, bursts, EXIF parsing, vision helpers, XMP rendering, filename sanitising, settings, SQLite store, zip export | every `pytest`, CI |
| Integration | `tests/integration/` | HTTP API through FastAPI with the real pipeline and SQLite; CLI pipeline end to end; auth; startup recovery | every `pytest`, CI |
| Security | `tests/integration/test_security.py` | traversal, disguised non-images, oversize, bad ids, headers, auth bypass | every `pytest`, CI |
| Contract | `tests/integration/test_contract.py` | OpenAPI document exposes every public route with the documented methods | every `pytest`, CI |
| End-to-end | `tests/e2e/` (`-m e2e`) | Real uvicorn server + headless Chromium: upload → gallery → override → reload → export → delete; sign-in flow; basic accessibility (labels, alt text, named buttons) | CI e2e job |
| Smoke | `tests/smoke/` (`-m smoke`, `SHOTSIFT_BASE_URL`) | Against any running deployment: health, readiness, UI served, one-photo round trip, cleanup | CI after container start; `deploy.sh` before and after promotion |
| Performance | `tests/perf/` (`-m perf`) | 24 × 1080p frames processed within budget | CI e2e job |
| Static | ruff (lint), Bandit, Semgrep, CodeQL, TruffleHog | code quality and SAST | CI / existing workflows |

Commands:

```bash
pytest                                  # unit + integration + security + contract (coverage gate)
pytest -m e2e                           # browser end-to-end
pytest -m perf                          # performance budget
SHOTSIFT_BASE_URL=http://host:8080 pytest -m smoke   # smoke against a deployment
```

### Red/green log (2026-12-06, L390)

| Step | Red (observed failure) | Green |
|---|---|---|
| Baseline | 13 legacy tests pass; coverage 83 % < new 85 % gate | — |
| S0.2 pipeline library | 4 new tests: `ModuleNotFoundError: src.pipeline` | 17/17 |
| E1–E5 unit (settings, files, store, export) | 4 modules fail collection: `No module named src.web` | 37/37 unit |
| E1–E5 integration, security, auth, contract | conftest `ImportError` (no app) | 99/99, coverage 93 % |
| E2E (Playwright) | Written after the UI, so not test-first. Mutation check instead: removing the "Best" badge and rendering names via `innerHTML` turned 2 tests red | 5/5 after restore |
| Container smoke | Real bug: non-root user hit `PermissionError` on 0660 source files copied from the host | `chmod a+rX` in image → 4/4 smoke, container `healthy`, unauthenticated API 401 |
| Deploy gate drills | Broken candidate made `docker run` abort the script (exit 125, no RED message) | Gate hardened. Drills: first deploy GREEN; redeploy GREEN with data kept; forced live failure rolled back; broken candidate RED with live untouched |
| S3.2 Resolve photo export (2026-12-09) | 12 new unit/integration/contract/auth/security tests failed: `ImportError: build_photo_export`, missing route | 116/116 |
| S2.5 quick cull UI | New e2e journey failed: no Reject button | 6/6 e2e |
| UI regression (from screenshot with real photos) | E2E check "Sign out hidden in open mode" failed: CSS `display` overrode `[hidden]` | `[hidden]{display:none!important}` → 6/6 |
| Perf | — | 24 × 1080p frames in 3.9 s (0.16 s/frame) against a budget of 18 s |

Final local run: `pytest` 101 passed (93 % coverage) · `-m e2e` 5 passed ·
`-m perf` 1 passed · `-m smoke` 4 passed against the hardened container ·
`ruff` clean.

### Open decisions (v0.2)

- **Deployment target.** On demand on L390 (dev box) for now, by Bryan's call on 2026-12-09.
  3410 (production) is not used for this app.
- **Resolve CSV headers.** `File Name`, `Keywords` and `Comments` are not confirmed against a
  live Resolve (manual pages unavailable). The rating-folder bins work either way.
- **GHCR publishing.** Opt-in. Photo images are privacy-sensitive, so decide package visibility first.

### v0.3 build log (2026-12-09, full-send build of SPEC T1–T24)

| Stage | Red → Green evidence |
|---|---|
| T1–T2 reorganise + pairing | v0.2 suite replaced by new-layout tests; pairing/discovery V2/V3 green |
| T3–T5 metadata/preview/corpus | Scanner decoy bug found by test → marker-walking parser; corpus fetched 10/10 checksum-verified (1 manifest sha corrected from computed download after verifying Z9 metadata) |
| T6–T7 fast pipeline | Perf first failed: 0.49 s/photo sequential, 386 s extrapolated pooled at 1280 px on a noise fixture → DCT-scaled decode + 960 px scoring + photo-like fixture → 167 s extrapolated, first thumbs 1.04 s (V13) |
| T8–T11 store/server/API | Session-store deadlock found (`Lock` re-entry in apply_action) → `RLock`; V4/V6/V7 tests green |
| T12–T16 UI | Playwright journeys green (picker → grid → keys → loupe/compare/cheat sheet); folder-param regression found on deploy (token-strip URL bug) → URL-API fix + e2e regression test |
| T17–T20 moves/export/docs | File-safety suite green (pairs, clash, read-only rollback, byte-identical restore); Resolve TIFF + V9 single-source green |
| T19 RAW matrix | 10/10 listed + preview (iPhone DNG needed half-size develop fallback), 10/10 EXIF capture (pyexiv2), 9/10 genuine 16-bit TIFFs; Nikon Z9 HE gap → SPEC B1/V14 |
| Deploy (L390) | `scripts/setup.sh` ran clean (venv + desktop launcher); local app serving samples at 127.0.0.1 (session `done`, 10 photos in ~3 s); dhash ≥2⁶³ SQLite overflow found on deploy → hex-text storage + regression test |
| T23 retire v0.2 | `docker ps` shows no shotsift; images `shotsift:f9acde2`/`shotsift:live` removed |
| T21/T22 CI | Windows job failed 3x on test-only POSIX assumptions (Path.home, chmod, cp1252 reads) → fixed each from junit artifacts → CI green on ubuntu+windows+e2e (`40e4a97`); fresh-clone `setup.sh` verified on L390 |
| T24 acceptance | `scripts/acceptance.py` → `reports/acceptance-2026-12-09-linux.md` (builder-run; independent evaluator run still pending per protocol) |

| T25–T33 improvements (2026-12-11) | Score cache + spawn pool, resume races found by e2e (debounced persist capture-at-schedule; sort_mode persisted; form-restore guard) | Built + tested: 53 unit/integration + 6 e2e (range-select bulk + one-batch undo, sort, resume-after-reload, prefetch, export estimate); resume/export-resume/estimate tests green |
| VG4 weekly-raw dispatch | First dispatch: rate-limited (403). After quota reset: run 48731937986 raw job failed instantly on a bogus `actions/cache` SHA pin → fixed to `@v4` (`e3442fe`) → re-dispatch 48732542110: **raw job SUCCESS** (corpus fetched in CI, matrix green incl. named Z9 gap), all other jobs success | VG4 done |
| VG1 independent evaluator | Fresh-context general subagent on clean clone → `APIError: Insufficient Balance` (subagent pool credits exhausted, same failure as earlier delegations) | VG1 remains OPEN — needs an evaluator session with credits or Bryan; builder harness report is not substituted as the verdict |
| VG5 visual QA | Screenshots regenerated via `scripts/screenshots.py` (5 PNGs committed); by-eye tool unavailable twice | Geometry audit clean at 1400×900; by-eye PASS still pending |

Suites: `pytest` 52+ passed (coverage ≥85% gate on `shotsift/`) · `-m e2e` 2 passed ·
`-m perf` 1 passed · `-m raw` 1 passed (1 named LibRaw gap) · `ruff` clean.

---

## Audit hardening batch (2026-12-11) — built

Whole-repo ponytail audit (20 findings) turned into specced items: SPEC.md gains
goal G11, invariants V24–V38, tasks T34–T53 (§T) and bugs B2–B8 (§B); detail,
dependencies, sizes, and execution waves live in
`.agents/handoffs/2026-12-11-audit-spec-plan.md`. Bryan full-sent it the same
day (wave order accepted; T38 wipe-fresh; T42 cap 10 s; this session builds —
all four delegated subagents died on the known insufficient-balance pool error,
same as VG1, so the session implemented directly, test-first per ticket).

### Build log (2026-12-11)

| Wave | Commits | Evidence |
|---|---|---|
| 1 — T36, T37, T39, T34+T35 | `96f72ff`, `d9f0c1d`, `f1060c4`, `6e9705e` | Red-first reproductions for every Must bug, then fixes; suite gate 77 passed, 87.2% coverage |
| 2 — T38, T40 | `6aea9d9`, `32a6293` | Stable stem pids + prune (old-format DBs wiped fresh per Bryan), 409 single-job locks; e2e green incl. cookie flow |
| 3 — T44, T41, T43, T47, T45, T42, T46 | `3c80609`, `766eabd`, `900a863`, `423566d`, `620f49c`, `a399d9e`, `ab0dad5` | Loupe e2e red at exactly 2,000 imgs → windowed to ≤61 |
| 4 — T48, T49, T51, T50 | `ccb5f79`, `356436e`, `92520aa`, `195887f` | Grouping 2,000 frames 1.8s→0.012s measured; uvicorn 0.56 dropped `sock=`, verified `fd=` against a live socket instead |
| 5 — T52, T53 | `516e89d`, `2b22523` | Whole-tree grep evidence for every deletion; merges behaviour-preserving under the full suite |

Batch gate (builder-run): `scripts/acceptance.py` **PASS** — lint ok,
unit+integration 104 passed (88.97% coverage, gate 85%), e2e 7 passed,
perf 1 passed, raw 1 passed (previews 10/10, 16-bit TIFF 9/10, Nikon Z9 HE
gap = B1). Report: `reports/acceptance-2026-12-11-linux.md`. The independent
evaluator verdict (VG1) is still open and is not substituted by this run.
