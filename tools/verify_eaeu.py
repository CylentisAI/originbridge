"""Replay all EAEU tariff pages with PDFium against the saved release.

PyMuPDF supplies vertical coordinates of codes only. PDFium independently
reads each code and cell from bounded rectangles. Terminal scanned page 813
is checked against separately extracted signed tariff cells and the names
in the CET. Run python tools/verify_eaeu.py <public-source-folder>.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import re

import fitz
import pypdfium2 as pdfium

from authority_source import DATA, clean, require, sha
from build_eaeu import official, TREATY, KZ, LIST, text_lines, read_chapters, comparable


def within(page, lo, hi, one, two):
    h = page.get_height()
    z = page.get_textpage()
    try:
        for key, y0, y1 in one:
            code = z.get_text_bounded(lo, h - y0 - 6, hi, h - y0 + 13)
            vs = [z.get_text_bounded(x, h - y1, a, h - y0 + 11.7) for x, a in two]
            yield key, clean(code), list(map(clean, vs))
    finally:
        z.close()


def proofs(path, ls, columns):
    ranges = defaultdict(list)
    for k, (p, y, *r) in ls.items():
        ranges[p].append((k, y))
    out = {}
    bypage = sorted(ranges)
    with pdfium.PdfDocument(path) as d:
        for i, p in enumerate(bypage):
            lines = sorted(ranges[p], key=lambda a: a[1])
            top = [
                (
                    k,
                    y,
                    lines[j + 1][1] - (17.2 if len(columns[2]) == 1 and columns[2][0][0] == 422 else 12.3)
                    if j + 1 < len(lines)
                    else 320
                    if columns[0] == 80 and p == 304
                    else 999,
                )
                for j, (k, y) in enumerate(lines)
            ]
            page = d[p - 1]
            try:
                out.update({k: (c, v) for k, c, v in within(page, columns[0], columns[1], top, columns[2])})
            finally:
                page.close()
    return out


def n(s):
    return re.sub(r"[\s\u200b]+", "", s).replace("–", "-").replace("²", "2").replace("³", "3")


def read_english(pdf, pl):
    bounds = (14.04, 64, 199.04, 258, *[323.76 + 62.4 * i for i in range(9)])
    out = []
    for p, lines in pl:
        if 165 <= p <= 455:
            pts = [(y, t) for x, y, t, *_ in lines if x < 65 and y > 71]
            page = pdf[p - 1]
            h = page.get_height()
            text = page.get_textpage()
            try:
                for i, (y, t) in enumerate(pts):
                    lower = (pts[i + 1][0] - 5.4) if i + 1 < len(pts) else 561.1
                    cells = [
                        clean(text.get_text_bounded(x, h - lower, r, h - y + 5.35))
                        for x, r in zip(bounds, bounds[1:])
                    ]
                    out.append([p, i + 3, cells])
            finally:
                text.close()
                page.close()
    return out


def first_pass(paths, items):
    with fitz.open(paths[TREATY]) as doc, pdfium.PdfDocument(paths[TREATY]) as pdf:
        rows = read_english(pdf, ((p, lines) for p, lines in text_lines(doc) if 165 <= p <= 455))
    expected = sorted(
        (z["page"], z["row"], key, z) for key, item in items.items() for z in (item["signed"] or [])
    )
    require(len(rows) == len(expected) == 13130, "English page geometry")
    for (p, i, got), (page, row, key, z) in zip(rows, expected):
        reference = [("ex " if z["part"] else "") + key, z["label"], z["category"], z["base"], *z["periods"]]
        require((p, i) == (page, row) and list(map(n, got)) == list(map(n, reference)), (p, i, key, got))
    return len(rows)


def locate(path, kind):
    coords = {}
    with fitz.open(path) as doc:
        for p, lines in text_lines(doc):
            if p > (304 if kind == "wto" else 812):
                continue
            for x, y, text, r, z in lines:
                if x > (178 if kind == "wto" else 124):
                    continue
                if kind == "wto" and (p == 1 and y < 732 or p == 304 and y >= 321):
                    continue
                if hit := re.match(r"(?:из )?(\d{4} \d{2} \d{3} \d)", text):
                    k = n(hit[1])
                    require(k not in coords, k)
                    coords[k] = (p, y)
    return coords


def rates(got, items, kind):
    for k, (code, v) in got.items():
        require(k in n(code), (k, code))
        row = items[k][kind]
        if kind == "board":
            expected = row["periods"]
        else:
            suffix = {"cet": "С)", "wto": ""}[kind]
            expected = [row["rate"] + (str(row["note"]) + suffix if row["note"] is not None else "")]

        def parts(a):
            return [n(x).replace("C)", "С)") for x in a]

        require(parts(v) == parts(expected), (k, expected, v))
    return len(got)


def local_cet(paths, refs):
    by_chapter = defaultdict(dict)
    for ch, p, grid in read_chapters(paths, refs):
        ends = [y for x, y, t, *_ in grid if x > 390 and "США)" in t]
        if not ends:
            continue
        for x, y, text, *_ in grid:
            if y <= ends[-1] or x > 120:
                continue
            if m := re.match(r"(?:\+ )?(\d{4} \d{2} \d{3} \d)", text):
                by_chapter[ch][n(m[1])] = (p, y)
    got = {}
    for ch, name in refs.items():
        got.update(proofs(paths[name], by_chapter[ch], (80, 185, [(444, 564)])))
    return got


def verify(folder):
    paths, records, refs = official(folder)
    manifest = json.loads((DATA / "manifest.json").read_bytes())["checks"]
    data = gzip.decompress((DATA / "eaeu-checked.json.gz").read_bytes())
    registry = (DATA / "eaeu-sources.json").read_bytes()
    require(
        sha(data) == manifest["eaeu-checked.json.gz"] and sha(registry) == manifest["eaeu-sources.json"],
        "Evidence release",
    )
    require(json.loads(registry) == records, "Changed inputs")
    items = json.loads(data)["items"]
    english = first_pass(paths, items)
    board = proofs(
        paths[LIST],
        locate(paths[LIST], "board"),
        (36, 135, [(357 + 56.7 * i, 357 + 56.7 * (i + 1)) for i in range(8)]),
    )
    require(rates(board, items, "board") == 7917, "113 printed codes")
    scanned = {k: x for k, x in items.items() if x["board"] and x["board"]["page"] == 813}
    require(len(scanned) == 5, "Final image")
    for key, x in scanned.items():
        require(x["board"]["label"] == x["cet"]["label"], key)
        require(
            list(map(comparable, x["board"]["periods"])) == list(map(comparable, x["signed"][0]["periods"])),
            key,
        )
    wto = proofs(paths[KZ], locate(paths[KZ], "wto"), (80, 185, [(422, 564)]))
    require(rates(wto, items, "wto") == 3876, "KZ")
    cet = local_cet(paths, refs)
    require(rates(cet, items, "cet") == 13295, "CET")
    return dict(
        files=len(records),
        release=sha(data),
        english_rows=english,
        english_cells=english * 12,
        decision_codes=len(board),
        decision_rates=len(board) * 8,
        scanned_codes=len(scanned),
        scanned_crosscheck=8 * len(scanned),
        national_terms=len(wto),
        union_terms=len(cet),
        differences=0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(verify(parser.parse_args().folder), indent=2))
