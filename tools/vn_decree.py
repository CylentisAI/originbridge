"""Bind the Vietnamese implementing Gazette to the signed scans and CEPA Annex.

Every numeric entry comes from a bounded native-text cell. The independent
Ministry table gives a second complete reading. The earlier scans supply a
third partial check and the original independently checked examples remain
the only individually reviewed rows. Never impute rates from a neighbouring
code, a heading, the base or a staged formula.
"""
from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import gzip
import io
import re

import pymupdf as fitz

if __package__:
    from .vn_treaty import TABLE_SHA, NOTES_SHA, TREATY_SHA, encoded, read_treaty, require
else:
    from vn_treaty import TABLE_SHA, NOTES_SHA, TREATY_SHA, encoded, read_treaty, require

GAZETTE = "540edbb45e6e2748d6d2b3677fa974eb6e8138119ecd3cf0596cb6a599fb17e8"
HS8 = re.compile(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}")
TERM = re.compile(r"\*|[0-9]+(?:,[0-9])?")
HEADER = ("Mã hàng", "Mô tả hàng hóa", "Thuế suất 2026", "CEPA (%) 2027")
SCOPE = "VN-143-2026"
OUTPUT = "vn-stage.json.gz"


def page_cells(page):
    """Physical horizontal rules span each description. Use the centres of words."""
    bounds = sorted(r.y0 for block in page.get_drawings()
                    if 150 < (r := block["rect"]).x0 < 160
                    and 282 < r.width < 292 and r.height < 1)
    require(len(bounds) > 2 and all(b - a > 8 for a, b in zip(bounds, bounds[1:])),
            (page.number + 1, "Gazette cell borders"))
    slots = [[[], [], [], []] for _ in range(len(bounds) - 1)]
    for x, y, right, bottom, word, *_ in page.get_text("words"):
        j = bisect_right(bounds, (y + bottom) / 2) - 1
        if 0 <= j < len(slots):
            slots[j][bisect_right((155, 444, 502), (x + right) / 2)].append(word)
        else:
            require(not HS8.fullmatch(word), (page.number + 1, "HS8 outside table"))
    for i, cells in enumerate(slots):
        fields = tuple(" ".join(col) for col in cells)
        if i == 0:
            require(fields == HEADER, (page.number + 1, "Gazette years or direction"))
        else:
            yield fields


def table(pdf):
    """Preserve heading context, including indented headings on previous pages."""
    stack = []
    orphaned = Counter()
    for p in range(5, len(pdf) + 1):
        for printed, title, a, b in page_cells(pdf[p - 1]):
            code = printed.replace(".", "")
            depth = re.match("[- ]*", title)[0].count("-")
            if not printed and depth == 0:
                require(not (a or b), (p, "unassigned duty"))
                continue
            scope = (p, printed)
            if len(code) == 4 or (len(code) == 8 and depth == 0):
                stack = []
            if not printed and len(stack) < depth:
                # The printed table retains unnumbered subheadings after
                # 4011.70.00 and some vehicle parts, without a child line.
                require(not (a or b), (scope, "unassigned subheading"))
                orphaned[p] += 1
                continue
            require(title and len(stack) >= depth, (scope, "description hierarchy"))
            stack = stack[:depth]
            if code:
                require(all(code.startswith(prefix) for _, prefix, _ in stack),
                        (scope, "description prefix"))
            if not HS8.fullmatch(printed):
                require((not printed or re.fullmatch(r"[0-9]{2}\.[0-9]{2}|[0-9]{4}\.[0-9]{2}", printed))
                        and not a and not b, (scope, "heading or unassigned duty"))
                stack.append([p, code, title])
                continue
            require(TERM.fullmatch(a) and TERM.fullmatch(b), (scope, "decree terms"))
            yield code, p, [a.replace(",", "."), b.replace(",", ".")], [*stack, [p, code, title]]
    require(orphaned == {201: 2, 534: 2, 537: 2, 538: 1}, "unassigned captions")


def crosscheck(code, p, periods, paths, treaty, scan):
    """One-to-one agreement. Asterisk is neither zero nor a numeric rate."""
    item = treaty[code]
    require(len(periods) == 2 and len(item["periods"]) == 11, (code, "period count"))
    for year, (a, b) in enumerate(zip(periods, item["periods"]), 2026):
        ok = a == "*" if b in ("CKD", "X") else a != "*" and Decimal(a) == Decimal(b)
        require(ok, (code, year, "Gazette and treaty differ"))
    flag = "gazette"
    observed = []
    if scan is not None:
        require(scan[0] == code and scan[1] == p - 4, (code, "scan page mismatch"))
        for year, term in enumerate(scan[4], 2026):
            if term is not None:
                require(term == periods[year - 2026], (code, year, "scan conflicts with Gazette"))
                observed.append(year)
        if scan[5] == "checked_scan":
            flag = scan[5]
    row = [code, p - 4, "", "", periods, flag]
    details = [p, item["page"], item["base"], item["category"], item["periods"],
               paths, observed if scan is not None else None]
    return row, details


def pack(path: Path, obj) -> None:
    """Byte-stable wrapper. Store canonical content integrity independently of gzip."""
    stream = io.BytesIO()
    with gzip.GzipFile(fileobj=stream, mode="wb", filename="", compresslevel=9, mtime=0) as fh:
        fh.write(encoded(obj))
    path.write_bytes(stream.getvalue())


def reconcile(src: Path, records: list, scans: list, output: Path):
    sources = {r["file"]: r["sha256"] for r in records}
    for name, pin in (("VN-GZ143-1.pdf", GAZETTE), ("vn-origin/fta2ab.pdf", TABLE_SHA),
                      ("vn-origin/fta2a.pdf", NOTES_SHA)):
        require(sources.get(name) == pin and sha256((src / name).read_bytes()).hexdigest() == pin, name)
    treaty = read_treaty(src / "vn-origin/treaty.json")
    scan_index = {r[0]: r for r in scans}
    require(len(scan_index) == len(scans) == 11280, "signed scan count")
    rows, details = [], {}
    with fitz.open(src / "VN-GZ143-1.pdf") as doc:
        require(len(doc) == 586 and "Điều 3." in doc[1].get_text()
                and "143/2026/NĐ-CP" in doc[4].get_text()
                and "Thuế suất" in doc[4].get_text(), "Decree 143")
        for code, page, terms, paths in table(doc):
            require(code not in details and code in treaty, (code, "duplicate or unknown code"))
            row, detail = crosscheck(code, page, terms, paths, treaty, scan_index.pop(code, None))
            rows.append(row)
            details[code] = detail
    require(list(details) == list(treaty) and not scan_index, "unmatched tariff codes")
    require(sum(len(r[-1] or []) for r in details.values()) == 21925, "signed cells")
    require(Counter(r[-1] for r in rows) == {"checked_scan": 24, "gazette": 11390},
            "independent review controls")
    pack(output / OUTPUT, {"edition": SCOPE, "decree_sha256": GAZETTE, "table_sha256": TABLE_SHA,
                           "notes_sha256": NOTES_SHA, "rebuilt_sha256": TREATY_SHA, "lines": details})
    if __package__:
        from .vn_duty import build
    else:
        from vn_duty import build
    build(src, output, treaty)
    return rows
