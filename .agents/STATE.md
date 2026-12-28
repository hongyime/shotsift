# Current State

**T60 Windows clean-clone smoke built (2026-12-28):** `scripts/windows_setup_smoke.ps1`
clones the checked revision into a temp dir, builds a disposable `DCIM/100SMOKE`
card fixture from copied samples, runs the clone's `scripts/setup.ps1`, launches
the generated launcher with `--no-browser` (data/cache isolated via
`SHOTSIFT_DATA_DIR`/`SHOTSIFT_CACHE_DIR`), asserts `/api/health` 200 and a
headless-Edge rendered landing screenshot with a fresh profile, then in
`finally` stops processes and removes clone/card/data/cache/profile/logs plus
only shortcuts targeting the temp clone (prior shortcuts restored). Token is
redacted from all artifacts. CI gains a separately named "T60 Windows
clean-clone smoke" step (windows-latest) uploading redacted diagnostics only
on failure. Static regressions in `tests/unit/test_windows_setup_smoke_script.py`.
Linux: 113 passed, ruff clean. Audited PASS (all seven phases) on Prawn-T14 at
e9280a0; evidence in `reports/t60-windows-smoke-2026-12-28/` and the T14-local
`shotsift-t14-evidence` dir. CI run 52202174955 green, including the Windows
T60 step, Linux e2e and perf. Acceptance harness PASS:
`reports/acceptance-2026-12-28-linux.md`. T61 manual items (physical SD card,
Resolve import) remain blocked on Bryan/hardware.

**T14 Windows setup repair (2026-12-21, audited 2026-12-28):** `scripts/setup.ps1`
now invokes `py -3` / `python` as a command plus argument array (no
`Invoke-Expression`), checks the venv's `Scripts\\pip.exe` before installing
dependencies, and reports failed venv/pip/dependency commands clearly. The
launcher and shortcut block is unchanged. A focused static regression test was
added in `tests/unit/test_windows_setup_script.py`. Linux checks pass: focused
test 1/1 (`--no-cov`), `ruff check shotsift scripts tests`, and default pytest
111 passed, 19 deselected, 89% coverage (known SQLite ResourceWarnings). Committed
in 9b90cc6; Windows/PowerShell execution audited via the T60 smoke PASS above.

**Virtual-media acceptance (2026-12-21, prawn-l390):** No physical removable
SD/USB media was attached (`lsblk`: internal `nvme0n1` only); local card
copy/image inspection found no candidate, and bounded CIFS-share inspection was
inconclusive. The ten-file CC0 RAW corpus was checksum-verified, copied only
to a `mktemp` virtual `DCIM/100VIRT`, then scanned/cull-tested: 2 rejected,
Finish/Restore moved/restored 2 with no errors, 8 rated RAWs exported with
source-matching hashes, and both virtual-card and corpus pre/post SHA-256
listings matched. Temp roots are removed. Resolve is not installed and has no
project/scripting traces; the official Resolve 21 Linux download requires
personal registration details, so no download/install occurred. Evidence:
`reports/virtual-media-acceptance-2026-12-21-l390.md`. Next: attach a physical
card/USB for the real-media pass and provide Resolve or approve its registration
details for actual import verification.

**T58/T59/T61 deployment decision (2026-12-21):** T58's reproducible normal-fixture
measurement now covers rate (`1`), Loupe (visible control), and shortcut discovery
(visible Help) at 1400x900 and 390x844, each completing within 10 seconds. The gate
is not met: no failures and T54's smaller layout correction was accepted, not
rejected; no palette was added. T59 isolation passed: tracked `demo/` is only
`index.html` + `demo.css`, with no app/network/data surface. Under the user's approved
deployment action, Vercel production now serves only those two source files at
https://shotsift.vercel.app and https://shotsift.hong-yi.me, visibly labelled
non-functional; the old misleading app shell is gone. Evidence:
`reports/t58-t61-deployment-decision-2026-12-21.md`. Next: independent T61
audit/Windows smoke/manual SD+Resolve evidence before any functional release claim.

**Release lint repair (2026-12-19):** Ruff's import sorter and formatter repaired
the sole I001 in `tests/unit/test_visual_demo_markup.py`, without changing test
behavior. `ruff check shotsift scripts tests`, formatter check, every UI-module
`node --check`, and full pytest passed (110 passed; known SQLite ResourceWarnings
only). No deploy. Next: push the authorized fix commit and monitor its GitHub CI.

**T54 completed and lead-audited (2026-12-19):** The deck is viewport-bounded;
narrow sessions compact top controls and default the accessible left rail closed while
desktop rails remain expanded. T54 browser assertions now bound desktop/narrow canvas
and filmstrip geometry plus vertical/horizontal overflow; T55 covers the narrow
closed-by-default rail before its existing keyboard path. `node --check`, markup 3/3,
focused T54–T57 e2e 4/4, and all browser journeys 15/15 passed. No API, persistence,
palette, dependency, or user-file changes; temporary repro material was removed. Next:
T60/T61 only if separately assigned. Waiting on Bryan: any later release/deploy decision.

**T55–T57 complete (2026-12-19):** Added client-only, deck-gated presentation controls: accessible left-rail/inspector collapse with focus restoration, default-off Lights Out chrome dimming, and a default-off Loupe/Compare metadata overlay derived from the shared focus renderer. No API, persistence, C6 mapping, backend, dependency, or T58 palette change. Markup checks 3/3 and focused browser journeys T55–T57 3/3 passed; no push or deploy. Next: only T54/T60/T61 work if separately assigned; T58 remains deferred. Waiting on Bryan: any later release/deploy decision.

