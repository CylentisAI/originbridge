"""Reconcile the two bases, category, duration and ten annual cells of DRC Annex 2A.

Offline. Pass a directory with the pinned official publications. The independent
pypdf and PyMuPDF readers must agree, including on visible title prefixes.
The signed Finance Act table is a manual transcription of scanned pages. Older
nomenclature selectors, exceptions and mixed-use rows remain explicit.
"""
from __future__ import annotations
import argparse
import bisect
from collections import Counter
from decimal import Decimal
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import re

DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
INPUTS = {
    "CD.pdf": (
        "UAE–DR Congo CEPA · English text and annexes",
        509,
        "a560513911a15b10db58aaa47e4bf2cb5e0aa1a2debf7507f1a179dd8c7f9fb3",
        "https://www.trade.gov.ae/documents/d/guest/uae-drc_cepa_eng",
    ),
    "CD-entry": (
        "UAE Ministry of Foreign Trade · 30 October 2026 entry",
        None,
        "7098ad85781470bf52240d78aa0a71ba34e8a3bb641f6a6699c3f367034c01e9",
        "https://www.trade.gov.ae/en/UAE%20%E2%80%93%20Democratic%20Republic%20of%20the%20Congo",
    ),
    "CD-ministry": (
        "DR Congo Ministry of Foreign Trade · ratification law",
        None,
        "f02170e7fdf4892bda81eed7937706b9d6d8144347fb5a0d328d617ddf321863",
        "https://www.commerce.gouv.cd/detailsActualites.php?id=616",
    ),
    "CD-customs-focal": (
        "DGDA · tariff classification, origin and customs rulings",
        None,
        "101b8b6eda9515f16f67e4317795227948aa4ae2d77b12d6e149f6175e6b1820",
        "https://douane.gouv.cd/dgda/services/direction-du-tarif-et-des-regles-dorigine/",
    ),
    "CD-DGDA-2022": (
        "DGDA · HS 2022 tariff change",
        None,
        "d916bab51a863a33cec6a585db55ca57d21dcff608566cee0b2f95468a72f714",
        "https://douane.gouv.cd/dgda/tarif-des-droits-et-taxes-a-limportation-et-a-lexportation-aligne-sur-la-version-sh-2022/",
    ),
    "CD-lfr2026.pdf": (
        "DR Congo · amended Finance Act 26/032 of 7 August 2026",
        158,
        "8eea6caea4642c8fc2dd9e0e87acd460a6e91698071d89cb1c4642f9b8884127",
        "https://www.budget.gouv.cd/wp-content/uploads/budget2026/lfr_2026/lfr_2026_recettes.pdf",
    ),
    "CD-budget2025rect.pdf": (
        "DR Congo · amended Finance Act 25/044 of 28 June 2025",
        158,
        "f5550e6eae855c868b8e449f78f3d5b4e337df543dcff3dbf3d5fa9428066d33",
        "https://www.budget.gouv.cd/wp-content/uploads/budget2025/budget2025_rect/lf_2025_recettes.pdf",
    ),
    "CD-budget2026.pdf": (
        "DR Congo · Finance Act 25/060 of 29 December 2025, before correction",
        250,
        "6b1f0c92f07d6fda86a1e5178da3b3924e5a838e4b56e0dec1e3f953de63bd24",
        "https://www.budget.gouv.cd/wp-content/uploads/budget2026/lf_2026_recettes.pdf",
    ),
    "CD-WTO-2026.pdf": (
        "WTO · WT/TPR/S/489 · DR Congo trade policy review",
        116,
        "884adeabcb8651f95c5cceee60a3604fc5070ba09d5cffff4c5728270069e9d7",
        "https://www.wto.org/french/news_f/news_docs/S489_f.pdf",
    ),
    "CD-products": (
        "DGDA · authorisations and import prohibitions",
        None,
        "ecab97fcf6e2acbf1ba106ab54505159215e8e7c154dbb8f8e2b44ac7ddbc12a",
        "https://douane.gouv.cd/entreprises/commerce-international/produits-soumis-a-reglementation-particulieres-embargos/",
    ),
    "CD-measures": (
        "DR Congo Ministry of Foreign Trade · regional restrictions · 21 January 2026",
        None,
        "e0efdc80c16b3cade5ae00217716f7b37fb6f20f3cdae9524015b8e322074c8f",
        "https://commerce.gouv.cd/detailsActualites.php?id=584",
    ),
}
BASE_SHA = "0cf8f6bc1af837362545baf77cc8e0ab625427ce21098841b1d4f50be12f50d7"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def source(root: Path, filename: str):
    for loc in (root, root / "legal", root.parent / "partner-extension"):
        path = loc / filename
        if path.is_file():
            return path
    raise FileNotFoundError(filename)


