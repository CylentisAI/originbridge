"""Rebuild the Ukrainian importer check from a local set of official originals.

Run python tools/build_ukraine.py EVIDENCE_ROOT [--write]. EVIDENCE_ROOT
contains research/, research/commerce/ and partner-ua/. Needs PyMuPDF,
beautifulsoup4 and openpyxl during the offline build only.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
import gzip
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from bs4 import BeautifulSoup
import fitz
import openpyxl

from authority_source import DATA, clean, publish, require, sha

BASE = "fcb102483496abc6e4309f8fbae4f3dbca7665d750ab00bb258cb8a155f9ea36"
ENTRY = "2026-07-01"
LAST = "2026-12-29"
PINS = {
    "main": (
        "research/UA-arch",
        "Ukraine Ministry of Economy · Annex 2A, Ukrainian tariff schedule",
        "e7aa58051e9cfc6300444525356bc5021357d6820309690bcf48d17a0c61d1f7",
        "https://me.gov.ua/view/617350b4-ab5b-4265-8f7b-1022579964af",
    ),
    "treaty": (
        "research/U-UA.pdf",
        "Ukraine–UAE CEPA · signed English text, annual schedules and origin rules",
        "2e61c667b7748ffccdb6b373961b31eac0ed3c4961ec93b209a571fcc8636747",
        "https://www.trade.gov.ae/documents/d/guest/uae-ukraine-cepa_eng_fully-executed-1",
    ),
    "implementation": (
        "research/commerce/UA-code.html",
        "Ukraine Ministry of Finance · Order 264 · changes registered 20 May 2026",
        "9ff80e610670704d6f5d6b39832c55d7f903e343f887a433691e21d5d7abdcac",
        "https://customs.gov.ua/en/documents/pro-zatverdzhennia-zmin-do-klasifikatora-zvilnen-vid-splati-mitnikh-platezhiv-pri-vvezenni-tovariv-na-mitnu-teritoriiu-ukrayini-klasifikatora-zvilnen-vid-splati-viviznogo-mita-ta-klasifikatora-697",
    ),
    "entry": (
        "research/commerce/UA-trade.html",
        "UAE Ministry of Foreign Trade · Ukraine CEPA entry into force",
        "f5463c4fd1125df9b0ad90b4d084315c32a59a4db191301d1844bff32be818b7",
        "https://www.trade.gov.ae/uae-ukraine-cepa",
    ),
    "law": (
        "partner-ua/signed-1526003.pdf",
        "Ukraine · Law 2697-IX · 19 October 2022",
        "4085a3e439acb6ef3e41e501813fe4eb21e22cd716664531029d456c2c663726",
        "https://itd.rada.gov.ua/billinfo/Bills/pubFile/1526003",
    ),
    "law1": (
        "partner-ua/signed-1526006.pdf",
        "Ukraine · Law 2697-IX · tariff annex · Chapters 1–49",
        "256930d5c559e9525db9b9a11b5d633da6f5f5e6cf4be62e7c3e78ca86573834",
        "https://itd.rada.gov.ua/billinfo/Bills/pubFile/1526006",
    ),
    "law2": (
        "partner-ua/signed-1526008.pdf",
        "Ukraine · Law 2697-IX · tariff annex · Chapters 50–97",
        "373ed204aaf4b8d99e11aa3f1bc62702f00af35023bd19eac8f28180e20abdf8",
        "https://itd.rada.gov.ua/billinfo/Bills/pubFile/1526008",
    ),
    "register": (
        "partner-ua/register.html",
        "Parliament of Ukraine · enacted law and annex files · Bill 7737",
        "edfac6b46def94dc4c7057a8296621e0bfa8ab1dd1ac5ed30d37b5c2a56e87f7",
        "https://itd.rada.gov.ua/billinfo/Bills/Card/40404",
    ),
    "card": (
        "partner-ua/law-card.json",
        "Parliament of Ukraine · Law 2697-IX · edition history",
        "a6989d4535ba42711fe2d429b3847757555761cf4f4c458d2831a67caf6aa431",
        "https://data.rada.gov.ua/laws/card/2697-20.json",
    ),
    "card1": (
        "partner-ua/annex1-card.json",
        "Parliament of Ukraine · Annex 2697а-20 · edition history",
        "a09d876d25f8b4789b99d9f4e7ae6f6432b87421bd6e7b86027172fc1e844c66",
        "https://data.rada.gov.ua/laws/card/2697%D0%B0-20.json",
    ),
    "card2": (
        "partner-ua/annex2-card.json",
        "Parliament of Ukraine · Annex 2697б-20 · edition history",
        "dff58a55c602f2c4946cd7bfeb559a97b6026d2c4a2f9e91a716ce1e6fadd08b",
        "https://data.rada.gov.ua/laws/card/2697%D0%B1-20.json",
    ),
    "cepa": (
        "partner-ua/cepa-card.json",
        "Parliament of Ukraine · treaty 784_001-25 · effective date and history",
        "0ef4c1b3012a4285bed4d9047d47a3fe7a04afed4a8cece7a2c80b4f1c8478f8",
        "https://data.rada.gov.ua/laws/card/784_001-25.json",
    ),
    "ratification": (
        "partner-ua/ratification.html",
        "Parliament of Ukraine · Law 4802-IX · ratification of 26 February 2026",
        "49a53c0932a1303acb53ceb6e54c53c00438cd3d8b44fcda4bce7de930808f54",
        "https://data.rada.gov.ua/ogd/zak/perv/text/d552873.htm",
    ),
    "codex": (
        "partner-ua/customs-code.html",
        "Parliament of Ukraine · Customs Code · Articles 279–282 and Section XXI",
        "45193c142e3239dc7d15e479f39debf028b5b6846b8114da69defd3bfc9d2bcb",
        "https://data.rada.gov.ua/ogd/zak/perv/text/d377274.htm",
    ),
    "codex_card": (
        "partner-ua/code-card.json",
        "Parliament of Ukraine · Customs Code · edition history",
        "f71df75c67afd0577801f7adf1ab3920c0b3cb0c8ab21d9948d551a57982e28c",
        "https://data.rada.gov.ua/laws/card/4495-17.json",
    ),
}


def originals(root):
    paths, sources = {}, {}
    for key, (file, title, expected, url) in PINS.items():
        path = root / file
        raw = path.read_bytes()
        receipt = json.loads(path.with_suffix(path.suffix + ".json").read_bytes())
        require(sha(raw) == expected == receipt["sha256"] and receipt["url"] == url, key)
        day = (receipt.get("retrieved") or receipt["date"])[:10]
        require(day == LAST, (key, day))
        pages = []
        if file.endswith(".pdf"):
            with fitz.open(path) as pdf:
                pages = [1, len(pdf)]
        sources[key] = dict(
            file=path.name, sha256=expected, url=url, title=title, retrieved=day, pages=pages, size=len(raw)
        )
        paths[key] = path
    require(
        [sources[k]["pages"][-1] for k in ("treaty", "law", "law1", "law2")] == [1483, 1, 649, 645],
        "Check the signed editions and physical page offsets",
    )
    return paths, sources


def html_text(path):
    return clean(" ".join(BeautifulSoup(path.read_bytes(), "html.parser").stripped_strings))


def legislation(paths):
    for key, nreg, history in (
        ("card", "2697-20", "20221019:4:|20230101:1:"),
        ("card1", "2697а-20", "20221019:4:|20230101:1:"),
        ("card2", "2697б-20", "20221019:4:|20230101:1:"),
        (
            "cepa",
            "784_001-25",
            "20250217:22:|20250813:7:851-2025-р|20260226:8:4802-20|20260701:21:v1000321-26",
        ),
    ):
        d = json.loads(paths[key].read_bytes())
        require(
            d["nreg"] == nreg
            and d["history"] == history
            and d["status"] == 5
            and d["is_archive"] == 0
            and (key == "cepa" or (d["datred"] == 20221019 and d["edcnt"] == 1)),
            key,
        )
    d = json.loads(paths["codex_card"].read_bytes())
    require(
        d["nreg"] == "4495-17"
        and d["status"] == 5
        and d["datred"] == 20261023
        and d["eds"][-1]["datred"] == 20270701,
        "Review Customs Code edition and pending changes",
    )
    register = paths["register"].read_text(encoding="utf8")
    require(all("/" + str(i) in register for i in [1526003, 1526006, 1526008]), "Signed annex links")
    ratified = html_text(paths["ratification"])
    require("4802-IX" in ratified and "17 лютого 2025 року" in ratified, "Ratification")
    implementation = html_text(paths["implementation"])
    require(
        all(s in implementation for s in ["264", "26.05.2026", "427", "428", "7030", "7031", "2.13"]),
        "Check Ukrainian import, export and certificate codes",
    )
    code = html_text(paths["codex"])
    require(
        all(
            s in code
            for s in [
                "Стаття 279.",
                "Стаття 280.",
                "Світової організації торгівлі",
                "застосовуються пільгові ставки ввізного мита",
                "Стаття 282.",
                "№ 5026-IX",
            ]
        ),
        "Customs Code",
    )
    return code


def member(archive, filename):
    with ZipFile(archive) as z:
        (item,) = [n for n in z.namelist() if n.endswith("/" + filename)]
        return z.read(item)


def section(text, first, after):
    begin = text.index(first)
    return text[begin : text.index(after, begin + len(first))]


def schedule(archive):
    payload = member(archive, "2A_Додаток Тарифний графік України 27.11.2024.xlsx")
    wb = openpyxl.load_workbook(BytesIO(payload), read_only=True, data_only=True)
    sheet = wb["Аркуш1"]
    rows = list(sheet.values)
    wb.close()
    require(
        len(rows) == 11017
        and clean(rows[1][0]) == "ТАРИФНИЙ ГРАФІК УКРАЇНИ"
        and [clean(c) for c in rows[8][:9]]
        == ["Код ГС 2022", "Опис", "Базова ставка", "Тарифні зобов’язання"]
        + [f"Рік {n}" for n in range(1, 6)],
        "Ukrainian Annex 2A only",
    )
    require(all("з дати набрання чинності" in x[1] for x in rows[3:6]), "Check timing notes")
    result, labels = [], {}
    for i, (raw, label, initial, category, *values) in enumerate(rows[9:], 10):
        require(re.fullmatch("[0-9]{4} [0-9]{2} [0-9]{2} [0-9]{2}", clean(raw)), i)
        code = clean(raw).replace(" ", "")
        require(code not in labels and label, (i, code))
        labels[code] = clean(label)
        mode = clean(category).replace("Е ", "E")
        require(mode in {"E(0)", "E(3)", "E(5)", "Виключення"}, i)
        periods = 0 if mode == "Виключення" else int(mode[2])
        specific = "євро" in initial
        base = clean(initial) if specific else clean(initial).removesuffix("%").replace(",", ".")
        flag = "specific" if specific else ("excluded" if mode == "Виключення" else "")
        if specific:
            require(mode == "E(5)" and re.fullmatch(r"\d+,\d+ євро за (?:1 кг|1 л|1000 шт)", base), i)
        else:
            require(initial.endswith("%") and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", base), i)
        amount = Decimal(base.split()[0].replace(",", "."))
        annual = []
        for j, x in enumerate(values[:5], 1):
            if type(x) in (int, float):
                num = Decimal(str(x)) * 100
                display = format(num.normalize(), "f")
            else:
                display = clean(x)
                require(specific and display.split()[1:] == base.split()[1:], (code, j, display))
                num = Decimal(display.split()[0].replace(",", "."))
            # Independent reconstruction, including every zero and every specific-unit amount.
            target = amount if flag == "excluded" else amount * max(0, periods - j) / max(1, periods)
            target = target.quantize(Decimal("0.01" if specific else "0.1"), ROUND_HALF_UP)
            require(num == target, (code, j, display, target))
            annual.append(display)
        result.append([code, i, base, mode, annual, flag])
    raw = gzip.decompress((DATA / "UA.json.gz").read_bytes())
    require(sha(raw) == BASE and json.loads(raw) == result, "Reconcile all Ukrainian dates, units and codes")
    require(
        Counter(x[3] for x in result) == {"E(0)": 6465, "E(3)": 3155, "E(5)": 1371, "Виключення": 17},
        "Annex 2A totals",
    )
    manual = json.loads((DATA / "reviewed-1.json").read_bytes())["UA"]
    require(manual["entry"] == ENTRY and len(manual["checks"]) == 38, "Original checks")
    for check in manual["checks"]:
        i = check["locator"]
        require(
            [check["code"], i, check["base"], check["category"], check["periods"]] == result[i - 10][:5], i
        )
    return result, labels


# Read each table's own headings. Repeated tables on a single page and
# changes to the widths of the columns are material. Never take 'повна'
# (the full rate for other origins) as the WTO rate.


def statutory_pages(documents):
    offset = 0
    for doc in documents:
        for local, p in enumerate(doc, 1):
            number = local + offset
            words = p.get_text("words")
            left = [w for w in words if w[4] == "Код" and w[0] < 150]
            headings = [w for w in words if w[4].startswith(("піль-", "пільгова")) and w[0] > 350]
            headers = []
            for h in headings:
                mfn = (h[0] + h[2]) / 2
                fulls = [w for w in words if w[4] == "повна" and w[0] > mfn and abs(w[1] - h[1]) < 12]
                if len(fulls) == 1:
                    headers.append((h[1], mfn, (fulls[0][0] + fulls[0][2]) / 2))
            if not headers or not left:
                continue
            for j, word in enumerate(words):
                if word[0] > 110 or word[0] < 55 or not re.fullmatch("[0-9]{4}", word[4]):
                    continue
                y = word[1]
                nearest = max((h for h in headers if h[0] < y), default=None)
                if not nearest:
                    continue
                top, mfn, full = nearest
                code = "".join(
                    w[4] for w in words[j : j + 4] if abs(w[1] - y) < 2.5 and w[0] < 170 and w[4].isdigit()
                )
                if len(code) != 10 or not all(re.fullmatch(r"[0-9]{2}", w[4]) for w in words[j + 1 : j + 4]):
                    continue

                def rate(center):
                    return " ".join(
                        w[4] for w in words if abs((w[0] + w[2]) / 2 - center) < 20.0 and abs(y - w[1]) < 3
                    )

                initial = rate(mfn)
                # Monetary duties continue on subsequent lines in the same column.
                cell = [w[4] for w in words if abs((w[0] + w[2]) / 2 - mfn) < 20.0 and -3 <= w[1] - y < 68]
                if len(cell) > 1 and cell[1] == "євро":
                    initial = " ".join(cell[:5])
                yield code, number, initial
        offset += len(doc)


# Recover unambiguous, colon-terminated parent headings as navigation
# only. Distinct coordinate pass and exactly the same ten-digit order.


def table_lines(documents):
    offset = 0
    for doc in documents:
        for local, p in enumerate(doc, 1):
            n = offset + local
            words = p.get_text("words")
            headers = []
            for x, y, x2, _, text, *_ in words:
                if text == "Код" and x < 150:
                    title = [
                        (left + right) / 2
                        for left, t, right, _, s, *_ in words
                        if s == "Назва" and abs(t - y) < 5
                    ]
                    if len(title) != 1:
                        continue
                    mid = (x + x2) / 2
                    divider = mid + 42.5
                    end = 2 * title[0] - divider
                    headers.append((y + 32, mid, divider, end))
            if not headers:
                continue
            lines = {}
            for left, y, right, _, s, *_ in words:
                h = max((h for h in headers if h[0] < y), default=None)
                if not h:
                    continue
                top, mid, start, end = h
                center = (left + right) / 2
                band = next((a for a in lines if abs(a - y) < 2), y)
                line = lines.setdefault(band, [[], []])
                if mid - 44 < center < start:
                    line[0].append((left, s))
                elif start < center < end:
                    line[1].append((left, s))
            for y, (idx, desc) in sorted(lines.items()):
                hs = " ".join(s for _, s in sorted(idx))
                description = " ".join(s for _, s in sorted(desc))
                if hs or description:
                    yield n, round(y), hs, description
        offset += len(doc)


def header_labels(lines):
    result = {}
    current = None
    for n, y, key, desc in lines:
        if current and (key or desc.startswith(("-", "")) or n > current[2] + 1):
            current = None
        if re.fullmatch(r"[0-9]{4}(?: [0-9]{2}){0,2}", key):
            k = key.replace(" ", "")
            current = [k, n, n, ""]
            if k in result:
                result[k] = None
                current = None
            else:
                result[k] = current
        if current:
            current[2] = n
            current[3] = (current[3] + " " + desc).strip().replace("\uf02d", "-")
            if desc.endswith(":"):
                current = None
    return {k: r[1:] for k, r in result.items() if r and r[3].endswith(":") and len(r[3]) < 1500}


def statutory(paths, rows, labels):
    with fitz.open(paths["law1"]) as first, fitz.open(paths["law2"]) as second:
        docs = [first, second]
        rates = list(statutory_pages(docs))
        lines = list(table_lines(docs))
    require(len(rates) == len(rows) == 11008, "Parliamentary rate cells")
    items = {}
    for (code, n, cell), (key, loc, base, mode, annual, flag) in zip(rates, rows):
        require(code == key and code not in items and ((n <= 649) == (code[:2] < "50")), (key, code, n))
        display = cell if flag == "specific" else cell.replace(",", ".")
        require(display == base, (code, n, cell, base))
        items[code] = [loc, labels[code], mode, annual, flag, n, cell]
    direct = [(k.replace(" ", ""), n) for n, _, k, _ in lines if re.fullmatch(r"\d{4}(?: \d{2}){3}", k)]
    require(direct == [(k, n) for k, n, _ in rates], "Check the second independent table-column pass")
    headers = header_labels(lines)
    children = defaultdict(list)
    for k, n, _ in rates:
        for i in (4, 6, 8):
            children[k[:i]].append(n)
    # Page 958 prints 8512 41 ahead of two 8112 41 national lines.
    # Keep a warning. Do not silently repair or use that parent heading.
    require(
        set(headers) - set(children) == {"851241"} and headers["851241"][0] == 958,
        "Investigate unmatched tariff prefixes",
    )
    del headers["851241"]
    require(
        len(headers) == 3709
        and all(
            0 <= children[k][0] - r[0] <= 2 and not re.search("ОВО|пільгова|Група|Назва", r[-1])
            for k, r in headers.items()
        ),
        "Uncertain heading alignment",
    )
    return items, headers


def waiver_scopes(text, items):
    """Prefix screens for separate Code relief, not beneficiaries or eligibility."""
    prefixes = {k[:i] for k in items for i in (2, 4, 6, 8, 10)}

    def tokens(paragraph):
        # HS references are not dates, law numbers or amendment years.
        found = re.findall(r"(?<!№ )(?<![0-9.])[0-9]{4}(?: [0-9]{2}){0,3}(?![0-9-])", paragraph)
        return {
            s.replace(" ", "")
            for s in found
            if s.replace(" ", "") in prefixes and not re.fullmatch(r"(?:19[0-9]{2}|20[012][0-9])", s)
        }

    art = section(text, "Стаття 282.", "Стаття 283.")
    special = section(art, "20) товари оборонного призначення", "21) наукові прилади")
    research = art[art.index("21) наукові прилади") :]
    optics = section(text, "9 - 24 . У період", "{Розділ ХХІ доповнено пунктом 9 - 24")
    parts = section(text, "9 - 27 . До припинення", "що ввозяться на митну територію України")
    energy = section(text, "9 - 36 . Тимчасово", "{Абзац перший пункту 9 - 36")
    require(
        "до 1 січня 2027" in optics
        and "до 1 січня 2029" in energy
        and "8702-8705" in special
        and "групи 90" in special
        and "групи 93" in special,
        "Review exceptions, groups and sunsets",
    )
    scopes = {}
    for name, block in (
        ("equipment", optics),
        ("energy", energy),
        ("public", special),
        ("science", research),
        ("components", parts),
    ):
        # Remove only explicitly delimited negative scopes, not a
        # conditional product description within a broader tariff code.
        omitted = set()
        for block_ in re.findall(r"\(крім [0-9][^)]+\)", block):
            omitted.update(tokens(block_))
        covered = tokens(block) - omitted
        if name == "public":
            covered.update({"90", "93", "8702", "8703", "8704", "8705"})
        require((covered | omitted) <= prefixes and bool(covered), name)
        scopes[name] = {"include": sorted(covered), "except": sorted(omitted)}
    require(
        scopes["energy"]["except"] == ["8406100000", "8537109810"]
        and scopes["equipment"]["except"] == ["880610", "8806292000", "8806992000"]
        and scopes["components"]["except"] == ["8517130000", "8543400000", "8543705000"],
        "Re-check Code exceptions",
    )
    return scopes


# The Ministry archive is cp1251 RTF. Keep cell delimiters and ignore
# metadata, themes and embedded pictures. This only processes pinned files.
def rtf(blob):
    s = blob.decode("cp1251", errors="strict")
    require(r"\ansicpg1251" in s[:80], "RTF encoding")
    token = re.compile(
        r"\\([a-zA-Z]+)(-?[0-9]+)? ?|\\'([0-9a-fA-F]{2})|\\(.)|([{}])|[\r\n]+|([^\\{}\r\n]+)", re.S
    )
    ignore = set(
        "fonttbl colortbl stylesheet info generator xmlnstbl listtable listoverridetable latentstyles pict header footer headerf footerf footnote endnote objdata object datastore themedata colorschememapping datafield fldinst nofpages revtbl wgrffmtfilter listtext".split()
    )
    symbols = {
        "par": "\n",
        "line": "\n",
        "emdash": "—",
        "endash": "–",
        "tab": "\t",
        "cell": "|",
        "row": "\n~\n",
        "lquote": "‘",
        "rquote": "’",
        "ldblquote": "“",
        "rdblquote": "”",
    }
    skip = False
    state = []
    result = []
    uc = 1
    drop = 0
    for t in token.finditer(s):
        word, n, b, sym, brace, txt = t.groups()
        if brace == "{":
            state.append((skip, uc))
        elif brace == "}":
            skip, uc = state.pop()
        elif word in ignore or sym == "*":
            skip = True
        elif skip:
            continue
        elif word:
            if word in symbols:
                result.append(symbols[word])
            elif word == "uc":
                uc = int(n)
            elif word == "u":
                result.append(chr(int(n) % 65536))
                drop = uc
        else:
            v = (
                bytes.fromhex(b).decode("cp1251")
                if b
                else txt or {"~": " ", "_": "-", "-": "", "{": "{", "}": "}", "\\": "\\"}.get(sym, "")
            )
            if drop > 0:
                drop, v = max(drop - len(v), 0), v[drop:]
            result.append(v)
    require(not state, "Unclosed RTF structure")
    return "".join(result)


# Ordered independent reading of signed English Annex 3A, pp. 1265–1269.
# These are short rule descriptions. An 'ex' always requires checking the
# actual product. Headnotes, the special textile letter and Art. 3.8 remain.
# Each row is (key, column 3 short reading, column 4 cap or alternative).
RULES = [
    ("0101–0106", "Wholly obtained animals of Chapter 1", None),
    ("0201–0210", "Wholly obtained materials of Chapters 1 and 2", None),
    ("0301–0309", "Wholly obtained materials of Chapter 3", None),
    ("0401–0410", "Wholly obtained materials of Chapter 4", None),
    ("ex 0406", "CTSH", 15),
    ("0501–0511", "Wholly obtained materials of Chapter 5", None),
    ("0601–0604", "Wholly obtained materials of Chapter 6", None),
    ("0701–0714", "Wholly obtained materials of Chapter 7", None),
    ("0801–0814", "Wholly obtained materials of Chapter 8", None),
    ("0901", "CTSH", 50),
    ("0902", "CTSH", 50),
    ("ex 0904–0910", "CTSH for spice mixtures", 50),
    ("1001–1008", "Wholly obtained materials of Chapter 10", None),
    ("1101–1109", "CC", 25),
    ("1201–1214", "Wholly obtained materials of Chapter 12", None),
    ("ex 1208", "CTH", 60),
    ("1301", "WO", None),
    ("1302", "Check mucilages and thickeners separately from the all-materials 65% EXW test", 35),
    ("1401–1404", "Wholly obtained materials of Chapter 14", None),
    ("ex 15", "CTH", 25),
    ("1504–1506", "Materials of any heading", None),
    ("1507", "Wholly obtained materials of heading 1201", None),
    ("1508", "CTSH by refining crude oils", 35),
    ("1509–1514", "CTSH or refining of crude oils", 35),
    ("ex 1512", "Wholly obtained vegetable materials for sunflower oil", None),
    ("1515", "Wholly obtained vegetable materials for the listed oils", None),
    ("16", "CC", 30),
    ("ex 1701", "CTSH by refining sugar", 45),
    ("2401", "WO", None),
    ("2501–2530", "CTSH", 40),
    ("27", "CTH", 25),
    ("6101–6117", "CC and applicable knitting, sewing or assembly", 40),
    ("6201–6217", "CC and applicable cutting, sewing or assembly", 40),
    ("6301–6308", "CC and applicable cutting, sewing or assembly", 50),
    ("ex 64", "Check the heading 6406 upper assembly exception", 40),
    ("6406", "CTH", 40),
    ("65", "CTH", 50),
    (
        "ex 7106, 7108, 7110",
        "CTH for unwrought precious metals",
        "Electrolytic, thermal or chemical separation",
    ),
    ("8101–8113", "CTSH", 40),
    ("8401–8487", "CTSH + Max-NOM 60%", 50),
    ("8501–8549", "CTSH + Max-NOM 60%", 50),
    ("8709", "CTSH + Max-NOM 55%", 40),
    ("8716", "CTSH + Max-NOM 40%", 60),
    ("9001–9033", "CTSH + Max-NOM 60%", 50),
]


def origin(archive):
    def text(name):
        return rtf(member(archive, name + ".rtf"))

    attachment = text("3A_Додаток_Правила")
    table = attachment.split("~")[2:46]
    chapter = clean(text("3_Правила походження"))
    require(
        "перевагу матиме текст англійською мовою" in clean(text("18_Прикінцеві положення")),
        "Language precedence",
    )
    require(
        all(
            phrase in chapter
            for phrase in (
                "65% ціни на умовах франко-завод",
                "15% ціни товару",
                "протягом 12 місяців",
                "36 місяців",
                "Стаття 3.7:",
                "Стаття 3.17:",
                "Стаття 3.21:",
                "Стаття 3.35:",
            )
        ),
        "Origin chapter",
    )
    require(
        len(table) == len(RULES) == 44
        and "20%" in clean(attachment)
        and "53 – 60" in clean(text("Додатковий лист правила походження"))
        and "Запис про тлумачення" in clean(text("Запис про тлумачення торгівля товарами")),
        "Check headnotes, side letter and interpretation",
    )
    out = []
    for i, (raw, (key, a, b)) in enumerate(zip(table, RULES), 1):
        col, description, rule, alt, empty = map(clean, raw.split("|"))
        require(
            not empty
            and re.findall("[0-9]+", col) == re.findall("[0-9]+", key)
            and col.startswith("Окремі") == key.startswith("ex "),
            (i, col, key),
        )
        if isinstance(b, int):
            require("Max-NOM" in alt and re.findall("[0-9]+", alt) == [str(b)], (i, alt))
        elif b is None:
            require(alt == "N/A", (i, alt))
        else:
            require(i == 38 and "хімічне" in alt, (i, alt))
        if i == 40:
            # The number after CTSH + Max-NOM is absent in the Ministry RTF.
            # The signed English row on p. 1268 prints 60%, as distinct from 50% in C4.
            require(rule == "CTSH + Max-NOM" and "60%" in a, (i, rule))
        if i > 40:
            require(rule == a, (i, rule))
        if a in {"CC", "CTSH", "CTH", "WO"} and i not in {20, 36, 37}:
            require(a in rule, (i, rule))
        page = 1265 + sum(i > x for x in (13, 21, 32, 40))
        out.append([key, description, rule, alt, a, b, page])
    return out


def build(root, write=False):
    paths, sources = originals(root)
    codex = legislation(paths)
    rows, labels = schedule(paths["main"])
    scopes = waiver_scopes(codex, labels)
    rules = origin(paths["main"])
    items, headings = statutory(paths, rows, labels)
    header = dict(schema=1, direction="AE-UA", entry=ENTRY, first=ENTRY, last=LAST)
    register = dict(**header, sources=sources, scopes=scopes)
    publish("ua-sources.json", register, write)
    result = dict(
        **header,
        index_sha256=BASE,
        items=items,
        psr=rules,
        headings=headings,
        source_sha256=sha((DATA / "ua-sources.json").read_bytes()),
    )
    publish("ua-checked.json.gz", result, write)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    build(args.root, args.write)
