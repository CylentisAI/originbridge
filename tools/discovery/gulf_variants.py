"""Read first-party technical tables without combining specifications across stock items."""
from __future__ import annotations

from html.parser import HTMLParser
import re

from cepa.discovery.contracts import Record, identity


class _Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.table = self.row = self.cell = self.skip = None

    def handle_starttag(self, tag, attrs):
        if self.skip:
            return
        if tag in ("script", "style", "noscript", "template", "svg"):
            self.skip = tag
        elif tag == "table":
            if self.table is not None:
                raise ValueError("Nested product table.")
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in {"th", "td"} and self.row is not None:
            self.cell = []

    def handle_data(self, text):
        if self.cell is not None and not self.skip:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip:
                self.skip = None
            return
        if tag in {"th", "td"} and self.cell is not None:
            self.row.append(" ".join(" ".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            if self.row is not None or self.cell is not None:
                raise ValueError("Incomplete product table.")
            self.tables.append(self.table)
            self.table = None


_NUM = r"[1-9]\d{0,2}(?:\.\d{1,3})?"
_GRAM = re.compile(rf"({_NUM})\s*g", re.I)
_RATIO = r"[1-9]\d/[1-9]\d"
_FINISH = re.compile(
    rf"(?:{_RATIO}|[1-9]\d\s*mm(?:\s+PCO\s*-?\s*\d{{4}})?)"
    r"(?:,? (?:short neck|high neck|3 start|push-on|3 start, high neck|\(thin wall\)))?", re.I)
_PIECES = re.compile(
    r"([12])-PC Screw Cap(?: \(Compression Molding type\)| \(Inj\. Molding type\)|"
    r" L1 & L2 type with 90 serration| L3 type with 72 serration| \(High Rib or Low Rib\)| 3-Start)?",
    re.I,
)


def _neck(value):
    if not _FINISH.fullmatch(value):
        raise ValueError("Unknown neck finish.")
    return value.replace(",", "").replace(" - ", " ")


def _rawasy_preforms(row):
    if len(row) == 1:  # group heading
        return None
    position, mass, length, finish, _, _ = row
    weight = re.fullmatch(rf"({_NUM})( LX)?", mass)
    if (not re.fullmatch(r"\d{1,4}", position) or not weight
            or not re.fullmatch(_NUM, length)):
        raise ValueError("Bad PET preform dimensions.")
    spec = f"PET preform {_neck(finish)} {weight[1]} g{weight[2] or ''} length {length} mm"
    return spec, f"Preform table · no. {position} · weight, length and neck finish"


def _rawasy_caps(row):
    _, _, style, material, finish, weight = row
    pieces = _PIECES.fullmatch(style)
    if not pieces:
        raise ValueError("Unknown cap type.")
    if "/" in material:
        return None  # possible alternatives or different materials within the same part
    if material not in {"HDPE", "PP", "Organoleptic HDPE"}:
        raise ValueError("Unknown closure resin.")
    # 'Pet 29/25' describes the bottle neck, not PET material for this closure.
    neck = finish.removeprefix("Pet ")
    if re.fullmatch(_RATIO + " CTC", neck):
        shape = neck
    else:
        shape = _neck(neck)
    if style.casefold().endswith(" 3-start"):
        shape += " 3 start"
    spec = f"{material} screw cap {shape} {pieces[1]}-piece"
    mass = _GRAM.fullmatch(weight)
    if mass:
        spec += f" {mass[1]} g"
    elif weight and not re.fullmatch(rf"{_NUM} ± 0\.\d{{1,3}} g", weight):
        raise ValueError("Unknown cap weight format.")
    # A nominal value with a tolerance must not be described as an exact weight.
    note = f" · weight {weight}" if weight else ""
    return spec, "Closures · material, thread and neck finish" + note


def _bluewave(row):
    note = " · production in UAE and India"
    if row == ["Closure", "HDPE Closure"]:
        return "HDPE closure", "Specifications · closure" + note
    item, neck, weight = row
    mass = _GRAM.fullmatch(weight)
    if item != "PET Preform" or not re.fullmatch(_RATIO, neck) or not mass:
        raise ValueError("Unexpected Blue Wave specification.")
    return f"PET preform {neck} {mass[1]} g", "Specifications · PET preform" + note


SPECS = {
    "rawasy-pet": (
        ["No.", "Preform Weight (gms)", "Preform Length (mm)", "Neck Finish (mm)",
         "Volume (L)", "Application"], _rawasy_preforms),
    "rawasy": (
        ["Closure", "Application", "Closure Type", "Closure Material", "Neck Finish", "Weight"],
        _rawasy_caps),
    "bluewave": (["Product", "Neck Finish", "Weight"], _bluewave),
}


def variants(key: str, body: bytes, base: dict):
    header, parse = SPECS[key]
    parser = _Tables()
    parser.feed(body.decode("utf-8-sig"))
    parser.close()
    matching = [table[1:] for table in parser.tables if table and
                [identity(c) for c in table[0]] == [identity(c) for c in header]]
    # Some issuers embed identical desktop and mobile tables. Reject conflicts.
    if not matching or parser.table is not None or any(m != matching[0] for m in matching[1:]):
        raise ValueError("Missing or inconsistent manufacturer specifications.")
    records = []
    for position, row in enumerate(matching[0], 1):
        item = parse(row)
        if not item:
            continue
        label, locator = item
        record = {**base, "products": [label], "locator": f"{locator} · row {position}"}
        Record.model_validate(record)
        records.append(record)
    if not records:
        raise ValueError("No usable manufacturer specifications.")
    return records
