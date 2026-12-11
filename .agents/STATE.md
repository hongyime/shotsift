# Current State

**Read order for v0.3:** `SPEC.md` (authoritative; T1–T24 done, improvements T25–T33 specced)
-> `.agents/handoffs/2026-12-09-shotsift-v03-tickets.md` ->
`.agents/handoffs/2026-12-09-v03-verification-backlog.md` (VG1–VG6 triage + T25–T33 order) ->
`.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md` (evaluator protocol).
Build evidence: `PLAN.md` v0.3 build log; machine-readable gate: `reports/acceptance-2026-12-11-linux.md` (latest).

- v0.3 built 2026-12-09 on L390 and deployed locally: run `.venv/bin/python -m shotsift`
  (setup via `scripts/setup.sh`; Windows via `scripts/setup.ps1`). Listens on 127.0.0.1
  only with a per-launch token printed in the startup URL. Data in
  `~/.local/share/shotsift`, cache in `~/.cache/shotsift` — never on the card.
- Suites: `pytest` 66 passed (86.5% coverage, gate 85%), `-m e2e` 6,
  `-m perf` 1 (V13 extrapolated 167s/2000, thumbs 1.04s), `-m raw` 1 (10/10 preview +
  EXIF; 9/10 16-bit TIFF, Nikon Z9 HE gap = SPEC B1/V14), ruff clean.
- The L390 v0.2 container and images are removed. There is no server/Docker/app to stop.
- Pending (detail: verification backlog VG1–VG6): (1) evaluator-agent acceptance run;
  (2) Bryan's Canon RAW samples in `tests/fixtures/raw/local/` (optional, gitignored);
  (3) real Resolve 21 import test (VG2); weekly `-m raw` first run via manual dispatch (VG4);
  visual QA by eye inside VG1 (VG5). Improvements T25–T33 built 2026-12-11 (score cache, resume, multi-select, queue, export estimate/resume, undo history, cache admin, prefetch).
- Executing-agent rules stand: follow SPEC §T, test-first, STATE updated per commit,
  read back before claiming done. Fleet default: Herdr shared-main, Codex terra lead.
- Known limits: macOS untested; no taste model/Hailo (deferred, as in v0.2);
  Nikon HE TIFFs await a LibRaw version that decodes them (exports record the failure).
