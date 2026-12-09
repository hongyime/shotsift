"""Single-source export documentation (SPEC T20, V9).

EXPORT_DOCS_BLOCK is the canonical text. It appears verbatim in:
1. the in-app export panel (GET /api/export-docs),
2. SHOTSIFT-EXPORT.txt written into every export folder,
3. the README "Exports" section.
A test compares all three (V9).
"""

from __future__ import annotations

EXPORT_DOCS_BLOCK = """Exports — what's in the folder
==============================

Rating folders ("5 stars", "4 stars", ...): your keepers, sorted by the star
rating you gave them in ShotSift. Import the event folder into DaVinci
Resolve 21's Photo page (Media Storage: add the folder) and each rating
folder becomes an album/bin. Resolve keeps its own stars inside the project,
so these folders are how the cull travels.

File kinds (choose per export):
- RAW only: the original camera RAW files, untouched.
- JPEG only: the camera JPEGs (or JPEG+other stills) as shot.
- RAW + JPEG: both halves of each RAW+JPEG pair.

16-bit TIFFs (_resolve_tiff/): Resolve 21 cannot open every camera's RAW
(e.g. older Sony ARW bodies). For those files the export also contains a
flat 16-bit TIFF developed from the RAW, in _resolve_tiff/ mirroring the
rating folders. The original RAW is still included.

manifest.csv lists every exported file: name, kind, rating, AI hint,
capture time, camera, and whether Resolve 21 supports that RAW natively.

Optional XMP sidecars (for darktable / Capture One / digiKam) carry the
ratings for those apps. DaVinci Resolve ignores XMP sidecars.

Nothing is ever deleted or overwritten by an export: name clashes get a
"-2", "-3" suffix, and every copy is size-verified.
"""

KIND_NOTES = {
    "raw": "This export contains RAW files only (plus TIFFs for bodies Resolve can't open).",
    "jpeg": "This export contains JPEG files only.",
    "both": "This export contains both RAW and JPEG files.",
}


def export_docs_text(kind: str = "both") -> str:
    note = KIND_NOTES.get(kind, KIND_NOTES["both"])
    return f"{EXPORT_DOCS_BLOCK}\n{note}\n"


def readme_exports_section() -> str:
    """Markdown rendering for README.md; contains EXPORT_DOCS_BLOCK verbatim (V9)."""
    return "## Exports\n\n" + "```\n" + EXPORT_DOCS_BLOCK + "```\n"
