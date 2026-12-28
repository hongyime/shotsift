# VG1 evaluator run, 2026-12-28 (prawn-l390)

Verdict: **FAIL** (one UX defect, D1). Several items are also BLOCKED or not checked.
HEAD 6d7cd99, clean clone. Python 3.13.5, rawpy 0.28.0 (LibRaw 0.22.2).
The evaluator did not build v0.3.

## Automated gate (protocol section 2): PASS
lint, unit+integration (113 passed, coverage 88.51%), e2e (17), perf (1), raw (1).
Needed beyond setup.sh: requirements-dev.txt and `playwright install chromium`.

## Real-photo pass (section 5), adapted: API instead of keyboard, temp copies instead of a card
20 files (10 samples JPEG, 10 public RAW).
- Scan 20/20, rate and reject, ratings persisted across a new app instance: PASS
- Finish then Restore: all 20 originals byte-identical. Listing is 21 entries because
  `_rejected/SHOTSIFT-REJECTED.txt` stays (D2).
- Export both: 6 photos, 8 files, 0 failures. raw and jpeg kinds complete and report
  each photo lacking that kind as a failure. TIFF is 16-bit per channel.

## Resolve 21.0.1.11 import (VG2), Windows free edition
CR2, CR3, ARW, NEF (Z9 HE) and two 16-bit TIFFs registered with resolutions; Photo
page opened. Visual rendering of each clip was not inspected. RAF, DNG not imported.

## UX (section 6 / VG5): FAIL
Screenshots in reports/screenshots at 1400x900 and 1280x720.
- D1: Compare at 1280x720 clips the image bottom and hides its caption.
- Grid, loupe, export panel (scrolls), help sheet: no defect seen.
- Not checked: one-key actions by hand, rejected state, error messages.

## Security (section 7): PASS
No token 401, bad Host 403, bound to 127.0.0.1, connection from 3410 refused.

## Cleanup (section 8)
No shotsift docker container or image: PASS.

## Defects and notes
- D1 (UX): Compare clipping at 1280x720.
- D2 (low): Restore leaves `_rejected/` and its note, so the section 5 "identical
  listings" check fails as written.
- N1: samples/sample_7.jpg is truncated in the repo; the app shows "no preview".
- N2: scripts/setup.sh is mode 100644, so `./scripts/setup.sh` is denied.
- N3: setup.sh in a throwaway clone repoints the desktop launcher (restored).

## BLOCKED / not checked
- Real SD card or USB stick: none attached to the fleet.
- VG3, Bryan's own Canon samples: tests/fixtures/raw/local/ is absent (public CR2/CR3 pass).
- Not filled: section 3 goal table (G1-G3, G6, G8, V11-V13 timings) and section 4 matrix.
