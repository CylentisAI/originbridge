"""Vietnam general import tariff and conditional amendments, offline only.

Decree 26/2023, Appendix II section I (Ch 1–97) starts on volume 2 p.58
and ends at volume 13 p.74. Exclude the exports table in Appendix I.
Preserve Ch 98 page leads and Appendix IV out-of-quota figures separately.
Neither a special classification nor a remaining quota can be inferred by
matching an HS code. Selected notices bound the period of this review.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import contextmanager
from decimal import Decimal
from hashlib import sha256
import json
import re

import pymupdf as fitz

if __package__:
    from .vn_decree import HS8, pack, require
    from .vn_origin import read_origin
else:
    from vn_decree import HS8, pack, require
    from vn_origin import read_origin

GENERAL = "2023-07-15"
FIRST = "2026-02-03"
THROUGH = "2026-12-29"
NOTICES = (  # file ID, first page of import lines, last page, count, starts
    ("144-2024", 4, 8, 58, "2024-12-16"),
    ("73-2025", 3, 53, 616, "2025-03-31"),
    ("199-2025", 5, 7, 34, "2025-07-08"),
    ("72-2026", 3, 6, 67, "2026-03-09"),
)
VEHICLES = {"Theo hướng dẫn tại khoản 1.1 Chương 98",
            "Theo hướng dẫn tại điểm b.5.3 và b.5.4 khoản 2.2 Chương 98"}
SPLIT = {("26-2023-12", 20, "87032313"), ("26-2023-12", 76, "87045291"),
         ("73-2025", 23, "87033311")}
IGNORED = {("26-2023-07", 30, "48042910"), ("26-2023-07", 31, "48119092")}
RESOLUTION = ("27101920", "27101989", "27111900")
PIN = "9aa56a9c2d435c18ca53475f0250f0f5f253472a70dab76a775912e065d95b7f"
EICN = "c65bf3cae06ec1f5902b1408653ee94d8effaf5d73eb933d6bad2d7389864eb1"


def verify(src, target):
    raw = (target / "vn-sources.json").read_bytes()
    require(sha256(raw).hexdigest() == PIN, "Vietnam supplementary source list")
    sources = json.loads(raw)
    for name, item in sources.items():
        path = src / item["file"]
        require(path.stem == name and sha256(path.read_bytes()).hexdigest() == item["sha256"], name)
    return sources


def text(pg):
    return " ".join(pg.get_text().split())


@contextmanager
def document(src, sources, name):
    info = sources[name]
    with fitz.open(src / info["file"]) as doc:
        require(info["pages"] == [1, len(doc)], (name, "length"))
        yield doc


def cells(doc, name, page):
    """Each code and rate must belong to the same bounded printed cell."""
    pg = doc[page - 1]
    words = pg.get_text("words")
    rules = [s["rect"] for s in pg.get_drawings()]
    cuts = [r for r in rules if 411 < r.x0 < 490 and r.width > 40 and r.height < 1]
    if name == "73-2025":
        # Full-width rules within the table. The last row has a separate border.
        cuts.extend(fitz.Rect(444.48, r.y0, 534, r.y1) for r in rules
                    if 56 < r.x0 < 75 and r.width > 450 and r.height < 1 and r.y0 > 77)
    for x, y, _, end, w, *_ in words:
        if x >= 127 or not HS8.fullmatch(w):
            continue
        code = w.replace(".", "")
        if (name, page, code) in IGNORED:  # explanatory notes outside the table
            continue
        if code == "98530000" and (name, page) == ("73-2025", 53):
            continue  # separate Ch 98 provision for ethane, recorded below
        top = max((r for r in cuts if r.y0 < (y + end) / 2), key=lambda r:r.y0, default=None)
        bottom = min((r for r in cuts if r.y0 > (y + end) / 2), key=lambda r:r.y0, default=None)
        require(top is not None and bottom is not None, (name, page, code, "bounds"))
        term = " ".join(s for u, v, j, k, s, *_ in words
                        if (u + j) / 2 > top.x0 and top.y0 < (v + k) / 2 < bottom.y0)
        if (name, page, code) in SPLIT:
            tail = next((t.removeprefix(term + " ") for t in VEHICLES if t.startswith(term + " ")), None)
            require(tail and "(%) " + tail in text(doc[page]), (name, page, code, "carry"))
            term += " " + tail
        require(term, (name, page, code, "blank duty"))
        yield code, term


def schedule(src, sources, treaty):
    lines = {}
    for volume in range(2, 14):
        name = f"26-2023-{volume:02}"
        with document(src, sources, name) as doc:
            if volume == 2:
                require("Phụ lục II BIỂU THUẾ NHẬP KHẨU ƯU ĐÃI" in text(doc[57]), "import direction")
            if volume == 13:
                require("Mục II CHƯƠNG 98" in text(doc[74]), "chapter 98 boundary")
            for page in range(58 if volume == 2 else 1, 75 if volume == 13 else len(doc) + 1):
                for code, term in cells(doc, name, page):
                    require(code in treaty and code not in lines, (name, page, code, "edition"))
                    base = treaty[code]["base"]
                    if base == "CKD":
                        require(term in VEHICLES, (code, "Ch 98 vehicle"))
                    else:
                        require(term.isascii() and term.isdigit() and Decimal(term) == Decimal(base),
                                (code, term, base, "2023 MFN differs from treaty base"))
                    lines[code] = [[GENERAL, name, page, term]]
    require(list(treaty) == list(lines), "complete 97-chapter index in order")
    return lines


def changed(src, sources, lines):
    for name, first, last, count, starts in NOTICES:
        with document(src, sources, name) as doc:
            touched = set()
            for p in range(first, last + 1):
                for code, term in cells(doc, name, p):
                    require(code in lines and code not in touched, (code, name, "amendment"))
                    touched.add(code)
                    history = lines[code]
                    if (name, code) == ("199-2025", "72091810"):
                        require(term == "0%. Từ ngày 01/9/2025 áp dụng mức thuế suất 7%.", "TMBP transition")
                        history.append([starts, name, p, "0"])
                        history.append(["2025-09-01", name, p, "7"])
                        continue
                    require(term in VEHICLES if history[0][3] in VEHICLES else term.isascii() and term.isdigit(),
                            (name, p, code, "changed duty"))
                    history.append([starts, name, p, term])
            require(len(touched) == count, (name, "imported count"))
    with document(src, sources, "25-2026") as doc:
        provision = text(doc[1]).split("Điều 2.")[1].split("Điều 3.")[0]
        require(provision.endswith("là 0%. ") and tuple(code.replace(".", "")
                for code in HS8.findall(provision)) == RESOLUTION, "25/2026 Art. 2")
        for code in RESOLUTION:
            lines[code].append(["2026-05-01", "25-2026", 2, "0"])
    for name, date_text in (("25-2026", "30 tháng 6"), ("34-2026", "30 tháng 9"),
                            ("43-2026", "31 tháng 12")):
        with document(src, sources, name) as doc:
            provision = text(doc[0]).split("Điều 1.")[1].split("Điều 2.")[0]
            require("72/2026/NĐ-CP" in provision and "đến hết ngày " + date_text + " năm 2026" in provision,
                    (name, "petroleum extensions"))
    with document(src, sources, "fta2") as doc:
        require("Tiểu Phụ lục 2A-b" in text(doc[1]) and "nếu, và cho đến khi, thấp hơn" in text(doc[1]),
                "Article 2.4(2) and (3)")


def quota(doc):
    out = {}
    for p in range(92, 95):
        pg = doc[p - 1]
        words = pg.get_text("words")
        cuts = sorted(r.y0 for obj in pg.get_drawings() if 440 < (r := obj["rect"]).x0 < 455
                      and r.width > 60 and r.height < 1)
        for a, b in zip(cuts, cuts[1:]):
            def column(left, right):
                return "".join(w for x,y,u,v,w,*_ in words if a<(v+y)/2<b and left<(u+x)/2<right)
            code = column(0, 175)
            if code.isdigit() and len(code) == 8:
                outside = column(447, 560)
                require(code not in out and outside.isdigit(), (p, code, "quota rate"))
                out[code] = [p, outside]
    require(Counter(v[1] for v in out.values()) == {"80":16, "90":6, "50":4, "85":2, "60":2, "100":1},
            "31 out-of-quota terms")
    return out


def special(src, sources, lines):
    # Page references only. A Chapter 98 duty can depend on processing or end use.
    leads = defaultdict(list)
    for name, lo, hi in (("26-2023-14", 1, 61), ("144-2024", 9, 9), ("73-2025", 53, 53)):
        with document(src, sources, name) as doc:
            for p in range(lo, hi + 1):
                body = text(doc[p-1])
                if name == "73-2025":
                    body = body.split("9853.00.00")[1]
                for c in dict.fromkeys(HS8.findall(body)):
                    code = c.replace(".", "")
                    if code.startswith("98"):
                        continue
                    require(code in lines, (p, code, "Ch 98 cross-reference"))
                    leads[code].append([name, p])
    with document(src, sources, "26-2023-14") as doc:
        outside = quota(doc)
    require(outside.keys() <= lines.keys(), "quota classification")
    return dict(leads), outside


def build(src, output, treaty):
    sources = verify(src, output)
    lines = schedule(src, sources, treaty)
    changed(src, sources, lines)
    leads, limits = special(src, sources, lines)
    raw = (src / "vn-origin/eicn.json").read_bytes()
    require(sha256(raw).hexdigest() == EICN, "English classification edition")
    labels = json.loads(raw)
    require(lines.keys() == labels.keys(), "EICN classification")
    for code, item in labels.items():
        for entry in [*item["parents"], item]:
            require(code.startswith(entry.get("code", code)) and entry["title"]
                    and 1 <= entry["page"] <= entry["through_page"] <= sources[entry["source"]]["pages"][1],
                    (code, "English title and locator"))
    register = read_origin(src / "vn-origin/origin.json")
    require(register["inputs"]["eicn.json"] == EICN and register["index"].keys() == labels.keys()
            and register["direction"] == "AE-VN", "origin sources")
    for key in register["sources"].keys() & sources.keys():
        require(register["sources"][key]["sha256"] == sources[key]["sha256"], (key, "source alignment"))
    controls = json.loads((output / "vn-checks.json").read_bytes())
    reviewed = json.loads((output / "reviewed-3.json").read_bytes())["VN"]["checks"]
    manual = set()
    for sheet in controls["sheets"]:
        for code, pct in sheet["printed"].items():
            require(code not in manual and lines[code] == [[GENERAL, sheet["id"], sheet["page"], str(pct)]],
                    (code, "general comparison needs new review"))
            manual.add(code)
    require(manual == {r["code"] for r in reviewed}, "paired national review list")
    pack(output / "vn-origin.json.gz", register)
    pack(output / "vn-eicn.json.gz", labels)
    pack(output / "vn-ordinary.json.gz", {
        "source_sha256": PIN, "from": FIRST, "through": THROUGH, "lines": lines,
        "chapter98": leads, "outside": limits,
    })
    print("VN Appendix II", len(lines), "amended records", sum(len(s)-1 for s in lines.values()),
          "Ch. 98 page leads", len(leads), "quota", len(limits), flush=True)
