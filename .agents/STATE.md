# Current State

**Read order for v0.3:** `SPEC.md` (authoritative; T1–T20, T23, T24 done, T21/T22 pending CI
verification) -> `.agents/handoffs/2026-12-09-shotsift-v03-tickets.md` ->
`.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md` (evaluator protocol).
Build evidence: `PLAN.md` v0.3 build log; machine-readable gate: `reports/acceptance-2026-12-09-linux.md`.

- v0.3 built 2026-12-09 on L390 and deployed locally: run `.venv/bin/python -m shotsift`
  (setup via `scripts/setup.sh`; Windows via `scripts/setup.ps1`). Listens on 127.0.0.1
  only with a per-launch token printed in the startup URL. Data in
  `~/.local/share/shotsift`, cache in `~/.cache/shotsift` — never on the card.
- Suites at build: `pytest` 52+ passed (coverage gate 85% on `shotsift/`), `-m e2e` 2,
  `-m perf` 1 (V13 extrapolated 167s/2000, thumbs 1.04s), `-m raw` 1 (10/10 preview +
  EXIF; 9/10 16-bit TIFF, Nikon Z9 HE gap = SPEC B1/V14), ruff clean.
- The L390 v0.2 container and images are removed. There is no server/Docker/app to stop.
- Pending: (1) Windows CI green for T21/T22 (check the run on the build commit);
  (2) independent evaluator-agent acceptance run per the protocol (builder-run harness
  report exists; evaluator must be a different agent in a fresh session);
  (3) Bryan's real Canon RAW samples in `tests/fixtures/raw/local/` (optional, gitignored);
  (4) Bryan to try a real card end-to-end (cull -> Finish -> export into Resolve 21).
- Executing-agent rules stand: follow SPEC §T, test-first, STATE updated per commit,
  read back before claiming done. Fleet default: Herdr shared-main, Codex terra lead.
- Known limits: macOS untested; no taste model/Hailo (deferred, as in v0.2);
  Nikon HE TIFFs await a LibRaw version that decodes them (exports record the failure).
