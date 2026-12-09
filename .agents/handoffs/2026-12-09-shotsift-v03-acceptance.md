# ShotSift v0.3 — acceptance & evaluation protocol

> Read order: `SPEC.md` (repo root) first, then this protocol. Build detail:
> `.agents/handoffs/2026-12-09-shotsift-v03-tickets.md`.

**Who runs this:** an evaluator agent that did **not** build the feature, in a fresh
session, from a **clean clone of `origin/main`**. The evaluator never fixes code —
it reports. Every defect found becomes a §B row in `SPEC.md` plus a new §I
invariant, filed via `backprop`.

**Verdict rules**

- **PASS** — every automated gate green, every G/V row in the evidence table
  proven with numbers, RAW matrix meets its thresholds, real-photo pass and
  security spot-checks clean.
- **FAIL** — any automated gate red, any invariant violated, or any manual check
  failed. The report names the failing check and the evidence.
- **BLOCKED** — the evaluation itself cannot run (setup fails on a clean clone,
  corpus unfetchable, missing Bryan-supplied samples for a required check).
  State exactly what is missing; a BLOCKED verdict is not a pass.

## 1. Setup (clean clone)

```bash
git clone <origin> shotsift-acceptance && cd shotsift-acceptance
./scripts/setup.sh            # Debian/L390 path; Windows via setup.ps1 in CI (T21/T22)
python scripts/fetch_raw_samples.py   # RAW corpus (T5), checksums verified
```

Record in the report: OS, Python version, `rawpy` version + `libraw_version()`,
`pyexiv2` version, git HEAD sha.

## 2. Automated gate

```bash
python scripts/acceptance.py   # T24: lint + unit/integration (coverage) + -m e2e + -m perf + -m raw
```

The harness writes `reports/acceptance-<date>-<os>.md` (+ JSON) and exits
non-zero on any FAIL. Any FAIL here → overall verdict **FAIL** (continue the
manual steps only if they still run, and report what was skipped).

| Layer | Command | Proves |
|---|---|---|
| Lint | `ruff check shotsift tests` (via harness) | house style |
| Unit + integration | `pytest` (coverage ≥ 85 % on `shotsift/`) | formats/pairing (V2), metadata fallbacks, JPEG scanner, scoring/bursts, session store (V7), select/copy rules (V5), docs single-source (V9), AI-never-rates (V6) |
| File safety | `pytest tests/integration/test_file_safety.py` | never deletes (V1), pairs together (V2), name clashes, read-only folder → clean error, no half-move, idempotent restore |
| Integration API | `pytest tests/integration` | browse, session lifecycle, actions/undo, finish/restore, export incl. TIFF (V10), Host/token guard (V4), names as text (V12) |
| RAW compatibility | `pytest -m raw` | per body: listed, preview, capture time, pairing, TIFF develops; outputs the compatibility matrix (§4) |
| E2E | `pytest -m e2e` (Playwright Chromium) | folder pick → progress → grid → loupe/compare keys → accept AI → undo → finish → export to temp dir → files + README checked |
| Perf | `pytest -m perf` | V13 with 2,000 generated 24 MP JPEGs: first thumbnails ≤ 5 s, scoring ≤ 5 min on L390; grid DOM ≤ 300 cards (V8) |
| Accessibility | inside e2e | labelled controls, alt text, keyboard-only path, visible focus, `?` cheat sheet reachable |
| Cross-OS | CI matrix `ubuntu-latest` + `windows-latest` | V11: Windows paths, drive roots, launcher script |

## 3. Goal-by-goal evidence

Fill one row per goal/invariant with the *actual* numbers — no "should work".

