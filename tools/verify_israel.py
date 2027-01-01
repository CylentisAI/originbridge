"""Re-read the Israel evidence with PDFium and a separate public-data parser.

Provide the same evidence directory as build_israel.py. No network or writes.
Physical rows come from the opposite border of each table, not the builder.
"""
from hashlib import sha256
from pathlib import Path
from collections import Counter
import gzip
import json
import re
import pypdfium2 as pdfium
from pypdfium2.raw import FPDF_PAGEOBJ_PATH


def opposite(path):
    """PDFium right-border paths, independent text boxes, including continuation pages."""
    out = []
    with pdfium.PdfDocument(path) as document:
        for n in range(28, 409):
            page = document[n - 1]
            text = page.get_textpage()
            edges = sorted(
                (
                    (y, v)
                    for shape in page.get_objects(filter=[FPDF_PAGEOBJ_PATH])
                    for x, y, u, v in (shape.get_bounds(),)
                    if 768 < x < 772 and 0 < u - x < 1.8 and v - y > 5
                ),
                reverse=True,
            )

            def cells(y, v):
                return [
                    " ".join(text.get_text_bounded(left=left, bottom=y, right=u, top=v).split())
                    for left, u in (
                        (72, 134),
                        (136, 182),
                        (184, 425),
                        (426, 483),
                        (485, 565),
                        (567, 627),
                        (629, 667),
                        (669, 720),
                        (722, 769),
                    )
                ]

            if not edges or cells(*edges[0])[0] != "HS Code":
                raise ValueError(("missing header", n))
            for i, edge in enumerate(edges[1:], 1):
                a, b, *c = cells(*edge)
                if not a:
                    if b or i != 1 or not out or out[-1][-1] != n - 1:
                        raise ValueError(("unexpected continuation", n, i, a, b))
                    out[-1][4:-1] = [
                        " ".join(filter(None, pair)) for pair in zip(out[-1][4:-1], c, strict=True)
                    ]
                    out[-1][-1] = n
                else:
                    out.append([n, i, a, b, *c, n])
            text.close()
            page.close()
    return out


def require(ok, where):
    if not ok:
        raise ValueError("Evidence mismatch at " + str(where))


def clean(s):
    """PDFium uses STX for 36 embedded discretionary hyphens."""
    return "".join(str(s).split()).replace("\x02", "-")


def compare_grid(path, index):
    rows = opposite(path)
    require(len(rows) == 12872, "Annex 2B geometry")
    found = set()
    glyphs = 0
    for page, i, k, b, *cols in rows:
        if b == "0":
            continue
        require(b == "1" and k not in found, (k, "identity"))
        found.add(k)
        t = index[k][1]
        glyphs += int("\x02" in cols[0])
        if k == "2707500000":
            # A temperature symbol in the source is not portable. The runtime holds it.
            require("\uf8fb" in t[3] and "unreadable_glyph" in index[k][5], "missing temperature hold")
            cols[0] = clean(cols[0]).replace("250C", "250\uf8fbC")
        expected = [page, i, cols[-1], *cols[:-1]]
        require(list(map(clean, expected)) == list(map(clean, t[:10])), ("annex", page, k))
    require(len(found) == 8938 and glyphs == 36, "Annex 2B count")
    return len(found)


def psr_rows(path, offset):
    out = []
    with pdfium.PdfDocument(path) as doc:
        for n in range(684, 695):
            page = doc[n - 1 - offset]
            text = page.get_textpage()
            edges = sorted(
                (
                    (y, v)
                    for shape in page.get_objects(filter=[FPDF_PAGEOBJ_PATH])
                    for x, y, u, v in (shape.get_bounds(),)
                    if 539 < x < 540 and v - y > 9
                ),
                reverse=True,
            )
            for i, (y, v) in enumerate(edges[2:], 1):
                k, a, b, c = [
                    " ".join(text.get_text_bounded(left=left, bottom=y, right=u, top=v).split())
                    for left, u in [(72, 147), (154, 358), (367, 462), (471, 540)]
                ]
                if not k:
                    require(i == 1 and not (a or c) and out[-1][2] == n - 1, ("origin", n, i))
                    out[-1][5] += " " + b
                    out[-1][2] = n
                else:
                    out.append([n, i, n, k, a, b, c])
            text.close()
            page.close()
    return out


def gazette_lines(page, start=0, end=680):
    text = page.get_textpage()
    body = text.get_text_bounded(bottom=page.get_height() - end, top=page.get_height() - start)
    text.close()
    return [k.replace(".", "") for k in re.findall(r"[0-9]{2}\.[0-9]{2}\.[0-9]{6}", body)]


