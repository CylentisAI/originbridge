"""Build Indonesia's ordinary-duty and classification evidence from local originals.

python tools/build_indonesia_law.py EVIDENCE_ROOT [--write]
PyMuPDF, beautifulsoup4 and the optical review archive are required only for
this offline build. The installed service does no PDF parsing or networking.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from decimal import Decimal
import gzip
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

import fitz
from bs4 import BeautifulSoup

from authority_source import DATA, clean, publish, require, sha


LAST = "2026-12-29"
SCHEDULE = "bee9635f055354fe500e387a1461ab05252a9604c693590a7d2b574b784172d7"
STAGING = "ff91ae1ffd16bf5e20ab9017dcdf71397e783289f402c32a414ded15f52891de"
CUSTOMS = "cc5729b80cec5882709b62339686ca3b12fee67a586b56991ce775496c0a5863"
OPTICAL = "c30d97c146fd49e37238b1b101dd36a9d631a6ca2f26fb8ad956a67d750fdb8d"
VISUAL = "30fdeaae7c5fdf72dd23fde44c0869e1d00635854baacdfe72cb856b2df4aa6b"
CATALOGUE = "b8be71645da24ed4f7f76b7a0a69fa27b2cf94cf8e8038b6a2f04788f1b25459"
EDITION = "id-law-v1.json.gz"
REGISTER = "id-law-sources.json"
IDENTIFIERS = 11414
CHAPTERS = sorted(set(range(1, 98)) - {77})
ROUTE = "AE to ID"
DATES = {
    "pmk26": ("01 Apr 2022", "2022-04-01"),
    "pmk10": ("15 Feb 2024", "2024-02-15"),
    "pmk62": ("15 Sep 2025", "2025-09-15"),
    "pmk50": ("28 Jul 2026", "2026-07-28"),
    "pmk68": ("09 Okt 2026", "2026-10-09"),
    "labels": ("01 Des 2026", "2026-12-01"),
}
PINS = {
    "pmk26": ("bm2022", "PMK 26/PMK.010/2022 · General duties, classification and national provisions"),
    "pmk10": ("bm2024", "PMK 10/2024 · Conditional electric vehicle imports"),
    "pmk62": ("bm2025", "PMK 62/2025 · Amended tariff and translations"),
    "pmk50": ("pmk50", "PMK 50/2026 · Chapter 98 and restated classification"),
    "pmk68": ("pmk68", "PMK 68/2026 · Temporary ordinary duty"),
    "pmk87": ("pmk87", "PMK 87/2023 · UAE concession and annual columns"),
    "pmk88": ("pmk88", "PMK 88/2023 · Origin criteria and procedures"),
    "treaty": ("treaty", "UAE–Indonesia CEPA · Signed text, Chapter 3"),
}


def encoded(data):
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def baseline(name, digest):
    raw = (DATA / name).read_bytes()
    if name.endswith(".gz"):
        raw = gzip.decompress(raw)
    require(sha(raw) == digest, name)
    return json.loads(raw)


def sources(root, staging):
    research = root / "research"
    earlier = research / "commerce" / "id-jo"
    archive = root / "partner-id3"
    registry = {}
    paths = {}

    def add(key, path, title, host, previous=None):
        receipt = json.loads(path.with_suffix(path.suffix + ".json").read_bytes())
        url = receipt["url"]
        parts = urlsplit(url)
        require(
            parts.scheme == "https" and parts.hostname == host and not parts.username and not parts.fragment,
            path.name,
        )
        digest = sha(path.read_bytes())
        accessed = receipt.get("checked") or receipt.get("accessed") or receipt.get("date")
        require(receipt["status"] == 200 and digest == receipt["sha256"] and accessed[:10] == LAST, path.name)
        if previous:
            require(
                previous["sha256"] == digest and previous["url"] == url and previous["file"] == path.name,
                path.name,
            )
        pages = []
        if path.suffix == ".pdf":
            with fitz.open(path) as doc:
                pages = [1, len(doc)]
        registry[key] = {
            "file": path.name,
            "url": url,
            "sha256": digest,
            "retrieved": LAST,
            "title": "Indonesia · " + title,
            "pages": pages,
            "size": path.stat().st_size,
        }
        paths[key] = path

    ministry = "jdih.kemenkeu.go.id"
    for key, (edition, title) in PINS.items():
        earlier_entry = staging["sources"][edition]
        folder = research if key in ("pmk87", "pmk88", "treaty") else earlier
        add(
            key,
            folder / earlier_entry["file"],
            title,
            "www.trade.gov.ae" if key == "treaty" else ministry,
            earlier_entry,
        )

    add(
        "labels",
        archive / "pmk83-full.pdf",
        "PMK 83/2026 · Indonesian codes and descriptions only (columns 1–4)",
        ministry,
    )
    for key, (text, _) in DATES.items():
        path = archive / "pmk83.html" if key == "labels" else paths[key].with_suffix(".html")
        add(key + "_date", path, registry[key]["title"].split(" · ")[1] + " · Effective date", ministry)
        page = BeautifulSoup(path.read_bytes(), "html.parser")
        require("Tanggal Berlaku " + text in clean(page.get_text(" ", strip=True)), key)
        require(urlsplit(registry[key]["url"]).path in {a.get("href") for a in page.select("a[href]")}, key)

    add(
        "notice",
        archive / "minister-mro.html",
        "Economic Affairs Ministry · Aircraft parts and LPG schemes",
        "ekon.go.id",
    )
    add("btki", earlier / "id-btki.html", "Customs · BTKI chapter index", "www.beacukai.go.id")
    links = {
        a["href"].replace("http://", "https://", 1)
        for a in BeautifulSoup(paths["btki"].read_bytes(), "html.parser").select("a[href]")
    }
    for number in CHAPTERS:
        key = f"chapter{number:02}"
        add(
            key,
            archive / f"chapter-{number:02}.pdf",
            f"Customs · BTKI Chapter {number:02}",
            "repository.beacukai.go.id",
        )
        require(registry[key]["url"] in links, key)

    require(
        sha(encoded(registry)) == CATALOGUE,
        ("Unexpected government files or retrieval metadata", sha(encoded(registry))),
    )
    return registry, paths


def tariff_index(staging):
    records = baseline("ID.json.gz", SCHEDULE)
    exact = {}
    leads = set()
    for code, page, _, _, series, kind in records:
        if kind == "locator":
            leads.add(code)
            continue
        require(re.fullmatch(r"[0-9]{8}", code) and code not in exact, (code, page))
        if kind in {"quota", "split"}:
            require(not series, code)
        else:
            require(len(series) == 11, code)
            if "MFN" in series:
                require(series == ["MFN"] * 11, code)
            else:
                require(all(re.fullmatch(r"[0-9]{1,3}(?:\.[0-9])?", v) for v in series), code)
                require(sorted(series, key=Decimal, reverse=True) == series, code)
        exact[code] = (page, series, kind)
    require(
        len(records) == 11477
        and len(exact) == IDENTIFIERS
        and len(leads) == 63
        and not leads.intersection(exact),
        "IUAE identifiers",
    )
    require(sum(len(v[1]) for v in exact.values()) == 124289, "IUAE annual coverage")
    require(len(staging["lines"]) == 24 and all(c in exact for c in staging["lines"]), "Reviewed controls")
    return exact


def printed(text):
    if re.fullmatch(r"(?:0|[1-9][0-9]{0,2})[.,][0-9]{2}%", text):
        return int(re.sub(r"[^0-9]", "", text))
    return None


def ordinary(archive, codes):
    """Join by printed order, row ID and code. Treat conflicts as manual work."""
    expected = archive / "mfn-visual.json"
    require(sha(expected.read_bytes()) == VISUAL, "PMK 26 visual checks")
    visual = json.loads(expected.read_bytes())
    require(len(visual) == 1001 and len(set(v[0] for v in visual)) == 1001, "Visual register")
    by_serial = {n: (code, page, value) for n, code, page, value in visual}
    files = [archive / "mfn-scan" / f"{n}.json" for n in range(230, 665)]
    require(sha(b"".join(p.read_bytes() for p in files)) == OPTICAL, "PMK 26 optical archive")
    rows = []
    for file in files:
        page = int(file.stem)
        prior = 0
        for seq, hs, rate in json.loads(file.read_bytes()):
            require(len(seq) == len(hs) == 7 and len(rate) == 9, page)
            require(seq[1] > prior and seq[2] < hs[0] < hs[2] < rate[0], (page, seq[1]))
            require(abs((rate[1] + rate[3] - seq[1] - seq[3]) / 2) < (23 if page == 230 else 15), page)
            prior = seq[1]
            rows.append((page, seq, hs, rate))
    require(len(rows) == 11423, "Unexpected Annex III continuation")
    result = {}
    punctuated = []
    misread = []
    for serial, (code, (page, seq, hs, rate)) in enumerate(zip(codes, rows), 1):
        require(
            re.sub(r"[,.]", "", hs[5]) == code
            and re.fullmatch(r"[0-9]{4}[.,][0-9]{2}[.,][0-9]{2}\.?", hs[5]),
            (serial, code, hs[5]),
        )
        if hs[5] != f"{code[:4]}.{code[4:6]}.{code[6:]}":
            punctuated.append(serial)
        if seq[5] != str(serial):
            misread.append(serial)
        require(str(serial) in (re.sub(r"\D", "", seq[4]), re.sub(r"\D", "", seq[5])), (serial, seq))
        a, b, c = (printed(rate[i]) for i in (4, 5, 7))
        reread = a is None or a != b or a != c or rate[6] < 0.96
        if reread:
            reviewed = by_serial.pop(serial, None)
            require(reviewed and reviewed[:2] == (code, page), (code, serial))
            amount = reviewed[2]
            # Visual readings also need a machine corroboration. A few short
            # or otherwise clear cells contain an extra mark or trailing space.
            require(
                (isinstance(amount, int) and not isinstance(amount, bool) and amount in (a, b, c))
                or (
                    isinstance(amount, str)
                    and amount == rate[5]
                    and re.fullmatch(r"Rp\. (?:[0-9]{3}|[0-9]{2}\.[0-9]{3}),-/(?:kg|liter|menit)", amount)
                ),
                (code, rate),
            )
        else:
            amount = a
        result[code] = (page, amount, reread)
    # Independently re-opened against the images. All eight digits agree.
    require(punctuated == [371, 1101, 1320, 1918, 4702, 5738, 6142, 7240, 8478, 9523, 10877], punctuated)
    require(misread == [2952, 6243, 6426, 7024, 7122, 7521], misread)
    require(not by_serial and len(result) == IDENTIFIERS, "Unbound PMK 26 observations")
    require(all(cell[2][5].startswith("98") for cell in rows[IDENTIFIERS:]), "Chapter 98 boundary")
    require(sum(isinstance(v[1], str) for v in result.values()) == 30, "Specific rates")
    return result


def depth(value):
    return re.match(r"^(?:-\s*)*", value).group().count("-")


def labels83(doc):
    """Read columns 1 to 4 only. Column 5 starts at x=388.8 on every page."""
    require(len(doc) == 689 and "NOMOR 83 TAHUN 2026" in clean(doc[0].get_text()), "Nomenclature PDF")
    for page in range(7, len(doc) + 1):
        p = doc[page - 1]
        grid = sorted(
            set(
                y
                for item in p.get_cdrawings()
                for x, y, xx, yy in [item["rect"]]
                if 75 < x < 79 and yy - y < 1 and xx - x > 27 and y > (315 if page == 7 else 117)
            )
        )
        require(len(grid) >= 2, (page, grid))
        rows = [["", "", "", ""] for _ in grid[:-1]]
        for block in p.get_text("dict", clip=fitz.Rect(72, grid[0] - 1, 388, grid[-1] + 1))["blocks"]:
            for line in block.get("lines", []):
                x, y, _, y2 = line["bbox"]
                t = clean("".join(span["text"] for span in line["spans"]))
                if not t:
                    continue
                ri = bisect_right(grid, (y + y2) * 0.5) - 1
                j = bisect_right([110.4, 161.5, 274.8], x)
                require(0 <= ri < len(rows), (page, line["bbox"], t))
                rows[ri][j] = clean(rows[ri][j] + " " + t)
        for row in rows:
            yield page, *row


def join_continuations(rows):
    merged = []
    for page, serial, code, local, en in rows:
        if not code and not depth(en or local) and not en.startswith("SUB-CHAPTER"):
            require(merged and page == merged[-1][0][-1] + 1 and not serial, (page, serial, code))
            last = merged[-1]
            last[0].append(page)
            last[3] = clean(last[3] + " " + local)
            last[4] = clean(last[4] + " " + en)
        else:
            merged.append([[page], serial, code, local, en])
    require(sum(len(row[0]) > 1 for row in merged) == 152, "Unresolved page boundaries")
    return merged


def customs_rows(paths):
    """The first 15 Customs chapters are scans. Their text is not substituted."""
    for chapter in range(16, 98):
        if chapter == 77:
            continue
        with fitz.open(paths[f"chapter{chapter:02}"]) as document:
            for page, sheet in enumerate(document, 1):
                codes, english, bahasa = [], [], []
                for block in sheet.get_text("dict")["blocks"]:
                    for line in block.get("lines", []):
                        for span in line["spans"]:
                            x, y = span["bbox"][:2]
                            value = clean(span["text"])
                            if value and 86 < y < 563:
                                col = codes if x < 110 else english if x >= 419 else bahasa
                                col.append((round(y, 1), value))
                for y, code in codes:
                    if not re.fullmatch(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}", code):
                        continue
                    bottom = min((y2 for y2, _ in codes if y2 > y + 3), default=570)

                    def fragment(segments):
                        parts = []
                        for y2, text in segments:
                            if y - 2 <= y2 < bottom - 2:
                                if parts and text.startswith("- ") and y2 > y + 3:
                                    break
                                parts.append(text)
                        return " ".join(parts)

                    yield chapter, page, code, fragment(bahasa), fragment(english)


def normal(text):
    return re.sub(r"\s", "", text.replace("‐", "-").replace("–", "-").replace("’", "'")).lower()


def nomenclature(paths, codes, revised):
    with fitz.open(paths["labels"]) as doc:
        return verified_tree(join_continuations(labels83(doc)), customs_rows(paths), codes, revised)


def verified_tree(rows, customs, codes, revised):
    order = list(codes)
    stack = []
    tree = []
    nodes = {}
    leaves = {}
    for pages, serial, key, local, en in rows:
        if en.startswith("SUB-CHAPTER"):
            require(not serial and not key, pages)
            stack = []
            continue
        level = depth(en)
        code = key.replace(".", "")
        stack = stack[:level]
        require(len(stack) == level == depth(local) and local and en, (pages, key))
        if code:
            require(len(code) in (4, 6, 8) and code.isascii() and code.isdigit() and code not in nodes, key)
            nodes[code] = len(tree)
        if serial:
            require(serial == str(len(leaves) + 1) and order[len(leaves)] == code, (serial, code))
            require(all(code.startswith(tree[k][1]) for k in stack), code)
            leaves[code] = [len(tree), None]
        else:
            require(len(code) < 8, key)
        require(not stack or len(tree[stack[-1]][1]) < 8, key)
        tree.append([stack[-1] if stack else None, code, local, en, pages])
        stack.append(len(tree) - 1)
    require(
        len(tree) == 16726 and len(leaves) == IDENTIFIERS and revised <= nodes.keys(),
        "Incomplete nomenclature",
    )
    # Double check all searchable Customs chapters. The 2025 translation
    # amendment covers 17 of the old Indonesian leaf text differences here.
    # Two spelling/continuation differences were separately re-opened against
    # PMK 26 pages 470 and 570. Neither changes the English description.
    vector = []
    differences = set()
    for chapter, page, raw, local, en in customs:
        code = raw.replace(".", "")
        require(int(code[:2]) == chapter and code in leaves, raw)
        leaf = tree[nodes[code]]
        require(normal(leaf[3]) == normal(en), (code, en))
        if normal(leaf[2]) != normal(local):
            differences.add(code)
        vector.append(code)
        leaves[code][1] = page
    require(vector == [k for k in codes if k >= "16"] and len(vector) == 10090, "Customs chapters")
    require(
        differences == ({c for c in revised if len(c) == 8 and c >= "16"} | {"72121094", "85121000"}),
        differences,
    )
    return tree, leaves


def annex(doc, number, sections=None):
    pages = sections or (range(46, 411) if number == 50 else range(77, 262))
    columns = (121.8, 190, 332, 464) if number == 50 else (123.5, 180.5, 331.5, 482)
    for page in pages:
        fields = defaultdict(lambda: [""] * 5)
        raw = []
        for block in doc[page - 1].get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                t = clean("".join(span["text"] for span in line["spans"]))
                if t:
                    raw.append((round(line["bbox"][0], 1), round(line["bbox"][1], 1), t))
        start = next(i for i, r in enumerate(raw) if r[2] == "(5)")
        for x, y, t in raw[start + 1 :]:
            if y < raw[start][1] + 3:
                continue
            column = bisect_right(columns, x)
            fields[y][column] = clean(fields[y][column] + " " + t)
        for _, group in sorted(fields.items()):
            if group[0]:
                yield page, group[0], group[1].replace(".", ""), group[4]


def provisions(doc, number, codes):
    by_code = {}
    rates = {}
    for page, serial, code, cell in annex(doc, number):
        if int(serial) > IDENTIFIERS:
            require(code.startswith("98") and int(serial) == IDENTIFIERS + 1, number)
            break
        require(serial == str(len(by_code) + 1) and code not in by_code, (number, serial, code))
        by_code[code] = page
        if cell != "Tetap":
            require(cell == "0.00%" and number == 62 and page == 223, (code, cell, page))
            rates[code] = 0
    require(list(by_code) == list(codes), (number, "identifier alignment"))
    return by_code, rates


def revised_labels(doc):
    text = clean(doc[5].get_text()).split("3. Terjemahan")[-1].split("sebagaimana")[0]
    entries = {
        item.replace(".", "") for item in re.findall(r"\b(?:\d{2}\.|\d{4}\.)\d{2}(?:\.\d{2})?\b", text)
    }
    require(Counter(map(len, entries)) == {4: 14, 6: 11, 8: 19}, "2025 description amendment")
    return entries


def lines_in(document, page, initial, final):
    text = clean(document[page - 1].get_text())
    require(initial in text and final in text, page)
    chunk = text[text.index(initial) : text.index(final) + len(final)]
    return [k.replace(".", "") for k in re.findall(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}", chunk)]


# PMK 26 Annex III, Chapter 98. Each space advances one printed serial.
# A slash denotes two references in one row. Do not collapse repeated codes.

SHIP = {
    665: (11437, "72164090 72165019 72165099 72224010"),
    666: (
        11441,
        "72141011 72221100 72221900 73061110 73160000 73043920 73044900 73045990 73072110 73072190 73072210",
    ),
    667: (
        11452,
        "73072290 73072310 73072390 73072910 73072990 73158100 73158200 73269099 73269099 74112100 74112200 76090000 76042910",
    ),
    668: (
        11465,
        "76042990 76042990 76061110 76061235 76061239 76081000 76082000 76109099 76109099 84041019 84178010 84243000 84834020 84842000 84871000",
    ),
    669: (
        11480,
        "84081020 84081030 84099959 84099969 84145930 84145950 84148049 84194010 84195092 84198110 84198110 84212119 84212391 84212960/84212990 84212960/84212990",
    ),
    670: (
        11495,
        "84212960/84212990 84261100 84261990 84263000 84798969 84798969 84798969 84798970 84798970 84811011 84812011 84818061 84818062 84818062 84818063",
    ),
    671: (
        11510,
        "84818073 84818074 85143290/85143990 85185010 85371019 85437090 85014019 85014029 85015119 85015219 85015229",
    ),
    672: (
        11521,
        "85016110 85016120 85016210 85016220 85016300 85016400 85021100 85021210 85021220 85311020 85318019 85318090 85318090 90158090 90200090 90141000 90148011",
    ),
    673: (11538, "90148011 90148011 90148019 90148019 90148019 90148090 90328100 90328939 39269099 40169959"),
}


def references(text):
    return [s.replace(".", "") for s in re.findall(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}", text)]


def aircraft_and_gas(doc):
    """Read each numbered special entry across any page continuation."""
    groups = []
    active = None
    for page in range(414, 432):
        first = False
        for block in doc[page - 1].get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                text = clean("".join(span["text"] for span in line["spans"]))
                if not text:
                    continue
                x = line["bbox"][0]
                if not first:
                    first = text == "(5)"
                    continue
                if x < 120 and text.isdigit():
                    active = [int(text), set(), [], [], [], []]
                    groups.append(active)
                if 120 <= x < 190 and re.fullmatch(r"9[89]\.\d\d", text):
                    active = None
                if active is not None and x >= 120:
                    active[1].add(page)
                    active[2 if x < 190 else 3 if x < 332 else 4 if x < 464 else 5].append(text)
    for serial, pages, code, local, en, rate in groups:
        if 11548 <= serial <= 11697:
            values = references(" ".join(en))
            require(values and values == references(" ".join(local)), (serial, values))
            require("".join(rate) == "0.00%" and len(code) == 1, serial)
            yield serial, sorted(pages), code[0].replace(".", ""), values


def exceptions(paths, codes, customs):
    special = {}
    with fitz.open(paths["pmk50"]) as amended, fitz.open(paths["pmk26"]) as base:
        same = {}
        for page, key, code, cell in annex(amended, 50, range(410, 415)):
            n = int(key)
            if 11415 <= n <= 11547:
                require(cell == "Tetap" and code.startswith("98"), code)
                same[n] = (code, page)
        require(list(same) == list(range(11415, 11548)), "Chapter 98 series")
        # Direct eight-digit references only. Heading-level motor vehicle
        # conditions are explained separately. This does not classify a kit.
        for n, code in [(11428, "87060022"), (11429, "87060023")]:
            require(code in references(clean(base[664].get_text())), code)
            special[str(n)] = ["chassis", same[n][0], [665], same[n][1], [code]]
        for page, (first, items) in SHIP.items():
            text = re.sub(r"\D", "", base[page - 1].get_text())
            for serial, items_in_row in enumerate(items.split(), first):
                refs = items_in_row.split("/")
                require(all(c in text and c in codes for c in refs), (page, serial))
                require(str(serial) not in special, serial)
                special[str(serial)] = ["ship", same[serial][0], [page], same[serial][1], refs]
        require([int(k) for k in special][2:] == list(range(11437, 11548)), "Ship articles")
        for n, pages, code, items in aircraft_and_gas(amended):
            require(all(c in codes for c in items) and code.startswith("98") and len(code) == 8, (n, code))
            require(str(n) not in special, n)
            special[str(n)] = ["lpg" if n >= 11696 else "mro", code, pages, None, items]
        require(len(special) == 263 and list(special)[-1] == "11697", "Special articles")
        for category, n, distinct in [("ship", 115, 98), ("mro", 311, 311), ("lpg", 2, 2), ("chassis", 2, 2)]:
            linked = [c for tag, _, _, _, items in special.values() if tag == category for c in items]
            require(len(linked) == n and len(set(linked)) == distinct, (category, len(linked)))
        require(special["11696"][4] == ["27111200"] and special["11697"][4] == ["27111300"], "LPG reference")
        require("selama 6 (enam) bulan" in clean(amended[2].get_text()), "LPG sunset")
    with fitz.open(paths["pmk10"]) as first, fitz.open(paths["pmk62"]) as second:
        ev = lines_in(first, 3, "8703.80.17", "8703.80.99")
        require(len(ev) == 6 and ev == lines_in(second, 4, "8703.80.17", "8703.80.99"), "EV")
        for page in (first[2], second[3]):
            t = clean(page.get_text())
            require("0% (nol persen)" in t and "31 Desember 2025" in t, "EV sunset")
    with fitz.open(paths["pmk68"]) as temp:
        resin = lines_in(temp, 3, "3901.10.12", "3902.30.30")
        require(resin == customs["temporary"] and "6 (enam) bulan" in clean(temp[2].get_text()), "Plastics")
    require(set(ev + resin) <= codes.keys(), "Special cases")
    return special, ev, resin


def verify_schedule(codes, base, pages50, staging):
    for serial, (code, (page, series, _)) in enumerate(codes.items(), 1):
        if code not in staging["lines"]:
            continue
        row = staging["lines"][code]
        rate = row["ordinary_2022"]
        require(row["serial"] == serial and row["locator"] == page and row["periods"] == series, code)
        require(rate["page"] == base[code][0] and rate["pmk50_page"] == pages50[code], code)
        require(Decimal(rate["printed_pct"]) * 100 == base[code][1], code)
        require(not row["rule_verified"] and not row["calculation_supported"], code)

    # Independently reopened PMK 87 scans where an early treaty rate exceeds
    # ordinary duty, and all three telecom rows affected by the 2025 change.
    higher = {
        c
        for c, (_, series, _) in codes.items()
        if series and series[0] != "MFN" and Decimal(series[0]) * 100 > base[c][1]
    }
    require(higher == {"38229090", "84041020", "84191910"}, higher)
    for code, source, rate in (
        ("38229090", 142, "8 6 4 2 0 0 0 0 0 0 0"),
        ("84041020", 316, "5.1 4.3 3.4 2.6 1.7 0.9 0 0 0 0 0"),
        ("84191910", 330, "5.4 4.8 4.2 3.6 3 2.4 1.8 1.2 0.6 0 0"),
        ("85176210", 389, "9 8 7 6 5 4 3 2 1 0 0"),
        ("85176249", 389, "9 8 7 6 5 4 3 2 1 0 0"),
        ("85176269", 389, "8 6 4 2 0 0 0 0 0 0 0"),
    ):
        page, series, _ = codes[code]
        require(page == source and list(map(Decimal, series)) == list(map(Decimal, rate.split())), code)
    require(all(codes[c][1] == ["MFN"] * 11 for c in codes if isinstance(base[c][1], str)), "Specific duty")


def build(root):
    staging = baseline("id-staging.json", STAGING)
    customs = baseline("id-customs-v1.json", CUSTOMS)
    registry, paths = sources(root, staging)
    codes = tariff_index(staging)
    base = ordinary(root / "partner-id3", codes)
    with fitz.open(paths["pmk50"]) as third, fitz.open(paths["pmk62"]) as second:
        pages50, changes = provisions(third, 50, codes)
        require(not changes, "Only Chapter 98 amended in PMK 50")
        pages62, rates = provisions(second, 62, codes)
        require(
            set(rates) == {"85176210", "85176249", "85176269"}
            and all(base[k][:2] == (573, 1000) for k in rates),
            "PMK 62 changes",
        )
        revised = revised_labels(second)
    verify_schedule(codes, base, pages50, staging)
    special, ev, resin = exceptions(paths, codes, customs)
    tree, leaves = nomenclature(paths, codes, revised)
    # Amounts are hundredths of a percentage point or a printed unit charge.
    rows = [[code, *base[code], pages62[code], pages50[code], *leaves[code]] for code in codes]
    data = {
        "schema": 1,
        "direction": ROUTE,
        "checked": LAST,
        "starts": {k: v[1] for k, v in DATES.items()},
        "registry_sha256": CATALOGUE,
        "schedule_sha256": SCHEDULE,
        "customs_sha256": CUSTOMS,
        "staging_sha256": STAGING,
        "optical_sha256": OPTICAL,
        "visual_sha256": VISUAL,
        "rows": rows,
        "hierarchy": tree,
        "revised_labels": sorted(revised),
        "changed_duty": rates,
        "vehicle": ev,
        "temporary": resin,
        "special": special,
    }
    return registry, data


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("--write", action="store_true", help="Write the two new ID files after all checks.")
    args = cli.parse_args()
    registry, data = build(args.root)
    publish(REGISTER, registry, args.write)
    publish(EDITION, data, args.write)


if __name__ == "__main__":
    main()
