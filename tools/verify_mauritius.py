"""Verify the Mauritius release with PDFium directly, without the builder.

This second reader uses the PDF's text stream, physical header anchors
and a separate transcription of selector order. It runs without network
access and accepts the same source folder as build_mauritius.py.
"""

from __future__ import annotations

import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
REGISTRY_SHA = "cd3cb69df6dc1df3c353b5c2c8b202d9885af5a5ea744bb1b7e8e7633d9ba7ff"
BOOK_SHA = "089c299d5278fb139cd8a393c7ca24255bbb29392a1d1f012dc1dc365d9f1645"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def publications(root, sources):
    paths = {}
    for name, item in sources.items():
        path = next(
            (
                p / f
                for p in (root, root / "legal", root.parent / "partner-extension")
                for f in (name, item["url"].rsplit("/", 1)[-1])
                if (p / f).is_file()
            ),
            None,
        )
        if not path:
            raise FileNotFoundError(name)
        require(sha256(path.read_bytes()).hexdigest() == item["sha256"], name)
        paths[name] = path
    return paths


def words(path, start, last):
    import pypdfium2 as fi

    with fi.PdfDocument(path) as doc:
        for n in range(start, last + 1):
            page = doc[n - 1]
            text = page.get_textpage()
            try:
                stream = text.get_text_range(errors="strict")
                require(len(stream) == text.count_chars(), f"PDFium glyph offset {n}")
                height = page.get_height()
                output = []
                for m in re.finditer(r"\S+", stream):
                    a, b = m.span()
                    x0, y0, x1, y1 = text.get_charbox(a)
                    right = text.get_charbox(b - 1)[2] if b > a + 1 else x1
                    output.append(((x0 + right) / 2, height - (y0 + y1) / 2, m[0]))
            finally:
                text.close()
                page.close()
            yield n, output


def clean(text):
    # PDFium represents five embedded end-of-line hyphens with U+FFFE
    # in Annex 3A. Preserve the boundary instead of dropping the glyph.
    return "".join(unicodedata.normalize("NFKC", text.replace("\ufffe", "-")).split())


def intervals(tokens, limit=107):
    # References in description cells and footnotes must not become rows.
    marks = [
        (i, t.replace(".", "").rstrip("*-"))
        for i, (x, y, t) in enumerate(tokens)
        if x < limit and re.fullmatch(r"\d{4}\.\d\d\.\d\d[-*]?", t)
    ]
    for idx, (start, code) in enumerate(marks):
        end = marks[idx + 1][0] if idx + 1 < len(marks) else len(tokens)
        yield start, code, tokens[start + 1 : end]


def annex(path, rows):
    seen = {}
    zones = (362, 427, 493, 547, 601, 659, 718, 784)
    for n, words_on_page in words(path, 1, 349):
        for _, code, run in intervals(words_on_page):
            page, desc, unit, base, category, annual, _ = rows[code]
            require(code not in seen and n == page, code)
            seen[code] = page
            run = [(x, y, s) for x, y, s in run if 102 < y < 553]
            title = clean("".join(s for x, y, s in run if x < 362))
            if code == "87042392":
                # p.303 clips text where it reaches the edge of the title cell.
                # The embedded (uncropped) run extends through the unit column.
                require(desc.endswith("knocked d") and title == clean(desc + "own condition" + unit), code)
            else:
                require(title == clean(desc + unit), f"Annex description {code}")
            if n == 19 and code == "03071100":
                # Five further zeros have no printed HS selector, base or stage.
                require([t for _, y, t in run if 316 < y < 319] == ["0"] * 5, "Orphan p.19 row")
                run = [(x, y, t) for x, y, t in run if y < 316]
            actual = ["".join(s for x, y, s in run if a <= x < b) for a, b in zip(zones, zones[1:])]
            expected = [clean(s) for s in (base, category, *annual)]
            require(actual == expected, f"Annex base, category or years {code}")
    require(seen.keys() == rows.keys() and len(seen) == 6874, "Annex coverage")
    return len(seen)


def rate_cells(tokens, anchors, integrated):
    # Pull only rate-shaped terms at the General and UAE header positions.
    # A wider margin for short words handles the wrapped kg quota unit.
    general, uae = anchors
    normal = "".join(
        t
        for x, y, t in tokens
        if abs(x - general) < (14 if integrated else 22) and re.fullmatch(r"\d+(?:\.\d+)?", t)
    )
    preference = []
    for x, y, t in tokens:
        dx = 26 if t in ("Kg", "at", "duty") else 17
        if abs(x - uae) < (dx if integrated else 27) and re.fullmatch(
            r"\d+(?:,\d+)*(?:\.\d+)?%?|Kg|at|duty", t
        ):
            preference.append(t)
    return normal, "".join(preference)


def anchors(prev, words_before, n, integrated):
    if integrated and n == 584:
        return prev
    idx, uae = next(
        (i, x) for i, (x, y, t) in reversed(list(enumerate(words_before))) if t == "UAE" and x > 650
    )
    general = next(
        x
        for x, y, t in reversed(words_before[:idx])
        if x > 190 and re.fullmatch("Gen(?:e(?:r(?:a(?:l)?)?)?)?", t)
    )
    return general, uae


