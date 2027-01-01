"""Cross-check NZ Customs CusMod with the two dated Working Tariff editions.

Run python tools/build_nz.py SOURCE_DIR [--write] after downloading the pinned
tariff and agreement PDFs into SOURCE_DIR/nz. NZ.pdf and NZ-tariff.tar.gz sit
beside that directory. No network calls. Requires PyMuPDF and pdfplumber.
The operating register remains the independent CusMod import. No guessed keys.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
import gzip
import json
from pathlib import Path
import re
import tarfile

import pdfplumber
import pymupdf as fitz

from build_partner_schedules import DATA, SOURCES, cusmod_date, seal, verified

REGISTER = json.loads((DATA / "nz-sources.json").read_bytes())
SECTIONS = ("i ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi xvii xviii xix xx xxi").split()
STAMP = datetime(2026, 12, 29, 4, 0, 1)
DOCS = SOURCES["NZ"]["sources"]


def require(value, context):
    if not value:
        raise ValueError("Recheck NZ evidence · " + str(context))


def space(text):
    return " ".join((text or "").split())


def clauses(pages):
    """Read every rule, including explicit alternatives and exceptional clauses."""
    seen = set()
    rows = []
    headings = []
    carry = []
    for page, table in pages:
        require(table[0][:4] == ["Chapter", "Heading", "Subheading", "Description"], page)
        for cells in table[3:]:
            chapter, heading, sub, desc, rule, extra, tail = map(space, cells)
            require(not (extra or tail or (chapter and (heading or sub))), (page, cells))
            if heading and sub:
                require(sub.startswith(heading.replace(".", "")), (page, heading, sub))
            # When both columns are filled the printed six-digit term takes
            # priority. Never backfill modern splits from withdrawn 1510.00.
            key = chapter.zfill(2) if chapter else (sub or heading).replace(".", "")
            if not key and rule:
                if page == 322 and not desc and rows[-1]["key"] == "7106":
                    rows[-1]["rule"] += " " + rule
                    rows[-1]["end"] = page
                    carry.append(page)
                else:
                    # Unnumbered group caption. Children carry their own rules.
                    headings.append(page)
                continue
            if not key or not rule:
                continue
            require(len(key) in (2, 4, 6) and key.isdecimal(), (page, key))
            if key in seen:
                require((key, page, rule) == ("080290", 271, "CC"), (page, key))
            seen.add(key)
            rows.append({"key": key, "page": page, "rule": rule})
    require(headings == [269, 328, 344, 348] and carry == [322], "continuations")
    require((len(rows), len(seen)) == (1455, 1454), "Annex 3-A key count")
    return rows


def rules(src):
    docs = REGISTER["agreements"]
    # Validate identical text across the NZ composite, NZ individual chapter
    # and annex, and UAE ministry copy. Compare table cells using different
    # parsers on the two ministries' publications.
    with (fitz.open(src / DOCS[0]["file"]) as nz,
          fitz.open(src / "nz" / docs["mfat"]["file"]) as annex,
          fitz.open(src / "nz" / docs["origin"]["file"]) as origin,
          fitz.open(src / "nz" / docs["moet"]["file"]) as ae):
        for j in range(173):
            other = origin[j] if j < 24 else annex[j - 24]
            texts = {"".join(p.get_text().split()) for p in (nz[240 + j], other, ae[20 + j])}
            require(len(texts) == 1 and "" not in texts, ("agreement", 241 + j))
        tables = {}
        for page in range(267, 414):
            table, = nz[page - 1].find_tables().tables
            tables[page] = table.extract()
    with pdfplumber.open(src / "nz" / docs["moet"]["file"], pages=list(range(47, 194))) as doc:
        require(len(doc.pages) == len(tables), "UAE annex pages")
        for page in doc.pages:
            table, = page.find_tables()
            local = page.page_number + 220
            # The two PDF writers differ on soft word gaps in 19 cells.
            # Preserve row, column, punctuation, digits and merged cells.
            def same_cells(rows):
                return [[None if s is None else "".join(s.split()) for s in row] for row in rows]
            require(same_cells(table.extract()) == same_cells(tables[local]), ("UAE and NZ cells disagree", local))
            page.close()
    return clauses(tables.items())


def active_items(archive, name, size, date_col):
    reader = archive.extractfile("Tariff_" + name + ".csv")
    next(reader)
    for i, line in enumerate(reader, 2):
        fields = line.decode("latin1").rstrip("\r\n").split("~")
        require(len(fields) == size, (name, i))
        key = "".join(fields[:5])
        if name == "Rates" and fields[5] not in ("NML", "UAE"):
            continue
        start, end = map(cusmod_date, fields[date_col:date_col + 2])
        if start <= STAMP < end:
            yield i, key, fields, start.date().isoformat(), end.date().isoformat()


def customs(src):
    index = {}
    with tarfile.open(src / DOCS[1]["file"], "r:gz") as arc:
        require(arc.extractfile("time_stamp.txt").read().strip() ==
                b"Tue Dec 29 04:00:01 AM NZDT 2026", "CusMod timestamp")
        for i, code, t, start, end in active_items(arc, "Details", 15, 12):
            require(code not in index and not t[9] and not t[10], ("classification", code))
            index[code] = {"label": space(t[14]), "unit": t[7], "supplement": t[8],
                           "letter": t[5], "detail": i, "section": int(t[6]),
                           "gst_flag": t[11], "from": start, "to": end}
        for i, code, rate, start, end in active_items(arc, "Rates", 16, 6):
            if code not in index:
                continue
            group = rate[5]
            require(group not in index[code], ("rate", code, group))
            index[code][group] = {"row": i, "from": start, "to": end, "formula": rate[9],
                                  "factor": rate[10], "other": [rate[8], *rate[11:]]}
        formulas = {}
        reader = arc.extractfile("Tariff_Levy_Formulas.csv")
        next(reader)
        for i, line in enumerate(reader, 2):
            k, v = line.decode("latin1").rstrip("\r\n").split("~")
            require(k not in formulas, ("levy", k))
            formulas[k] = i, v
        for i, code, t, start, end in active_items(arc, "Levies", 9, 7):
            if code in index:
                row, factor = formulas[t[6]]
                index[code].setdefault("levies", []).append(
                    {"row": i, "type": t[5], "formula": t[6], "formula_row": row,
                     "factor": factor, "from": start, "to": end})
    require(len(index) == 16853 and sum("levies" in x for x in index.values()) == 959, "detail count")
    return index


def section_pages(root, ed):
    result = {}
    header = None
    pair_count = {}
    for roman in SECTIONS:
        key = "section-" + roman
        with fitz.open(root / ed[key]["file"]) as doc:
            for p in doc:
                words = p.get_text("words")
                anchors = [x for x, y, _, _, t, *_ in words if t == "Number" and y < 150 and x < 120]
                if not anchors:
                    continue
                require(len(anchors) == 1, (key, p.number))
                # Even pages shift left. Use the Number column, not a fixed
                # page margin or the text stream's object order.
                offset = anchors[0] - 78
                layout = sorted(((round(x - offset, 2), y, t) for x, y, _, _, t, *_ in words),
                                key=lambda r: (round(r[1]), r[0]))
                page = p.number + 1
                entries = [(y, t.replace(".", "")) for x, y, t in layout
                           if 54 < x < 92 and re.fullmatch(r"\d{4}\.\d\d\.\d\d", t)]
                footer = " ".join(t for _, y, t in layout if y > 793)
                for num, (y, tariff) in enumerate(entries):
                    require(tariff not in pair_count, ("duplicate tariff", tariff))
                    require("AE," in footer and "Free" in footer, ("AE footer", key, page))
                    end = entries[num + 1][0] - 1.1 if num + 1 < len(entries) else 800
                    cols = [(u, v, t) for u, v, t in layout if u > 450 and y - 1.1 <= v < end]
                    require(not any("AE" in t for _, _, t in cols), ("AE override", tariff))
                    # Only co-linear Normal and *Preferential entries. Ignore
                    # country overrides for CA, RCEP etc. and future RCEP steps.
                    found = [(t, pt) for u, v, t in cols if 471 <= u <= 484 and t in ("5", "10", "Free")
                             for ux, vy, pt in cols if 526 < ux < 536 and abs(vy - v) < 1.7 and pt == "Free"]
                    require(len(found) <= 1, ("rate collision", tariff))
                    pair_count[tariff] = found[0] if found else None
                for x, _, token in layout:
                    if 54 < x < 92 and re.fullmatch(r"\d{4}\.\d\d\.\d\d", token):
                        header = (token.replace(".", ""), key, page)
                    if 131 < x < 151 and re.fullmatch(r"\d\d[A-Z]", token):
                        require(header and header[1] == key and header[2] >= page - 1, ("orphan", token))
                        code = header[0] + token[:2]
                        require(code not in result, ("duplicate key", code))
                        result[code] = {"section": key, "item_page": header[2], "key_page": page,
                                        "letter": token[-1], "pair": pair_count[header[0]]}
    require(len(pair_count) == 8436 and len(result) == 16717, "section coverage")
    return result


def excise(root, ed):
    domestic, imports = {}, defaultdict(list)
    with fitz.open(root / ed["excise"]["file"]) as doc:
        for i, page in enumerate(doc):
            for x, _, _, _, token, *_ in page.get_text("words"):
                if not (33 < x < 40 or 61 < x < 68):
                    continue
                if i < 6 and re.fullmatch(r"99\.\d\d\.\d\d[A-Z]", token):
                    # Part A identifies NZ manufacture. Do not offer it as a
                    # UAE import rate. CusMod pads the item with four zeros.
                    k = token[:-1].replace(".", "") + "0000"
                    require(k not in domestic, ("excise key", k))
                    domestic[k] = token[-1], i + 1
                if i >= 6 and re.fullmatch(r"\d{4}\.\d\d\.\d\d,?", token):
                    main = token.rstrip(",").replace(".", "")
                    if i + 1 not in imports[main]:
                        imports[main].append(i + 1)
    require((len(domestic), len(imports)) == (134, 142), "excise page index")
    return domestic, imports


def working(src, index, day):
    ed = REGISTER["tariffs"][day]
    root = src / "nz"
    with fitz.open(root / ed["introduction"]["file"]) as doc:
        require(any("United Arab Emirates" in space(p.get_text()) for p in doc), "country")
    pages = section_pages(root, ed)
    domestic, imports = excise(root, ed)
    require(set(pages) - set(index) == {"8543700000"}, "printed-only classification")
    require(set(index) - set(domestic) - set(pages) ==
            {"8543707000", "3800000000", "9999000001"}, "CusMod-only classification")
    require({k for k in pages if k in index and pages[k]["letter"] != index[k]["letter"]} ==
            {"9405410500"}, "check-letter difference")
    for k, (letter, page) in domestic.items():
        require(index[k]["letter"] == letter, ("domestic", k))
        pages[k] = {"section": "excise", "part": "A", "letter": letter, "item_page": page}
    section_conflicts = set()
    for k, row in pages.items():
        if k[:8] in imports:
            row["part_b"] = imports[k[:8]]
        if k in index and row["section"] != "excise":
            if SECTIONS[index[k]["section"] - 1] != row["section"][8:]:
                section_conflicts.add(k)
                row["section_conflict"] = True
    require(section_conflicts == {"0811200923", "0811200928", "1106300015", "1211300010"}, "section mismatches")
    return pages


def build(src):
    for record in DOCS:
        verified(src, record)
    for group in [REGISTER["agreements"], *REGISTER["tariffs"].values()]:
        for file in group.values():
            verified(src / "nz", file)
    require(REGISTER["direction"] == "AE exports" and REGISTER["partner"] == "NZ", "direction")
    index = customs(src)
    editions = {day: working(src, index, day) for day in REGISTER["tariffs"]}
    print("Working tariff", [(d, len(v)) for d, v in editions.items()], flush=True)
    reference = json.loads(gzip.decompress((DATA / "NZ.json.gz").read_bytes()))
    require(set(index) == {row[0] for row in reference}, "CusMod index")
    for code, loc, base, group, series, flag in reference:
        t = index[code]
        letter = t["letter"]
        ref = f"D{t['detail']}-{letter} N{t['NML']['row']}"
        if "UAE" in t:
            ref += f" U{t['UAE']['row']}"
        require(loc == ref, ("CusMod locator", code))
        if not flag:
            require(group == "UAE-1" and series == ["0"], ("preference", code))
            for day, printed in editions.items():
                row = printed[code]
                require(row["letter"] == letter and row["pair"] ==
                        ("Free" if base == "0" else base, "Free"), ("WTD pair", code, day))
                require(not row.get("part_b"), ("excise attached", code))
    terms = rules(src)
    print("Origin table", len(terms), "printed numbered rules", flush=True)
    # Store one set of locators only when every field in both editions agrees.
    require(editions["2026-10-20"] == editions["2027-01-01"], "WTD locations or pair changed")
    return {"direction": "AE exports", "index": index, "working": editions["2026-10-20"],
            "rules": terms, "dates": list(editions), "stamp": STAMP.isoformat() + "+13:00"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--write", action="store_true", help="write only after every primary check passes")
    args = parser.parse_args()
    data = build(args.source)
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    target = DATA / "nz-checked.json.gz"
    if args.write:
        target.write_bytes(gzip.compress(raw, mtime=0))
        seal(json.loads((DATA / "manifest.json").read_bytes())["markets"])
    else:
        require(raw == gzip.decompress(target.read_bytes()), "rebuild mismatch")
    print("NZ", len(data["index"]), sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
