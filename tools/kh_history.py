"""Build a non-preferential Cambodia AHTN 2022 evidence register, offline.

Python 3.11+ and PyMuPDF. Pass the evidence root containing 'research/cambodia'
and 'full-cambodia-legal', or the latter directory with the former as 'archive'.
This module makes no network or file writes unless --output is explicitly used.

The 1 Jan 2025 MFN column is a dated general-rate observation. No preference,
staging category, origin criterion or other bilateral concession is used.
Only dated Cambodian sub-decrees modify that observation. It is not a customs
determination or a statement that no other relief or legislation exists.

The embedded compact grids preserve the original page, article, bullet,
code-bearing row, column and order. SD122 was independently decoded from the
signed scan by glyph matching. Grids and scan hashes travel together. The
other four grids were transcribed visually. Import customs duty is the only
tax in the grids. Additional per-litre text on mixed rate rows stays separate.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re

import fitz


AS_OF = "2026-12-29"
SNAPSHOT = "2025-01-01"
SCHEMA = "kh-ordinary-history-1"
OUTPUT_SHA256 = "92d7046c38875303eec6c95c0056de91a7c9fee0350463e4a38b6be1d9fb1119"
GDCE_SHA256 = "a17b58ab590556267df48fb05643042668051ab276297854796f2fd8cd6a052c"
AVAILABILITY = {"66032000", "66039010", "66039020"}
# Two correctly printed HS8 lines are filed by GDCE under the preceding
# heading. The independent AHTN matrix is keyed strictly by printed HS8.
OTHER_HEADING = {"90160000": ("9015", 31731), "90330000": ("9032", 32155)}
CONTINUATIONS = {5, 51, 91, 118, 130, 209, 233, 241, 276, 280, 281}
FUEL = {**{f"271012{i}": "0.02$/l" for i in [11, 12, 13, *range(21, 30)]},
        "27101971": "0.04$/l", "27101972": "0.04$/l"}
HS = re.compile(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}")
RAW_RATE = re.compile(r"(0|7|15|35)(?: (0\.0[24]\$/l))?")

# source ID -> (location relative to capture root or archive, digest, public URL, label)
FILES = {
    "mfn": ("pdf/kh-mfn-schedule.pdf",
        "c013385c7e4734be4f04a7cac987686d0f00037a32f81a56953d859c95e699b6",
        "https://www.whitehouse.gov/wp-content/uploads/2025/10/3-Cambodia-Art-Schedule-1-Treaty-Size-1.pdf",
        "Cambodia tariff schedule, Applied MFN Rate 01 Jan 2025, AHTN 2022"),
    "mfn_notes": ("pdf/kh-mfn-notes.pdf",
        "5a7b3cbc45ca0d3298b2038e7a07932efec00f52449f1c37bf45c4767ec40a07",
        "https://www.whitehouse.gov/wp-content/uploads/2025/10/Annex-1.pdf",
        "Annex I, Schedule 1, General Notes on Cambodian tariff schedule"),
    "publication": ("links/kh-mfn-landing.html",
        "89c214286d701f27f7528e7b34c1ecfad3267d0f024a54d58a9f78eba63a95bb",
        "https://www.whitehouse.gov/briefings-statements/2025/10/agreement-between-the-united-states-of-america-and-the-kingdom-of-cambodia-on-reciprocal-trade/",
        "Cambodian schedule and notes as published by the White House, October 2025"),
    "sd229": ("GD-6045.pdf",
        "16c2014ac31912964f567daca5afb8d7b71f76c84b3501ca1aafd24bf3538f3d",
        "https://tools.customs.gov.kh/documents/reader/6045/16371477216731226/%E1%9E%80%E1%9E%B6%E1%9E%9A%E1%9E%80%E1%9F%86%E1%9E%8E%E1%9E%8F%E1%9F%8B%20%E1%9E%93%E1%9E%B7%E1%9E%84%E1%9E%80%E1%9F%82%E1%9E%9F%E1%9E%98%E1%9F%92%E1%9E%9A%E1%9E%BD%E1%9E%9B%E1%9E%A2%E1%9E%8F%E1%9F%92%E1%9E%9A%E1%9E%B6%E1%9E%96%E1%9E%93%E1%9F%92%E1%9E%92%E1%9E%82%E1%9E%99%20%E1%9E%A2%E1%9E%8F%E1%9F%92%E1%9E%9A%E1%9E%B6%E1%9E%A2%E1%9E%B6%E1%9E%80%E1%9E%9A%E1%9E%96%E1%9E%B7%E1%9E%9F%E1%9F%81%E1%9E%9F%20%E1%9E%93%E1%9E%B7%E1%9E%84%E1%9E%A2%E1%9E%B6%E1%9E%80%E1%9E%9A%E1%9E%93%E1%9E%B6%E1%9F%86%E1%9E%85%E1%9F%81%E1%9E%89%E1%9E%9B%E1%9E%BE%E1%9E%98%E1%9E%BB%E1%9E%81%E1%9E%91%E1%9F%86%E1%9E%93%E1%9E%B7%E1%9E%89%E1%9E%98%E1%9E%BD%E1%9E%99%E1%9E%85%E1%9F%86%E1%9E%93%E1%9E%BD%E1%9E%93",
        "Royal Government of Cambodia, Sub-Decree 229, ordinary import rates, Arts 1–3"),
    "sd122": ("GD-9499.pdf",
        "5f6ff8cd71b18b17b9241fedc1c2a0795f29c1cbe2de27491eba3a6da37cb149",
        "https://tools.customs.gov.kh/documents/reader/9499/16887161052516228/%E1%9E%80%E1%9E%B6%E1%9E%9A%E1%9E%80%E1%9F%82%E1%9E%9F%E1%9E%98%E1%9F%92%E1%9E%9A%E1%9E%BD%E1%9E%9B%E1%9E%A2%E1%9E%8F%E1%9F%92%E1%9E%9A%E1%9E%B6%E1%9E%96%E1%9E%93%E1%9F%92%E1%9E%92%E1%9E%82%E1%9E%99%20%E1%9E%A2%E1%9E%8F%E1%9F%92%E1%9E%9A%E1%9E%B6%E1%9E%A2%E1%9E%B6%E1%9E%80%E1%9E%9A%E1%9E%96%E1%9E%B7%E1%9E%9F%E1%9F%81%E1%9E%9F%20%E1%9E%93%E1%9E%B7%E1%9E%84%E1%9E%A2%E1%9E%B6%E1%9E%8F%E1%9F%92%E1%9E%9A%E1%9E%B6%E1%9E%A2%E1%9E%B6%E1%9E%80%E1%9E%9A%E1%9E%93%E1%9E%B6%E1%9F%86%E1%9E%85%E1%9F%81%E1%9E%89%E1%9E%9B%E1%9E%BE%E1%9E%98%E1%9E%BB%E1%9E%81%E1%9E%91%E1%9F%86%E1%9E%93%E1%9E%B7%E1%9E%89%E1%9E%98%E1%9E%BD%E1%9E%99%E1%9E%85%E1%9F%86%E1%9E%93%E1%9E%BD%E1%9E%93",
        "Royal Government of Cambodia, Sub-Decree 122, ordinary import rates, Arts 1–2"),
    "sd265": ("pdf/royal-6092.pdf",
        "b52fc6050bf35099eaa8212431c50b05e8e5eddbfd9421ec8055570d5f86880c",
        "https://api.saladigital.org/books/67e500e9b6cd11f124fe6680/download",
        "Royal Gazette 24 no. 93, Sub-Decree 265, ordinary import rates, Art 1"),
    "gazette93": ("links/royal-6092.html",
        "941fe811cd2beddeb89ec1bef266e818acfdc9cab96f68dda482320f6d9c1e0e",
        "https://sala.moeys.gov.kh/kh/library/00006092",
        "Ministry of Education digital library, Royal Gazette 24 no. 93"),
    "bulletin14": ("pdf/gdce-18217.pdf",
        "aa741623f86f9dc80416c4b4e886fe24e3a77c4e11aef29d7f347a0a05768c96",
        "https://tools.customs.gov.kh/documents/reader/18217/1743495996979512097/%E1%9E%96%E1%9F%92%E1%9E%9A%E1%9E%B9%E1%9E%8F%E1%9F%92%E1%9E%8F%E1%9E%B7%E1%9E%94%E1%9E%8F%E1%9F%92%E1%9E%9A%E1%9E%82%E1%9E%99%E1%9E%9B%E1%9F%81%E1%9E%81%E1%9F%A1%E1%9F%A4%E1%9E%94%E1%9F%92%E1%9E%9A%E1%9E%85%E1%9E%B6%E1%9F%86%E1%9E%8F%E1%9F%92%E1%9E%9A%E1%9E%B8%E1%9E%98%E1%9E%B6%E1%9E%9F%E1%9E%91%E1%9E%B8%E1%9F%A4%E1%9E%85%E1%9E%B6%E1%9E%94%E1%9F%8B%E1%9E%96%E1%9E%B8%E1%9E%81%E1%9F%82%E1%9E%8F%E1%9E%BB%E1%9E%9B%E1%9E%B6%E1%9E%8A%E1%9E%9B%E1%9F%8B%E1%9E%81%E1%9F%82%E1%9E%92%E1%9F%92%E1%9E%93%E1%9E%BC%E1%9E%86%E1%9F%92%E1%9E%93%E1%9E%B6%E1%9F%86%E1%9F%A2%E1%9F%A0%E1%9F%A2%E1%9F%A4",
        "General Department of Customs and Excise, Bulletin 14, Oct–Dec 2024"),
    "sd255": ("GD-27429.pdf",
        "5e14fde515accda9f8d56efcb5a30bf1b57d6b59a6c9c6ebd38e1e3efa948fd5",
        "https://tools.customs.gov.kh/documents/reader/27429/1766493342350112097/%20%E1%9E%80%E1%9E%B6%E1%9E%9A%E1%9E%80%E1%9F%82%E1%9E%9F%E1%9E%98%E1%9F%92%E1%9E%9A%E1%9E%BD%E1%9E%9B%E1%9E%A2%E1%9E%8F%E1%9F%92%E1%9E%9A%E1%9E%B6%E1%9E%96%E1%9E%93%E1%9F%92%E1%9E%92%E1%9E%82%E1%9E%99%E1%9E%93%E1%9E%B7%E1%9E%84%E1%9E%A2%E1%9E%B6%E1%9E%80%E1%9E%9A%E1%9E%96%E1%9E%B7%E1%9E%9F%E1%9F%81%E1%9E%9F%E1%9E%9B%E1%9E%BE%E1%9E%98%E1%9E%BB%E1%9E%81%E1%9E%91%E1%9F%86%E1%9E%93%E1%9E%B7%E1%9E%89%E1%9E%98%E1%9E%BD%E1%9E%99%E1%9E%85%E1%9F%86%E1%9E%93%E1%9E%BD%E1%9E%93",
        "Royal Government of Cambodia, Sub-Decree 255, ordinary import rates, Art 1"),
    "sd52": ("pdf/mef52.pdf",
        "3f6d17e95ef98228b7682a8cbb4b4377dacd2308bcabfb12ea92e56a391c3b14",
        "https://data.mef.gov.kh/api/v1/public-datasets/pd_69c8ed36b207380007f1cb0b/file",
        "Royal Government of Cambodia, Sub-Decree 52, ordinary import rates, Art 1"),
    "sd52_province": ("pdf/pur52.pdf",
        "6e8c554c94ae81e4f795655b6d08f4ac72345900e4c2bc868ebadbbc00ebbb46",
        "https://mefpur.gov.kh/images/filemanager/31-Mar-2026/អនុក្រឹត្យ_លេខ_៥២_អនក្រ_បក_ចុះថ្ងៃទី_២៦_មីនា_២០២៦.pdf",
        "Pursat provincial Department of Economy and Finance, Sub-Decree 52"),
    "manual": ("pdf/manual.pdf",
        "5b1b295fbc4635783f10472f3326d0fec7847377e4c2a5762a87381993858753",
        "https://tools.customs.gov.kh/documents/reader/17709/17373560374410226/Manual%20on%20Customs%20Procedures%20in%20Cambodia%20%28English%29",
        "General Department of Customs and Excise, Manual on Customs Procedures in Cambodia"),
}

# number -> (source, signed, effective, commencement article, commencement PDF page)
INSTRUMENTS = {
    "229": ("sd229", "2021-11-17", "2022-01-01", 9, 4),
    "122": ("sd122", "2023-06-06", "2023-07-01", 8, 14),
    "265": ("sd265", "2024-11-20", "2025-01-01", 4, 27),
    "255": ("sd255", "2025-12-19", "2026-01-01", 5, 3),
    "52": ("sd52", "2026-03-26", "2026-04-01", 4, 6),
}
# (article, bullet) -> (old rate, new rate, exact count). A dash means
# a newly specified rate. A vertical bar means a grouped prior rate.
COUNTS = {
    "229": {(1, 1): ("-", 0, 3), (1, 2): ("-", 7, 6),
            (1, 3): ("-", 15, 14), (1, 4): ("-", 35, 4),
            (2, 1): ("0", 7, 2), (2, 2): ("0", 15, 1),
            (3, 1): ("15", 0, 2), (3, 2): ("15", 7, 7), (3, 3): ("35", 7, 1)},
    "122": {(1, 1): ("35", 15, 327), (1, 2): ("35", 7, 21),
            (1, 3): ("15", 7, 265), (1, 4): ("15", 0, 37),
            (1, 5): ("7", 0, 35), (2, 1): ("7", 15, 86),
            (2, 2): ("0", 15, 5), (2, 3): ("0", 7, 8)},
    "265": {(1, 1): ("15|7", 0, 4), (1, 2): ("15", 7, 14), (1, 3): ("35", 15, 171)},
    "255": {(1, 1): ("7", 0, 24), (1, 2): ("15", 0, 9),
            (1, 3): ("15", 7, 17), (1, 4): ("35", 7, 2), (1, 5): ("35", 15, 11)},
    "52": {(1, 1): ("7", 0, 9), (1, 2): ("15", 0, 179),
           (1, 3): ("35", 7, 92), (1, 4): ("35", 0, 12)},
}


def _require(ok, why):
    if not ok:
        raise ValueError(f"KH historical evidence mismatch: {why}")


def _digest(file):
    with file.open("rb") as inp:
        return file_digest(inp, "sha256").hexdigest()


def _inputs(capture, archive):
    sources, files = {}, {}
    for key, (name, digest, url, title) in FILES.items():
        file = archive / name if name.startswith("GD-") else capture / name
        _require(_digest(file) == digest, f"{key} file hash")
        files[key] = file
        sources[key] = {"title": title, "url": url, "sha256": digest}
    for number, (key, signed, effective, article, page) in INSTRUMENTS.items():
        sources[key].update(sub_decree=number, signed=signed, effective=effective,
                            commencement_article=article, commencement_pdf_page=page)
    sources["sd122"]["signed_note"] = (
        "6 June 2023 in the recital of SD265, Royal Gazette p12610 (PDF p25), "
        "GDT and NCDD. The GDCE catalogue and English manual give 2 June. "
        "Article 8 fixes 1 July 2023 independently."
    )
    sources["sd265"].update(issue="Royal Gazette 24, no. 93, Q4 2024", gazette_pages=[12610, 12612],
                            toc_pdf_page=3, ministry_index="gazette93", official_summary="bulletin14")
    sources["sd52"].update(cover_pdf_page=1, alternate="sd52_province")
    sources["mfn"].update(as_at=SNAPSHOT, notes="mfn_notes", note_pdf_page=2,
                          note="Schedule 1, General Notes para. 2", publication="publication")
    sources["manual"].update(section="Import duties and taxes, printed p62", pdf_page=76)
    sources["bulletin14"].update(section="SD265 briefing, printed p31", pdf_page=33)
    return sources, files


def _mfn(schedule, notes):
    """Read HS8 and MFN rate cells using actual horizontal/vertical cell edges."""
    with fitz.open(notes) as doc:
        line = " ".join(doc[1].get_text().split())
        _require("Schedule 1 Tariff Schedule of Cambodia" in line and
                 "Most-Favored-Nation (MFN) rates of duty in effect on January 1, 2025." in line,
                 "MFN date and direction")
    out, continuations = {}, set()
    prev = ""
    with fitz.open(schedule) as doc:
        _require(len(doc) == 291, "MFN page count")
        for page, pg in enumerate(doc, 1):
            # Ignore decorative underlines and reconstruct all four horizontal
            # cell runs. The final column is excluded from the data extraction.
            edges = [[] for _ in range(4)]
            for shape in pg.get_cdrawings():
                x, y, xx, yy = shape["rect"]
                if yy - y >= 1 or xx - x < 40:
                    continue
                for idx, (left, right) in enumerate(((101, 173), (173, 412), (413, 515), (515, 587))):
                    if abs(x - left) < 0.6 and abs(xx - right) < 0.6:
                        edges[idx].append(round(y, 1))
            cuts = sorted(edges[0])
            _require(len(cuts) > 2 and len(set(cuts)) == len(cuts)
                     and all(sorted(e) == cuts for e in edges), f"grid p{page}")
            cells = [[[] for _ in range(3)] for _ in range(len(cuts) - 1)]
            for x, y, xx, yy, token, *_ in pg.get_text("words"):
                cx, cy = (x + xx) / 2, (y + yy) / 2
                if not (100 < cx < 514.9 and cuts[0] < cy < cuts[-1]):
                    continue
                row = bisect_right(cuts, cy) - 1
                col = bisect_right((173, 412.5), cx)
                cells[row][col].append(token)
            header = [" ".join(tokens) for tokens in cells[0]]
            _require(header == ["Tariff Code (AHTN2022)", "Description of Goods",
                                "Applied MFN Rate 01 Jan 2025"], f"MFN header p{page}")
            for row, cols in enumerate(cells[1:], 1):
                code, desc, raw = (" ".join(tokens) for tokens in cols)
                if not code and not raw and desc and row == 1 and page in CONTINUATIONS:
                    continuations.add(page)
                    continue  # first physical row only carries over the preceding description
                m = RAW_RATE.fullmatch(raw)
                _require(HS.fullmatch(code) and desc and m, f"MFN cell p{page} r{row}")
                code = code.replace(".", "")
                _require(code > prev and code not in out, f"HS8 order or duplicate {code}")
                prev = code
                pct, extra = int(m[1]), m[2]
                _require(extra == FUEL.get(code) and (not extra or pct == 0), f"mixed rate {code}")
                out[code] = {"base": {"source": "mfn", "as_at": SNAPSHOT, "pdf_page": page,
                                      "row": row, "pct": pct, "extra": extra},
                             "changes": [], "cd_pct": pct, "gdce_match": None}
                if code in AVAILABILITY:
                    out[code]["fallback_en"] = desc
    _require(continuations == CONTINUATIONS, "MFN description continuations")
    _require(len(out) == 11414 and FUEL.keys() <= out.keys(), "MFN universe")
    _require(Counter(r["cd_pct"] for r in out.values()) == {0: 1716, 7: 4859, 15: 4190, 35: 649},
             "MFN cell counts")
    return out


def _amend(rows):
    seen, prior, counts = set(), {}, Counter()
    context = None
    for line in _GRID.splitlines():
        if not line.strip():
            continue
        if line.startswith("@"):
            _, number, pg, ar, bullet = line.split()
            pg, ar, bullet = int(pg), int(ar), int(bullet)
            context = (number, ar, bullet)
            source, _, effective, _, end_pg = INSTRUMENTS[number]
            printed = pg - {"265": 24, "52": 1}.get(number, 0)
            _require(1 <= printed and pg <= end_pg, f"page SD{number}")
            before, after, _ = COUNTS[number][ar, bullet]
            row = 0
            continue
        _require(context is not None, "missing decree context")
        row += 1
        for col, code in enumerate(line.split(), 1):
            _require(code in rows and (number, code) not in seen and code > prior.get(context, ""),
                     f"code, order or duplicate SD{number} {code}")
            prior[context] = code
            seen.add((number, code))
            counts[context] += 1
            item = {"source": source, "sub_decree": number, "effective": effective,
                    "old_pct": int(before) if before.isdigit() else None, "new_pct": after,
                    "article": ar, "bullet": bullet, "pdf_page": pg, "printed_page": printed,
                    "code_row_in_page_bullet": row, "code_column": col, "item_in_bullet": counts[context]}
            if number == "265":
                item["gazette_page"] = pg + 12585
            if "|" in before:
                item["old_pct_group"] = [int(rate) for rate in before.split("|")]
            data = rows[code]
            chain = data["changes"]
            if chain:
                last = chain[-1]
                _require(last["effective"] < effective and last["new_pct"] in
                         item.get("old_pct_group", [item["old_pct"]]), f"successor SD{number} {code}")
                last.update(superseded_from=effective, superseded_by=number)
            if effective > SNAPSHOT:
                _require(item["old_pct"] == data["cd_pct"], f"2026 predecessor SD{number} {code}")
                data["cd_pct"] = after
            chain.append(item)
    _require(counts == {(s, ar, b): n for s, groups in COUNTS.items()
                        for (ar, b), (_, _, n) in groups.items()}, "decree control totals")
    for code, entry in rows.items():
        old = [r for r in entry["changes"] if r["effective"] <= SNAPSHOT]
        if old:
            _require(old[-1]["new_pct"] == entry["base"]["pct"], f"2025 MFN mismatch {code}")


def _observe(rows, folder):
    """Cross-check 1,228 public heading responses and their independently captured table views."""
    hh = sha256()
    found, special = set(), set()
    heads = 0
    for file in sorted(folder.glob("h[0-9][0-9][0-9][0-9]")):
        view = file.with_suffix(".view")
        raw, visible = file.read_bytes(), view.read_bytes()
        digest = sha256(raw).hexdigest()
        hh.update(f"{file.name} {digest} {sha256(visible).hexdigest()}\n".encode("ascii"))
        meta = json.loads(file.with_suffix(".json").read_text(encoding="utf8"))
        _require(meta["retrieved"][:10] == AS_OF and meta["sha256"] == digest, file.name)
        body, surface = json.loads(raw)["data"], json.loads(visible)
        _require(len(body) == len(surface), f"{file.name} row count")
        heads += 1
        for rec, face in zip(body, surface, strict=True):
            raw_code = rec.get("code") or ""
            if not HS.fullmatch(raw_code):
                _require(not rec.get("cd"), f"unclassified duty {file.name} {raw_code}")
                continue
            code = raw_code.replace(".", "")
            heading, row_id = OTHER_HEADING.get(code, (code[:4], rec["id"]))
            _require((rec["head"], raw_code, rec["cd"]) == (face[0], face[1], face[4])
                     and file.name == "h" + heading and rec["head"] == heading and rec["id"] == row_id
                     and (rec.get("desc_en") or "").strip(), f"GDCE visible row {code}")
            _require(code not in found and code not in special, f"repeated GDCE row {code}")
            if code.startswith("98"):
                _require(rec["cd"] == "NIL" and code not in rows, f"Chapter 98 {code}")
                special.add(code)
                continue
            _require(code in rows and rec["cd"] == str(rows[code]["cd_pct"]), f"GDCE duty {code}")
            found.add(code)
            rows[code]["gdce_match"] = True
    _require((heads, len(found), len(special)) == (1228, 11411, 16)
             and rows.keys() - found == AVAILABILITY, "GDCE universe")
    _require(hh.hexdigest() == GDCE_SHA256, "public heading capture set")
    return {"heads": heads, "matched": len(found), "chapter98_excluded": len(special),
            "placed_under_preceding_heading": {k: {"head": h, "gdce_id": i}
                                                for k, (h, i) in OTHER_HEADING.items()},
            "absent_hs8": sorted(AVAILABILITY), "paired_capture_sha256": hh.hexdigest(),
            "url": "https://customs.gov.kh/en/publications/14043-customs-tariff-of-cambodia-km-2022"}


def encoded(result):
    """Stable UTF-8 JSON, with one terminating LF."""
    return (json.dumps(result, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf8")


def build(root: str | Path, archive: str | Path | None = None) -> dict:
    """Validate local inputs, return the in-memory evidence register and never fetch anything."""
    capture = Path(root).resolve()
    if (capture / "full-cambodia-legal").is_dir():
        capture = capture / "full-cambodia-legal"
    old = Path(archive) if archive is not None else capture.parent / "research" / "cambodia"
    sources, files = _inputs(capture, old)
    rows = _mfn(files["mfn"], files["mfn_notes"])
    _amend(rows)
    observed = _observe(rows, old / "gdce")
    totals = Counter(r["cd_pct"] for r in rows.values())
    _require(totals == {0: 1949, 7: 4937, 15: 3996, 35: 532}, "final ordinary mix")
    all_changes = [row for row in rows.values() if row["changes"]]
    before = {c for c, r in rows.items() if any(d["effective"] <= SNAPSHOT for d in r["changes"])}
    after = {c for c, r in rows.items() if any(d["effective"] > SNAPSHOT for d in r["changes"])}
    stats = Counter(d["sub_decree"] for r in all_changes for d in r["changes"])
    _require((len(all_changes), len(before), len(after), sum(stats.values())) == (1343, 1009, 347, 1368),
             "history control totals")
    out = {"schema": SCHEMA, "as_of": AS_OF, "sources": sources,
           "controls": {"observation": observed, "hs8": len(rows), "decree_lines": sum(stats.values()),
                        "decree_codes": len(all_changes), "per_instrument": dict(stats),
                        "confirmed_through_snapshot": len(before), "amended_after_snapshot": len(after),
                        "current_pct_counts": {str(k): v for k, v in totals.items()}, "mixed_units": len(FUEL)},
           "rows": rows}
    digest = sha256(encoded(out)).hexdigest()
    _require(digest == OUTPUT_SHA256, f"canonical evidence output {digest}")
    return out


# Format: @ sub-decree PDF-page article bullet. Subsequent lines reproduce
# code-bearing rows, in physical order. Leading zeroes are significant.
_GRID = """
@ 229 2 1 1
38221200 38221900
85414900
@ 229 2 1 2
36031000 36032000 36034000
85249100 85249200 85249900
@ 229 2 1 3
84799090 85076090
85299099 88061000 88062100 88062200 88062300
88062400 88062900 88069100 88069200 88069300
88069400 88069900
@ 229 2 1 4
16010010 16010090 16021010
16021090
@ 229 2 2 1
71171990
72089010
@ 229 2 2 2
85434000
@ 229 2 3 1
84349000 84559000
@ 229 2 3 2
36033000 36035000 36036000
38160020 84229010 84229090 84249010
@ 229 3 3 3
85241100
@ 122 2 1 1
03053200 03054100 03054200 03054300
03057110 03057190 03069121 03069131 03069221
03069231 03069321 03069421 03069431 03069921
03069931 03071930 03072940 03077940 03078720
03078820 03079940 03081930 03082930 03083050
03089050 04072100 04072910 04072990 04079010
04079020 04079090 12113000 12119012 13019030
22011020 22029910 22029920 22029930 22029940
22029950 22029990 33011200 33011300 33011900
33012400 33012500 33012920 33012930 33012940
33012950 33012960 33012970 33012990 33013000
33019020 33019090 39269081 39269082 39269089
40121100 40121210 40121290 40121300 40121920
40121930 40121941 40121949 40121990 42031000
42032110 42032190 42032990 42033000 42034000
42050010 42050030 42050040 42050090 42060000
46012100 46012200 46012900 46019210 46019220
46019290 46019310 46019320 46019390 46019410
46019420 46019490 46019910 46019920 46019930
46019990 46021110 46021120 46021190 46021210
46021220 46021290 46021910 46021920 46021990
46029010 46029020 46029090 67021000 67029010
67029020 67029090 70071110 70071120 70071190
@ 122 3 1 1
70071910 70072110 70072120 70072190 70072910
70091000 70140010 73201011 73201012 73201019
73201090 73202011 73202012 73202019 73202090
73209010 73209090 73231000 73239110 73239120
73239190 73239200 73239310 73239320 73239390
73239400 73239910 73239920 73239990 74181010
74181030 74181090 74182000 74192010 74192020
74192090 74198010 74198021 74198029 74198030
74198040 74198050 74198060 74198070 74198080
74198090 75081000 75089030 75089050 75089090
78060020 78060030 78060040 78060090 83061000
83062100 83062910 83062920 83062930 83062990
83063010 83063091 83063099 85071010 85071092
85071095 85071096 85071097 85071098 85071099
85072010 85072094 85072095 85072096 85072097
85072098 85072099 85073010 85073090 85075010
85075020 85075090 85076031 85076033 85076039
85078011 85078019 85078091 85078099 85079011
85079012 85079019 85079091 85079092 85079093
85079099 85094000 85098010 85098020 85098090
85099010 85099090 85101000 85102000 85103000
85109000 85111010 85111020 85111090 85112010
85112021 85112029 85112091 85112099 85113030
85113041 85113049 85113091 85113099 85114010
85114021 85114031 85114032 85114033 85114091
85114099 85115010 85115021 85115029 85115031
85115032 85115033 85115091 85115099 85118010
85118020 85118090 85119010 85119020 85119090
85122020 85122091 85122099 85123010 85123020
85123091 85123099 85124000 85129020 85312000
85318011 85318019 85318021 85318029 85318090
85319010 85319020 85319030 85319090 87060031
87060032 87060033 87060034 87060039 87060050
87161000 90021100 90021900 90022010 90022020
90022090 90029020 90029030 90051000 90058010
90058090 90059010 90059090 90063000 90064000
@ 122 4 1 1
90065310 90065390 90065911 90065919 90065921
90065929 90065930 90065990 90066100 90066900
90069110 90069140 90069150 90069190 90069910
90069990 90131010 90131020 90132000 90138010
90138090 90139010 90139060 90139070 90139090
94012010 94012090 94032010 94036010 94037010
94037020 94038910 94039910
@ 122 4 1 2
34070010 34070020 34070030 35021100 35021900
35022000 35029000 36061000 36069010 36069020
36069030 36069090 43031000 43039020 43039090
70140090 76110000 85061091 85061099 85121000
85129010
@ 122 4 1 3
06031100 06031200
06031300 06031400 06031500 06031900 06039000
06042010 06042090 06049010 06049090 25010020
25010050 25010091 25010093 25010099 25020000
25030000 25041000 25049000 25051000 25059000
25181000 25182000 25191000 25199010 25199090
25261000 25262010 25262090 25280000 25291010
25291090 25292100 25292200 25293000 25301000
25302010 25302020 25309010 25309090 27079910
27079990 37031010 37031090 37032000 37039000
37071000 37079010 37079090 39262010 39262020
39262030 39262060 39262090 40161010 40161020
40161090 40170010 40170020 40170090 43011000
43013000 43016000 43018000 43019000 43021100
43021900 43022000 43023000 43040010 43040020
43040091 43040099 44151000 44152000 44160010
@ 122 5 1 3
44160090 44170010 44170090 65070000 68041000
68042100 68042200 68042300 68043000 68051000
68052000 68053000 68151100 68151200 68151310
68151390 68151910 68151920 68151990 70159010
70159090 73090011 73090019 73090091 73090099
73251020 73251030 73251090 73259100 73259920
73259990 73261900 73262070 73262090 73269010
73269030 73269060 73269070 73269091 73269099
82021000 82022000 82023100 82023900 82024000
82029100 82029910 82029990 82031000 82032000
82033000 82034000 82041100 82041200 82042000
82051000 82052000 82053000 82054000 82055100
82055900 82056000 82057000 82059000 82060000
82071300 82071900 82072000 82073000 82074000
82075000 82076000 82077000 82078000 82079000
82081000 82082000 82083000 82089000 82090000
82100000 82111000 82119100 82119292 82119299
82119330 82119390 82119490 82119500 82121000
82122010 82122090 82129000 82130000 82141000
82142000 82149000 82151000 82152000 82159100
82159900 83100000 84142010 84142090 84149050
84401010 84401020 84409000 84418010 84418020
84419000 84423000 84424000 84425000 85232110
85232190 85232919 85232939 85232949 85232959
85232969 85232979 85232982 85232989 85232992
85232994 85232999 85234190 85234911 85234913
85234919 85234991 85234999 85235119 85235199
85235929 85235930 85235990 85238040 85238059
85238091 85238099 86011000 86012000 86021000
86029000 86031000 86039000 86040000 86050000
86061000 86063000 86069100 86069200 86069900
86071100 86071200 86071900 86072100 86072900
86073000 86079100 86079900 86080020 86080090
86090010 86090090 90014000 90015000 90031100
90031900 90039000 90041000 90049090 94054110
94054120 94054130 94054140 94054190 95071000
@ 122 6 1 3
95072000 95073000 95079000 96032900 96110000
96121010 96121090 96122000
@ 122 6 1 4
06029010
12130000 84139110 84139120 84139130 84139200
84231010 84231020 84238110 84238190 84238231
84238232 84238239 84238241 84238242 84238249
84238910 84238990 84239010 84239030 84239040
84249024 84249093 84249094 84249095 84378059
84378069 84379011 84379019 84379021 84379029
84779010 84779020 84779032 84779039 87060011
90211010
@ 122 6 1 5
06029090 30069300 32011000 32012000 32019000
32021000 32029000 32030090 32041110 32041190
32041210 32041290 32041300 32041400 32041500
32041600 32041710 32041790 32041800 32041900
32042000 32049000 48201000 48202000 49059000
49060000 84714910 84733010 84733090 90200010
90200090 90212100 90212910 90212920 90212990
@ 122 6 2 1
20071000 20079100 20079910 20079920
20079930 20079990 25241000 25249000 40093191
42032910 42050020 45041000 57031010 57031030
57039021 57039022 57039091 57039093 57050021
57050092 83023010 83023090 84072110 84072190
84072920 84072990 84081010 84081020 84081030
@ 122 7 2 1
84081090 84089059 84089099 84099111 84099112
84099113 84099114 84099115 84099116 84099117
84099118 84099119 84099131 84099132 84099134
84099135 84099137 84099138 84099139 84099141
84099142 84099143 84099144 84099145 84099146
84099147 84099148 84099149 84099911 84099912
84099913 84099914 84099915 84099916 84099917
84099918 84099919 84099931 84099932 84099934
84099936 84099937 84099938 84099939 84099941
84099942 84099943 84099944 84099945 84099946
84099947 84099948 84099949 85177921 85414100
85444232 85444234
@ 122 7 2 2
84131910 84131920 84642020 84852000
85176299
@ 122 7 2 3
25140000 25171000 25172000 25173000 84339020
84339030 85232911 85235910
@ 265 26 1 1
19011091 19019011 19019091
21069096
@ 265 26 1 2
19019020 19019031
19019032 19019039 19019041 19019049 19019099
19041010 19041090 19042010 19042090 19043000
19049010 19049090
@ 265 26 1 3
04081100 04081900 04089100
04089900 04090000 04101000 04109010 04109020
04109090 09012111 09012112 09012119 09012120
09012210 09012220 09019010 09019020 16010010
16010090 16021010 16021090 16022000 16023110
16023191 16023199 16023210 16023290 16023900
16024110 16024190 16024210 16024290 16024911
16024919 16024991 16024999 16025010 16025090
16029010 16029020 16029090 16030010 16030090
16041110 16041190 16041610 16041690 16041710
16041790 16041810 16041891 16041899 16041920
16041930 16041990 16042020 16042030 16042040
16042091 16042099 16043100 16043200 16051011
16051012 16051013 16051014 16051090 16052100
16052920 16052930 16052990 16053000 16054000
16055100 16055200 16055300 16055410 16055490
16055500 16055600 16055710 16055790 16055800
16055900 16056100 16056200 16056300 16056900
18031000 18032000 18040000 18061000 18062010
18062090 18063100 18063200 18069010 18069030
18069040 18069090 19030000 20011000 20019010
20019090 20021000 20029010 20029020 20029090
20031000 20039010 20039090 20041000 20049010
20049090 20051020 20051030 20052011 20052019
20052091 20052099 20054000 20055100 20055910
20055990 20056000 20057000 20058000 20059100
20059910 20059990 20060000 20081110 20081120
20081190 20081910 20081991 20081999 20082010
20082090 20083010 20083090 20084000 20085000
20086010 20086090 20087010 20087090 20088000
20089100 20089310 20089390 20089710 20089720
20089790 20089910 20089920 20089930 20089940
20089990 21011111 21011119 21011190 21011210
21011291 21011292 21011299 21012020 21012030
21012090 21013000 21050000
@ 255 2 1 1
01051190 01051290 01051390 01051490 01051590
84713020 84713090 84714110 84714190 84714990
84715010 84715090 84716030 84716040 84716090
84717020 84717030 84717040 84717090 84718010
84718070 84718090 85232911 85235910
@ 255 2 1 2
85291021 85291029 85291030 85291040 85291060
85291093 85291094 85291099 90279000
@ 255 2 1 3
70196100 70196300 70196400 70196500 70196600
70196900 84642020 85094000 85166010 96190011
96190012 96190013 96190014 96190019 96190092
96190093 96190099
@ 255 2 1 4
32091050 32100091
@ 255 2 1 5
85165000 87021010 87021060 87022010 87022050
87023010 87023050 87024010 87024050 87029010
87029040
@ 52 3 1 1
85044020 85044040 85044090 85166010 94054110 94054120
94054130 94054140 94054190
@ 52 3 1 2
85013160 85013224 85013310 85015212 85015222 85015232
85015310 85017100 85017210 85017220 85017230 85017240
85018010 85018020 85018030 85018040 85076031 85076032
85076033 85076039 85076090 85165000 85167910 87012210
87012290 87012310 87012390 87012410 87012490 87022010
87022022 87022023 87022029 87022031 87022032 87022039
87022041 87022049 87022050 87022061 87022062 87022069
87022071 87022072 87022079 87022091 87022099 87023010
87023021 87023029 87023031 87023039 87023041 87023049
@ 52 4 1 2
87023050 87023061 87023069 87023071 87023079 87023091
87023099 87024010 87024021 87024029 87024031 87024039
87024041 87024049 87024050 87024061 87024069 87024071
87024079 87024091 87024099 87044111 87044119 87044121
87044122 87044123 87044124 87044125 87044126 87044129
87044211 87044219 87044221 87044222 87044223 87044224
87044225 87044229 87044231 87044239 87044241 87044242
87044243 87044245 87044246 87044247 87044251 87044259
87044311 87044319 87044321 87044322 87044323 87044324
87044325 87044329 87044351 87044359 87044361 87044362
87044363 87044364 87044365 87044369 87044371 87044379
87044381 87044386 87044389 87045111 87045119 87045121
87045122 87045123 87045124 87045125 87045126 87045129
87045211 87045219 87045221 87045222 87045223 87045224
87045225 87045229 87045231 87045239 87045241 87045242
87045243 87045244 87045245 87045248 87045249 87045251
87045259 87045261 87045262 87045263 87045264 87045265
87045269 87045272 87045279 87045281 87045282 87045283
87045284 87045285 87045286 87045289 87045291 87045292
87045293 87045294 87045299 87046011 87046019 87046021
87046029 87046091 87046092 87046093 87046094
@ 52 4 1 3
87036011 87036016 87036017 87036018 87036019 87036021
87036022 87036023 87036024 87036025 87036026 87036027
87036028 87036031 87036056 87036057 87036058 87036061
@ 52 5 1 3
87036062 87036063 87036064 87036065 87036066 87036067
87036068 87036071 87036072 87036073 87036074 87036075
87036076 87036077 87036081 87036082 87036083 87036084
87036085 87036086 87036087 87036091 87036092 87036093
87036094 87036095 87036096 87036097 87036098 87037011
87037016 87037017 87037018 87037019 87037021 87037022
87037023 87037024 87037025 87037026 87037027 87037028
87037031 87037056 87037057 87037058 87037061 87037062
87037063 87037064 87037065 87037066 87037067 87037071
87037072 87037073 87037074 87037075 87037076 87037077
87037081 87037082 87037083 87037084 87037085 87037086
87037087 87037091 87037092 87037093 87037094 87037095
87037096 87037097
@ 52 5 1 4
85166090 85167200 87038011 87038016 87038017 87038018
87038019 87038091 87038096 87038097 87038098 87038099
"""


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("root", type=Path)
    args.add_argument("--archive", type=Path)
    args.add_argument("--output", type=Path)
    ns = args.parse_args()
    result = build(ns.root, ns.archive)
    if ns.output is not None:
        ns.output.write_bytes(encoded(result))
    print(OUTPUT_SHA256, json.dumps(result["controls"], sort_keys=True))
