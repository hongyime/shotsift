# T58/T59/T61 deployment and palette decision (2026-12-21)

Commit reviewed before this record: `31e55b2f728608b0ffb28473655d998f7dbcb296` (`main`).

## Decision

No functional ShotSift app is hosted on Vercel. Under the user's approved deployment
action, the old public local-app shell was replaced with the isolated V40 static demo
only. The exact public URLs are [shotsift.vercel.app](https://shotsift.vercel.app)
and [shotsift.hong-yi.me](https://shotsift.hong-yi.me); both visibly say “Visual demo
— non-functional”. They are not a supported ShotSift service.

The replacement production deployment is `dpl_4ZFx97SqvE5CjyjvNgfuatPnCLB2`
(`shotsift-8ekbecjey-theprawnvercel.vercel.app`). Vercel's deployment file tree is
complete and contains exactly `src/index.html` and `src/demo.css`; all three project
aliases now resolve to it. Fetching both public URLs found the non-functional notice
and stylesheet link, and found neither `Open folder` nor a `<script>` element. No
API, server, proxy, environment, domain, or dependency was introduced.

## T59 static-demo isolation

`demo/` contains exactly `index.html` and `demo.css` in the tracked tree. The HTML
has only one local stylesheet link; it has no script, interactive element, source
attribute, API, token, app-module, customer-image, card-path, or network reference.
`tests/unit/test_visual_demo_markup.py` is the executable V40 boundary check.

## T58 threshold measurement

The gate is not met, so no command palette was implemented. First, T54's smaller
layout/visibility correction was accepted, not rejected, so the threshold's required
rejected-smaller-fix condition is absent. Second, the normal five-photo browser
fixture completed these frequent commands at both 1400x900 and 390x844 in less than
10 seconds each:

| Command | Path asserted | Evidence |
| --- | --- | --- |
| Rate active photo | C6 `1` | focused card shows a star |
| Change view | visible `#viewLoupeBtn` | `#loupeView` becomes visible |
| Discover shortcuts | visible `#helpBtn` | `#cheatSheet` opens, then Escape closes it |

`test_t58_frequent_commands_complete_inside_ten_seconds[desktop]` and
`[narrow]` reproduce those observations. Existing T54 coverage also asserts the
desktop/narrow deck geometry, no narrow horizontal overflow, and a usable canvas;
the source keeps the visible view and help controls in `index.html`, while `keys.js`
continues to route C6 without a palette listener.

Verification command: `.venv/bin/python -m pytest -q --no-cov -m e2e
tests/e2e/test_browser_journeys.py` (17 passed). The V40 static checks and stable
markup checks also passed with `.venv/bin/python -m pytest -q --no-cov
tests/unit/test_visual_demo_markup.py tests/unit/test_frontend_markup.py` (6 passed).

Therefore the required two observations of three command failures do not exist.
The deferred/disabled T58 state remains correct.

## Scope left open by T61

This is not the independent final audit: Windows temporary-clone smoke, a clean-clone
full gate, removable-SD workflow, and Resolve 21 import remain unexecuted. Those are
required before any functional-release claim under T61.