def verify_sources(root):
    import pymupdf

    out = {}
    for name, (title, pages, digest, url) in INPUTS.items():
        path = source(root, name)
        require(sha256(path.read_bytes()).hexdigest() == digest, f"Source mismatch: {name}")
        if pages:
            with pymupdf.open(path) as doc:
                require(len(doc) == pages, name)
        item = {"title": title, "url": url, "sha256": digest, "bytes": path.stat().st_size}
        if pages:
            item["pages"] = pages

        item["retrieved"] = "2026-12-29"
        out[name] = item
    return out


# Selector, scope in the French edition (English extract), caution.
# Physical pages 35-37, signed Annex XV to amended Act 25/044. Preserve
# the exact row identifiers even when the heading has since been divided
# or the printing does not resolve unambiguously in the 2022 HS.
DOMESTIC = {
    (
        35,
        5,
    ): """09052000 Vanilla powder
12081000 Soya flour
17023010 Glucose and syrup for the pharmaceutical industry
18050000 Cocoa powder without added sugar or other sweeteners
25182000 Uncalcined, unsintered dolomite|description_conflict
25221000 Quicklime
31023010 Ammonium nitrate for agricultural use
34029011 Other surfactant preparations for local industry
39191000 Self-adhesive plastics in rolls up to 20 cm for local tape manufacture|use_restriction
48031000 Paper for hygienic paper manufacture
48191000 Corrugated paper or board cartons
72082600 Hot-rolled uncoated steel, at least 3 mm but under 4.75 mm
72082700 Hot-rolled uncoated steel, under 3 mm
72083800 Hot-rolled uncoated steel, at least 3 mm but under 4.75 mm
72083900 Hot-rolled uncoated steel, under 3 mm
72091500 Cold-rolled steel, inconsistent 3 mm boundary|description_conflict
72091600 Cold-rolled steel over 1 mm but under 3 mm
72091700 Cold-rolled steel, 0.5 mm to 1 mm
72109010 Coated or plated coiled steel for roofing sheets
75021000 Unalloyed nickel
78011000 Refined lead
78019900 Other unrefined lead in unwrought form
78020010 Lead scrap
78020020 Lead waste
79031000 Zinc dust
73079900 Other fittings in cast iron, iron or steel
76071900 Other thin aluminium sheet or strip up to 0.2 mm excluding backing""",
    (
        35,
        10,
    ): """15111000 Crude palm oil
19021100 Uncooked, unstuffed, unprepared pasta with eggs
19021900 Other uncooked, unstuffed pasta""",
    (
        36,
        10,
    ): """33061000 Dentifrices
34029020 Industrial degreasers and cleaners with specified ingredients
39233010 Bottle preforms
40111099 Other passenger car tyres, unclear rubber wording|description_conflict
40114011 Other synthetic rubber motorcycle tyres
40119991 Other synthetic rubber tyres for tractors of heading 8709
40119999 Other tyres for tractors of heading 8709
40121100 Retreaded or used passenger car tyres
40121200 Retreaded or used bus or truck tyres
40121300 Retreaded or used aircraft tyres
40121900 Other retreaded or used tyres
40122000 Other used tyres
40129000 Other rubber treads, bands and flaps
68091100 Undecorated paper- or board-faced or reinforced panels and related goods
68091900 Other boards, panels, tiles and similar articles
73170010 Spikes and nails
96190010 Sanitary towels""",
    (
        36,
        20,
    ): """0201 Fresh or chilled beef under heading 0201, frozen also mentioned
0202 Frozen beef
0203 Fresh, chilled or frozen pig meat
0204 Fresh, chilled or frozen sheep or goat meat
04072100 Poultry eggs, species text unfinished|description_conflict
31023090 Ammonium nitrate for specified mining applications
36021000 Ammonium nitrate for mining
36022000 Prepared explosives
3824 Foundry binders and other chemical industry products and preparations
48030090 Other specified household or sanitary paper
72092600 Cold-rolled steel over 1 mm but under 3 mm
72092700 Cold-rolled steel, 0.5 mm to 1 mm
7210 Plated or coated iron or non-alloy steel sheet except 72109010
72111400 Uncoated steel under 600 mm wide and at least 4.75 mm thick
72111910 Uncoated steel under 600 mm wide and under 4.75 mm thick
72142000 Specified ribbed or twisted iron or non-alloy steel bars""",
    (
        37,
        20,
    ): """72162100 L sections
7306 Other iron or steel tubes, pipes and hollow profiles except 73061100 through 73062900
73261100 Mill balls and similar articles
73261900 Other articles in this subheading""",
}
EXCEPTIONS = {"7210": ["72109010", "72109010"], "7306": ["73061100", "73062900"]}