def official_lists(papers, index, changes):
    memberships = Counter()
    with pdfium.PdfDocument(papers["gazette"]) as doc:
        for n in range(4, 29):
            page = doc[n - 1]
            segments = (
                [("A", 0, 315), ("B", 315, 680)]
                if n == 6
                else [("B", 0, 205), ("C", 205, 680)]
                if n == 15
                else [("A" if n < 6 else "B" if n < 15 else "C" if n < 19 else "D", 0, 680)]
            )
            for letter, lo, hi in segments:
                cells = gazette_lines(page, lo, hi)
                if n == 6:
                    # The PDFium text layer repeats 57 A and 11 B
                    # identifiers on this page. Count each visible page/list
                    # position once, preserving real repeats across pages 6–7.
                    expected = (122, 65) if letter == "A" else (24, 13)
                    require((len(cells), len(set(cells))) == expected, "page 6 duplicates")
                    cells = set(cells)
                memberships.update((k, letter, n) for k in cells)
            page.close()
    changed = {new for _, _, _, _, _, new in changes if new}
    prior = Counter(
        (k, o[0], p) for k, _, _, o, *_ in index.values() if o and k not in changed for p, i in o[1]
    )
    require(prior == memberships and sum(prior.values()) == 2486, "Gazette 2059")
    for no, p, top, bottom in (("2143", 7, 300, 620), ("2143", 8, 39, 412), ("2158", 3, 265, 353)):
        with pdfium.PdfDocument(papers["amend" + no]) as doc:
            page = doc[p - 1]
            found = gazette_lines(page, top, bottom)
            expected = [
                k
                for num, n, _, _, old, new in changes
                if (num, n) == (no, p)
                for k in old + ([new] if new else [])
            ]
            require(found == expected, (no, p, "affected lines"))
            page.close()
    return sum(prior.values())


def old_digits(path):
    seen = {}
    prefix = heading = None
    with pdfium.PdfDocument(path) as doc:
        for n in range(34, 3079):
            page = doc[n - 1]
            text = page.get_textpage()
            column = text.get_text_bounded(left=715, bottom=49, right=764, top=565)
            for item in re.findall(r"[0-9]{2}\.[0-9]{2}|[0-9]{6}/[0-9]", column):
                if "." in item:
                    prefix = item.replace(".", "")
                    heading = n
                else:
                    seen.setdefault(prefix + item[:6], []).append([n, item[-1], heading])
            text.close()
            page.close()
    return seen


def domestic(papers, index):
    languages = []
    for lang in ("he", "en"):
        published = json.loads(papers[lang].read_bytes())["result"]
        indexed = {str(v["_id"]): v for v in published["records"]}
        require(len(indexed) == published["total"] == 13172, lang)
        languages.append(indexed)
    hebrew, english = languages
    found = set()
    for i, v in hebrew.items():
        code = v["CustomsItemFullClassification"]
        if int(v["CustomsItemCategoryID"]) != 1 or not re.fullmatch("[0-9]{10}/[0-9]", code):
            continue
        k = code[:10]
        require(english[i]["CustomsItemFullClassification"] == code and k not in found, (code, i))
        found.add(k)
        row = index[k][2]
        require(row[:2] == [int(i), code[-1]], code)
        for part, start in [
            ("GoodsDescription", 2),
            ("MeasurementUnitDescription", 4),
            ("CustomsTariff", 6),
            ("PurchaseTaxTariff", 10),
        ]:
            require([english[i][part], v[part]] == row[start : start + 2], (k, part))
        for attr, j in [
            ("CustomsTariffEndDate", 8),
            ("CustomsItemEndDate", 9),
            ("PurchaseTaxTariffEndDate", 12),
            ("PercentageCapAdditionTariff", 13),
        ]:
            require(v[attr] == row[j], (k, attr))
    require(found == {k for k, r in index.items() if r[2]} and len(found) == 8771, "national ids")
    return len(found)


def run(directory):
    folder = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
    raw = (folder / "il-sources.json").read_bytes()
    zipped = gzip.decompress((folder / "il-checked.json.gz").read_bytes())
    require(
        sha256(raw).hexdigest() == "78ab0089c4809903cfe103f440dc1a07d6b14fc567dcc7b9b0112a8bc544dedb",
        "source registry pin",
    )
    register = json.loads(raw)
    require(sha256(zipped).hexdigest() == register["rows_sha256"], "logical row pin")
    rows = json.loads(zipped)
    index = {r[0]: r for r in rows}
    require(len(index) == len(rows) == 9114, "unique codes")
    papers = {
        k: directory / p
        for k, p in {
            "annex": "research/U-IL.pdf",
            "rules": "research/legal/IL-en.pdf",
            "procedure": "research/legal/IL-import.pdf",
            "gazette": "research/legal/IL-order.pdf",
            "frame": "research/legal/IL-current",
            "entry": "research/legal/IL-embassy",
            "amend2143": "partner-il/public/order2143.pdf",
            "amend2158": "partner-il/public/order2158.pdf",
            "he": "partner-il/public/he-rows.json",
            "en": "partner-il/public/en-rows.json",
            "archive": "partner-il/public/taxbook.pdf",
        }.items()
    }
    for key, path in papers.items():
        require(sha256(path.read_bytes()).hexdigest() == register["sources"][key]["sha256"], key)
    print("Pinned sources", len(papers))
    print("Live English and Hebrew row pairs", domestic(papers, index))
    print("Gazette list references", official_lists(papers, index, register["changes"]))
    for k, delta in (("annex", 0), ("rules", 634)):
        mirrored = psr_rows(papers[k], delta)
        require(len(mirrored) == 121, ("PSR count", k))
        for a, b in zip(register["rules"], mirrored, strict=True):
            require(list(map(clean, a)) == list(map(clean, b)), ("PSR", k, a[3]))
        print("Complete PSR entries", k, len(mirrored))
    digits = old_digits(papers["archive"])
    require(len(digits) == 7994 and sum(map(len, digits.values())) == 8714, "printed archive entries")
    for k, row in index.items():
        require(row[6][0] == digits.get(k, []), (k, "printed check digit"))
    print("In-scope historical digit references", sum(bool(r[6][0]) for r in rows))
    print("Signed schedule lines", compare_grid(papers["annex"], index))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    run(parser.parse_args().root.resolve())
