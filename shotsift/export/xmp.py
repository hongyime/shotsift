"""XMP sidecars for optional export (SPEC T20). Moved from v0.2 src/output."""

from __future__ import annotations

import html


def label_for(stars: int) -> str:
    return {5: "Red", 4: "Yellow", 3: "Green", 2: "Blue", 1: "Purple"}.get(stars, "None")


def render_xmp(rating: int, caption: str = "", keywords: list[str] | None = None) -> str:
    """Render an XMP sidecar body with an xmp:Rating, colour label, caption and keywords."""
    kw = "".join("<rdf:li>" + html.escape(k, quote=True) + "</rdf:li>" for k in (keywords or []))
    return (
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">\n'
        ' <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">\n'
        '  <rdf:Description rdf:about="" xmlns:xmp="http://ns.adobe.com/xap/1.0/"\n'
        '    xmlns:dc="http://purl.org/dc/elements/1.1/"\n'
        '    xmp:Rating="' + str(int(rating)) + '"\n'
        '    xmp:Label="' + label_for(rating) + '">\n'
        '   <dc:description><rdf:Alt><rdf:li xml:lang="x-default">'
        + html.escape(caption, quote=True)
        + "</rdf:li></rdf:Alt></dc:description>\n"
        "   <dc:subject><rdf:Bag>" + kw + "</rdf:Bag></dc:subject>\n"
        "  </rdf:Description>\n </rdf:RDF>\n</x:xmpmeta>\n"
    )
