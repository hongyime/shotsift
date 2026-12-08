# ShotSift Web App — Delivery Plan

Status baseline (2026-12-06 audit):

- **Not deployed.** No server, container, hosting config, GitHub Pages site or
  GitHub deployment existed. CI ran only security scans; no workflow ran tests.
- **Functioning only as a CLI.** `python -m src.main <in> <out>` worked and
  13/13 unittest tests passed. The "gallery" was a static HTML file.

Goal: turn the culling engine into a functioning, tested, deployable web
application that a photographer can use from a browser on the venue LAN.

## Method

1. **TDD red → green → refactor.** Every story starts with failing tests
   (red), then the minimum code to pass (green), then cleanup with tests still
   green. The red/green log is at the bottom.
2. **Red/green deployment gate.** A release candidate is started beside the
   live one, the smoke suite runs against it, and it is promoted only if smoke
   is green. If live smoke fails after the swap, the previous image is restored
   (`scripts/deploy.sh`).
3. **Definition of Done** for every story: acceptance tests pass, lint is clean,
   coverage holds (≥ 85 %), and the story is reachable from the UI or API.

## Architecture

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

## Epics and user stories

### E0 — Foundation
| ID | Story | Acceptance criteria |
|---|---|---|
| S0.1 | As a developer I can run every test layer with one command. | `pytest` runs unit + integration; markers `e2e`, `smoke`, `perf` select layers; coverage ≥ 85 % enforced. |
| S0.2 | As a developer the culling pipeline is a library shared by CLI and web. | `score_paths(paths)` returns scored, burst-rated frames; CLI output unchanged (existing tests stay green). |

### E1 — Upload and process an event
| ID | Story | Acceptance criteria |
|---|---|---|
| S1.1 | As a photographer I upload a batch of photos for an event from my browser. | `POST /api/jobs` (multipart) returns 202 with a job id; files stored under the job; UI has drag-and-drop and a file picker. |
| S1.2 | As a photographer I see processing status until results are ready. | Job moves `queued → processing → done` (or `failed` with an error); UI polls and then shows the gallery. |
| S1.3 | As a photographer I get a clear message for a bad upload. | Non-images → 415; too large → 413; too many files or none → 400/422; nothing is stored for a rejected job. |
| S1.4 | As an operator, jobs interrupted by a restart don't hang forever. | On startup, jobs left `queued`/`processing` become `failed` with a reason. |

### E2 — Review picks
| ID | Story | Acceptance criteria |
|---|---|---|
| S2.1 | As a photographer I review frames grouped by burst with the best frame highlighted. | `GET /api/jobs/{id}/frames` returns frames with burst id, scores, stars, best flag; UI groups by burst and marks "Best". |
| S2.2 | As a photographer I can show only picks or all frames. | UI toggle filters to burst-best frames. |
| S2.3 | As a photographer I override a star rating and it sticks. | `PATCH …/frames/{fid}` with `rating` 0–5 (or `null` to reset); persisted; UI stars clickable; survives reload. |
| S2.4 | As a photographer I see recent events. | `GET /api/jobs` lists jobs newest first; UI list links to each. |
| S2.5 | As a photographer I cull fast from the keyboard and reject bad frames. | Focused photo: `1`–`5` rate, `0`/`X` reject, arrows move; Reject button toggles; rejected frames greyed out; single shots share one grid. |

### E3 — Export
| ID | Story | Acceptance criteria |
|---|---|---|
| S3.1 | As a photographer I download XMP sidecars for Lightroom/Capture One. | `GET /api/jobs/{id}/export.zip` contains `<original>.xmp` per frame using the effective (overridden) rating, plus `summary.json`. |
| S3.2 | As a photographer I save out my keepers and import them into DaVinci Resolve. | `GET /api/jobs/{id}/export-photos.zip?min_rating=N` (default 3) holds the original photos in `<event>/<N stars>/` folders (Resolve turns them into bins), plus `resolve_metadata.csv` (File Name, Keywords, Comments) and `HOW-TO-IMPORT.txt`; 409 if nothing matches. Resolve does not read XMP ratings, so this is the Resolve path. |

### E4 — Privacy and access
| ID | Story | Acceptance criteria |
|---|---|---|
| S4.1 | As a photographer I delete an event and all its files. | `DELETE /api/jobs/{id}` → 204; DB rows and files removed; subsequent GET → 404. |
| S4.2 | As an operator I can protect the app with an access token. | If `SHOTSIFT_ACCESS_TOKEN` is set, `/api/*` needs the session cookie or a bearer token, otherwise 401; `/healthz` stays open; UI shows a sign-in form. |
| S4.3 | As an operator I trust the app with untrusted filenames and input. | Path-traversal names are neutralised; filenames are never rendered as HTML; bad job ids → 404; security headers (CSP, nosniff, frame-deny, referrer policy) on every response. |

### E5 — Operability and deployment
| ID | Story | Acceptance criteria |
|---|---|---|
| S5.1 | As an operator I can probe liveness and readiness. | `/healthz` → 200 `{status: ok}`; `/readyz` checks DB and data dir, 503 if not ready. |
| S5.2 | As an operator I run the app as a container. | Dockerfile (non-root, HEALTHCHECK), `compose.yaml` with a data volume, `.env.example`. |
| S5.3 | As a maintainer every push is verified. | `.github/workflows/ci.yml`: lint → unit+integration (coverage gate) → e2e (Playwright) → docker build → container smoke. |
| S5.4 | As an operator a deploy is gated and reversible. | `scripts/deploy.sh`: candidate on a staging port → smoke → promote → live smoke → automatic rollback on failure. |

### E6 — Stage II roadmap (out of scope here)
Taste model from the photographer's own ratings, Hailo-10H port, FTP tethered
ingest, CLIP search, captions. Tracked in `docs/architecture.md`.

## Test strategy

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

## Red/green log (2026-12-06, L390)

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

## Open decisions

- **Deployment target.** On demand on L390 (dev box) for now, by Bryan's call on 2026-12-09.
  3410 (production) is not used for this app.
- **Resolve CSV headers.** `File Name`, `Keywords` and `Comments` are not confirmed against a
  live Resolve (manual pages unavailable). The rating-folder bins work either way.
- **GHCR publishing.** Opt-in. Photo images are privacy-sensitive, so decide package visibility first.
