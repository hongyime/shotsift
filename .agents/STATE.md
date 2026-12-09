# Current State

**Read order for v0.3:** `SPEC.md` (authoritative, APPROVED) →
`.agents/handoffs/2026-12-09-shotsift-v03-tickets.md` (T1–T24 detail) →
`.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md` (evaluator protocol).
`PLAN.md` top section is the human summary (decisions + links); v0.2 history below it is kept.

- v0.3 spec/tickets/acceptance written 2026-12-09, **not built yet**. Next ticket is **T1**
  (reorganise into the `shotsift/` package, archive Stage I, remove Docker/compose/deploy/auth/upload).
  **Waiting on Bryan's go-ahead to start T1.**
- Waiting on Bryan (optional, does not block early tickets): real Canon RAW files from his
  bodies in `tests/fixtures/raw/local/` (gitignored) for the `-m raw` corpus alongside the
  CC0 samples from raw.pixls.us.
- Executing agent: follow `build --next` against `SPEC.md` §T, test-first (red → green logged
  in `PLAN.md`), update this file with every commit, read back before claiming done.
  Fleet default is Herdr shared-main with a Codex `gpt-5.6-terra` lead.
- Evaluator agent: a different agent from the builder, fresh session, clean clone of
  `origin/main`; runs the acceptance protocol and reports PASS / FAIL / BLOCKED. It never fixes code.

- App today (v0.2): ShotSift web app (FastAPI + SQLite + vanilla JS) on top of the culling engine.
  Plan, epics, stories and red/green log in `PLAN.md` (v0.2 history section).
- Runs on demand on L390 (dev box) via `scripts/deploy.sh` (container `shotsift`, Tailscale-only
  bind, access token in the gitignored `.env` on L390). Not on 3410 (Bryan 2026-12-09: no
  production server needed). Stop with `docker stop shotsift`; start with `docker start shotsift`.
  The container stays up until v0.3 ships, then it is stopped and removed (SPEC T23).
- Features: upload → burst grouping and best-of-burst → keyboard culling (1–5, 0/X, arrows) →
  export original photos in rating folders + `resolve_metadata.csv` for DaVinci Resolve, or XMP
  sidecars for Lightroom → delete event.
- Tests: `pytest` 116 pass (93 % coverage, gate 85 %); `-m e2e` 6; `-m perf` 1; `-m smoke` 4
  against the container; ruff clean. CI: `.github/workflows/ci.yml`.
- Was next (v0.2): Bryan to try the Resolve import on a real event. If Resolve rejects the CSV headers,
  export a metadata CSV from Resolve and match its headers in `src/web/export.py`.
- Open: keyboard culling works on the focused card only; no undo history.
