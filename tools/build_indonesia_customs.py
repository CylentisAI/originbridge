"""Build the reference-only Indonesian customs supplement offline.

The legal text and values were read from the ministry scans. The optical
readings are a second check. They cannot move a row, invent a value or
select an alternative for a shipment. See docs/indonesia-customs.md.
"""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re

PARTNERS = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
FILENAME = "id-customs-v1.json"
ARCHIVE_DATE = "2026-12-29"
PERIODS = [str(i) for i in range(2023, 2033)] + ["2033+"]
TRADE_ROOT = "https://ftasupportcenter.kemendag.go.id/cfind/source/files/iuae/"
FINANCE = "https://jdih.kemenkeu.go.id/api/download/"
SCHEDULE_HASH = "c12e0bdec9a059f38896fd88ecd8489a4f112a1f3b63d45d69bd33e64bb80c04"

# The third item refers to pages in the retrieved file, including appendices.
# HTML sources have no PDF page. The two existing core files are cross-checked
# with the shared source register at build and read time.
SOURCES = {
    "schedule": ("ID.pdf", "Indonesia · PMK 87/2023", 498, SCHEDULE_HASH,
        FINANCE + "4c80abfe-9780-4cc5-a8ad-631b880a7187/2023pmkeuangan087.pdf"),
    "origin": ("ID-Rules.pdf", "Indonesia · PMK 88/2023", 41,
        "1fed6b23de1505d9ddfc1cb08c22e0420de07b01dda7dff3595a3fbc1782440f",
        FINANCE + "2e1419b5-2419-4629-a7d8-47900e7c065a/2023pmkeuangan088.pdf"),
    "filing": ("pmk35.pdf", "Indonesia · PMK 35/2023 · Origin document filing", 16,
        "e0a8583ff0271969721142083de89ff6af6ff312dddbb0a67a5adb1a3807c166",
        FINANCE + "b5462fd0-fd59-4244-b752-fa4ce471370e/2023pmkeuangan035.pdf"),
    "trade": ("permendag29.pdf", "Indonesia · Permendag 29/2023 · Trade ministry quotas", 13,
        "3d888fc350b32e3f321600e8c375f2b86c20600d6bb2df8a73a82eb6025c1690",
        TRADE_ROOT + "permendag-no.-29-tahun-2023-tentang-penerapan-trq-iuae-cepa.pdf"),
    "industry": ("permenperin22.pdf", "Indonesia · Permenperin 22/2023 · Plastics quotas", 26,
        "0a79075233b848f3231c24fb452b9f7867759b9e0ee5b4bbe661d1a9ee53658f",
        TRADE_ROOT + "permenperin-no.-22-tahun-2023-tentang-pemanfaatan-trq-iuae-cepa.pdf"),
    "temporary": ("id-pmk-68-tahun-2026.pdf", "Indonesia · PMK 68/2026 · Temporary ordinary duty", 4,
        "5a60d7b21f8ee936a675b1a6e97e589bda321d9cf9ab1b6eb5a684a50d6c69e7",
        FINANCE + "ad3eaf94-d53c-46c7-98c4-dddd0cc4c2d6/2026pmkeuangan068.pdf"),
    "effective": ("id-pmk-68-tahun-2026.html", "Indonesia · PMK 68/2026 · Effective date", None,
        "2f382c19d4f99c4f0f06ef1862399fbcb253f1c2ecbbab9c0c00d879b9816821",
        "https://jdih.kemenkeu.go.id/dok/pmk-68-tahun-2026"),
    "kadi": ("kadi-pp.html", "Indonesia · KADI · PP copolymer investigation", None,
        "147b81879213a22e8494da2250ddf8ffe9ae0ed3b7b9f8e6b82846aa8e49f9b5",
        "https://kadi.kemendag.go.id/penyelidikan-berjalan/ppcopolymer"),
    "consultation": ("jcm-20260808.html", "Indonesia · Trade ministry · Implementation talks, 8 Aug 2026", None,
        "3d7909ecddd81dcbc65952e0ce0270aa455608b387a4f26ad02a258c4c23b871",
        "https://www.kemendag.go.id/index.php/berita/siaran-pers/"
        "bertemu-menteri-perdagangan-uea-mendag-busan-bahas-optimalisasi-pemanfaatan-iuae-cepa"),
}

