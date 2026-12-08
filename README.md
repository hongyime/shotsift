# ShotSift

**Edge AI photo culling for event photographers — ASUS UGen AI League Stage I submission.**

ShotSift scores every frame as it's shot, groups bursts, rejects blinks and soft-focus frames, and writes the cull directly into XMP sidecars so Lightroom/Capture One picks it up on import. A live HTML gallery gives the client's social team usable picks during the event.

## Stage I prototype (this repo)

Working on laptop CPU, no accelerator required:

- **Ingest**: discovers JPEGs, extracts EXIF (datetime, camera, embedded ratings if present)
- **Vision**: YuNet face detection, Laplacian-variance focus scoring, histogram exposure scoring, heuristic blink detection
- **Scoring**: burst grouping by capture-time gaps (≤3s), per-burst keeper ranking (70% focus + 30% exposure, hard blink reject)
- **Output**: XMP sidecars beneath the output directory (rating, color label, keywords, caption), preview-backed HTML gallery, `summary.json`

### Web app (v0.2)

Upload an event's photos in the browser, review the picks grouped by burst, adjust star
ratings, download the XMP sidecars as a zip, and delete the event when you're done.
Everything runs on your own machine or LAN.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m src.web                 # http://127.0.0.1:8080
```

Configuration comes from `SHOTSIFT_*` environment variables (see `.env.example`).
Set `SHOTSIFT_ACCESS_TOKEN` before exposing the app on any network.

Container:

```bash
cp .env.example .env                        # set SHOTSIFT_ACCESS_TOKEN
docker compose up -d --build                # simple: read-only, non-root, healthchecked
# or, instead of compose:
scripts/deploy.sh                           # gated deploy: stage → smoke → promote → smoke → auto-rollback
```

### How to use it (photographer)

1. **New event:** name it and drop in the shoot's JPEGs, then press **Upload and cull**. Burst frames
   (≤ 3 s apart, same camera) are grouped, and the sharpest well-exposed frame of each is marked **Best**.
2. **Cull fast:** click a photo, then press `1`–`5` to rate, `0`/`X` to reject, and `←`/`→` to move.
   **Picks only** hides everything but the best frames.
3. **Save out the keepers:**
   - **Download photos for DaVinci Resolve**: original photos rated at or above the threshold you
     pick (default 3★), in one folder per rating. Unzip, then drag the event folder into Resolve's
     Media Pool so each rating becomes a bin. `resolve_metadata.csv` (File > Import Metadata To >
     Media Pool, match by filename) adds keywords and a score comment for Smart Bins.
   - **Download XMP sidecars (Lightroom)**: ratings and labels for Lightroom / Capture One.
4. **Delete event** removes every uploaded photo and preview from the server.

### CLI (batch mode)

```bash
.venv/bin/python -m src.main <input_dir> <output_dir>
```

### Tests

| Command | Layer |
|---|---|
| `pytest` | unit + integration + security + contract (coverage gate 85 %) |
| `pytest -m e2e --no-cov` | Playwright browser journeys against a real server |
| `pytest -m perf --no-cov` | performance budget |
| `SHOTSIFT_BASE_URL=http://host:8080 pytest -m smoke --no-cov` | smoke against any deployment (`SHOTSIFT_SMOKE_TOKEN` if protected) |

CI (`.github/workflows/ci.yml`) runs lint → tests → e2e/perf → container build + smoke.
See [PLAN.md](PLAN.md) for the epics, user stories, test strategy and red/green log.

**Deployment status:** runs on demand on L390 (`scripts/deploy.sh`; stop with `docker stop shotsift`).

### What's real vs. deferred

| Component | Stage I status |
|---|---|
| Face detection (YuNet) | ✅ Working |
| Focus / exposure scoring | ✅ Working |
| Blink reject (heuristic) | ✅ Working |
| Burst grouping (EXIF time) | ✅ Working |
| XMP sidecars | ✅ Working |
| HTML gallery | ✅ Working |
| **Taste model** | ❌ **Deferred to Stage II** |

**Taste model — honest status:** Bryan no longer uses Lightroom (subscription ended), so there is no rating history to train on. We sampled 17 event photos from his archive (across 5 events: Singapore Night Festival, SMU Patrons Day, NTUC Health Volunteer Day, YCS Commencement, YCS Network for Good): **zero embedded EXIF/XMP ratings found in all 17**. The prototype therefore uses a generic quality baseline (focus + exposure). Training a personal taste model on his own keep/reject history is documented as Stage II work, contingent on him re-rating a seed set.

No ratings were fabricated. The deck will present the taste model as a roadmap item, not a completed result.

## Stage II plan (if shortlisted)

Models moving to the Hailo-10H on the ASUS UGen300:

| Model | Task | Source |
|---|---|---|
| SCRFD | Face detection | Hailo Model Zoo (precompiled) |
| ArcFace | Face embeddings → identity clustering | Hailo Model Zoo (precompiled) |
| 3DDFA / landmarks | Eye aspect ratio → blink | Hailo Model Zoo or CPU fallback |
| CLIP image encoder | Semantic + aesthetic embedding | Hailo Model Zoo or CPU fallback |
| Qwen2-VL-2B | Caption + keywords (top picks only) | Hailo GenAI zoo |
| Qwen2-1.5B-FC | Natural-language photo search | Hailo GenAI zoo |

Custom logic (burst grouping, keeper scoring, taste-model head) stays on CPU — no Hailo compiler needed.

## Project structure

```
shotsift/
├── src/
│   ├── ingest/     # discovery, EXIF + embedded rating extraction
│   ├── vision/     # face detection, focus/exposure/blink scoring
│   ├── scoring/    # burst grouping, keeper ranking
│   ├── output/     # XMP writer, HTML gallery
│   ├── pipeline.py # shared culling pipeline (library)
│   ├── web/        # FastAPI app, SQLite store, job runner, static UI
│   └── main.py     # CLI entry point
├── tests/          # unit/ integration/ e2e/ smoke/ perf/
├── scripts/deploy.sh
├── docs/architecture.md
├── Dockerfile, compose.yaml, .env.example
├── samples/        # dev samples (not committed)
└── requirements.txt, requirements-dev.txt
```

## License

Private — ASUS UGen AI League submission.
