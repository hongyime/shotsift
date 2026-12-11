# ShotSift v0.3 — verification backlog & improvement triage

> Read order: `SPEC.md` (authoritative; improvements specced as G9–G10, C7–C11,
> V15–V23, T25–T33) → `.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md`
> (evaluator protocol) → this file (what is unverified, who owns it, in what order).

Status at triage (2026-12-09): v0.3 built and pushed (T1–T24 done). The automated
gate passes builder-run (`reports/acceptance-2026-12-09-linux.md`). Everything
below is *manual* verification the builder could not honestly self-certify, plus
the next improvements, specced in SPEC.md §T as T25–T33.

## Verification gaps — triage

| ID | Gap | Pri | Owner | Effort | Blocks |
|---|---|---|---|---|---|
| VG1 | Independent evaluator acceptance run (protocol §§1–9) | P1 | Evaluator agent (≠ builder) | 1–2 h | Any claim of verified PASS |
| VG2 | Real Resolve 21 import test (RAW + TIFF, rating-folder bins) | P1 | Bryan | 30 min | "Resolve-ready" claim (G6) |
| VG3 | Bryan's Canon RAW samples in the `-m raw` matrix | P2 | Bryan | 10 min | Canon-first confidence (T3/T4) |
| VG4 | Weekly `-m raw` CI job never yet executed | done | Any agent with `gh` auth | — | Corpus-drift detection (T22); first dispatch run 48732542110 raw job SUCCESS 2026-12-11 (after fixing a bogus actions/cache SHA pin) |
| VG5 | Visual QA by eye at 1400×900 and 1280×720 | P2 | Evaluator (inside VG1) | 30 min | UX sign-off (§6 of protocol); screenshots regenerated, geometry audit clean, by-eye pending |
| VG6 | STATE.md stale "T21/T22 pending CI" line | done | — | — | Fixed in the speccing commit; SPEC all-done + CI green on `40e4a97` |

Recommended order: **VG4** (dispatch now, proves the weekly job while doing other
steps) → **VG3** (when Bryan drops files) → **VG2** (needs one export; can use the
deployed samples session) → **VG5+VG1** (evaluator run last, sweeping up VG5 and
re-checking VG2/VG3 evidence).

### VG1 — Independent evaluator acceptance run (P1)

Per `.agents/handoffs/2026-12-09-shotsift-v03-acceptance.md`, by an agent that did
not build v0.3, fresh session, clean clone of `origin/main`:

1. `git clone` → `scripts/setup.sh` (Debian) → `python scripts/fetch_raw_samples.py`.
2. `python scripts/acceptance.py` — automated gate (§2).
3. Goal-by-goal evidence table with actuals (§3), RAW matrix (§4, incl. the named
   Z9 HE gap), real-photo pass (§5), UX review (§6 = VG5), security spot-checks
   including a curl from another tailnet machine (§7), cleanup check (§8).
4. Commit `reports/acceptance-<date>-<os>.md`; verdict PASS / FAIL / BLOCKED.
   Defects → SPEC §B via backprop. The evaluator never fixes code.

Done when: a committed evaluator report exists at a HEAD ≥ the build commits,
written by a session that is not the builder's.

Status 2026-12-11: ATTEMPTED AND BLOCKED — a fresh-context general subagent was
dispatched on a clean clone at HEAD `e3442fe`+ and died immediately with
`APIError: Insufficient Balance` (the same subagent credit pool that failed the
earlier writing delegations). VG1 remains OPEN: it needs an evaluator session
with available credits (or Bryan running the protocol). The builder does not
self-certify in its place; the builder-run harness reports remain evidence,
not the VG1 verdict.

### VG2 — Real Resolve 21 import test (P1, owner: Bryan)

The one core promise never exercised in the real application:

