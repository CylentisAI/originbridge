"""Offline reconciliation of both Georgian Annex 2A releases with Georgia's own tax law.

The two 11-digit vocabularies have different scopes. Keep the union and its
exceptions. Never infer a national suffix or copy one across an HS revision.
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
import unicodedata
from xml.etree.ElementTree import iterparse
from zipfile import ZipFile

DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
INDEX = "c52b3516c8e0e08497f6dab5b9f1c39a2919502315a8956af0e9b34f0c821cee"
PAPERS = {
    "ka": (
        "GE.pdf",
        "e9c13bf14de61bfcd1b9330dd297ef37f3b19b28855375ed2cb656d497b50527",
        "https://www.economy.ge/uploads/files/sagareo_vachroba/2024/geo_uae_cepa_geo_1_.pdf",
        1046,
        "Georgia · CEPA · Georgian text",
    ),
    "en": (
        "commerce/GE-English.pdf",
        "a53d41b5e9656ceaef530d1a21c00184760fec5206bc26756a02c71df5ac14b3",
        "https://www.economy.ge/uploads/files/sagareo_vachroba/2024/geo_uae_cepa_eng.pdf",
        1024,
        "Georgia · CEPA · English text",
    ),
    "entry": (
        "commerce/GE-entry.html",
        "6d846bd8048993408cff53dba8751319a62d93182139fbb2f97afd0ba728fa5b",
        "https://www.economy.ge/?lang=en&nw=2548&page=news",
        None,
        "Georgia Ministry of Economy · entry into force",
    ),
    "signed": (
        "../partner-ge/public/moet-cepa.pdf",
        "de3d1a19f0d57fcf8daed55e55e5115007cccdf7ca0fcb70825f3b4327421bba",
        "https://www.moet.gov.ae/documents/20121/1347101/UAE%2B-%2BGeorgia%2BCEPA.pdf/7134dae8-9a32-db3f-0193-66c449108618?t=1719586945399",
        1068,
        "UAE Ministry of Economy · signed CEPA",
    ),
    "ratify": (
        "../partner-ge/public/ratify.pdf",
        "4dee7fcf49be885256f62af9cea95cc4484780b3a5fefafc3addad15144bbcc7",
        "https://new.matsne.gov.ge/ka/document/download/6165534/0/ge/pdf",
        1,
        "Parliament of Georgia · ratification on 15 May 2024",
    ),
    "order": (
        "../partner-ge/public/nom-order.pdf",
        "bf46b53b042dd48df271567fdc3055f3daea440967ac79b6fe5ef9154c728582",
        "https://new.matsne.gov.ge/ka/document/download/6086072/0/ge/pdf",
        1,
        "Georgia · Ministry of Finance Order 21 of 26 January 2024",
    ),
    "goods": (
        "../partner-ge/public/nom-attachment.zip",
        "7fee741dfcb966846e572580cdc96733528c548c2b75b1554691414971a2e51d",
        "https://new.matsne.gov.ge/ka/document/download/6086072/0/1",
        None,
        "Georgia · Order 21 · national nomenclature annex (DOCX)",
    ),
    "tax": (
        "../partner-ge/public/tax-249-pdf.pdf",
        "a4fc98449661db72072f62ec65c3a8822186a07d405dae547ae4ca48b9729fb5",
        "https://www.matsne.gov.ge/ka/document/download/1043717/249/ge/pdf",
        212,
        "Tax Code of Georgia · edition 249",
    ),
    "initial": (
        "../partner-ge/public/tax223-pdf.pdf",
        "d769bee1910bd1b897e80a996443361ee30e4fcd6404f4b4c53ceee50952f4ef",
        "https://www.matsne.gov.ge/ka/document/download/1043717/223/ge/pdf",
        214,
        "Tax Code of Georgia · edition 223",
    ),
    "revision": (
        "../partner-ge/public/law4022-pdf.pdf",
        "21f42efcb82ce6f609f6ea19362b7614f0b4552d0150e32bdb03a84dffcb1dc4",
        "https://www.matsne.gov.ge/ka/document/download/6003250/0/ge/pdf",
        24,
        "Georgia · Law 4022 · tariff amendment",
    ),
    "tobacco": (
        "../partner-ge/public/law1061-pdf.pdf",
        "fc2c518b27c3b3101a078a5bf8ac89c239735e8f8fb6419145dcc1561fa3b080",
        "https://www.matsne.gov.ge/ka/document/download/6669028/0/ge/pdf",
        6,
        "Georgia · Law 1061 · raw tobacco",
    ),
    "revenue": (
        "../partner-ge/public/rs-rates.pdf",
        "bc604efb77f71190b8c82da26ae4acf5ecd2ab5f7f84a7c5e5ab2793852d3036",
        "https://www.rs.ge/Media/Default/Images/CustomsBrochures/exsport%20import.pdf",
        7,
        "Georgia Revenue Service · basic import duty",
    ),
    "wco": (
        "../partner-ge/public/wco-table-1.pdf",
        "e6aa91163b993bee6d7bf77c2a5e01914c6a9794829f9164491442ec2b1c1361",
        "https://www.wcoomd.org/-/media/wco/public/global/pdf/topics/nomenclature/instruments-and-tools/hs-nomenclature-2022/table-i_en.pdf?la=en",
        34,
        "WCO · HS 2022 correlation risks · Table I",
    ),
}
ANNEXES = {
    "ka": (296, 829, (53, 142, 445, 518, 586)),
    "en": (246, 738, (53, 143, 439, 508, 584)),
}
TAX_PAGES = {"tax": (139, 149), "initial": (142, 152), "revision": (11, 21)}
LABELS = ["code", "english", "georgian", "national", "issues", "hs_review_page"]
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
DASHES = re.compile(r"^[\s\-–—‐−]*")
OBSERVED = "2026-12-29"


def ensure(ok, why):
    if not ok:
        raise ValueError(why)


def digest(raw):
    return sha256(raw).hexdigest()


def packed(value):
    return (
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode()


def hashes(root):
    import pymupdf

    sources = {}
    for key, (loc, expected, url, pages, title) in PAPERS.items():
        path = root / loc
        with path.open("rb") as f:
            h = sha256()
            for buf in iter(lambda: f.read(1 << 20), b""):
                h.update(buf)
        ensure(h.hexdigest() == expected, f"Wrong Georgian source {key}")
        item = dict(title=title, url=url, sha256=expected)
        if pages:
            with pymupdf.open(path) as pdf:
                ensure(len(pdf) == pages, "Unexpected page count in " + key)
            item["pages"] = [1, pages]
        sources[key] = item
    return sources


def nominal(path):
    """Yield table and row ordinals in document order. Read no active content."""
    with ZipFile(path) as z, z.open("word/document.xml") as fp:
        table = line = 0
        for event, node in iterparse(fp, events=("start", "end")):
            if event == "start":
                if node.tag == W + "tbl":
                    table += 1
                    line = 0
            elif node.tag == W + "tr":
                line += 1
                cells = []
                for cell in node.findall(W + "tc"):
                    words = ["".join(v.text or "" for v in p.iter(W + "t")) for p in cell.iter(W + "p")]
                    cells.append(" ".join(" ".join(words).split()))
                node.clear()
                if table < 3 or len(cells) != 3 or not cells[1]:
                    continue
                key, text, unit = cells
                if not re.fullmatch(r"[0-9\s]*", key):
                    continue
                key = "".join(key.split())
                if len(key) in (0, 4, 6, 8, 9, 11):
                    yield table, line, key, text, unit
            elif node.tag == W + "tbl":
                node.clear()
    ensure((table, line) == (113, 8), "Order 21 attachment layout changed")


def annex(pdf, lang):
    start, end, edges = ANNEXES[lang]
    out = []
    for no in range(start, end + 1):
        page = pdf[no - 1]
        # Every row in the two systems has five matching vertical boundaries.
        # Rows split at the page edge can lack a top rule.
        grid = {x: [] for x in edges}
        for drawing in page.get_drawings():
            r = drawing["rect"]
            x = round(r.x0)
            if drawing["items"][0][0] == "re" and r.height > 5 and r.width < 1.3 and x in grid:
                grid[x].append((round(r.y0, 1), round(r.y1, 1)))
        rows = sorted(grid[edges[0]])
        ensure(rows and all(sorted(v) == rows for v in grid.values()), f"Broken {lang} grid on p.{no}")
        starts = [y for y, _ in rows]
        ensure(len(rows) == len(set(starts)), f"Duplicate row on p.{no}")
        table = [[[] for _ in range(4)] for _ in rows]
        outer = []
        for x0, y0, x1, y1, word, *_ in page.get_text("words"):
            y = (y0 + y1) / 2
            x = (x0 + x1) / 2
            if y < starts[0] or y > rows[-1][1]:
                outer.append(word)
                continue
            i = bisect_right(starts, y) - 1
            col = bisect_right(edges, x) - 1
            ensure(y <= rows[i][1] and 0 <= col < 4, f"Unassigned word on {lang} p.{no}")
            table[i][col].append(word)
        ensure(
            outer and outer[0] == f"2-A-{no-start+1}" and (no == start or len(outer) == 1),
            f"Wrong schedule p.{no}",
        )
        for i, (code, words, base, stage) in enumerate(table, 1):
            k, t, b, c = "".join(code), " ".join(words), " ".join(base), "".join(stage)
            if no == start and i == 1:
                ensure(k in ("HScode", "კოდი"), "Wrong heading")
                continue
            line = bool(re.fullmatch("[0-9]{11}", k))
            # One English six-digit parent repeats the vehicle formula
            # without a commitment. Never present it as a national line.
            parent = (lang, no, i, k) == ("en", 692, 14, "870331")
            if parent:
                ensure(b == "(V X 0.05l)+(V X 0.05l)X 0.05 X N*" and not c, "Vehicle note changed")
            ensure(
                line == (c in ("A", "C")) and (line or parent) == bool(b),
                f"Unexpected base or concession on {lang} p.{no}, row {i}",
            )
            if line:
                ensure(t, f"Empty product line {k}")
            else:
                ensure(not c and (k.isdecimal() or k.startswith("[") or not k), f"Unexpected note {k}")
            out.append((no, i, k, t, b, c))
    return out


def tariff(pdf, key):
    """Art.197(1)–(3), including all printed prefix widths and specific units."""
    start, end = TAX_PAGES[key]
    values = []
    for n in range(start, end + 1):
        words = pdf[n - 1].get_text("words")
        for x0, y0, _, _, word, *_ in words:
            if not (10 <= x0 <= 28 and re.fullmatch(r"[1-9][0-9]{0,2}", word)):
                continue
            same = sorted((x, w) for x, y, _, _, w, *_ in words if abs(y - y0) < 0.6 and x > 30)
            if not same or same[0][0] > 99 or not same[0][1].isdigit():
                continue
            edge = 119 if same[0][0] < 58 else 168
            prefix = "".join(w for x, w in same if x < edge)
            ensure(
                prefix.isascii() and prefix.isdigit() and len(prefix) in (2, 4, 6, 8, 11),
                f"Wrong selector {prefix}",
            )
            pos = len(values)
            section, start_at = (1, 0) if pos < 176 else (2, 176) if pos < 213 else (3, 213)
            ensure(int(word) == pos - start_at + 1, f"Wrong Art.197 row {key} p.{n}")
            rate = "12%" if section == 1 else "5%"
            if section == 3:
                rate = " ".join(w for x, w in same if x >= 373)
                ensure(
                    re.fullmatch(r"[0-9](?:[.,][0-9])? euro/(?:lit|%vol/HL)", rate), f"Wrong unit p.{n}"
                )
            values.append((prefix, section, int(word), rate, n))
    ensure(len(values) == 230, "Art.197 row count")
    return values


# Art.199(პ) lists complete codes and four-digit commodity groups with one
# embedded exception. Do not reintroduce duty just because Art.197 lists a group.
RELIEF = (
    "17049051000",
    "22071000000",
    "25010031000",
    "25010051000",
    "2506",
    "2507",
    "2508",
    "2509",
    "2511",
    "2522",
    "2524",
    "2525",
    "2526",
    "68052000000",
    "68053000009",
)
CARVE_OUT = "25262000000"


def confirm_relief(pdf, key):
    page = {"initial": 154, "tax": 151, "revision": 22}[key]
    text = re.sub(r"\s+", "", pdf[page - 1].get_text())
    i, j = text.find(RELIEF[0]), text.find(RELIEF[-1])
    numbers = re.findall(r"[0-9]+", text[i : j + len(RELIEF[-1])])
    ensure(
        i >= 0 and j > i and numbers == [*RELIEF[:-2], CARVE_OUT, *RELIEF[-2:]], "Art.199 scope changed"
    )
    ensure("გარდა" + CARVE_OUT in text[i:j], "Missing Art.199 exception")


def wco_notes(doc):
    """Use only the 2022 column as a risk flag. Do not generate a correlation."""
    out = {}
    for page in doc:
        for x0, _, x1, _, w, *_ in page.get_text("words"):
            if (x0 + x1) / 2 < 145 and re.fullmatch(r"[0-9]{4}\.[0-9]{2}", w):
                k = w.replace(".", "")
                ensure(k not in out, "Overlapping HS review markers")
                out[k] = page.number + 1
    ensure(len(out) == 537, "Unexpected WCO marker coverage")
    return out


def hierarchy(rows):
    """Carry physical parent captions into a scope check, never into a rate."""
    ancestors = []
    out = {}
    for row in rows:
        _, _, k, text, *_ = row
        if not text or len(k) == 2 or (k and not k.isdecimal()):
            continue
        level = len("".join(DASHES.match(text)[0].split()))
        if not level or len(k) == 4:
            ancestors.clear()
        else:
            ancestors = [(d, r) for d, r in ancestors if d < level]
        if len(k) == 11:
            ensure(k not in out, "Duplicate product " + k)
            out[k] = [v for _, v in ancestors] + [row]
        else:
            ancestors.append((level, row))
    return out


def normalize(text):
    return re.sub(r'[\s\-–—‐„“”‘’"»«]', "", unicodedata.normalize("NFKC", text).lower())


# Reviewed editorial changes only. Require the identical numbered heading,
# matching ancestor list and exact remaining text on each side. E.g. a stray
# letter in 'chilled', 'other articles' and spelling out 'two litres' twice.
EDITS = {
    "02071210000": ("მადრამ", "მაგრამ"),
    "0302": ("გაცივიებული", "გაცივებული"),
    "0304": ("გაცივიებული", "გაცივებული"),
    "220421": ("2ლან2ლზენაკლები", "2ლანნაკლები"),
    "220510": ("2ლან2ლზენაკლები", "2ლანნაკლები"),
    "2914": ("ფუნქციონალური", "ფუნქციური"),
    "3304": ("გარუჯვისანგარუჯვისსაწინააღმდეგო", "გარუჯვისადასაწინააღმდეგო"),
    "7610": ("ანალოგიურინაკეთები", "ანალოგიურინაწარმი"),
    "9603": ("მომზადებე", "მომზადებუ"),
}


def wording(old, new):
    if len(old) != len(new):
        return False
    for a, b in zip(old, new):
        if a[2] != b[2]:
            return False
        left, right = normalize(a[3]), normalize(b[3])
        if left == right:
            continue
        if a[2] not in EDITS or left.replace(*EDITS[a[2]]) != right:
            return False
    return True


def excerpt(t, cap=108):
    t = DASHES.sub("", t).strip().rstrip(":")
    if len(t) <= cap:
        return t
    return t[: cap - 1].rsplit(" ", 1)[0].rstrip(" .,:;") + "…"


def label(path):
    short = excerpt(path[-1][3])
    trivial = {"other", "others", "დანარჩენი", "სხვა"}
    parent = next(
        (excerpt(v[3], 72) for v in reversed(path[:-1]) if v[3] and excerpt(v[3]).lower() not in trivial),
        None,
    )
    if parent and len(short) < 49:
        return parent + " · " + short
    return short


def corroborate(ka, en, prior):
    ensure(
        len(ka) == len(en) == len(prior) == 10058 and list(ka) == list(en),
        "Treaty key or sequence mismatch",
    )
    indexed = {row[0]: row for row in prior}
    count = Counter()
    for code, ka_path in ka.items():
        p, _, _, _, raw, c = ka_path[-1]
        ensure(en[code][-1][4:] == (raw, c), "Different English/Georgian terms on " + code)
        base, flag = (raw[:-1], "") if raw in {"0%", "5%", "12%"} else ("", "terms")
        ensure(indexed.get(code) == [code, p, base, c, [], flag], "Stored GE index differs on " + code)
        count[(c, flag)] += 1
    ensure(
        count == {("A", ""): 9438, ("C", ""): 324, ("A", "terms"): 140, ("C", "terms"): 156},
        "Concession counts",
    )


def controls(code, native, ka, pages, normal):
    flags = []
    if code not in native:
        return ["not_in_edition"]
    if code not in ka:
        return ["no_annex_link"]
    if code in ("39233010100", "39233010900"):
        flags.append("bottle_capacity")
    if code in ("01051300000", "01051400000"):
        flags.append("poultry_names")
    if code == "68129990000":
        flags.append("partial_materials")
    if code == "44187400000":
        flags.append("wood_base")
    if code.startswith("24"):
        flags.append("tobacco_scope")
    if code.startswith(("98", "99")):
        flags.append("national_use")
    if code.startswith("8703"):
        flags.append("vehicles")
    if code[:6] in pages and not code.startswith("180690"):
        flags.append("hs_change")
    if not wording(ka[code], native[code]):
        flags.append("changed_scope")
    base = ka[code][-1][4]
    if base.endswith("%") and base != normal and not flags:
        flags.append("different_rate")
    return flags


def combine(ka, en, native, markers, selectors):
    ensure(len(native) == 10242 and len(ka.keys() & native.keys()) == 9381, "Order 21 key count")
    ensure(set(markers) <= set(c[:6] for c in native), "Missing HS 2022 subheading")
    seen = set()
    ledger = []
    # The same 11 digits and the same words can denote a different
    # residual set when a national sibling has appeared or disappeared.
    changed_families = {k[:6] for k in native.keys() ^ ka.keys()}
    for k in sorted(native.keys() | ka.keys()):
        a = b = n = None
        rate = None
        if k in ka:
            ep, ei = en[k][-1][:2]
            kp, ki, _, _, raw, c = ka[k][-1]
            a = [ep, ei, raw, c, label(en[k])]
            b = [kp, ki]
        if k in native:
            table, pos, _, _, unit = native[k][-1]
            matches = [q for m in (2, 4, 6, 8, 11) if (q := k[:m]) in selectors]
            ensure(len(matches) <= 1, "Overlapping duty selectors on " + k)
            selector = matches[0] if matches else ""
            rate = selectors[selector][2] if selector else "0%"
            if selector:
                seen.add(selector)
            n = [table, pos, label(native[k]), unit, selector]
        flags = controls(k, native, ka, markers, rate)
        if a and n and k[:6] in changed_families:
            residual = any(
                re.match(r"^(?:other\b|დანარჩენი\b|სხვა\b)", DASHES.sub("", part[3]), re.I)
                for part in (en[k][-1], native[k][-1])
            )
            if residual:
                flags.append("changed_residual")
        ledger.append([k, a, b, n, flags, markers.get(k[:6])])
    ensure(seen == selectors.keys(), "Tax selectors without a national item")
    ensure(len(ledger) == 10919, "Unexpected union size")
    return ledger


def legal_text(doc, start, end):
    return digest(packed([" ".join(doc[i - 1].get_text().split()) for i in range(start, end + 1)]))


def build(root):
    import pymupdf

    documents = hashes(root)

    def book(key):
        return pymupdf.open(root / PAPERS[key][0])

    with book("ka") as d:
        ka = hierarchy(annex(d, "ka"))
        rules_ka = legal_text(d, 23, 61)
    with book("en") as d:
        en = hierarchy(annex(d, "en"))
        rules_en = legal_text(d, 17, 46)
    ensure(
        (rules_en, rules_ka)
        == (
            "3b9e239deb32d0c1750e1c058552aa7c200056e4c972a304ef1822da09b8ffbd",
            "df3045cea788627a37959dc80b33067e92d3f6e69403a5e5953802458417ae60",
        ),
        "Origin text changed",
    )
    raw = gzip.decompress((DATA / "GE.json.gz").read_bytes())
    ensure(digest(raw) == INDEX, "Unexpected founding GE index")
    corroborate(ka, en, json.loads(raw))
    native = hierarchy(nominal(root / PAPERS["goods"][0]))
    tables = []
    for name in ("tax", "initial", "revision"):
        with book(name) as d:
            tables.append(tariff(d, name))
            confirm_relief(d, name)
    selectors = {}
    for entries in zip(*tables):
        key, part, i, rate = entries[0][:4]
        ensure(
            key not in selectors and all(e[:4] == entries[0][:4] for e in entries),
            "Duty selector changed " + key,
        )
        selectors[key] = [part, i, rate, *[e[4] for e in entries]]
    with book("wco") as d:
        markers = wco_notes(d)
    combined = combine(ka, en, native, markers, selectors)
    rows = digest(packed(combined))
    ensure(
        rows == "a63184550fdfedab2eec495cc28ddf36f8448248b8728c032e5f1f20840d75cc",
        "The reviewed Georgian register changed",
    )
    registry = dict(
        partner="GE",
        direction="AE exports",
        schema=1,
        observed=OBSERVED,
        entry="2024-06-27",
        sources=documents,
        columns=LABELS,
        selector_columns=["part", "row", "charge", "tax", "initial", "revision"],
        selectors=selectors,
        relief=list(RELIEF),
        dutiable_exception=CARVE_OUT,
        rules_en_sha256=rules_en,
        rules_ka_sha256=rules_ka,
        index_sha256=INDEX,
        rows_sha256=rows,
    )
    return registry, combined


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Research directory adjacent to partner-ge")
    parser.add_argument("--write", action="store_true", help="Write supplements only after reconciliation")
    args = parser.parse_args()
    register, rows = build(args.root.resolve())
    for name, value in (("ge-sources.json", register), ("ge-checked.json.gz", rows)):
        raw = packed(value)
        target = DATA / name
        if args.write:
            target.write_bytes(gzip.compress(raw, mtime=0) if name.endswith(".gz") else raw)
        else:
            old = target.read_bytes()
            if name.endswith(".gz"):
                old = gzip.decompress(old)
            ensure(old == raw, "Offline regeneration differs for " + name)
        print(name, digest(raw))


if __name__ == "__main__":
    main()
