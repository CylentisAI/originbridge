"""Rebuild the dated Turkish importer supplement from its government originals.

Usage: python tools/build_turkiye.py EVIDENCE_ROOT [--write]
EVIDENCE_ROOT contains research/, research/commerce/ and partner-tr/.
Build only: PyMuPDF, openpyxl, xlrd and python-docx. No network calls.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import gzip
from io import BytesIO
import json
from pathlib import Path
import re
from urllib.parse import quote, urlsplit
from zipfile import ZipFile

import docx
import fitz
import openpyxl
import xlrd

from authority_source import DATA, clean, publish, require, sha


PINS = {
    "industry_1": ("partner-tr/IQ3.pdf", "Decision 10792 · industrial product quotas and end use",
             "820d8cfb6074ad43fd14d82b866bd11de9a83650c580d6340e1d0390251b95e6"),
    "industry_2": ("partner-tr/IQ4.pdf", "Decision 10793 · industrial product quotas",
             "41829bed7d5d8633a517c7951d56e90173c0d975eea14b7e1941fb40e45f2f11"),
    "industry_3": ("partner-tr/IQ5.pdf", "Decision 10794 · İGV quota for specified fabrics",
             "32ccc4e9a6a47b44eb090a684943506676b363df542a95766e02295f9368f1d3"),
    "main": ("research/TR-arch", "Türkiye Ministry of Trade · 2026 Import Regime, 27 August edition",
             "64d1f61526ac670afd044a3ee7357cf339b616b78f729e8accbd563f95e66c7e"),
    "treaty": ("research/U-TR.pdf", "Türkiye–UAE CEPA · signed English text and annexes",
             "e866d62d638d54bedc88c786478e17e6c548e3aab1968b88dfe965c6ac508b43"),
    "extra": ("research/commerce/TR-added.zip", "Decision 3351 · 2026 additional customs duty · Lists 1–3",
             "ac2731d9f5e01ad2189e057fad54ea2ccacf64527dd3fc14a9944500093ad36b"),
    "general": ("research/commerce/TR-index2026.html", "Ministry of Trade · Import Regime Decision 3350 · Article 9 and lists",
             "3534d760d64f058f5058396d7acb7205fdd8a5643fce592236b2731c899a0b9f"),
    "igv": ("research/commerce/TR-added.html", "Ministry of Trade · additional customs duty Decision 3351 · Articles 2 and 4",
             "92ec65146a3fc420d3df22f158ead2e2e62fbdcab0d21a4694cc983222674119"),
    "changes": ("research/commerce/TR-main-amends.html", "Decision 3350 · 2026 amendments",
             "f86ffa64acd73762a95cd59f576394ab9b44cd5b7ae898d2c0868a034b0ccbaa"),
    "changes_igv": ("research/commerce/TR-supp-amends.html", "Decision 3351 · 2026 amendments",
             "ae7c5c91c3b16eec8fa58275cf1461aff66cc26699f4719788e68f0c4dec6e83"),
    "eng": ("research/commerce/TR-annex.zip", "Türkiye Ministry of Trade · English CEPA schedules and annexes",
             "8d565a7359f20c19d2424a034a2b250cd90f20367c0545032908a6ae4ab5fe5f"),
    "tur": ("partner-tr/Turkish.zip", "Türkiye Ministry of Trade · Turkish CEPA schedules and annexes",
             "deefdad2c93e36d0e54079c002cd76303d01125fc40e763c8c891ef6aa838363"),
    "entry": ("research/commerce/TR-cepa.html", "Ministry of Trade · Türkiye–UAE CEPA entry and documents",
             "e18a3ae8d657a59acebaea6960a71245c8653a77ab20b9f78a2142e1fc472607"),
    "catalog": ("research/commerce/TR-GTIP.zip", "Türkiye Customs · GTİP 2026 · Decision 10781",
             "073bef48ff2bcaf5f04bf2f48e17b26a4062b06ece30067249d635afb90a55f3"),
    "new_codes": ("research/commerce/TR-gtip-amend.pdf", "Decision 11507 · GTİP changes · 11 July 2026",
             "7d2888e92c434b61482bf4bcd0b0793453314d3e6615a1722543cf10ee1a6189"),
    "midyear": ("research/commerce/TR-imp-amend.pdf", "Decision 11506 · import changes · 11 July 2026",
             "89186009b788218ff5566fe0bbddb4d468249cfcb50ec58d97bc6f29a53056cb"),
    "midyear_igv": ("research/commerce/TR-extra-amend.pdf", "Decision 11508 · additional duty changes · 11 July 2026",
             "477f8bc4cd14746747427d1ca1f5b0080eb2ecc9855e7049486cdc26412f456c"),
    "latest": ("research/commerce/TR-main-amend.pdf", "Official Gazette · import regime changes · 27 August 2026",
             "e24ee1b9157440a863f747918e41b5f625234aec6a0a8034ef9a445956b32763"),
    "quota": ("research/commerce/TR-quota-order.docx", "Decision 7545 · tariff quotas for UAE-origin goods",
             "662e03ea3c4298a50f9a919942ce6f14bb17f6198e8a6f48f097c9b5a325a7b4"),
    "quota_notice": ("research/commerce/TR-quota-notice.doc", "Ministry of Trade · UAE tariff quota administration · Annex 1",
             "baa6d2fc016af2d42e2f9b352c63ca26f9918a494e2b3139253969680847092d"),
    "origin": ("research/commerce/TR-rules.html", "Official Gazette · UAE origin regulation · 23 July 2023",
             "2bf62659bc447af9db4464064548607a9464af0df6dccc09052b42e81652a348"),
    "origin_annex": ("research/commerce/TR-ops.pdf", "Official Gazette · UAE origin regulation annexes · 23 July 2023",
             "31aa096673fdcf693b50ea1e145187b954b6e4c70844dea894a900cdd57955cf"),
    "order": ("partner-tr/10790.pdf", "Decision 10790 · 2026 main duty schedules",
             "f27cdb47c1d4f85d863655c3ae0163333e2ac0c6ce1f0bf2ebf520789fe81076"),
    "order_igv": ("partner-tr/10791.pdf", "Decision 10791 · 2026 additional duty schedules",
             "859052cf2d5cc91b1d6486dbd5fed93055da57eb4c9b6a94c7630bdfd051cb68"),
    "safeguard": ("partner-tr/safeguards.xlsx", "Ministry of Trade · safeguards register · 30 July 2026",
             "c91776aa08bd9b2120ebc9def67d313ec3af2ba6c5687a2994cadd2d0d8fb7b1"),
    "resin": ("partner-tr/decision11509.pdf", "Decision 11509 · PET resin safeguard · 11 July 2026",
             "9baad125bbc31a65be40bc072a2ae5f2316fa45c13120a38d0c6312e8a664b22"),
    "chips": ("partner-tr/D12117.pdf", "Decision 12117 · PET chips safeguard · 11 December 2026",
             "b42b4e9a6258b508a35b59db96a5253ce247a32f228fbaf246622be4837e6b0d"),
}

FIRST = "2026-08-27"
LAST = "2026-12-29"
BASE = "c2214861715d969b3e878ef53321137ae49234fe3861214fa9f649efebe07d31"
ENTRY = "2023-09-01"

# Page locators read from image-only schedules. All periods include both
# endpoints. A prefix match signals possible narrower product coverage only.
# Repeated prefixes on the same page do not multiply an allocation.
INDUSTRIAL = [
    ["industry_1", 3, "2026-01-01", "2027-02-15",
     "27122090 281119809019 29141990 291521 291532 291612000013 292610 29319000 29322090 380400 38151990 390330".split()],
    ["industry_1", 4, "2026-01-01", "2027-02-15",
     "39072920 59021090 841430819000 85043180".split()],
    ["industry_1", 5, "2026-01-01", "2027-02-15",
     "85075000 85076000 85078000 852990930000 853951000000 940541310000 940542310000 940549400000".split()],
    ["industry_1", 6, "2026-01-01", "2027-02-15",
     "95030075 95030029 95030095 96072010 96072090".split()],
    ["industry_2", 3, "2026-02-16", "2026-12-31",
     "29214500 29215119 29242100 29309095 380610 38159090 76061299".split()],
    ["industry_3", 2, "2026-01-01", "2026-12-31",
     "590310909000 590320909000 590390999000".split()],
]


def originals(root):
    sources, paths = {}, {}
    for key, (subpath, title, expected) in PINS.items():
        path = (root / subpath).resolve()
        require(root.resolve() in path.parents and path.is_file(), subpath)
        receipt = json.loads(path.with_name(path.name + ".json").read_bytes())
        require(sha(path.read_bytes()) == expected == receipt["sha256"], subpath)
        retrieved = (receipt.get("retrieved") or receipt.get("date") or "")[:10]
        require(retrieved == LAST, (subpath, retrieved))
        url = quote(receipt["url"], safe=":/?&%+=,;@")
        parts = urlsplit(url)
        require(parts.scheme == "https" and not parts.username and
                parts.hostname in {"resmigazete.gov.tr", "www.resmigazete.gov.tr", "www.trade.gov.ae",
                                   "ticaret.gov.tr", "www.ticaret.gov.tr", "ggm.ticaret.gov.tr"}, url)
        pages = []
        if path.suffix == ".pdf":
            with fitz.open(path) as pdf:
                pages = [1, len(pdf)]
        sources[key] = dict(file=path.name, title=title, retrieved=retrieved, pages=pages, url=url,
                            sha256=expected, size=path.stat().st_size)
        paths[key] = path
    pinned = json.loads((DATA / "sources.json").read_bytes())["TR"]["sources"][0]
    require(all(sources["main"][k] == v for k, v in pinned.items()), "Ministry source mismatch")
    return paths, sources


def letters(s):
    return re.sub(r"\W", "", str(s)).lower()


def key(v):
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    value = str(v).zfill(12) if type(v) is int else re.sub(r"[ .]", "", clean(v))
    return value if re.fullmatch("[0-9]{12}", value) and value[:2] != "00" else None


def text(v):
    if isinstance(v, (float, int)):
        return format(Decimal(str(v)).quantize(Decimal("0.00001")), "f").rstrip("0").rstrip(".")
    return clean(v)


def precision(code, cell, controls):
    """Record a discrepancy. Never decide which precision Customs will apply."""
    if not isinstance(cell.value, (int, float)):
        return
    raw = Decimal(str(cell.value))
    fmt = cell.number_format
    if fmt in ("General", "@"):
        displayed = raw
    else:
        require(re.fullmatch(r"(?:#,##)?0(?:\.0+)?", fmt), (code, fmt))
        unit = Decimal(1).scaleb(-len(fmt.partition(".")[2]))
        displayed = raw.quantize(unit, rounding=ROUND_HALF_UP)
    # Disregard only binary representation noise around exact published decimals.
    if abs(raw - displayed) > Decimal("1e-10") or abs(Decimal(text(cell.value)) - raw) > Decimal("1e-10"):
        require(code not in controls, code)
        controls[code] = dict(raw=str(raw), displayed=str(displayed), format=fmt)


def document(path, suffix):
    with ZipFile(path) as z:
        member, = [k for k in z.namelist() if k.endswith(suffix)]
        return docx.Document(BytesIO(z.read(member)))


def sheets(path, match):
    with ZipFile(path) as z:
        for name in z.namelist():
            if not name.endswith(".xlsx") or not match(name):
                continue
            book = openpyxl.load_workbook(BytesIO(z.read(name)), data_only=True, read_only=True)
            for sheet in book.worksheets:
                if sheet.sheet_state == "visible" and sheet.title != "Module1":
                    yield name, clean(sheet.title), sheet
            book.close()


def table(document):
    """Only count each physical cell once in horizontally merged headings."""
    for row in document.tables[0].rows:
        cells = {cell._tc: cell for cell in row.cells}
        yield [clean(c.text) for c in cells.values()]


def spans(pdf, first, last):
    """Reconstruct the four printed columns independently of the Word tables."""
    for page_no in range(first, last + 1):
        page = pdf[page_no - 1]
        groups = defaultdict(set)
        for d in page.get_cdrawings():
            x, top, right, bottom = d["rect"]
            if bottom - top > 3 and right - x < 2:
                groups[(round(top, 1), round(bottom, 1))].add(round(x, 1))
        words = [((x + r) / 2, (y + b) / 2, s) for x, y, r, b, s, *_ in page.get_text("words")]
        for (t, b), boundaries in sorted(groups.items()):
            edges = sorted(boundaries)
            if len(edges) == 5:
                row = [" ".join(s for x, y, s in words if t < y < b and l < x < r)
                       for l, r in zip(edges, edges[1:])]
                yield page_no, *row


def pages(printed, evidence, first_row, quotas=False):
    """No near matches. Six Word footnotes appear as markers only in the PDF."""
    flags = {101: "1", 114: "2", 137: "3", 202: "4", 206: "5", 223: "6"}
    pos, previous, inherited = 0, None, 0
    for row_no, row in enumerate(printed, first_row):
        expected = [letters(x) for x in row]
        matched = []
        for count in (1, 2, 3):
            blocks = evidence[pos:pos + count]
            if len(blocks) != count or any(a[0] == b[0] for a, b in zip(blocks, blocks[1:])):
                break
            values = [letters(" ".join(r[i + 1] for r in blocks)) for i in range(4)]
            if not values[0] and previous and previous[0] == expected[0]:
                values[0] = previous[0]
            borrowed = quotas and not values[-1] and previous and expected[-1] == previous[-1]
            if borrowed:
                values[-1] = previous[-1]
            if not quotas and row_no in flags:
                marker = flags[row_no]
                require(expected[2] != "", row_no)
                if not any(values[2][:i] + values[2][i + 1:] == expected[2]
                           for i, char in enumerate(values[2]) if char == marker):
                    continue
                values[2] = expected[2]
            if values == expected:
                matched.append((blocks, borrowed))
        require(len(matched) == 1, ("PDF contrast", quotas, row_no, row[0], pos))
        (blocks, borrowed), = matched
        pos += len(blocks)
        inherited += int(bool(borrowed))
        previous = expected
        yield blocks[0][0], blocks[-1][0]
    require(pos == len(evidence) and inherited == (156 if quotas else 0), (pos, inherited))


def origin(paths):
    eng = list(table(document(paths["eng"], "7. Annex 7-2.docx")))
    tur = list(table(document(paths["tur"], "7. Ek 7-2.docx")))
    exc = list(table(document(paths["eng"], "7. Annex 7-2(a)+.docx")))
    local = list(table(document(paths["tur"], "7. Ek 7-2(a).docx")))
    require(len(eng) == len(tur) == 361 and len(exc) == len(local) == 161, "Origin annex size")
    with fitz.open(paths["treaty"]) as pdf:
        a = list(pages(eng[2:], list(spans(pdf, 142, 212)), 3))
        b = list(pages(exc, list(spans(pdf, 214, 233)), 1, quotas=True))
    rules, exceptions = [], {}
    for i, ((start, last), row, native) in enumerate(zip(a, eng[2:], tur[2:]), 3):
        require(len(row) == len(native) == 4, i)
        require([int(v) for v in re.findall(r"\d+", row[0])] ==
                [int(v) for v in re.findall(r"\d+", native[0])], (row, native))
        if row[0]:
            selector = row[0]
        else:
            require(i in (48, 49, 51, 52, 203, 313, 314), i)
        rules.append([selector, *row[1:], start, last])
    for i, ((start, last), row, native) in enumerate(zip(b[1:], exc[1:], local[1:]), 2):
        code = key(row[0])
        require(code and code not in exceptions and key(native[0]) == code, (row, native))
        amount = int(row[3].split()[0].replace(".", ""))
        require(str(amount) in re.sub(r"\D", "", native[3]), native)
        exceptions[code] = [i, row[2], amount, start, last]
    require(Counter(r[2] for r in exceptions.values()) == {40000: 101, 1000: 14, 500: 21, 300: 24},
            "Origin quota pools")
    return rules, exceptions


def offers(paths, exceptions):
    """Select Türkiye's 12-digit offer by filename AND worksheet contents.

    Its tab is confusingly named 2-1B in both files. The reverse offer is
    a separate file, contains eight digits and is never used as a fallback.
    """
    records = []
    for lang in ("eng", "tur"):
        (sheet_name, data), = [(s, list(t.values)) for _, s, t in sheets(paths[lang], lambda n: "2-1A" in n)]
        require(sheet_name == "2-1B", lang)
        require(str(data[0][0]).startswith("2-1A") and len(data) == 15943, lang)
        if lang == "eng":
            require(data[2][0] == "HS Code 2022 (12 Digits)", data[2])
        else:
            require("TÜRKİYE" in data[0][0], data[0])
        records.append(data[3:])
    offers = {}
    for i, (en, tr) in enumerate(zip(*records), 4):
        code = key(en[0])
        require(code and code == key(tr[0]) and code not in offers, (i, code))
        require(all(re.sub(r"\s", "", text(a)) == re.sub(r"\s", "", text(b))
                    for a, b in zip(en[1:4], tr[1:4])), (i, en, tr))
        offer, local = map(clean, [en[4], tr[4]])
        require(offer and local, i)
        if offer in {"0", "3", "5", "7", "10", "E"}:
            require((offer == local if offer != "E" else local == "Hariç"), (code, offer, local))
        elif offer.startswith("OQ"):
            excluded = code.startswith("17049099") and "(excl. 17049099)" in offer
            require((code in exceptions) != excluded, (code, offer))
        offers[code] = [i, *map(text, en[1:4]), offer]
    require(len(offers) == 15940 and sum(x[4].startswith("OQ") for x in offers.values()) == 167,
            "Concession coverage")
    return offers


def quotas(paths):
    """Group by physical quantity cells, never by the printed amount alone."""
    decision = docx.Document(paths["quota"])
    order = list(decision.tables[0].rows)
    text_body = " ".join(x.text for x in decision.paragraphs)
    special = "25,82 EUR/100kg/net"
    require(len(order) == 33 and special in text_body and "1517.10.10.00.00" in text_body, "Decision 7545")
    notice = paths["quota_notice"].read_bytes().decode("utf-16le", "ignore")
    pools = {}
    prior = None
    for i, row in enumerate(order[1:], 2):
        scope, _, amount, duty = (clean(c.text) for c in row.cells)
        amount_node = row.cells[2]._tc
        if prior != amount_node:
            prior = amount_node
            name = f"BAET{len(pools) + 1:03d}"
            j = notice.rfind(name)
            require(j >= 0, name)
            seg = notice[j:].split(f"BAET{len(pools) + 2:03d}", 1)[0].split("\x0c")[0]
            fields = seg.split("\x07")
            method = clean(fields[6])
            require(fields[3] == "01.01-31.12" and method == ("TTY" if name == "BAET014" else "BSGTY"),
                    (name, method))
            pools[name] = {"tonnes": int(amount.replace(".", "")), "method": method, "scope": []}
        require(amount.replace(".", "") == str(pools[name]["tonnes"]), name)
        codes = re.findall(r"\d+(?:\.\d+)+", scope)
        require(all(k in seg for k in codes) and (len(codes) == 1 or "hariç" in scope), (name, codes))
        include, *exclude = (k.replace(".", "") for k in codes)
        require(duty == ("i" if include == "151710100000" else "0"), (scope, duty))
        pools[name]["scope"].append([include, exclude, i, special if duty == "i" else ""])
    require(len(pools) == 21 and pools["BAET016"]["tonnes"] == 500 and pools["BAET014"]["tonnes"] == 40000,
            "Tariff quota count")
    return pools


def controls(paths):
    records = []
    book = openpyxl.load_workbook(paths["safeguard"], read_only=True, data_only=True)
    for i, row in enumerate(book.active.values, 1):
        if "All Countries" in clean(row[5]):
            stems = [n.replace(".", "") for n in re.split(r"[\s,/]+", clean(row[4])) if n]
            require(stems and all(re.fullmatch(r"[0-9]{6}([0-9]{6})?", n) for n in stems), (i, stems))
            records.append([i, clean(row[3]), stems, row[13].date().isoformat(), row[14].date().isoformat()])
    book.close()
    require(len(records) == 9 and {r[0] for r in records if "390769000000" in r[2]} == {25},
            "Safeguard workbook")
    # Scanned Decisions 11509 and 12117, Article 2. Separate measures and units.
    stages = {
        "390761000000": dict(source="resin", unit="USD/t", page=2, annex=4,
                            periods=[["2026-07-19", "2026-12-30", "120"],
                                     ["2026-12-31", "2027-12-30", "115"],
                                     ["2027-12-31", "2028-12-30", "110"]]),
        "390769000000": dict(source="chips", unit="USD/kg", page=2, annex=3,
                            periods=[["2026-12-13", "2027-12-12", "0.048"],
                                     ["2027-12-13", "2028-12-12", "0.046"],
                                     ["2028-12-13", "2029-12-12", "0.044"]]),
    }
    return records, stages


def labels(path):
    """First public chapter sheets only. The 474 column is never an applied rate."""
    products, headings = {}, []
    with ZipFile(path) as z:
        filenames = sorted(k for k in z.namelist() if k.startswith("2026 TGTC/2026 TGTC/") and k.endswith(".xls"))
        require(len(filenames) == 98, filenames[:3])
        for file in filenames:
            chapter = file.split("/")[-1][:2]
            if chapter in ("77", "99"):  # reserved chapter and administrative codes
                continue
            wb = xlrd.open_workbook(file_contents=z.read(file), on_demand=True)
            sheet = next(s for s in wb.sheets() if s.visibility == 0)
            require(sheet.ncols == (11 if chapter == "48" else 4), file)
            prior, continuation = None, False
            for i in range(sheet.nrows):
                raw, title, unit, _ = sheet.row_values(i)[:4]
                k = key(raw)
                heading = clean(raw).replace(".", "")
                label = clean(title)
                if k:
                    require(chapter == k[:2] and k not in products and label, (file, i, k))
                    h = prior if prior is not None and headings[prior][0] == k[:4] else None
                    products[k] = [i + 1, label, clean(unit), h]
                    continuation = False
                elif re.fullmatch(chapter + r"\d\d", heading):
                    prior = len(headings)
                    headings.append([heading, i + 1, label])
                    continuation = True
                else:
                    # The published headings wrap across lines. Only append
                    # immediate continuation lines with blank code and unit.
                    previous = headings[prior] if prior is not None else None
                    if (continuation and previous and not clean(unit) and not clean(raw) and label and
                            not re.match(r"^[-–(]", label) and not previous[2].endswith(":")):
                        left = previous[2]
                        previous[2] = (left[:-2] if left.endswith(" -") else left + " ") + label
                    else:
                        continuation = False
            wb.release_resources()
    require(len(products) == 15704, len(products))
    return products, headings


def extras(path):
    result, counts, rounded = {}, Counter(), {}
    names = {"EK-1": ("1", 4, 8), "Nihai İGV Ek 2": ("2", 6, 10), "Nihai İGV Ek 3": ("3", 9, 13)}
    for _, name, sheet in sheets(path, lambda _: True):
        annex, ae, other = names[name]
        verified = False
        for i, cells in enumerate(sheet.rows, 1):
            values = [cell.value for cell in cells]
            if i < 8 and ((values[ae], values[other]) == (3, 7) or
                          (clean(values[ae]), clean(values[other]).replace(".", "")) == ("BAE", "DÜ")):
                verified = True
            code = key(values[0])
            if code:
                require(verified and code not in result, (annex, i, code))
                precision(code, cells[ae], rounded)
                general = {}
                precision(code, cells[other], general)
                require(not general, (code, "ordinary İGV precision"))
                counts[annex] += 1
                result[code] = [annex, name, i, text(values[ae]), text(values[other]), text(values[1])]
    require(counts == {"1": 4592, "2": 14, "3": 12}, counts)
    require(len(rounded) == 15, len(rounded))
    return result, rounded


def exceptions(part, name, sheet):
    """Return candidate-only suspension and designated-use scopes."""
    end = {"V": 2107, "VI": 41, "VII": 121}[part]
    for i, r in enumerate(sheet.values, 1):
        if i < 3 or i > end:
            continue
        if part == "V":
            raw = re.sub(r"\D", "", clean(r[0]))
            stems = re.findall(r"[0-9]{8}", raw)
            require(raw == "".join(stems) and stems, (i, raw))
            serial, marker, duty = text(r[2]), text(r[3]), text(r[5])
            # List V reports a review date, not an expiry.
            review = r[6].date().isoformat() if isinstance(r[6], date) else text(r[6])
        elif part == "VI":
            stems = [s.strip().replace(".", "") for s in r[2].split(",")]
            serial, marker, duty, review = "", text(r[3]), text(r[5]), ""
        else:
            stems = [key(r[0])]
            serial, marker, duty, review = "", "", text(r[3]), ""
        require(all(s and s.isdigit() and len(s) in {6, 8, 12} for s in stems), (i, stems))
        yield [part, name, i, stems, serial, duty, marker, review]


def tariffs(path):
    brief = document(path, ".docx")
    rows = [" ".join(clean(c.text) for c in r.cells) for t in brief.tables for r in t.rows]
    require(re.search(r"3\s*:\s*Birleşik Arap Emirlikleri", " ".join(rows)), "Industrial UAE key")
    scopes, cells, rounded = [], {}, {}
    for file, name, sheet in sheets(path, lambda f: re.match(r"^I{1,3}V? |^VI{0,2} ", f)):
        part = file.split()[0]
        if part in ("V", "VI", "VII"):
            scopes.extend(exceptions(part, name, sheet))
            continue
        ae, other = {"I": (10, 13), "II": (6, 10) if name == "5-24 FASILLAR" else (4, 8),
                     "III": (9, 13), "IV": (9, 12)}[part]
        additional = {"III": (21, 22), "IV": (20, 23)}.get(part)
        verified = False
        for i, physical in enumerate(sheet.rows, 1):
            row = [cell.value for cell in physical]
            if i < 9 and (clean(row[ae]), clean(row[other])) in (("3", "7"), ("BAE", "DÜ")):
                verified = True
                if additional:
                    require(tuple(clean(row[k]) for k in additional) == ("BAE", "DÜ"), (part, name, i))
            code = key(row[0])
            if not code:
                continue
            require(verified and code not in cells, (part, name, code, i))
            if ae == 4:
                require(code[:2] == name and int(name) >= 25, (name, code))
            precision(code, physical[ae], rounded)
            general = {}
            precision(code, physical[other], general)
            require(not general, (code, "ordinary rate precision"))
            cells[code] = [part, name, i, text(row[ae]), text(row[other]), text(row[1]),
                           *([text(row[col]) for col in additional] if additional else [])]
    require(Counter(r[0] for r in scopes) == {"V": 2105, "VI": 39, "VII": 119}, len(scopes))
    require(Counter(r[0] for r in cells.values()) == {"I": 2251, "II": 12731, "III": 198, "IV": 569},
            len(cells))
    require(len(rounded) == 695, len(rounded))
    return cells, scopes, rounded


def verify(cells):
    raw = gzip.decompress((DATA / "TR.json.gz").read_bytes())
    require(sha(raw) == BASE, "Underlying Turkish index changed")
    existing = json.loads(raw)
    require(len(existing) == len(cells) == len(set(cells)), "Import register size")
    matched = set()
    for code, where, base, mode, annual, flag in existing:
        part, name, i, ae, other, note, *_ = cells[code]
        require(code not in matched and where == f"{part} · {name} · {i}" and not base and not mode, code)
        rate = [ae.replace(",", ".").rstrip("%")] if re.fullmatch(r"\d{1,4}([.,]\d{1,5})?%?", ae) else []
        require(annual == rate and bool(flag) == bool(note or not rate or part in ("III", "IV")),
                (code, ae, annual, note, flag))
        matched.add(code)
    require(matched == set(cells), "Missing GTİP in index")


def july_changes():
    """Decision 11507, Article 1, pages 2–16, read from the gazetted scans.

    Concise locators for July subdivisions and continuing residual categories.
    Only the classification and physical page are carried. The final column
    is the Law 474 tariff and cannot replace the Import Regime duty.
    """
    changed = {}

    def add(page, key, description):
        require(key not in changed and re.fullmatch("[0-9]{12}", key), key)
        changed[key] = [page, description]

    add(2, "285000200011", "Boron nitride")
    add(2, "285000200019", "Other hydrides or nitrides under 2850.00.20")
    add(3, "321590700012", "Tattoo inks")
    add(3, "321590700019", "Other inks under 3215.90.70, excluding tattoo inks and ribbon inks")
    add(4, "382499650011", "Mixtures under 3824.99.65 containing boron nitride")
    add(4, "382499650019", "Other mixtures under 3824.99.65")
    for page, head in ((6, "39011090"), (7, "39012090")):
        add(page, head + "0013", "Polyethylene compounds with glass fibre")
        add(page, head + "0018", "Other polyethylene compounds")
        add(page, head + "0019", f"Other polyethylene under {head}, outside the compound branches")
    for head, name in (("390210", "Polypropylene"), ("390230", "Propylene copolymer")):
        add(7, head + "000001", name + " compounds with glass fibre")
        add(7, head + "000009", name + " compounds without glass fibre")
        add(7 if head == "390210" else 8, head + "000019", name + " outside the compound branches")
    add(9, "392690979023", "Gaskets under 3926.90.97")
    add(9, "392690979029", "Other articles under 3926.90.97 after the gasket split")
    for head, name in (("48102930", "Paper in rolls"), ("4810298010", "Recording chart paper"),
                       ("4810298090", "Other paper"), ("48109210", "Multi-ply board with every layer bleached"),
                       ("48109230", "Multi-ply board with only one outer layer bleached"),
                       ("48109290", "Other multi-ply board")):
        stem = head.ljust(10, "0")
        add(9, stem + "11", name + " · virgin fibre")
        add(9, stem + "19", name + " · other fibre category")
    add(10, "481190009001", "Thermal paper up to and including 10 cm wide")
    add(10, "481190009009", "Other widths of thermal paper")
    add(10, "481190009019", "Other goods under 4811.90.00, outside the thermal paper branches")
    add(10, "830110000012", "Padlocks with brass body")
    add(10, "830110000019", "Other padlocks, excluding combination locks and brass-body locks")
    add(10, "842430900011", "Steam cleaning machines")
    add(10, "842430900019", "Other machines under 8424.30.90")
    for stem, name in (("84818081001", "Ball or plug valves"), ("84819000000", "Cast metal valve parts"),
                       ("84819000002", "Other valve parts")):
        for digit, material in (("1", "aluminium"), ("2", "copper including brass"), ("9", "other material")):
            add(11, stem + digit, name + " · " + material)
    add(12, "851762009011", "Smart watches")
    add(12, "851762009019", "Other goods under 8517.62.00 after the smart-watch split")
    add(12, "851830009011", "Wireless headphones outside the civil aircraft category")
    add(12, "851830009019", "Other equipment under 8518.30.00")
    add(12, "853650190011", "Switches under 8536.50.19 with motion detection")
    add(12, "853650190019", "Other switches under 8536.50.19")
    add(12, "853650800010", "Switches under 8536.50.80 with motion detection")
    add(13, "853650800015", "Household switches excluding those with motion detection")
    add(13, "853650800018", "Other switches under 8536.50.80 after the motion-detection split")
    for head, material in (("87088091", "closed-die forged steel"), ("87088099", "other material")):
        add(13, head + "0011", "Suspension control arms · " + material)
        add(13, head + "0019", "Other suspension parts · " + material)
    for suffix, group in (("2", "cast metal"), ("3", "other")):
        for digit, part in (("1", "Pressure plate assemblies"), ("2", "Disc assemblies"), ("9", "Other clutch parts")):
            add(14, "8708939000" + suffix + digit, part + " · " + group)
    for suffix, product in (("11", "Doll carriages"), ("12", "Tricycles"), ("13", "Scooters"),
                            ("19", "Other wheeled toys"), ("29", "Wheeled toy parts and accessories")):
        add(14, "9503001000" + suffix, product)
    toys = {"30": "Electric trains or assembly models", "35": "Plastic construction toys",
            "39": "Other construction toys", "41": "Stuffed animal or non-human figure toys",
            "49": "Other animal or non-human figure toys", "55": "Toy musical instruments",
            "61": "Wooden puzzles", "69": "Other puzzles", "70": "Toys in sets or outfits",
            "75": "Motorised plastic toys or models", "79": "Other motorised toys or models",
            "81": "Toy weapons", "85": "Die-cast metal miniature models",
            "87": "Interactive portable electronic educational devices for children",
            "95": "Other plastic toys", "99": "Other toys"}
    for head, product in toys.items():
        page = 14 if head == "30" else 15 if head <= "85" else 16
        add(page, "950300" + head + "0011", product)
        add(16 if head == "85" else page, "950300" + head + "0019", product + " · parts and accessories")
    return changed


def build(root, write=False):
    paths, sources = originals(root)
    rules, ex = origin(paths)
    treaty = offers(paths, ex)
    pools = quotas(paths)
    safeguards, specific = controls(paths)
    catalog, headings = labels(paths["catalog"])
    add, add_formats = extras(paths["extra"])
    cells, scopes, formats = tariffs(paths["main"])
    verify(cells)
    require(add.keys() <= cells.keys() and ex.keys() <= cells.keys(), "Supplement without a main row")
    require(len(cells.keys() - catalog.keys()) == 94 and len(catalog.keys() - cells.keys()) == 49,
            "Midyear classification review")
    changes = july_changes()
    require(len(changes) == 104 and changes.keys() <= cells.keys() and
            (cells.keys() - catalog.keys()) <= changes.keys() and
            all(2 <= p <= sources["new_codes"]["pages"][-1] for p, _ in changes.values()),
            "July classification references")
    require(len(cells.keys() - treaty.keys()) == 1053, "2022 and 2026 correspondence changed")
    for source, page, first, last, keys in INDUSTRIAL:
        require(page <= sources[source]["pages"][-1] and first <= FIRST <= LAST <= last, source)
        for stem in keys:
            require(any(k.startswith(stem) for k in cells), (source, page, stem))
    items = {}
    for code, main in cells.items():
        item = {"main": main}
        for name, source in (("catalog", catalog), ("offer", treaty), ("extra", add), ("origin_quota", ex),
                             ("main_format", formats), ("extra_format", add_formats)):
            if code in source:
                item[name] = source[code]
        items[code] = item
    header = dict(schema=1, direction="AE-TR", first=FIRST, last=LAST, entry=ENTRY)
    registry = dict(**header, sources=sources, pools=pools, safeguards=safeguards, july=changes,
                    specific=specific, industrial=INDUSTRIAL)
    publish("tr-sources.json", registry, write)
    payload = dict(**header, items=items, psr=rules, headings=headings, scopes=scopes,
                   source_sha256=sha((DATA / "tr-sources.json").read_bytes()), index_sha256=BASE)
    publish("tr-checked.json.gz", payload, write)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    build(args.root, args.write)