1. From the deployed app, export keepers (any rating ≥ 3★) including at least one
   RAW Resolve 21 cannot open natively (corpus Sony ARW works if Bryan's bodies are all Canon).
2. In DaVinci Resolve 21 Photo page: add the export folder; confirm rating folders
   become bins/albums; open a CR3/NEF/RAF RAW and the fallback 16-bit TIFF;
   confirm the TIFF reads as 16-bit and grades sanely.
3. Record: Resolve version/build, what opened, what didn't, screenshots.
4. Defects → SPEC §B (e.g. support-table corrections feed T19's toml with a new cite date).

Done when: a note in PLAN.md's build log (or the VG1 evaluator report) records the
Resolve version and per-format open results. Until then G6 is "implemented", not "verified".

### VG3 — Bryan's Canon samples (P2, owner: Bryan)

Copy 2–3 files per body (CR2 and/or CR3 incl. C-RAW if available) to
`tests/fixtures/raw/local/` (gitignored — they never enter git), then:

```bash
python scripts/fetch_raw_samples.py          # CC0 corpus (idempotent)
.venv/bin/python -m pytest -m raw --no-cov   # matrix now includes local/ Canon rows
```

Done when: matrix rows for Bryan's bodies are green (listed/preview/EXIF/TIFF)
or any gap is named like B1. Optional and unblocking for nothing else — the CC0
Canon rows already cover the code paths.

### VG4 — Weekly RAW CI job (P2)

The `raw` job only runs on schedule (`cron: "41 3 * * 1"`) or manual dispatch; it
has never executed. Don't wait for Monday:

```bash
gh workflow run ci.yml --ref main   # raw job runs on workflow_dispatch by design
gh run watch <id>                    # confirm raw job green + corpus cache populated
```

Note: `gh` API rate limits were hit repeatedly during the build (shared user
quota); if dispatch/list calls 403, wait and retry — the schedule will also catch it.
Done when: one completed green `raw` job run exists (manual or scheduled).

Status 2026-12-11: DONE — manual dispatch run 48732542110 (head `e3442fe`):
raw job SUCCESS (corpus fetched in CI, `-m raw` green incl. named Z9 HE gap),
all other jobs also success. First attempt 48731937986 failed only on a bogus
`actions/cache` SHA pin in the workflow (fixed to `@v4` in `e3442fe`).

### VG5 — Visual QA by eye (P2, inside VG1 §6)

Screenshots were captured in `/tmp/shotsift-shots/` during the build but the
visual-review tool failed, and `/tmp` is ephemeral. Regenerate deterministically
against a local server with the `samples/` folder (Playwright, 1400×900 and
1280×720: grid, loupe, compare, export panel), eyeball against the protocol §6
checklist (no overlap/overflow, AI hint vs user rating unambiguous, focus visible,
errors actionable), and keep the PNGs under `reports/screenshots/` as evidence.
Findings become §B rows or fixes via new tickets; PASS requires the checklist clean.

Status 2026-12-11: screenshots regenerated deterministically (`scripts/screenshots.py`
→ `reports/screenshots/`, 1400×900 grid/loupe/compare/export + 1280×720 grid).
By-eye review tool was unavailable in both sessions; a DOM/geometry audit at
1400×900 passed instead (no horizontal overflow, loupe preview loads, exactly one
focused card). By-eye PASS still pending a working visual review (Bryan or evaluator).

### VG6 — Doc debt (done)

STATE.md header claimed T21/T22 pending CI verification after CI was already green
and SPEC marked them done. Fixed in the speccing commit (see that commit's diff).

## Improvements — triage (specced as SPEC T25–T33)

| ID | Improvement | SPEC | Pri | Effort | Depends on | Why (measure it by) |
|---|---|---|---|---|---|---|
| IMP-1 | Range multi-select + bulk actions as one undo batch | T27 (V17) | P1 | M | — | 2,000-photo cull currently rates one-by-one through the UI despite batch API support; e2e: range-rate + single undo |
| IMP-2 | Worst-first review queue (sort modes + hint presets) | T28 (V18) | P1 | S–M | — | Triage the likely-rejects first instead of paging linearly; deterministic order test + e2e queue walk |
| IMP-3 | Score cache keyed (path,size,mtime) | T25 (V15) | P1 | M | — | Re-culls/second events skip decode+YuNet; second-scan wall time on same folder ≈ DB read |
| IMP-4 | Resumable export (skip verified files) | T30 (V20) | P1 | M | T29 design shared selection code | Interrupted 100 GB TIFF export no longer restarts from zero; interrupted-vs-clean tree identical |
| IMP-5 | True resume (photo/view/selection persistence) | T26 (V16) | P2 | S | T27 (selection model) | Reopen lands where you stopped, across restarts |
| IMP-6 | Export preflight estimate in panel | T29 (V19) | P2 | S | — | No more surprise 140 MB/file TIFF exports; estimate == realized counts/bytes |
| IMP-7 | Undo history panel + redo | T31 (V21) | P3 | M | — | Today: single-step batch undo only, no redo, no visibility |
| IMP-8 | Cache management (stats + clear, Settings) | T32 (V22) | P3 | S | — | Derivative cache grows unbounded; stats must match disk |
| IMP-9 | Bounded neighbour-preview prefetch | T33 (V23) | P3 | S | T28 (queue order) | Loupe stepping stops hitching on first preview load; V8 cap preserved |

Suggested build order: **T27 → T28** (same UI surface, biggest throughput win),
then **T25 → T26** (cache + resume together), **T29 → T30** (estimate then resume),
then P3s **T31/T32/T33** in any order. Each is one session per the tickets format;
write per-ticket Do/Acceptance into `.agents/handoffs/` at build time following the
2026-12-09 tickets file pattern.

## Explicitly not planned (from triage)

- **Nikon HE TIFF development** — blocked upstream (LibRaw 0.22.2, SPEC B1/V14).
  Revisit only on a LibRaw/rawpy upgrade; exports already record the failure per file.
- **Taste model / Hailo port** — still deferred; no rating history exists to train on.
- **macOS packaging** — remains a non-goal (SPEC non-goals unchanged).
- **Live folder watching / tethering** — remains out of scope (SPEC non-goals).
