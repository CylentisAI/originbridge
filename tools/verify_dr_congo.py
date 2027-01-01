"""Cross-check DR Congo using PDFium and a second transcription of the fiscal selectors.

Pass the same official source directory as build_dr_congo.py. This reader
uses neither the production extractor nor the runtime duty decisions.
The source files must be available locally. No network access is needed.
"""
from __future__ import annotations
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
REGISTRY_SHA = "a68d7660f9c8aa6cba5da9abd27f935f52fc7b1c9002f1030ab9de1d8e0220cf"
BOOK_SHA = "c4106ff814be0dabb14b9c77984e5f515eb986b6193da7c02c6fe64fbc5216ab"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def publications(root, sources):
    out = {}
    for name, entry in sources.items():
        f = next(
            (
                p / name
                for p in [root, root / "legal", root.parent / "partner-extension"]
                if (p / name).is_file()
            ),
            None,
        )
        if not f:
            raise FileNotFoundError(name)
        require(sha256(f.read_bytes()).hexdigest() == entry["sha256"], name)
        out[name] = f
    return out


def texts(d):
    for n in range(17, 131):
        p = d[n - 1]
        t = p.get_textpage()
        tx = t.get_text_range(errors="strict").splitlines()
        t.close()
        p.close()
        yield n, tx


def normalized(s):
    return " ".join(s.split())


def match(tx):
    return re.fullmatch(
        r"(\d{8}) (.*?) ?([ABC]) (Exclu|0|5|10) (-|\d+(?:\.\d+)?) ((?:\d+\.\d+% ){10}\d+\.\d+%)", tx
    )


