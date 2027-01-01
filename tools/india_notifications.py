"""Replay India’s 2025 and 2026 CEPA notifications against the pinned PDFs.

No network or model. The serial is the primary key. An amendment can replace
one tariff item with many, omit a serial, insert a new one, or change the duty
without touching the description. Keep dates, original cells and page spans.
Run through build_imports.py. Requires PyMuPDF for the builder only.
"""
from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
import hashlib
import re
from pathlib import Path

import fitz

FILES = {
    "21/2025": (
        "in-notification2025.pdf",
        "2025/262096",
        "2025-04-01",
        "97b057a22cc0a71ec1279410559b941e6da9e768b1e8b033ebf241b7bc34ae8b",
    ),
    "25/2025": (
        "eg-262786.pdf",
        "2025/262786",
        "2025-05-01",
        "457dd3f51a1c1181788f4303faa572a1c47fb3a23a5dcdf2ababdfa89b7a4ad3",
    ),
    "09/2026": (
        "india2026.pdf",
        "2026/271472",
        "2026-04-01",
        "05a561d08b6943656ef0386f51128e886e06fc271c5cce5ded27a038476b1ede",
    ),
    "14/2026": (
        "eg-272187.pdf",
        "2026/272187",
        "2026-05-01",
        "a0cab0964ef261cafb7f16bcb8e257ed392b009ed40a76ad4d12c0962be605ce",
    ),
    "18/2026": (
        "eg-272491.pdf",
        "2026/272491",
        "2026-05-13",
        "b590727f1a1c47d48a9907726df74f25bcf92e1ec2a34e7ad2210abcbb07172c",
    ),
}
# First + last English pages of Table I, number of rows, cell boundaries.
FORMATS = {
    "21/2025": (334, 587, 10869, (64.34, 122.78, 221.81, 428.86, 541.44), 594, 148),
    "09/2026": (433, 682, 10967, (72.02, 142.46, 207.17, 420.10, 522.94), 689, 153),
}


def check(ok, cause):
    if not ok:
        raise ValueError(f"Check Gazette {cause}")


def clean(t):
    return " ".join((t or "").split()).rstrip('”;."')


def codes(t):
    items = re.findall(r"[0-9]{8}", t)
    check(items and re.fullmatch(r"[\s,]*", re.sub(r"[0-9]{8}", "", t)), t)
    check(len(items) == len(set(items)), t)
    return items


def table_i(doc, name):
    # Geometric extraction adapted from the independent foundation review.
    first, last, count, bounds, *_ = FORMATS[name]
    rows = {}
    for n in range(first, last + 1):
        p = doc[n - 1]
        separators = sorted(
            {
                round((r.y0 + r.y1) / 2, 2)
                for draw in p.get_drawings()
                for r in [draw["rect"]]
                if r.height < 1.2 and abs(bounds[0] - r.x0) < 1.5 and abs(bounds[1] - r.x1) < 1.5
            }
        )
        check(len(separators) >= 2, (name, n))
        cells = defaultdict(list)
        for x0, y0, x1, y1, w, *_ in p.get_text("words"):
            x, y = (x0 + x1) / 2, (y0 + y1) / 2
            i = bisect_right(separators, y) - 1
            j = bisect_right(bounds, x) - 1
            if 0 <= i < len(separators) - 1 and 0 <= j < 4:
                cells[i, j].append((round(y, 2), x, w))
        for i in range(len(separators) - 1):
            serial, hs, desc, rate = [clean(" ".join(z[-1] for z in sorted(cells[i, j]))) for j in range(4)]
            if not re.fullmatch(r"[0-9]+", serial):
                check(n == first, (n, serial))
                continue
            check(int(serial) == len(rows) + 1 and re.fullmatch(r"\d+(\.\d+)?", rate), (n, serial, rate))
            rows[serial] = {"codes": codes(hs), "description": desc, "bcd": rate, "page": n}
    check(len(rows) == count, name)
    check(
        sum(len(x["codes"]) == 1 and x["description"].lower() == "all goods" for x in rows.values())
        == count - 12,
        name,
    )
    return rows