def domestic(annex):
    selectors = {}
    book = {}
    for (page, pct), lines in DOMESTIC.items():
        for line in lines.splitlines():
            key, desc = line.split(" ", 1)
            label, _, problem = desc.partition("|")
            require(key not in selectors and re.fullmatch("[0-9]{4}(?:[0-9]{4})?", key), key)
            cut = EXCEPTIONS.get(key)
            identified = [k for k in annex if k.startswith(key) and not (cut and cut[0] <= k <= cut[1])]
            if len(key) == 4:
                require(identified, "Empty heading " + key)
            else:
                identified = [key]  # no successor assumed when absent from Annex 2A
            selectors[key] = {
                "page": page,
                "pct": pct,
                "label": label,
                "problem": problem or None,
                "except_inclusive": cut,
                "scope": "heading" if len(key) == 4 else "line",
            }
            for code in identified:
                require(code not in book, "Conflicting domestic selectors for " + code)
                book[code] = key
    match = book.keys() & annex.keys()
    require(len(selectors) == 67 and len(book) == 116 and len(match) == 100, "Finance Act coverage")
    require(sum(len(book[k]) == 8 for k in match) == 44, "Direct selector count")
    require(book["72109010"] == "72109010" and book["72109090"] == "7210", "Steel exception")
    require(all(c not in book for c in ("73061100", "73061900", "73062100", "73062900")), "Pipe exceptions")
    return selectors, book


# Layout cells and actual PDF text objects are deliberately different readers.
def extract_rows(doc):
    prev = ""
    for n in range(17, 131):
        p = doc[n - 1]
        words = p.get_text("words")
        anchors = sorted(
            ((y1 + y0) * 0.5, x0, word)
            for x0, y0, x1, y1, word, *_ in words
            if x0 < 70 and re.fullmatch(r"[0-9]{8}", word)
        )
        require(anchors, f"Missing anchors p. {n}")
        bounds = [(a[0] + b[0]) * 0.5 for a, b in zip(anchors, anchors[1:])]
        table = [[[] for i in range(16)] for _ in anchors]
        for x0, y0, _, y1, t, *_ in words:
            y = (y0 + y1) * 0.5
            i = bisect.bisect_right(bounds, y)
            if abs(y - anchors[i][0]) > 2:
                continue
            j = bisect.bisect_right([70, 169, 213, 263, 316, 363] + [403 + 39.7 * k for k in range(9)], x0)
            table[i][j].append((x0, t))
        for row, (_, _, code) in zip(table, anchors):
            cols = [" ".join(w[1] for w in sorted(items)) for items in row]
            require(cols[0] == code and code > prev, (code, prev, n))
            prev = code
            yield n, cols


def raw_rows(doc):
    for page in range(17, 131):
        cells = []

        def visit(s, _, m, *args):
            if s.strip():
                cells.append((float(m[4]), float(m[5]), " ".join(s.split())))

        doc.pages[page - 1].extract_text(visitor_text=visit)
        anchors = [(y, t) for x, y, t in cells if x < 70 and re.fullmatch(r"\d{8}", t)]
        for y, code in anchors:
            work = [t for x, yp, t in sorted(cells) if abs(yp - y) < 1.5]
            require(work[0] == code and len(work) >= 6, (page, code, work[:8]))
            yield page, [*work[:6], *" ".join(work[6:]).split()]