def glyph(page, txt, code):
    text = txt.get_text_range(errors="strict")
    idx = text.index(code + " ")
    _, bottom, _, _ = txt.get_charbox(idx)
    y = round(bottom, 2)
    x0, x1 = 236, 242
    ppm = 12
    w, h = page.get_size()
    image = page.render(scale=ppm, crop=(x0, y - 0.56, w - x1, h - (y + 3.62)), grayscale=True)
    pixels = bytes(image.buffer)
    ink = {
        (i % image.stride, i // image.stride)
        for i, p in enumerate(pixels)
        if p < 110 and i % image.stride < image.width
    }
    image.close()
    if not ink:
        raise ValueError("blank")
    dx = min(x for x, y in ink)
    dy = min(y for x, y in ink)
    return {(x - dx, y - dy) for x, y in ink}


def overlap(a, b):
    return len(a & b) / len(a | b)


def duration_zero(doc):
    # The clipped final "85.02" in the label overlaps a duration digit
    # in PDFium's text stream. Compare the rendered duration, not its text,
    # against both adjacent zeroes and separate 5, 10 and Exclu controls.
    def read(n, code):
        page = doc[n - 1]
        txt = page.get_textpage()
        try:
            return glyph(page, txt, code)
        finally:
            txt.close()
            page.close()

    target = read(114, "85030000")
    controls = [(114, "85024000"), (114, "85041000"), (104, "83119000"), (104, "83113000"), (114, "85078000")]
    scores = [overlap(target, read(n, c)) for n, c in controls]
    require(min(scores[:2]) > 0.85 and max(scores[2:]) < 0.7, ("Duration raster needs review", scores))
    return {c: round(score, 4) for (_, c), score in zip(controls, scores)}


def comp(s):
    return "".join(unicodedata.normalize("NFKC", s).split())


def verify_table(doc, rows):
    seen = set()
    pages = set()
    missing = []
    kinds = Counter()
    for page, lines in texts(doc):
        for line in lines:
            s = normalized(line)
            if not re.match(r"^[0-9]{8}", s):
                continue
            m = match(s)
            if not m:
                require(
                    page == 114 and s.startswith("85030000 ") and s.count("85.02 A 5 5.00%") == 1,
                    ("Unexpected layout", page, s),
                )
                missing.append(
                    {
                        "code": "85030000",
                        "page": 114,
                        "cell": "duration",
                        "read": "0",
                        "raster_overlap": duration_zero(doc),
                    }
                )
                m = match(s.replace("85.02 A 5 5.00%", "85.02 A 0 5 5.00%"))
                require(m, "Check 85030000 manually")
            code, title, group, horizon, first, percentages = m.groups()
            page0, title0, _, bucket, duration, base, other, annual = rows[code]
            require(code not in seen and page == page0, (code, "page"))
            require(comp(title) == comp(title0), (code, "embedded description"))
            require([group, horizon, first] == [bucket, duration, base], (code, "category, duration or base"))
            require([i.rstrip("%") for i in percentages.split()] == [other, *annual], (code, "percentages"))
            kinds[group + horizon] += 1
            seen.add(code)
            pages.add(page)
    require(seen == set(rows) and len(seen) == 6450 and len(pages) == 114, "Annex 2A coverage")
    return {
        "pages": len(pages),
        "titles": len(seen),
        "categories": dict(kinds),
        "raw_bases": len(seen) * 2,
        "annual_rates": len(seen) * 10,
        "raster_check": missing,
    }


# Separate page-level read of signed Annex XV. The 25/060 copy was
# removed by the 2026 amendment and is never the basis of this table.
DOMESTIC_TABLE = {
    (
        35,
        5,
    ): """09052000 12081000 17023010 18050000 25182000 25221000 31023010 34029011 39191000 48031000 48191000 72082600 72082700 72083800 72083900 72091500 72091600 72091700 72109010 75021000 78011000 78019900 78020010 78020020 79031000 73079900 76071900""",
    (35, 10): """15111000 19021100 19021900""",
    (
        36,
        10,
    ): """33061000 34029020 39233010 40111099 40114011 40119991 40119999 40121100 40121200 40121300 40121900 40122000 40129000 68091100 68091900 73170010 96190010""",
    (
        36,
        20,
    ): """0201 0202 0203 0204 04072100 31023090 36021000 36022000 3824 48030090 72092600 72092700 7210 72111400 72111910 72142000""",
    (37, 20): """72162100 7306 73261100 73261900""",
}
DOM = {c: [p, pct] for (p, pct), codes in DOMESTIC_TABLE.items() for c in codes.split()}


def verify_selectors(registry, book):
    selectors = registry["selectors"]
    require(set(DOM) == set(selectors), "Published heading and line selectors")
    for c, (page, rate) in DOM.items():
        entry = selectors[c]
        require([entry["page"], entry["pct"]] == [page, rate], c)
    mapped = {}
    for code in sorted(book["annex"].keys() | {k for k in DOM if len(k) == 8}):
        prefix = code[:4]
        if code in DOM:
            mapped[code] = code
        elif prefix in DOM and code not in {"73061100", "73061900", "73062100", "73062900"}:
            mapped[code] = prefix
    require(mapped == book["national"], "Wrong national selector or unhandled exception")
    intersection = mapped.keys() & book["annex"].keys()
    require(len(mapped) == 116 and len(intersection) == 100, "Fiscal coverage")
    require(mapped["72109010"] == "72109010" and mapped["72109090"] == "7210", "7210 carve-out")
    return {
        "selectors": len(DOM),
        "overlap": len(intersection),
        "domestic_only": sorted(mapped.keys() - intersection),
        "coverage_by_source_page": dict(Counter(p for p, _ in DOM.values())),
    }


def verify(root):
    import pypdfium2 as fi

    blob = (DATA / "cd-sources.json").read_bytes()
    body = gzip.decompress((DATA / "cd-checked.json.gz").read_bytes())
    require(sha256(blob).hexdigest() == REGISTRY_SHA, "Changed source manifest")
    require(sha256(body).hexdigest() == BOOK_SHA, "Changed data release")
    registry = json.loads(blob)
    book = json.loads(body)
    paths = publications(root, registry["sources"])
    with fi.PdfDocument(paths["CD.pdf"]) as doc:
        table = verify_table(doc, book["annex"])
    return {
        "reader": "PDFium " + str(fi.PYPDFIUM_INFO),
        "sources": len(paths),
        "annex": table,
        "ordinary": verify_selectors(registry, book),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.source), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