| ID | Check (test or measurement) | Actual | Result |
|---|---|---|---|
| G1 / V13a | Open SD-card folder; time to first thumbnails | | |
| G2 / V13b | 2,000 × 24 MP scored end-to-end on L390 | | |
| G3 | Grid/loupe/compare at 2,000 photos; DOM card count (V8 ≤ ~300); scroll smoothness | | |
| G4 / V6 | Fresh session: no photo rated; hints shown; ratings only after Accept AI picks | | |
| G5 / V1, V2 | Finish moves pairs to `_rejected/`; Restore is byte-identical (sha256 listings) | | |
| G6 / V5, V9, V10 | Export RAW/JPEG/both at 3★+; layout vs C4; TIFF for unsupported bodies; docs identical in app/folder/README | | |
| G7 / V4 | Setup + desktop launcher on a clean machine; binds 127.0.0.1 only | | |
| G8 | `shotsift/` package only; no `src/`, Dockerfile, compose, `deploy.sh`; Stage I under `archive/` | | |
| V3 | Every known-extension file listed; unpreviewable shows "no preview", never dropped | | |
| V7 | Kill + restart app mid-cull; reopen folder; ratings/rejects/view restored | | |
| V11 | Windows CI green; drive-letter/UNC/long-path fixtures pass | | |
| V12 | Folder/file named with HTML/JS payload renders as literal text | | |
| V13 | Perf numbers above (≤ 5 s thumbs; ≤ 5 min scoring) | | |

## 4. RAW compatibility matrix

From `pytest -m raw`. Required: **100 % listed and preview** (V3); **capture
time ≥ 90 %** (any gap named in the report); **TIFF develops for every RAW**.

| Body / format | Listed | Preview | Capture time | TIFF (16-bit) | Resolve-supported flag |
|---|---|---|---|---|---|
| Canon CR2 | | | | | |
| Canon CR3 (incl. C-RAW) | | | | | |
| Sony ARW (incl. compressed) | | | | | |
| Nikon NEF (incl. HE) | | | | | |
| Fujifilm RAF (compressed) | | | | | |
| iPhone ProRAW (DNG) | | | | | |
| Android DNG | | | | | |
| DJI DNG | | | | | |

## 5. Real-photo pass

On L390 with Bryan's `samples/` plus any `tests/fixtures/raw/local/` files, from a
real card or USB stick:

1. Cull ≥ 20 photos **by keyboard only** (grid → loupe → compare).
2. Finish, then Restore — compare recursive sha256 listings before/after: must be identical.
3. Export RAW, JPEG, and both at 3★+ to a temp folder; check layout against SPEC C4,
   check `SHOTSIFT-EXPORT.txt` matches the in-app export panel and README "Exports".
4. Open one exported TIFF; confirm 16-bit depth and sane dimensions.
5. Reopen the folder after an app restart; confirm ratings persisted (V7).

## 6. UX review

Screenshots of grid, loupe, compare, and the export panel at 1400×900 and
1280×720, reviewed by eye. Check and note: one-key actions all work (C6);
nothing overflows or overlaps at either size; state always visible (progress,
AI hint vs user rating, rejected); every error says what to do next; `?`
cheat sheet reachable and complete.

## 7. Security spot-checks

- Request with a wrong `Host` header → refused (V4).
- Request without the per-launch token → refused (V4).
- Server not reachable from another tailnet machine (`curl` from 3410 times out) (G7).

## 8. Cleanup check

- No temp dirs left behind by the app or the harness.
- L390 v0.2 `shotsift` container and images are gone (`docker ps` clean) — T23.

## 9. Report

Commit `reports/acceptance-<date>-<os>.md` with: verdict (PASS / FAIL / BLOCKED),
versions + HEAD sha, the §3 evidence table filled with actuals, the §4 matrix,
screenshots list, defects found (each becomes a SPEC §B row + new invariant via
`backprop`), and anything BLOCKED with what is needed to unblock.

### Report template

```markdown
# ShotSift v0.3 acceptance — <YYYY-MM-DD> (<os>)
Verdict: PASS | FAIL | BLOCKED
HEAD: <sha> · Python <x.y> · rawpy <ver> (LibRaw <ver>) · pyexiv2 <ver> · Machine: <host/CPU/RAM>

## Automated gate (scripts/acceptance.py)
- lint: … · unit+integration: … (coverage …%) · e2e: … · perf: … · raw: …

## Evidence (SPEC §3 table, filled)

## RAW compatibility matrix (SPEC §4 table, filled)

## Real-photo pass · UX review · Security · Cleanup
- …

## Defects (→ SPEC §B via backprop)
- …

## Blocked on
- …
```
