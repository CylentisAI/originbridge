"""Read the Malaysian gazette by complete ruled cells, offline.

The eight year columns and the widths and heights of the rows move between
pages. A rate can sit below its code, and a numeric first line can continue
with a currency alternative or an additional charge. Only expose a complete
unambiguous series. The caller already verifies the source edition.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re

import pymupdf


def _bands(page):
    """Group vertical rules with the same upper and lower table bounds."""
    rules = defaultdict(set)
    for drawing in page.get_cdrawings():
        for shape in drawing["items"]:
            if shape[0] != "re":
                continue
            left, top, right, bottom = shape[1]
            if 0 < right - left < 2 and bottom - top > 4:
                span = round(top, 1), round(bottom, 1)
                rules[span].add(round((left + right) / 2, 1))
    for (top, bottom), edges in sorted(rules.items()):
        if len(edges) >= 6:
            yield top, bottom, sorted(edges)


def _page(page):
    words = [((x + r) / 2, (y + b) / 2, s.strip())
             for x, y, r, b, s, *_ in page.get_text("words") if s.strip()]
    header = None
    for top, bottom, rules in _bands(page):
        # Some rows have missing internal lines between annual figures. Use
        # the page's own year divisions only when the surrounding and remaining
        # rules align. Every year must still contain a single printed value.
        if header is None and len(rules) != 13:
            continue
        edges = header or rules
        if (any(abs(a - b) > 1 for a, b in zip(rules[:5], edges[:5]))
                or abs(rules[-1] - edges[-1]) > 1
                or any(min(abs(x - edge) for edge in edges) > 1 for x in rules)):
            continue
        row = sorted((x, y, s) for x, y, s in words if top < y < bottom)
        if any(abs(x - edge) < 0.15 for x, _, _ in row for edge in edges[4:]):
            continue
        cells = [[s for x, _, s in row if lo < x < hi]
                 for lo, hi in zip(edges, edges[1:])]
        years = [s for col in cells[4:] for s in col if re.fullmatch(r"20\d\d", s)]
        if len(years) == 8 and "subsequent" in cells[-1]:
            if all(str(int(years[0]) + j) in col for j, col in enumerate(cells[4:])):
                header = edges
            continue
        if header is None:
            continue
        code = "".join(cells[1]).replace(".", "")
        if not re.fullmatch(r"[0-9]{10}", code):
            continue
        values = cells[4:]
        if all(len(col) == 1 and re.fullmatch(r"\d+(?:\.\d+)?%?|N\.O\.", col[0]) for col in values):
            yield code, [col[0].rstrip("%") for col in values]
        else:
            yield code, None


def recover(path: Path) -> dict[tuple[str, int], list[str]]:
    """Return one series per identifiable national line and one-based PDF page."""
    result = {}
    seen = set()
    with pymupdf.open(path) as document:
        for number, page in enumerate(document, 1):
            for code, series in _page(page):
                key = code, number
                if key in seen or series is None:
                    result.pop(key, None)
                else:
                    result[key] = series
                seen.add(key)
    return result