def title_row(row):
    i = next(i for i in range(2, 5) if row[i] in ("A", "B", "C") and row[i + 1] in ("0", "5", "10", "Exclu"))
    return [row[0], " ".join(row[1:i]).replace(" ²", "²"), *row[i:]]


def annual(category, base):
    if category == "C":
        return [base] * 10
    duration = int(category[1:])
    return [base * (duration - i) / duration if i < duration else Decimal(0) for i in range(1, 11)]


def treaty(root):
    import pypdf
    import pymupdf

    baseline = gzip.decompress((DATA / "CD.json.gz").read_bytes())
    require(sha256(baseline).hexdigest() == BASE_SHA, "Review a changed national edition explicitly")
    rows = json.loads(baseline)
    path = source(root, "CD.pdf")
    result = {}
    category = Counter()
    flags = []
    with pymupdf.open(path) as pdf, path.open("rb") as stream:
        objects = raw_rows(pypdf.PdfReader(stream))
        for (page, layout), (p, row), old in zip(extract_rows(pdf), objects, rows, strict=True):
            title = title_row(row)
            code, desc, kind, years, raw, base, *cells = title
            require(
                page == p and layout[0] == code and layout[2:] == title[2:], (page, code, "cell disagreement")
            )
            visible = "".join(layout[1].split())
            embedded = "".join(desc.split())
            require(
                visible and embedded.startswith(visible) and "\ufffd" not in desc,
                (page, code, "label mismatch"),
            )
            clipped = visible != embedded
            require(
                (kind, years) in {("A", "0"), ("A", "5"), ("B", "10"), ("C", "Exclu")}, (code, "duration")
            )
            stage = "C" if kind == "C" else kind + years
            category[stage] += 1
            require(
                len(cells) == 10 and all(re.fullmatch(r"[0-9]+\.[0-9]{2}%", s) for s in [base, *cells]), code
            )
            pct = base[:-1]
            rates = [s[:-1] for s in cells]
            if raw == "-":
                flags.append(code)
                require(pct == "0.00", code)
            else:
                require(Decimal(raw) == Decimal(pct), (code, "base disagreement"))
            require(list(map(Decimal, rates)) == annual(stage, Decimal(pct)), (code, "annual reduction"))
            require(old == [code, page, pct, stage, rates, ""], (code, "baseline mismatch"))
            result[code] = [page, desc, clipped, kind, years, raw, pct, rates]
    require(category == {"A0": 3790, "A5": 1970, "B10": 587, "C": 103}, "Category counts")
    require(flags == ["71181000", "71189000"], "Base dashes")
    require(sum(row[2] for row in result.values()) == 3857, "Changed visible PDF descriptions")
    return result


# Annex 3A, printed pp. 3A-5 to 3A-8. Each selector is a chapter or
# inclusive heading range. Preserve the 'ex' branches for product checks.
RANGES = (
    ("0101-0106", 299, "wo1"),
    ("0201-0210", 299, "wo1,2"),
    ("0301-0309", 299, "wo3"),
    ("0401-0410", 299, "wo4"),
    ("ex 0406", 299, "cheese"),
    ("0501-0511", 299, "wo5"),
    ("0601-0604", 299, "wo6"),
    ("0701-0714", 300, "wo7"),
    ("0801-0814", 300, "wo8"),
    ("0901", 300, "coffee"),
    ("0902", 300, "subheading"),
    ("ex 0904-0910", 300, "spices"),
    ("1001-1008", 300, "wo10"),
    ("1201-1207", 300, "wo12"),
    ("1209-1214", 300, "wo12"),
    ("1401-1404", 300, "wo14"),
    ("1507-1508", 300, "oil"),
    ("1510-1515", 300, "oil"),
    ("1701", 301, "sugar"),
    ("2501-2530", 301, "subheading"),
    ("6101-6117", 301, "chapter"),
    ("6201-6217", 301, "chapter"),
    ("6301-6308", 301, "chapter"),
    ("71", 301, "chapter71"),
    ("ex 7102", 301, "stones"),
    ("ex 7103", 301, "stones"),
    ("ex 7104", 301, "stones"),
    ("7106", 301, "precious"),
    ("7108", 301, "precious"),
    ("7110", 301, "precious"),
    ("8101-8113", 302, "subheading"),
    ("8401-8487", 302, "joint"),
    ("8501-8549", 302, "joint"),
    ("8709", 302, "joint"),
    ("8716", 302, "joint"),
    ("9001-9033", 302, "joint"),
)


