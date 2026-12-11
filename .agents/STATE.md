# Current State

**Read order for v0.3:** `SPEC.md` (authoritative; T1–T24 done, improvements T25–T33 specced)
-> `.agents/handoffs/2026-12-09-shotsift-v03-tickets.md` ->
`.agents/handoffs/2026-12-09-v03-verification-backlog.md` (VG1–VG6 triage + T25–T33 order) ->
`.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md` (evaluator protocol).
**Audit batch (2026-12-11, specced not built):** 20 whole-repo audit findings mapped 1:1 to
SPEC T34–T53 / invariants V24–V38 / bugs B2–B8, goal G11 ->
`.agents/handoffs/2026-12-11-audit-spec-plan.md` (per-ticket detail + wave/owner execution order).
Next build step when Bryan says go: Wave 1 (T37, T36, T39, T34→T35).
Build evidence: `PLAN.md` v0.3 build log; machine-readable gate: `reports/acceptance-2026-12-11-linux.md` (latest).

- v0.3 built 2026-12-09 on L390 and deployed locally: run `.venv/bin/python -m shotsift`
  (setup via `scripts/setup.sh`; Windows via `scripts/setup.ps1`). Listens on 127.0.0.1
  only with a per-launch token printed in the startup URL. Data in
  `~/.local/share/shotsift`, cache in `~/.cache/shotsift` — never on the card.
- Suites: `pytest` 66 passed (86.5% coverage, gate 85%), `-m e2e` 6,
  `-m perf` 1 (V13 extrapolated 167s/2000, thumbs 1.04s), `-m raw` 1 (10/10 preview +
  EXIF; 9/10 16-bit TIFF, Nikon Z9 HE gap = SPEC B1/V14), ruff clean.
- The L390 v0.2 container and images are removed. There is no server/Docker/app to stop.
- Pending (detail: verification backlog VG1–VG6): VG1 independent evaluator run BLOCKED
  2026-12-11 (fresh subagent died on Insufficient Balance; needs a credited evaluator
  session or Bryan); VG2 real Resolve 21 import test (Bryan); VG3 Bryan's Canon RAW
  samples (optional); VG5 by-eye visual PASS (tool unavailable; screenshots committed).
  VG4 weekly-raw dispatch DONE (run 48732542110 raw SUCCESS). Improvements T25–T33 built.
- Executing-agent rules stand: follow SPEC §T, test-first, STATE updated per commit,
  read back before claiming done. Fleet default: Herdr shared-main, Codex terra lead.
- Known limits: macOS untested; no taste model/Hailo (deferred, as in v0.2);
  Nikon HE TIFFs await a LibRaw version that decodes them (exports record the failure).
