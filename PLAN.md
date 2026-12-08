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
| Export | Choose RAW / JPEG / both per export and a minimum rating; the destination folder is picked each time; copies into `<dest>/<event>/<N stars>/`; no zip |
| Grading target | DaVinci Resolve 21 Photo page (opens CR3, NEF, RAF, RW2; Sony ARW only on newer bodies). Its stars live in the Resolve project and XMP is not confirmed, so rating folders carry the cull |
| L390 upload server | **Removed**: Docker, compose, token auth, `deploy.sh`, upload flow. The running container stays until v0.3 ships, then it is stopped |
| Stage I material | Moved to `archive/stage1-submission/` |

### Defaults chosen by Claude (override any of them)

- Folder picker: an in-app folder browser served by the local app, with removable drives listed first (Windows drive letters, `/media/$USER`, `/run/media/$USER`).
- Session memory: ratings are saved per card folder in a local SQLite file under the user data dir (`%LOCALAPPDATA%\ShotSift`, `~/.local/share/shotsift`), never on the card. Re-opening the card resumes the cull.
- Thumbnails and previews are cached in the user cache dir, not on the card. Grid thumbnails are about 400 px / 30 KB; loupe previews are about 2,048 px, loaded on demand.
- RAW previews come from the embedded JPEG (`rawpy`/LibRaw). Supported: CR2, CR3, NEF, ARW, RAF, RW2, ORF, DNG.
- XMP sidecars: optional checkbox on export, for darktable / Capture One / digiKam; Resolve ignores them.
- `Finish` also offers "Restore rejects", which moves files back out of `_rejected/`.

### Epics and user stories (v0.3)

| ID | Story | Acceptance criteria |
|---|---|---|
| **L1 Open a card** | | |
| L1.1 | As a photographer I open a card folder and see thumbnails fast. | Folder browser shows removable drives first; on open, the first screen of thumbnails appears in < 5 s for 2,000 photos; scoring continues in the background with progress "n / N". |
| L1.2 | RAW, RAW+JPEG and JPEG-only cards all work. | Pairs merge on base name; RAW-only uses the embedded preview; each photo shows a badge `RAW`, `JPG` or `RAW+JPG`. |
| L1.3 | Re-opening a card resumes my cull. | Ratings, rejects and view position restored for the same folder. |
| **L2 Fast scoring** | | |
| L2.1 | 2,000 photos are scored within 5 minutes on the laptop. | Reduced-size decode (JPEG draft / embedded preview), face detection at ≤ 1,280 px, multiprocessing across cores; perf test uses **real-size** 24 MP fixtures. |
| L2.2 | Bursts are found even when capture time is missing. | Falls back to file order plus visual similarity; capture time from EXIF when present. |
| **L3 Review UX** | | |
| L3.1 | Grid view scrolls smoothly at 2,000 photos. | Virtualised grid (≤ ~200 DOM cards); 60 fps scroll; lazy thumbnails. |
| L3.2 | Loupe view: one big photo + filmstrip. | `L`/`Space` opens it; `1`–`5` rate, `0`/`X` reject, auto-advance toggle, `Z` zoom to 100 % to check eyes/focus. |
| L3.3 | Compare view picks the burst winner. | `C` shows the current burst side by side; arrows move, `1`–`5` rate the highlighted frame. |
| L3.4 | AI suggests, I decide. | Photos start unrated; hint chips (Best, Soft, Blink, Dark, Bright); "Accept AI picks" bulk-applies; filter by hint. |
| L3.5 | Undo and a shortcut cheat sheet. | `Ctrl+Z` undoes the last rating/reject; `?` shows every key. |
| **L4 Finish and export** | | |
| L4.1 | Finish moves rejects aside, reversibly. | Confirmation shows counts; RAW+JPEG halves move together into `_rejected/`; "Restore rejects" moves them back; never deletes. |
| L4.2 | Export keepers for Resolve 21. | Pick destination, min rating, RAW/JPEG/both; copies (with progress) into `<dest>/<event>/<N stars>/`; writes `SHOTSIFT-EXPORT.txt` + `manifest.csv`; verifies the copy by file size. |
| L4.3 | Every export type is documented in three places. | In-app "What's in this export?" panel next to each export button; a README written into each export folder; the README "Exports" section. All three come from one source text. |
| **L5 Install and run** | | |
| L5.1 | One-time setup on Windows and Debian. | `scripts/setup.ps1` / `scripts/setup.sh` create the venv and a desktop shortcut; `shotsift` launcher opens the browser at a free localhost port. |
| L5.2 | The app never listens on the network. | Binds `127.0.0.1` only; test asserts it. |
| **L6 Codebase** | | |
| L6.1 | Files are neatly organised. | `src/` → `shotsift/` package: `core/` (ingest, raw, vision, scoring, pipeline), `library/` (sessions, pairing, file moves), `export/`, `app/` (local server, routes, `static/`), `cli.py`; Stage I material → `archive/stage1-submission/`; Docker/deploy/auth removed. |
| L6.2 | CI proves Windows and Linux. | Test matrix on `ubuntu-latest` + `windows-latest`; e2e on Linux. |

### Test additions (v0.3)

- **Real-size perf fixtures**: generated 24 MP JPEGs. The perf budget is checked against 2,000-photo extrapolation, not 1080p.
- **RAW**: unit tests mock LibRaw; an optional `-m raw` test runs on real RAW files from `tests/fixtures/raw/` (gitignored, supplied locally).
- **File-safety tests**: Finish/Restore never deletes, keeps pairs together, survives name clashes and read-only cards, and is idempotent.
- **E2E**: open folder → grid → loupe keys → compare → accept AI → finish → export to a temp folder → verify files and README.
- **Visual check**: screenshot review with real sample photos at each UI milestone.

### Open question

- Camera bodies used (Canon / Nikon / Sony / Fuji). This decides which RAW formats to test first and whether Resolve can open Sony ARW from those bodies.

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