def supplements(doc, name):
    _, start, _, _, end, count = FORMATS[name]
    levy, quota = {}, {}
    for n in range(start + (name == "09/2026"), end + 1):
        page = doc[n - 1]
        finder = page.find_tables()
        for table in finder.tables:
            if table.col_count == 4 and n == start:
                continue
            rows = levy if table.col_count == 5 else quota
            check(table.col_count in (5, 7), n)
            for cells in table.extract():
                serial, hs, desc, *fields = map(clean, cells)
                if serial in ("S. No", "(1)"):
                    continue
                if serial:
                    check(serial == str(len(rows) + 1), (n, serial))
                    rows[serial] = {"codes": [], "page": n}
                current = rows[str(len(rows))]
                if hs:
                    current["codes"].extend(codes(hs))
                if rows is quota:
                    quantity, bcd, aidc, cond = fields
                    check(serial and desc and bcd and aidc and cond, (n, cells))
                    # Only the quantity cell spans 8–11, never the BCD.
                    check(bool(quantity) == (serial not in ("9", "10", "11")), cells)
                    pool = "8–11" if 8 <= int(serial) <= 11 else serial
                    current.update(
                        description=desc,
                        quantity=quantity or rows["8"]["quantity"],
                        pool=pool,
                        bcd=bcd,
                        aidc=aidc,
                        condition=cond,
                    )
                else:
                    if n != current["page"]:
                        current["end_page"] = n
                    bcd, aidc = fields
                    options = current.setdefault("options", [])
                    if bcd or aidc:
                        check(bcd and aidc and desc, cells)
                        options.append({"description": desc, "bcd": bcd, "aidc": aidc, "page": n})
                    elif desc:
                        check(options, cells)
                        options[-1]["description"] += " " + desc
    check(len(levy) == count and len(quota) == 15, name)
    check(sum(len(row["options"]) == 3 for row in levy.values()) == 4, name)
    for serial, row in levy.items():
        check(row["codes"] and row["options"] and len(row["codes"]) == len(set(row["codes"])), serial)
    check(len(levy[str(count - 8)]["codes"]) == 16, name)
    check(len(levy[str(count - 1)]["codes"]) == 12, name)
    return levy, quota


def amend_codes(doc, name):
    is25 = name == "25/2025"
    start, end = (23, 27) if is25 else (41, 44)
    changes = []
    for n in range(start, end + 1):
        t = " ".join(doc[n - 1].get_text().split())
        if n == start:
            t = t[t.index("22/2022-") :]
            t = t[t.index("TABLE I") :]
        if n == end:
            t = t[: t.index("13 . Notification" if is25 else "19. Notification")]
        table = "II" if is25 and n == 27 else "I"
        t = t.replace("C. In the TABLE III, ", "(iii) TABLE III ")
        for part in re.split(r"\([ivxlcd]+\) ", t)[1:]:
            part = part.strip().rstrip(";")
            if part.startswith("TABLE III "):
                table = "III"
                part = part[10:]
            change = {"table": table, "page": n}
            m = re.fullmatch(
                r"against serial number (\d+),? for the entry in column \(2\), the entry “([^”]+)” shall be substituted",
                part,
            )
            if m:
                hs = re.sub(r"[\s&]", "", m[2].replace("&", ","))
                change.update(serial=m[1], codes=codes(hs))
            elif "inserted" in part:
                m = re.fullmatch(
                    r"after serial number (\d+) and the entries relating thereto, the following serial number and entries shall be inserted, namely: “(\d+A) ([0-9 ]+) All goods 0”",
                    part,
                )
                check(m and m[2] == m[1] + "A", part)
                change.update(
                    serial=m[2], codes=codes(m[3].replace(" ", "")), description="All goods", bcd="0"
                )
            else:
                check(part == "serial number 2173 and the entries relating thereto shall be omitted", part)
                change.update(serial="2173", codes=[], omitted=True)
            changes.append(change)
    check(len(changes) == (98 if is25 else 63), (name, len(changes)))
    return changes


def register(evidence: Path, originals: Path):
    records, changes, sources = {}, {}, {}
    for name, (file, number, start, digest) in FILES.items():
        path = (originals if file == "india2026.pdf" else evidence) / file
        check(hashlib.sha256(path.read_bytes()).hexdigest() == digest, file)
        sources[name] = dict(
            file=file, sha256=digest, start=start, url=f"https://egazette.gov.in/WriteReadData/{number}.pdf"
        )
        with fitz.open(path) as doc:
            if name in FORMATS:
                rows = table_i(doc, name)
                levy, quota = supplements(doc, name)
                records[name] = {"I": rows, "II": levy, "III": quota}
            elif name == "18/2026":
                t = " ".join(doc[1].get_text().split())
                check("TABLE III, against S. No. 12" in t and "13th day of May, 2026" in t, name)
                values = dict(re.findall(r"column \((\d)\), for the entry, the entry “(\d+)”", t))
                check(values == {"5": "10", "6": "4"}, name)
                changes[name] = [
                    {"table": "III", "serial": "12", "page": 2, "bcd": values["5"], "aidc": values["6"]}
                ]
            else:
                changes[name] = amend_codes(doc, name)
    return {"sources": sources, "tables": records, "changes": changes}