**T59 complete (2026-12-19):** Added a separately addressable, dependency-free `demo/` visual study with visible/accessible “Visual demo — non-functional” copy and CSS-only abstract tiles. It has no scripts, controls, local-app coupling, customer imagery, or network/data references; `tests/unit/test_visual_demo_markup.py` locks those V40 boundaries (3 passed). Demo files remain outside `/static/`; no push or deploy occurred. Next implementation must follow the T54–T61 traces and keep V4/V8/V31/V38/C6 intact.

**Deck redesign (2026-12-18, in progress):** step 1 - landing stays the session gateway; deck chrome (view switch, session actions, workspace) appears only after a scan completes; scan progress is a centered transition panel. Review fix: every scan resets to the transition state (body.deck removed, toolbar hidden), a scan error restores the landing with the error visible, and `#toolbar[hidden]` is explicit in CSS. e2e 9/9 x3 (2 new state-transition assertions; the scan-error one waits on the #appError observable first, no race). Step 2: deck topology - left rail (session/filter/order/history), central Grid/Loupe/Compare
canvas, right inspector (moved `#loupeMeta`), bottom filmstrip dock; responsive reflow at 1100/820px,
no horizontal overflow at 390px. Step 3: shared focus renderer feeds inspector + one bounded
filmstrip in every view; grid cards use roving tabindex (one tab stop); compare highlight drives
the same inspector. e2e 11/11. Step 4: Finish/Restore go through one opaque, accessible safety sheet with
state-derived preflight (rejected/moved counts, pairs together, `_rejected/` destination,
reversible, no deletion), returned result + direct Restore, same API calls and semantics;
export estimate styling aligned; duplicate `#historyBtn` removed (single control in rail)
with a unique-id markup test; safety e2e isolated on a throwaway card. e2e 12/12 x2,
pytest 106, integration safety 7. Redesign steps 1-4 done; pending Bryan's deployment vet.

**Done, verified, committed (2026-12-16):** Scope C front-end redesign from
`/home/bryan/.codex/attachments/3a3ba7dd-5ee7-4b48-a034-abd9ad2a85fe/approved-plan.md`
(Codex implementation, independently verified here). Static front-end files only: API contracts,
stable selector IDs, keyboard culling, and grid/filmstrip virtualisation remain intact.
Evidence: `node --check` all UI modules, `ruff check shotsift scripts tests`, `pytest` (104 passed,
88.97% coverage), and the e2e browser suite (7/7, Playwright) pass. The browser ban was lifted for
this verification; one grid overflow bug (card width ignored `#gridScroll` padding) was fixed.
Untracked `out/` and `samples/*.xmp` belong to Bryan and are untouched.

**Vercel UI preview (2026-12-16):** static front end deployed at https://shotsift.vercel.app and
https://shotsift.hong-yi.me (project `shotsift`, team theprawnvercel; CLI deploy of the static
dir, UI only - culling/export still need the local FastAPI app).

**Windows CI fix (2026-12-18):** pre-existing windows-latest failures fixed: pids are now '/'-separated on every OS (discover.py) and the CLI hands the pre-bound socket to uvicorn.Server.run(sockets=...) instead of a Unix-only fd (cli.py); unit tests updated.

**Read order for v0.3:** `SPEC.md` (authoritative; T1–T24 done, improvements T25–T33 specced)
-> `.agents/handoffs/2026-12-09-shotsift-v03-tickets.md` ->
`.agents/handoffs/2026-12-09-v03-verification-backlog.md` (VG1–VG6 triage + T25–T33 order) ->
`.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md` (evaluator protocol).
**Audit batch (2026-12-11, BUILT):** 20 whole-repo audit findings mapped 1:1 to
SPEC T34–T53 / invariants V24–V38 / bugs B2–B8, goal G11 ->
`.agents/handoffs/2026-12-11-audit-spec-plan.md` (per-ticket detail + wave/owner execution order).
All 20 built test-first in this session (delegated subagents died on the known
insufficient-balance pool error), commits `96f72ff`..`2b22523`; builder-run
acceptance PASS. Note T38 changed the pid format: existing local DBs are wiped
fresh on first rescan (Bryan's decision) — reopening a card re-derives ratings
storage, score cache is unaffected.
Build evidence: `PLAN.md` v0.3 build log; machine-readable gate: `reports/acceptance-2026-12-11-linux.md` (latest).

- v0.3 built 2026-12-09 on L390 and deployed locally: run `.venv/bin/python -m shotsift`
  (setup via `scripts/setup.sh`; Windows via `scripts/setup.ps1`). Listens on 127.0.0.1
  only with a per-launch token printed in the startup URL. Data in
  `~/.local/share/shotsift`, cache in `~/.cache/shotsift` — never on the card.
  Audit batch T34–T53 deployed 2026-12-11 on L390 (pushed `a6d7f1c`, setup clean,
  instance running detached; port/token rotate per launch — see `/tmp/opencode/shotsift-deploy.log`
  for the current one, or relaunch from the desktop launcher).
- Suites (2026-12-11, post audit batch): `pytest` 104 passed (88.97% coverage, gate 85%),
  `-m e2e` 7, `-m perf` 1 pass, `-m raw` 1 pass (10/10 preview + EXIF; 9/10 16-bit TIFF,
  Nikon Z9 HE gap = SPEC B1/V14), ruff clean; `scripts/acceptance.py` verdict PASS.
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

## VG1 evaluator run (2026-12-28): FAIL, D1 since fixed
Report: reports/vg1-evaluator-2026-12-28.md. D1 (Compare clipped) and the e2e
helper race behind the test_t55 CI timeout are fixed; VG1 not re-run. Open:
D2 (Restore leaves _rejected/ note); test_t56 failed once in 11 local runs, cause unknown.
Waiting on Bryan: real SD card run, own Canon samples (VG3).