def origin(root, annex):
    import pymupdf

    with pymupdf.open(source(root, "CD.pdf")) as doc:
        texts = {n: re.sub(r"\s+", "", doc[n - 1].get_text()).lower() for n in range(295, 303)}
    for n, markers in {
        295: ["2022", "alternativeproduct", "non-originating"],
        296: ["QVC", "Ex-Works", "firstascertainableprice"],
        297: ["freight,insurance,packing", "28-38", "ChemicalReaction"],
        298: ["IsomerSeparation", "SeparationProhibition"],
        299: ["SpecialTolerance", "20%", "CheeseandCurd"],
        300: ["Mixtureofspices", "refiningcrudeoils"],
        301: ["QVC30%", "Unwrought", "CTSH"],
        302: ["CTSH+QVC25%", "QVC35%", "preciousmetals"],
    }.items():
        for marker in markers:
            require(marker.lower() in texts[n], (n, marker))
    heading_map = {}
    used = set()
    for code in annex:
        h = code[:4]
        if h in heading_map:
            continue
        hits = []
        for key, page, route in RANGES:
            bounds = key.removeprefix("ex ").split("-")
            if bounds[0] <= h[: len(bounds[0])] <= bounds[-1]:
                require(all(k in texts[page] for k in bounds), (key, page))
                hits.append(key)
                used.add(key)
        require(len(hits) <= 1 or (len(hits) == 2 and (h == "0406" or h.startswith("71"))), h)
        heading_map[h] = hits or ["3.4"]
    # Annex 2A p.26 jumps from 0814 to 0902. A PSR for coffee exists
    # separately. It supplies no code, duty or proof of market access.
    require({s for s, _, _ in RANGES} - used == {"0901"}, "Unused PSR")
    require("0901" in texts[300] and "roasting" in texts[300], "Coffee row")
    heading_map["0901"] = ["0901"]
    require(
        heading_map["1208"] == ["3.4"] and heading_map["0406"] == ["0401-0410", "ex 0406"], "PSR boundaries"
    )
    return heading_map


def build(root):
    sources = verify_sources(root)
    annex = treaty(root)
    selectors, book = domestic(annex)
    rule_map = origin(root, annex)
    meta = {"schema": 1, "direction": "AE-CD", "hs": 2022, "annex_sha256": BASE_SHA}
    registry = {
        **meta,
        "sources": sources,
        "selectors": selectors,
        "rules": {k: {"page": p, "route": r} for k, p, r in (*RANGES, ("3.4", 278, "general"))},
    }
    data = {**meta, "annex": annex, "national": book, "rules": rule_map}
    return {"cd-sources.json": registry, "cd-checked.json.gz": data}


def save(data, verify):
    for name, payload in data.items():
        path = DATA / name
        zipped = name.endswith(".gz")
        options = {"separators": (",", ":")} if zipped else {"indent": 2}
        encoded = (json.dumps(payload, sort_keys=True, ensure_ascii=False, **options) + "\n").encode()
        if verify:
            actual = path.read_bytes()
            require((gzip.decompress(actual) if zipped else actual) == encoded, f"Release mismatch {name}")
        elif zipped:
            out = io.BytesIO()
            with gzip.GzipFile(filename="", fileobj=out, mode="wb", mtime=0) as f:
                f.write(encoded)
            path.write_bytes(out.getvalue())
        else:
            path.write_bytes(encoded)
        print(name, sha256(encoded).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--verify", action="store_true")
    opts = parser.parse_args()
    save(build(opts.source), opts.verify)


if __name__ == "__main__":
    main()