def label_and_unit(code, row, run, nextpage):
    value = clean("".join(s for _, _, s in run)).lstrip("-")
    title = clean(row[1]).lstrip("-")
    unit = clean(row[2])
    if value.startswith(title + unit):
        return
    more = clean("".join(t for _, y, t in nextpage if y < 235))
    require(
        row[0] + 1 == row[10]
        and any(value.startswith(title[:i] + unit) and title[i:] in more for i in range(1, len(title))),
        f"Description or unit {code}",
    )


def domestic(path, rows, first, last, parents=()):
    current = bool(parents)
    pages = dict(words(path, first, last))
    seen = {}
    prior = None
    for n, tokens in pages.items():
        for i, code, run in intervals(tokens, 130 if first == 2 else 107):
            row = rows[code]
            require(code not in seen and row[0] == n, f"Domestic selector p.{n} {code}")
            seen[code] = n
            prior = anchors(prior, tokens[:i], n, current)
            normal, pref = rate_cells(run, prior, current)
            nextpage = pages.get(n + 1, [])
            if current and code == "73066190":
                require(n == 559 and row[10] == 560 and pref == "1,680,000", code)
                first_idx = next(intervals(nextpage))[0]
                _, tail = rate_cells(
                    nextpage[:first_idx], anchors(prior, nextpage[:first_idx], 560, True), True
                )
                pref += tail
            require(row[3] == normal and clean(row[4]) == pref, f"Domestic General or UAE cell {n} {code}")
            label_and_unit(code, row, run, nextpage)
    require(seen.keys() == rows.keys(), f"Domestic coverage {path.name}")
    if parents:
        txt = {n: clean("".join(t for _, _, t in ws)) for n, ws in pages.items()}
        for n, end, _, title in parents:
            value = clean(title).lstrip("-")
            if value in txt[n]:
                continue
            require(
                end == n + 1
                and any(value[:k] in txt[n] and value[k:] in txt[end] for k in range(1, len(value))),
                f"Heading p.{n}",
            )
    return len(seen)


# Physical order, with the two multi-heading ex rows identified by their
# first selector. An empty selector at the top of the next page continues
# the previous row. Page breaks must not create new product rules.
PSR = (
    "01 02 03 0305 04 0406 040390 05 06",
    "07 08 09 0901 0902 0905 0910 10 11 12",
    "13 14 15 16 17 1701 18 19 20",
    "2009 21 22 23 24 25 26 27 28 29",
    "30 31 32 33 34 35",
    "36 37 38 39 40 41 42 43",
    "44 45 46 47 48 49 50 51 52 53 54 55",
    "56 57 58 59 60 61 62 63 64 65 66 67 68 69",
    "70 71 7102 7106 7108",
    "7110 7107",
    "7117 72 73 74 75 76 78 79 80 81 82 83 84 85",
    "86 87 8709 8716 88 89 90",
    "91 9111 9112 9113 9114 92 93 94 95 96 9603",
    "97",
)


def origin(path, rules):
    bounds = (95, 239, 399, 479, 568)
    groups = ("selector", "description", "column3", "column4")
    observed = {k: "" for k in groups}
    expected = {k: "" for k in groups}
    count = 0
    for n, ws in words(path, 48, 61):
        by_page = PSR[n - 48].split()
        for key in by_page:
            require(rules[key]["page"] == n, key)
            count += 1
        for field, a, b in zip(groups, bounds, bounds[1:]):
            raw = "".join(s for x, y, s in ws if a < x < b and y > (200 if n == 48 else 159))
            ref = "".join(rules[k][field] for k in by_page)
            if field == "selector":
                require(clean(raw) == clean(ref), f"Selector sequence p.{n}")
            observed[field] += clean(raw)
            expected[field] += clean(ref)
    require(observed == expected and count == 118, "PSR descriptions or criteria changed")
    for group in [("7102", "7103", "7104"), ("7107", "7109", "7111")]:
        require(all(rules[k] == rules[group[0]] for k in group), group)
    return count


def verify(root):
    import pypdfium2 as fi

    blob = (DATA / "mu-sources.json").read_bytes()
    body = gzip.decompress((DATA / "mu-checked.json.gz").read_bytes())
    require(sha256(blob).hexdigest() == REGISTRY_SHA, "Changed source manifest")
    require(sha256(body).hexdigest() == BOOK_SHA, "Changed data release")
    registry = json.loads(blob)
    book = json.loads(body)
    paths = publications(root, registry["sources"])
    rows = book["editions"]
    return {
        "reader": "PDFium " + str(fi.PYPDFIUM_INFO),
        "sources": len(paths),
        "annex": annex(paths["MU-a.pdf"], book["annex"]),
        "psr": origin(paths["MU-portal-signed.pdf"], registry["rules"]),
        "entry": domestic(paths["MU-import-list.pdf"], rows["2025-04-01"], 2, 24),
        "phase": domestic(paths["MU-phase.pdf"], rows["2026-04-01"], 1, 10),
        "integrated": domestic(paths["MU.pdf"], rows["2026-10-01"], 20, 809, book["headings"]),
        "headings": len(book["headings"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.source), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
