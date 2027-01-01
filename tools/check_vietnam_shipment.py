"""Independent, offline VN price and product-rule verification for shipment screens.

Run with the government PDF directory supplied via --evidence. Read printed
cells using PDFium geometry first. Only then bind to the existing PyMuPDF
registrations, serial order, original chapters and date changes. Keep each
file and page in the record. No export prices or actual claims are inferred.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

import pypdfium2 as pdfium

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cepa import national_data as db, vietnam as vn


CODE = re.compile(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}")
GAZETTE = "VN-GZ143-1"
SCHEDULE = "vn-origin/fta2ab"
AMENDED = {
    "144-2024": (4, 8, "2024-12-16"),
    "73-2025": (3, 53, "2025-03-31"),
    "199-2025": (5, 7, "2025-07-08"),
    "72-2026": (3, 6, "2026-03-09"),
}
PSR_PAGES = {"fta3a": (2, 11), "gaz24": (19, 27), "gaz49": (19, 27)}
EX_ROWS = {"ex0901": "ex0901", "ex0902": "ex0902", "ex2515": "ex2515",
           "ex7102,ex7103vàex7104": "ex7102_7104"}
ALTERNATIVE = ("CTH,tuynhiêntrongtrườnghợphànghóavàcácbộphậnhoặcphụkiệncủachúng"
               "đượcphânloạitrongcùngmộtnhómthìápdụngquytắcCTSHthayvìCTH")
# Source is a signed scan. These are the manually checked *cross-references*
# in column 3, including repetitions, not unconditional zero rates. Appendix
# II paragraphs 5 and 6 of 448/2026, PDF pages 36–42 (printed pages 5–11).
CH98_448 = {
    36: "40169999 73181510 73181590 73269020 73269099 80030010 83119000 85011049",
    37: ("85011022 85011029 85043193 85043199 85065000 85177932 85369093 85361012 85361092 "
         "85364191 85366923 85369099 85423900 85444294 85444291 85444292 85444929 85043429 "
         "85065000 85366999 85371019 85444296 85177992"),
    38: ("85423100 85423200 85423300 85423900 85181090 85183020 85183059 90066900 39219041 "
         "39219042 39219043 39219049 39219050 39219060 39219070 39219090 39269059 73121030 "
         "73121099 85366992"),
    39: "40093191 40114000 40139020 40169320 40169912 70091000 73201012 73202011",
    40: ("73209010 83012000 85122020 85122091 85123010 85123020 85123099 85129020 85361013 "
         "85361093 85391010"),
    41: ("85392130 85392920 85395100 85399020 85443012 85443014 87141010 87141030 87141050 "
         "87141060 87141090 87141090 87141090 87141090"),
    42: "87141090 90251911 90262050 90292010 90292020",
}
DECREE_448 = "1af63a31a09070390395f7898900166a5167f1b0f044b14a34f07cd05b1171d5"


def require(value, detail):
    if not value:
        raise ValueError(f"Viet Nam shipment source mismatch: {detail}")


def check_files(root):
    refs = {k: v for k, v in vn._resources()[0].items() if not k.startswith("eicn-")}
    for key in (GAZETTE, SCHEDULE, "vn-origin/fta2a"):
        refs[key] = vn.PATHS[key+".pdf"]
    for key in (*PSR_PAGES, "U-VN"):
        src = vn._origin()["sources"][key]
        stem = key if key == "U-VN" else "vn-origin/"+key
        refs[key] = {**src, "file": stem+".pdf", "pages": [1, src["pages"]]}
    require(refs["448-2026"]["sha256"] == DECREE_448, "amendment scan")
    paths = {}
    for key, item in refs.items():
        path = paths[key] = root / item["file"]
        require(sha256(path.read_bytes()).hexdigest() == item["sha256"], key)
        with pdfium.PdfDocument(path) as d:
            require(item["pages"] == [1, len(d)], (key, "extent"))
    return paths, {k: v["sha256"] for k, v in refs.items()}


def bands(points, slack=.85):
    result = []
    for x in sorted(points):
        if not result or x - result[-1] > slack:
            result.append(x)
    return result


def read_page(page, which, num):
    # Recover the actual columns from the repeated vertical rules on each page.
    treaty = which == SCHEDULE
    decree = which == GAZETTE
    rule = which in PSR_PAGES
    n = 16 if treaty else 5 if decree or rule else 4
    xs, ys = Counter(), []
    for obj in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_PATH]):
        a, b, c, d = obj.get_bounds()
        if c-a < 2 and d-b > 5:
            xs[round((a+c)/2, 1)] += d-b
        if c-a > 15 and d-b < 2:
            ys.append((a, c, -(b+d)/2))
    positions = sorted(a for a, _ in xs.most_common(n))
    if which == '26-2023-09' and num == 90:
        # Two tables on this page. Retain the four Chapter 78 column boundaries.
        positions = sorted(x for x, _ in xs.most_common(7)
                           if any(abs(x-z) < .5 for z in (64.1, 143.5, 459.6, 531.9)))
    if len(positions) != n:
        return []  # Glossary and break pages. All indexed HS8 must still be independently located.
    rate_x = sum(positions[-2:])/2
    stripes = bands(y for a, c, y in ys if a < rate_x < c)
    # Project glyph centres directly into row and column cells. Use the
    # first and last printed rules to exclude page marks and adjacent notes.
    rows = {}
    text = page.get_textpage()
    try:
        for i in range(text.count_chars()):
            c = chr(pdfium.raw.FPDFText_GetUnicode(text, i))
            if c.isspace():
                continue
            left, low, right, high = text.get_charbox(i)
            x, y = (left + right) / 2, -(low + high) / 2
            col = bisect_right(positions, x) - 1
            if col < 0 or col == 1 or col >= n - 1:
                continue
            row = bisect_right(stripes, y) - 1
            if 0 <= row < len(stripes) - 1:
                rows.setdefault(row, {}).setdefault(col, []).append((-round(text.get_charbox(i, loose=True)[1]), x, c))
    finally:
        text.close()
    result = []
    for _, data in sorted(rows.items()):
        def cell(idx):
            return "".join(char for _, _, char in sorted(data.get(idx, ())))
        hs = cell(0)
        if not rule and not CODE.fullmatch(hs):
            if not hs and cell(2):
                result.append(["", cell(2)])
            continue
        legal = [cell(idx) for idx in range(2, n - 1)]
        result.append([hs.replace(".", ""), *legal])
    return result


def pages(path, start, stop=None):
    with pdfium.PdfDocument(path) as doc:
        for p in range(start, (stop or len(doc))+1):
            page = doc[p-1]
            try:
                yield p, page
            finally:
                page.close()


def terms(paths):
    tables = {}
    for name in (GAZETTE, SCHEDULE, *(f"26-2023-{v:02}" for v in range(2, 14)), *AMENDED):
        first = 5 if name == GAZETTE else 58 if name == "26-2023-02" else 1
        first, last, _ = AMENDED.get(name, (first, 74 if name == "26-2023-13" else None, None))
        data = tables[name] = {}
        carry = None
        for page, pdf_page in pages(paths[name], first, last):
            for n, (code, *fields) in enumerate(read_page(pdf_page, name, page)):
                if carry:
                    # Vehicle conditions straddle three page boundaries. A
                    # continuation needs its own blank-code cell immediately
                    # above the first code on the very next printed page.
                    prior_page, term = data[carry]
                    require(not code and n == 0 and page == prior_page+1, (name, carry, page))
                    term[0] += fields[0]
                    require(term[0].endswith("Chương98"), (name, page, "condition"))
                    carry = None
                elif code:
                    require(code not in data, (name, page, code, "duplicate"))
                    data[code] = [page, [w.replace(",", ".") for w in fields]]
                    if fields[0].startswith("Theohướng") and not fields[0].endswith("98"):
                        carry = code
        require(not carry, (name, "vehicle continuation"))
    return tables


def _text(path, page):
    with pdfium.PdfDocument(path) as doc:
        pg = doc[page-1]
        text = pg.get_textpage()
        try:
            return "".join(text.get_text_bounded().split())
        finally:
            text.close()
            pg.close()


def history(paths, tables):
    rows = {}
    for name, items in tables.items():
        if name in (GAZETTE, SCHEDULE):
            continue
        for code, (page, fields) in items.items():
            if code == "98530000" and (name, page) == ("73-2025", 53):
                continue  # Supplementary Chapter 98, not an import classification in section I.
            value, = fields
            if name.startswith("26-2023-"):
                require(code not in rows, (name, code))
                rows[code] = [["2023-07-15", name, page, value]]
                continue
            on = AMENDED[name][2]
            if code == "72091810" and name == "199-2025":
                change = re.fullmatch(r"(\d+)%\.Từngày(\d+)/(\d+)/(\d+)ápdụngmứcthuếsuất(\d+)%\.", value)
                require(change, (name, page, code, value))
                start, d, m, y, value = change.groups()
                rows[code].append([on, name, page, start])
                on = f"{y}-{int(m):02}-{int(d):02}"
            rows[code].append([on, name, page, value])
    petroleum = _text(paths["25-2026"], 2).split("Điều2.")[1].split("Điều3.")[0]
    require(petroleum.endswith("là0%."), "Resolution 25 Article 2")
    for c in CODE.findall(petroleum):
        rows[c.replace(".", "")].append(["2026-05-01", "25-2026", 2, "0"])
    for file, until in (("25-2026", "30tháng6"), ("34-2026", "30tháng9"), ("43-2026", "31tháng12")):
        part = _text(paths[file], 1).split("Điều1.")[1].split("Điều2.")[0]
        require("72/2026/NĐ-CP" in part and "đếnhếtngày"+until+"năm2026" in part, file)
    return rows


def _column(page, start, end):
    text, lines = page.get_textpage(), {}
    try:
        for i in range(text.count_chars()):
            char = chr(pdfium.raw.FPDFText_GetUnicode(text, i))
            if char.isspace():
                continue
            left, _, right, _ = text.get_charbox(i)
            if start < (left+right)/2 < end:
                y = -round(text.get_charbox(i, loose=True)[1])
                lines.setdefault(y, []).append((left, char))
    finally:
        text.close()
    return ["".join(c for _, c in sorted(data)) for _, data in sorted(lines.items())]


def conditions(paths, general):
    special, headings, late, outside = {}, {}, {}, {}
    for name, low, high, a, b in (("26-2023-14", 1, 61, 387.5, 476.5),
                                  ("144-2024", 9, 9, 397.8, 482.5),
                                  ("73-2025", 53, 53, 355.7, 472.0)):
        for p, page in pages(paths[name], low, high):
            for entry in _column(page, a, b):
                key = entry.replace(".", "")
                if CODE.fullmatch(entry):
                    special.setdefault(key, set()).add((name, p))
                elif re.fullmatch(r"\d{2}\.\d{2}", entry):
                    headings[key] = [name, p]
    require(special == {c: set(map(tuple, v)) for c, v in general["chapter98"].items()},
            "Chapter 98 HS8 entries")
    require(headings == {str(n): ["26-2023-14", 4] for n in range(7224, 7230)}, "98.11")
    for p, pg in pages(paths["26-2023-14"], 92, 94):
        for entry in _column(pg, 62.7, 170.5):
            if re.fullmatch("[0-9]{8}", entry):
                outside[entry] = p
    require(outside == {c: v[0] for c, v in general["outside"].items()}, "Appendix IV")
    for p, codes in CH98_448.items():
        for code in codes.split():
            require(code in general["lines"], ("448", code, p))
            late.setdefault(code, []).append(p)
    return headings, late


def psrs(paths, rules):
    """Check shifts, percentages, exceptions and page carry across three official tables."""
    target = {k for k, r in rules.items() if r["kind"] in ("direct", "parts_check")} | set(EX_ROWS.values())
    receipts = {}
    for name, (first, last) in PSR_PAGES.items():
        seen, pending = set(), None
        for p, page in pages(paths[name], first, last):
            for key, shift, pct in read_page(page, name, p):
                if pending and not key and shift:
                    pending[1] += shift
                    pending[3].append(p)
                    term, shift, pct, printed = pending
                    pending = None
                else:
                    if key == "Chương25ex2515" and name == "fta3a":
                        # Ministry p.4 uses a single cell for the chapter and ex line.
                        require((shift, pct) == ("CTHCTSH", "QVC35%QVC35%"), "Ch 25 & ex2515")
                        require(rules["ex2515"]["pages"][name] == [p], "ex2515 page")
                        seen.add("ex2515")
                        key, shift, pct = "Chương25", "CTH", "QVC35%"
                    m = re.fullmatch(r"Chương(\d+)", key)
                    term = ("ch" + m[1].zfill(2)) if m else EX_ROWS.get(key)
                    if term not in target:
                        continue
                    printed = [p]
                    if shift.startswith("CTH,") and shift != ALTERNATIVE:
                        require(not pending and ALTERNATIVE.startswith(shift), ("parts", name, p))
                        pending = [term, shift, pct, printed]
                        continue
                rule = rules[term]
                expected = ALTERNATIVE if rule["kind"] == "parts_check" else rule["shift"]
                # In four rows only the description wraps to the following page.
                pages_used = rule["pages"][name]
                if (name, term) in {("fta3a", "ch68"), ("fta3a", "ch86"),
                                    ("gaz49", "ch15"), ("gaz49", "ch32")}:
                    pages_used = pages_used[:1]
                require(term not in seen and printed == pages_used and shift == expected
                        and pct == "QVC" + rule["qvc_pct"] + "%", (name, term, shift, pct, printed))
                seen.add(term)
        require(not pending and seen == target, (name, "rule scope", seen ^ target))
        receipts[name] = len(seen)
    return receipts


def build(root):
    paths, refs = check_files(root)
    general = vn._resources()[2]
    rules = vn._origin()["rules"]
    headings, late = conditions(paths, general)
    rows = {}
    verified = psrs(paths, rules)
    tables = terms(paths)
    gazette, treaty = tables[GAZETTE], tables[SCHEDULE]
    ordinary = history(paths, tables)
    index = vn._index()
    require(tuple(gazette) == tuple(treaty) == tuple(ordinary) == tuple(index), "HS8 or serial order")
    for code, (g, t, b, s, years, _, _) in index.items():
        gp, pair = gazette[code]
        tp, (base, stage, *annual) = treaty[code]
        if stage == "Giữnguyênthuếsuấtcơsở":
            stage = "MFN"
        require((gp, tp, base, stage, annual) == (g, t, b, s, years), (code, "treaty terms"))
        require(pair == (["*", "*"] if stage in ("X", "CKD") else annual[:2]), (code, "decree terms"))
        historical = general["lines"][code]
        require(ordinary[code] == [[on, k, n, v.replace(" ", "")] for on, k, n, v in historical],
                (code, "general series"))
        rule = vn._origin()["index"][code]
        rows[code] = [gp, tp, stage, pair, ordinary[code], rule["mode"], rule["rule_ids"]]
    n = len(index)
    counts = {"hs8": n, "decree_cells": 2*n, "treaty_cells": 11*n,
              "statutory_entries": sum(map(len, ordinary.values())),
              "decree_asterisk": sum(1 for x in rows.values() if x[3][0] == "*"),
              "chapter98_lines": len(general["chapter98"]), "chapter98_headings": len(headings),
              "chapter98_448": len(late), "quota": len(general["outside"]), "rules": verified}
    require((n, counts["decree_asterisk"]) == (11414, 328), counts)
    return {"schema": 1, "direction": "AE-VN", "edition": db.MANIFEST["markets"]["VN"]["sha256"],
            "from": vn.SIGNED.isoformat(), "through": general["through"], "end": vn.LAST.isoformat(),
            "parents": db.vietnam_pins(), "pdfs": refs, "counts": counts, "rows": rows,
            "chapter98_headings": headings, "chapter98_448": late, "change": "2027-02-01"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--write", action="store_true", help="regenerate instead of checking")
    args = parser.parse_args()
    dest = db.DATA / "vn-shipment.json.gz"
    payload = build(args.evidence)
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    if args.write:
        dest.write_bytes(gzip.compress(raw, mtime=0))
    else:
        from cepa import vietnam_shipment
        require(sha256(raw).hexdigest() == vietnam_shipment.SHA256, "registered digest")
        require(gzip.decompress(dest.read_bytes()) == raw, "stored copy")
    print(dest.name, sha256(raw).hexdigest(), payload["counts"])


if __name__ == "__main__":
    main()