# Each vector is a visual transcription of all eleven columns. Repeated cells
# are expressed explicitly to avoid inferring zeroes or extrapolating a trend.
VECTORS = {
    "zero": (0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    "4": (4, 3, 2, 1, 0, 0, 0, 0, 0, 0, 0),
    "4.3": (4.3, 3.6, 2.9, 2.1, 1.4, 0.7, 0, 0, 0, 0, 0),
    "4.8": (4.8, 3.6, 2.4, 1.2, 0, 0, 0, 0, 0, 0, 0),
    "5": (5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 3.5),
    "6": (6, 4.5, 3, 1.5, 0, 0, 0, 0, 0, 0, 0),
    "8": (8, 6, 4, 2, 0, 0, 0, 0, 0, 0, 0),
    "12.9": (12.9, 10.7, 8.6, 6.4, 4.3, 2.1, 0, 0, 0, 0, 0),
}

# Short decision cues only. Product scope includes all parent descriptions.
OTHER = ("Remaining goods under this entry", "السلع الأخرى ضمن هذا البند")
ELECTRIC = ("Electrically powered", "يعمل بالكهرباء")
NON_ELECTRIC = ("Without electric power", "لا يعمل بالكهرباء")
FORMING = ("Machine for bending, folding, straightening or flattening", "آلة للثني أو الطي أو التقويم أو التسطيح")
NON_ELECTRIC_FORMING = ("Non-electric machine for bending, folding, straightening or flattening",
          "آلة غير كهربائية للثني أو الطي أو التقويم أو التسطيح")
REAGENTS = ("Plastic plates, sheets, film, foil or strip carrying diagnostic or lab reagents. Excludes immunological products.",
            "ألواح أو صفائح أو أغشية أو رقائق أو أشرطة بلاستيكية مشبعة أو مطلية بكواشف تشخيصية أو مخبرية، باستثناء المنتجات المناعية.")
# (heading serial, code, heading page, subentry page, description cue, vector id).
# Each subentry is keyed to its printed suffix in order. Code 38085919 spans two pages.
SPLITS = (
    (2788, "30041020", 117, 117, (
        (("Ointment", "مرهم"), "zero"), (OTHER, "4.3"))),
    (3222, "38085911", 138, 138, (
        (("Aerosol containing a substance listed in 3222a. Check the full list and excluded three-ingredient mixture.",
          "عبوة رذاذ تحتوي على مادة مدرجة في 3222a. راجع القائمة كاملة واستثناء الخليط الثلاثي."), "4"), (OTHER, "8"))),
    (3223, "38085919", 138, 139, (
        (("Contains trichlorfon or carbofuran. Excludes the three-ingredient mixture specified in 3223a.",
          "يحتوي على ترايكلورفون أو كاربوفوران. يُستثنى الخليط الثلاثي المحدد في 3223a."), "4"), (OTHER, "8"))),
    (3300, "38221200", 142, 142, ((REAGENTS, "8"), (OTHER, "zero"))),
    (3302, "38221900", 142, 142, ((REAGENTS, "8"), (OTHER, "zero"))),
    (7735, "84193310", 331, 331, (
        (("Dryer for farm produce", "مجفف للمنتجات الزراعية"), "6"),
        (("Dryer for wood, paper pulp, paper or board", "مجفف للخشب أو لب الورق أو الورق أو الورق المقوى"), "4"))),
    (8101, "84451200", 346, 346, ((ELECTRIC, "zero"), (NON_ELECTRIC, "4.3"))),
    (8102, "84451300", 346, 346, ((ELECTRIC, "zero"), (NON_ELECTRIC, "4.3"))),
    (8252, "84622290", 353, 353, ((ELECTRIC, "4.3"), (NON_ELECTRIC, "12.9"))),
    (8257, "84622900", 354, 354, ((ELECTRIC, "4.3"), (NON_ELECTRIC, "12.9"))),
    (8264, "84625100", 354, 354, ((FORMING, "12.9"), (OTHER, "4.3"))),
    (8265, "84625900", 354, 354, ((NON_ELECTRIC_FORMING, "12.9"), (OTHER, "4.3"))),
    (8269, "84626199", 354, 354, ((NON_ELECTRIC_FORMING, "12.9"), (OTHER, "4.3"))),
    (8277, "84626990", 355, 355, ((NON_ELECTRIC_FORMING, "12.9"), (OTHER, "4.3"))),
    (8279, "84629090", 355, 355, ((NON_ELECTRIC_FORMING, "12.9"), (OTHER, "4.3"))),
    (8451, "84798300", 363, 363, (
        (("Metal treatment, including winding electrical wire into coils", "معالجة المعادن، بما فيها لف الأسلاك الكهربائية"), "4.3"),
        (("Other electric presses", "المكابس الكهربائية الأخرى"), "4.8"),
        (("Other non-electric presses", "المكابس الأخرى غير الكهربائية"), "4.3"))),
    (8579, "84858000", 369, 369, (
        (("Deposits paper pulp, paper or board", "ترسيب لب الورق أو الورق أو الورق المقوى"), "zero"),
        (("Deposits wood, cork, bone, hard rubber, hard plastic or comparable hard material",
          "ترسيب الخشب أو الفلين أو العظم أو المطاط الصلب أو البلاستيك الصلب أو مادة صلبة مماثلة"), "4.3"),
        (OTHER, "4.8"))),
    (8581, "84859090", 369, 369, (
        (("Parts for subheading 8485.30.10", "أجزاء الآلات الداخلة في البند 8485.30.10"), "zero"), (OTHER, "4.3"))),
    (9523, "85480000", 413, 413, (
        (("Printed circuit assemblies, including those for connecting external equipment",
          "تجميعات الدوائر المطبوعة، بما فيها المخصصة للتوصيلات الخارجية"), "4"), (OTHER, "4.3"))),
    (10905, "90261050", 466, 466, ((ELECTRIC, "4.3"), (NON_ELECTRIC, "4"))),
    (10906, "90261090", 466, 466, ((ELECTRIC, "4.3"), (NON_ELECTRIC, "4"))),
    (10907, "90262050", 466, 466, ((ELECTRIC, "4.3"), (NON_ELECTRIC, "4"))),
    (10913, "90273000", 467, 467, ((ELECTRIC, "4.3"), (NON_ELECTRIC, "4"))),
    (10955, "90311000", 469, 469, ((ELECTRIC, "4.3"), (NON_ELECTRIC, "4"))),
    (10956, "90312000", 469, 469, ((ELECTRIC, "4.3"), (NON_ELECTRIC, "4"))),
    (11160, "94054140", 478, 478, (
        (("Lighting for public spaces or roads", "إنارة الأماكن العامة أو الطرق"), "4.3"),
        (("Other outdoor lighting", "الإنارة الخارجية الأخرى"), "5"))),
)

# Permendag 29/2023: page | linked codes | annual quota | 2023 quota.
TRADE = """9 32071000 1909520 636507
9 57032100,57032990 75211 25070
9 57039092 426 142
9 57039099 1618 539
10 68132090 20501 6834
10 69072211 290 97
10 69073019 5 2
10 69109000 70855 23618
10 69119000 6687 2229
10 69139090 17122 5707
10 70099100 2445689 815230
10 70109091 59482 19827
11 70169000 1260025 420008
11 73063099 872443 290814
11 73102199 215024 71675
11 73102999 1138179 379393
11 73141400 292398 97466
11 73151290 465524 155175
11 73158990 192352 64117
11 73181910 260780 86927
11 73182390 48832 16277
11 76061190 5652131 1884044
12 84145930 918998 306333
12 85094000 2129910 709970
12 85182190 205283 68428
12 85185090 1482823 494274
12 85287111 5547 1849
13 94052190,94052990 90477 30159
13 94054190,94054290,94054990 584060 194687"""
# Verify exact industry activity descriptions and carveouts, including wrapped rows.
INDUSTRIES = {20:"11040 11051 13930",21:"20131 20221 20301 22210 22220 22230 22291 22292",
            22:"22293 22299 24103",23:"25111 25952 26410 26490 26601 26602",
            24:"27202 27310 27320 27403 28210 29300",25:"30912 31003 32401 32402 32501 32502 32503",26:"32509"}
WRAPS = {"13930","22292","26602","32503"}
TEMP = set("39011012 39011019 39011099 39021030 39021090 39023030".split())



# (year index, visual value, other complete optical candidates).
# An empty tuple means neither OCR pass supplied a complete percentage.
RESOLVED = {
    "3222a": [(1, 3, ()), (5, 0, ())],
    "3223a": [(1, 3, ())],
    "3300b": [(8, 0, (0, 6))],
    "8269a": [(3, 6.4, ()), (4, 4.3, ())],
    "8277a": [(5, 2.1, ())],
    "8279b": [(7, 0, (0, 6))],
    "8451c": [(9, 0, (0, 10)), (10, 0, (0, 10))],
    "8579a": [(7, 0, ())],
    "8579b": [(9, 0, ())],
    "10905b": [(3, 1, (1, 11)), (10, 0, (0, 10))],
    "10906b": [(10, 0, (0, 10))],
    "10907a": [(0, 4.3, (4.3, 14.3)), (1, 3.6, (3.6, 13.6)), (4, 1.4, (1.4, 11.4)),
               (5, 0.7, (0.7, 10.7)), (6, 0, (0, 10)), (8, 0, (0, 10)), (9, 0, (0, 10))],
    "11160a": [(5, 0.7, ()), (6, 0, ())],
    "11160b": [(2, 5, (5, 15)), (5, 5, (2, 5)), (6, 5, (3, 5))],
}


def require(ok, context):
    if not ok:
        raise ValueError("Indonesia customs evidence mismatch: " + str(context))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def source_register(research, customs):
    extra = research / "commerce" / "id-jo"
    records = {}
    for key, (name, title, pages, pin, url) in SOURCES.items():
        base = (research if key in ("schedule", "origin")
                else extra if key in ("temporary", "effective") else customs)
        file = base / name
        require(digest(file.read_bytes()) == pin, name)
        metadata = json.loads((base / (name + ".json")).read_bytes())
        require(metadata["sha256"] == pin and metadata["url"] == url, name + " source")
        records[key] = {"file": name, "title": title, "pages": pages,
                        "url": url, "sha256": pin, "retrieved": ARCHIVE_DATE}
    # Corroborate the Ministry of Finance archive against the official INSW copy.
    require(digest((customs / "insw-87.pdf").read_bytes()) == SCHEDULE_HASH, "INSW")
    return records


def allocation_checks(data):
    lines = data["lines"]
    require(data["source_sha256"] == SCHEDULE_HASH and data["entry"] == "2023-09-01"
            and data["periods"] == PERIODS, "annex B")
    require(Counter(x["group"] for x in lines.values()) == {1: 27, 2: 33, 3: 14, 4: 15},
            "quota coverage")
    trade = {}
    for entry in TRADE.splitlines():
        page, keys, annual, partial = entry.split()
        codes = keys.split(",")
        for code in codes:
            line = lines[code]
            require(code not in trade and line["group"] == 2 and line["in"] == ["50% MFN"] * 11
                    and line["out"] == "MFN", code)
            pool = data["pools"][line["pool"]]
            require(pool["codes"] == codes and pool["kg"] == [int(partial)] + [int(annual)] * 10,
                    code + " linked quotas")
            trade[code] = {"serial": len(trade) + 1, "page": int(page)}
    require(len(TRADE.splitlines()) == 29 and len(trade) == 33, "trade annex")
    plastics = lines.keys() - trade.keys()
    require(plastics == {k for k in lines if k.startswith("39")}, "chapter 39 quotas")
    for code in plastics:
        line = lines[code]
        pool = data["pools"][line["pool"]]
        require(line["group"] in (1, 3, 4) and line["in"][-1] == 0
                and all(v > 0 for v in pool["kg"][:10]) and pool["kg"][-1] is None, code)
    require(TEMP <= plastics and all(lines[k]["group"] == 3 for k in TEMP)
            and "39023090" not in TEMP and lines["39023090"]["group"] == 1, "resin scope")
    kb = {code: {"serial": j, "pages": [p, p + 1] if code in WRAPS else [p]}
          for j, (code, p) in enumerate(((c, p) for p, v in INDUSTRIES.items()
                                        for c in v.split()), 1)}
    require(len(kb) == 34, "KBLI sectors")
    return {"trade": trade, "plastics": sorted(plastics), "kbli": kb,
            "temporary": sorted(TEMP), "investigation": ["39023090"]}


def readings(research, page):
    combined = {}
    for path in ("cells", "recrops"):
        register = json.loads((research / path / f"ID-{page}.json").read_bytes())
        require(register["key"] == "ID" and register["npage"] == page, path)
        for row, top, bottom, *cells in register["rows"]:
            values = combined.setdefault((top, bottom, row), [set() for _ in range(13)])
            for target, cell in zip(values, cells):
                if cell:
                    target.update(x.lower().replace(",", ".") for x in cell[::2] if x)
    return [combined[k] for k in sorted(combined)]


def split_checks(research, rows):
    observed = {}
    pages = {}
    entries = {}
    for serial, code, heading, page, alternatives in SPLITS:
        require(rows[serial - 1] == [code, heading, "", "SPLIT", [], "split"], code)
        if page not in pages:
            pages[page] = readings(research, page)
        ex = "ex" + code[:4] + "." + code[4:6] + "." + code[6:]
        ruled = [r for r in pages[page] if ex in r[1]]
        require(len(ruled) == len(alternatives), code + " alternatives")
        candidates = []
        for i, (description, vector) in enumerate(alternatives):
            ref = str(serial) + "abc"[i]
            row = ruled[i]
            # Page 142, serial 3302b. Both readings misread the final letter.
            require(ref in row[0] or (ref == "3302b" and row[0] == {"33026", "3302h"}), ref)
            rates = VECTORS[vector]
            for y, (expected, tokens) in enumerate(zip(rates, row[2:])):
                values = {float(v[:-1]) for v in tokens if re.fullmatch(r"\d{1,2}\.\d%", v)}
                if values != {expected}:
                    observed.setdefault(ref, []).append((y, expected, tuple(sorted(values))))
            candidates.append({"serial": ref, "page": page, "description": description, "rates": rates})
        entries[code] = {"serial": serial, "page": heading, "alternatives": candidates}
    require(observed == RESOLVED, "review split optical cells " + str(observed))
    require(set(entries) == {r[0] for r in rows if r[-1] == "split"} and len(entries) == 26,
            "split headings")
    require(sum(len(v["alternatives"]) for v in entries.values()) == 54, "split alternatives")
    return entries


def build(research, customs, partners=PARTNERS):
    sources = source_register(research, customs)
    metadata = json.loads((partners / "manifest.json").read_bytes())
    source_list = json.loads((partners / "sources.json").read_bytes())["ID"]["sources"]
    for k in ("schedule", "origin"):
        require(any(r["sha256"] == sources[k]["sha256"] and r["url"] == sources[k]["url"]
                    for r in source_list), k)
    raw = gzip.decompress((partners / "ID.json.gz").read_bytes())
    quotas = (partners / "id-allocations.json").read_bytes()
    require(digest(raw) == metadata["markets"]["ID"]["sha256"], "schedule catalogue")
    require(digest(quotas) == metadata["checks"]["id-allocations.json"], "quota catalogue")
    rows = [r for r in json.loads(raw) if r[-1] != "locator"]
    data = json.loads(quotas)
    require(len(rows) == 11414 and {r[0] for r in rows if r[-1] == "quota"} == set(data["lines"]),
            "classification coverage")
    for code, line in data["lines"].items():
        require(rows[line["serial"] - 1][0] == code, code + " serial")
    return {"schema": 1, "direction": "AE to ID", "source_date": ARCHIVE_DATE,
            "schedule_sha256": digest(raw), "quota_sha256": digest(quotas),
            "sources": sources, "periods": PERIODS, **allocation_checks(data),
            "splits": split_checks(research, rows), "optical_exceptions": RESOLVED}


def render(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2,
                       allow_nan=False) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--research", type=Path, required=True)
    parser.add_argument("--customs", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    extra = args.customs or args.research.parent / "partner-id2"
    payload = render(build(args.research, extra))
    path = PARTNERS / FILENAME
    if args.write:
        path.write_bytes(payload)
    if path.read_bytes() != payload:
        raise SystemExit(f"Inspect {FILENAME} before replacing the registered edition")
    print(FILENAME, digest(payload))
    print("89 quota routes, 29 linked trade pools, 34 sectors, 54 split subentries, 594 source cells")


if __name__ == "__main__":
    main()
