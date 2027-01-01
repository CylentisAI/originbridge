"""Read mixed-script pages without reversing Arabic-Indic digits.

Normal PDF text extraction may emit *digits* in reverse reading order or
detach Latin identifiers from their labels. Compare glyph inventories, then
work from the layout runs. Apply bidi ordering to physical Arabic text before
expanding shaped ligatures. Never reverse a string or repair a date by guessing.
Used in the isolated evidence reader too. Keep this module free of app state.
"""
from __future__ import annotations

from collections import Counter
import re
import unicodedata

from bidi.algorithm import get_display

_ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufefc]")
_SHAPED = re.compile(r"[\ufb50-\ufdff\ufe70-\ufefc]")
_DIRECTION = re.compile(r"[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")
_UNCLEAR = "Unclear PDF reading order. Supply a searchable copy with consistent text and numbers."


def _characters(s: str):
    return Counter(c for c in s if not c.isspace())


def _line(row: str) -> str:
    if not _ARABIC.search(row):
        return row
    # Some producers keep logical Unicode, others draw shaped glyphs in
    # physical order. Unshaped mirrored Arabic article prefixes are a reason
    # to hold ambiguous text, not to guess the direction of adjacent dates.
    if not _SHAPED.search(row):
        if re.search(r"[\u0621-\u064a]{3,}لا\b", row) and not re.search(r"\bال[\u0621-\u064a]{2,}", row):
            raise ValueError(_UNCLEAR)
        return row
    # Respect a Latin-led line. In a visually right-aligned row a trailing
    # reference may appear first. Keep it attached to its Arabic label.
    base = "L" if re.match(r"^\s*[A-Za-z]+\s+[^:]", row) and ":" not in row else "R"
    value = get_display(row, base_dir=base)
    if Counter(re.findall(r"\d+", value)) != Counter(re.findall(r"\d+", row)):
        raise ValueError(_UNCLEAR)
    return unicodedata.normalize("NFKC", value)


def page_text(page, *, limit=32_000) -> str:
    plain = page.extract_text() or ""
    if len(plain) > limit:
        raise ValueError("PDF page text exceeds the intake limit.")
    if _DIRECTION.search(plain):
        raise ValueError(_UNCLEAR)
    if not _ARABIC.search(plain):
        return plain
    layout = page.extract_text(extraction_mode="layout", layout_mode_space_vertically=False) or ""
    if len(layout) > limit * 4 or _characters(plain) != _characters(layout):
        raise ValueError(_UNCLEAR)
    result = "\n".join(_line(line.strip()) for line in layout.splitlines())
    if len(result) > limit:
        raise ValueError("PDF page text exceeds the intake limit.")
    return result
