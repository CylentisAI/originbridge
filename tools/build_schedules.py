"""Rebuild compact agreement snapshots. Developer-only, never invoked by the web app.

python tools/build_schedules.py /path/to/sources [--download]
Requires PyMuPDF, openpyxl. Only numeric cells, coordinates and rule codes are stored.
Complex text, quotas and exceptions are held for a specialist, never defaulted to zero.
"""
from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import urllib.request
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import fitz
import openpyxl


OUT = Path(__file__).resolve().parents[1] / "cepa" / "data"
IND = "https://www.commerce.gov.in/files/2025-04/"
AUS = "https://www.dfat.gov.au/sites/default/files/uaecepa-official-text-"
AU_BOOK = "uaecepa-official-text-chapter-2-annex-a-part-b-schedule-of-australia.xlsx"
SOURCES = {
    "india2026.pdf": (
        "https://egazette.gov.in/WriteReadData/2026/271472.pdf",
        "05a561d08b6943656ef0386f51128e886e06fc271c5cce5ded27a038476b1ede"),
    "annex2a.pdf": (
        IND + "Chapter-2-Annex-2A-Copy-of-India-UAE-CEPA-Final-Offer-to-UAE-Schedule-of-Tariff-Concessions-As-shared-on-20.12.21-1045AM.pdf",
        "0149d5a38096ef731cd6f28c29afec8de11ac975b589299036816215718904ac"),
    "annex3b.pdf": (
        IND + "Chapter-3-Annex-3B.pdf",
        "604edc3595c239e1ab237d4b3ae148bdd0ba17f87494f16c75333c5f2ef5de89"),
    "india3.pdf": (
        IND + "Chapter-3.pdf",
        "a6a07fa60f863b89e5388efd7543a3a0052f67b8b40b9b906c8a2137e33bd17a"),
    AU_BOOK: (
        AUS + "chapter-2-annex-a-part-b-schedule-of-australia.xlsx",
        "266dec4e2e737f479d26ae28227a0c59c1a9f5dc820fe38c846116b0487edbd8"),
    "au3a.docx": (
        AUS + "chapter-03-annex-3a-product-specific-rules-inc-appendix-3a-a.docx",
        "5f2683ab1cff0f1cfbde36afa6f086a1cfb385477e008b70c8e36cafb2e89f07"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verified_sources(folder, download):
    folder.mkdir(exist_ok=True, parents=True)
    for name, (url, sha) in SOURCES.items():
        path = folder / name
        if download and not path.exists():
            request = urllib.request.Request(url, headers={"User-Agent": "OriginBridge/3 Research"})
            with urllib.request.urlopen(request, timeout=60) as result:
                data = result.read()
            require(hashlib.sha256(data).hexdigest() == sha, f"Publisher changed {name}. Review first.")
            path.write_bytes(data)
        require(hashlib.sha256(path.read_bytes()).hexdigest() == sha, f"Source mismatch for {name}")


def india_rates(folder):
    # Validate the text stream against the geometry of the cells. Do not parse a
    # number out of a compound rate, an out-of-quota note, or the next product.
    data = {}
    with fitz.open(folder / "annex2a.pdf") as pdf:
        for page in pdf:
            rows = [s.strip() for s in page.get_text().splitlines() if s.strip()]
            anchors = [i for i, s in enumerate(rows) if i and re.fullmatch(r"\d{7,8}", s)
                       and rows[i-1].isdigit() and int(rows[i-1]) < 12000]
            words = [((x + a) / 2, (y + b) / 2, word)
                     for x, y, a, b, word, *_ in page.get_text("words") if (y+b)/2 > 51]
            indexed = {int(word): y for x, y, word in words if 60 <= x < 78 and word.isdigit()}
            cells = collections.defaultdict(list)
            for x, y, word in words:
                cells[round(y)].append((x, y, word))
            for i, end in zip(anchors, anchors[1:] + [len(rows) + 1]):
                hs = rows[i].zfill(8)
                serial = int(rows[i-1])
                require(serial == len(data)+1 and hs not in data, (page.number+1, serial, hs))
                raw = " ".join(rows[i+1:end-1])
                raw = re.split(r"Legends Explanation|Sl\. No\.|Annex 2A-", raw)[0].strip()
                y = indexed.get(serial, -2)
                aligned = [(x, w) for k in range(round(y)-2, round(y)+3)
                           for x, cy, w in cells[k] if abs(cy-y) < 1.5]

                def cell(x, tol=6):
                    return " ".join(w for cx, w in aligned if abs(cx - x) < tol)

                mode = re.search(r"\b(TEP|TEI|EXC|TR|TRQ)\b", raw)
                kind = mode[1] if mode else "CHECK"
                if re.search(r"TRQ|quota|tonne|(?:^|\s)MT\b", raw, re.I):
                    kind = "QUOTA"
                base, rates = None, []
                if kind in {"TEP", "TEI", "TR"}:
                    digits = [cell(361)] + [cell(475 + j * 34.81) for j in range(10)]
                    prefix = raw[:mode.start()].strip().split()
                    if (cell(105, 10).zfill(8) == hs and all(re.fullmatch(r"\d+(\.\d+)?", v) for v in digits)
                            and prefix and prefix[-1] == digits[0] and raw.split()[-10:] == digits[1:]
                            and kind in cell(433, 32).split()
                            and (kind != "TEI" or set(digits[1:]) == {"0"})):
                        base = float(digits[0])
                        rates = list(map(float, digits[1:]))
                        if not all(0 <= a <= b for a, b in zip(rates, [base] + rates)):
                            kind, base, rates = "CHECK", None, []
                    else:
                        kind = "CHECK"
                data[hs] = [serial, page.number+1, kind, base, rates]
    require(len(data) == 11908, len(data))
    return data


def india_notification(folder):
    # Notification 09/2026-Customs, effective 1 April 2026. Restrict to
    # unqualified Table I entries. Table II (AIDC) and III (quotas) need review.
    data = {}
    with fitz.open(folder / "india2026.pdf") as pdf:
        require(len(pdf) == 689 and "09/2026-Customs" in pdf[432].get_text(), "Wrong notification")
        for i in range(432, 682):
            page = " ".join(pdf[i].get_text().split())
            for serial, hs, pct in re.findall(
                r"\b(\d+)\.\s+(\d{7,8})\s+All [Gg]oods\s+(\d+(?:\.\d+)?)\b(?=\s+\d+\.\s+\d{7,8}|$)", page
            ):
                require(hs.zfill(8) not in data, hs)
                data[hs.zfill(8)] = [int(serial), i+1, float(pct)]
    require(len(data) == 10955, len(data))
    return data


def australia_rates(folder):
    data = {}
    book = openpyxl.load_workbook(folder / AU_BOOK, read_only=True, data_only=True)
    for i, row in enumerate(book.active.values, 1):
        hs = str(row[0]).replace(".", "").strip()
        if not re.fullmatch(r"\d{8}", hs):
            continue
        require(hs not in data, hs)
        rates = list(row[2:8])
        if len(rates) == 6 and all(type(r) in (int, float) and 0 <= r <= 1 for r in rates):
            base, *years = [round(r * 100, 6) for r in rates]
            require(all(x <= y for x, y in zip(years, [base] + years)), hs)
            data[hs] = [i, None, "TEI" if not years[0] else "TEP", base, years]
        else:
            data[hs] = [i, None, "CHECK", None, []]
    book.close()
    require(len(data) == 6752, len(data))
    return data


def australia_rules(folder):
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with ZipFile(folder / "au3a.docx") as book:
        xml = ET.fromstring(book.read("word/document.xml"))
    data = {}
    for tr in xml.iter(ns + "tr"):
        _, code, _, rule = ["".join(el.text or "" for el in td.iter(ns + "t")).strip()
                             for td in tr.iter(ns + "tc")]
        hs = code.replace(".", "")
        if not re.fullmatch(r"\d{6}", hs):
            continue
        rule = " ".join(rule.upper().split())
        match = re.fullmatch(r"(CTH|CTSH|CC) OR QVC\s*\((35|30) EX-WORKS/(40|35) FOB\)", rule)
        if match:
            op, exw, fob = match.groups()
            result = [op, int(exw), int(fob)]
        elif rule in {"CC", "CTH", "CTSH", "WO"}:
            result = [rule, None, None]
        else:
            result = ["CHECK", None, None]
        require(hs not in data, hs)
        data[hs] = result
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    verified_sources(args.folder, args.download)
    data = {"IN": india_rates(args.folder), "AU": australia_rates(args.folder),
            "AU_rules": australia_rules(args.folder), "IN_2026": india_notification(args.folder)}
    for key, code_map in data.items():
        if key == "IN_2026":
            print(key, len(code_map))
            continue
        print(key, len(code_map), collections.Counter(row[0 if key == "AU_rules" else 2]
                                                    for row in code_map.values()))
    matches = 0
    for code, (serial, page, rate) in data["IN_2026"].items():
        previous = data["IN"].get(code)
        if previous and previous[4]:
            require(previous[4][4] == rate, f"Year 5 mismatch for {code}")
            matches += 1
    print("Year 5 exact overlaps:", matches)
    raw = json.dumps(data, separators=(",", ":"), sort_keys=True).encode()
    compressed = io.BytesIO()
    with gzip.GzipFile(mode="wb", fileobj=compressed, mtime=0) as zipped:
        zipped.write(raw)
    manifest = {
        "version": "2026.12.28.1",
        "retrieved": "2026-12-28",
        "sources": {k: {"url": u, "sha256": s} for k, (u, s) in SOURCES.items()},
        "payload_sha256": hashlib.sha256(raw).hexdigest(),
        "counts": {k: len(v) for k, v in data.items()},
        "notice": "Agreement schedules, not live customs rates. HS editions, quotas, amendments and eligibility require specialist confirmation.",
    }
    OUT.mkdir(exist_ok=True)
    (OUT / "agreements.json.gz").write_bytes(compressed.getvalue())
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
