"""Reproduce the UAE → Vietnam CEPA treaty schedule offline.

Use only the pinned Vietnamese Ministry PDFs. Preserve printed terms, including
X and CKD, and independently check every transition against Annex 2A. Treaty
commitments do not establish the rate applied to an individual import.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
from datetime import date
from decimal import Context, Decimal, ROUND_HALF_UP, localcontext
import hashlib
import json
from pathlib import Path
import re

import pypdf


FTA = "https://fta.gov.vn/files/Hi%E1%BB%87p%20%C4%91%E1%BB%8Bnh%20CEPA%20%28TV%29/"
NOTES = FTA + "2.1.%20Hang%20hoa%20-%20Phu%20luc%202A-clean.pdf"
TABLE = FTA + "2.3.Tieu%20Phu%20luc%202A-b-%20Bieu%20cam%20ket%20thue%20cua%20VN.pdf"
NOTES_SHA = "62c4dd99a6f9c94c5938791fcf4b4ae0bd3dc9555be791ce64165a4eb13ade6a"
TABLE_SHA = "5335b380902ab0462668aaed0e32ddee056eb3009caa24db11a16d4c2c53099b"
TREATY_SHA = "8acbb28626a2c4b970cfc3df763730810b2d78a8f716a5f6736f9d17ec4b7c84"
FIRST = date(2026, 2, 3)
STARTS = (FIRST,) + tuple(date(y, 1, 1) for y in range(2027, 2037))
PAGES = 673
FROZEN = "Giữ nguyên thuế suất cơ sở"
FLAGS = {"X": "excluded", "CKD": "no_longer_valid", "MFN": "base_frozen"}
COUNTS = {
    "A": 3564, "B3": 554, "B5": 617, "B5*": 5, "B5**": 17, "B5***": 33,
    "B7": 3894, "B10": 1381, "MFN": 1021, "X": 64, "CKD": 264,
}
CODE = re.compile(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}")
NUMBER = re.compile(r"(?:0|[1-9][0-9]{0,2})(?:,[0-9])?")
# Nominal x-centres of the printed table columns, in points.
# Columns 3–15 contain one base, one category and eleven years respectively.
CENTRES = (305, 349, 396, 432, 466, 501, 535, 570, 604, 638, 672, 708, 745)
CUTS = tuple((a + b) / 2 for a, b in zip(CENTRES, CENTRES[1:]))


def require(ok: bool, context) -> None:
    if not ok:
        raise ValueError(f"Vietnam source review required for {context}")


def encoded(value) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=False,
                       separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def checked_pdf(path: Path, sha256: str, n: int) -> pypdf.PdfReader:
    with path.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == sha256, path.name)
    pdf = pypdf.PdfReader(path)
    require(len(pdf.pages) == n, (path.name, "page count"))
    return pdf


def _expected(base: Decimal, category: str, year: int) -> Decimal:
    """Annex 2A §§A.4–5, C.3. For audit only, never fill a missing cell."""
    if category == "A":
        return Decimal(0)
    if category == "MFN":
        return base
    if category == "B5***":
        return base if year <= 5 else Decimal(0)
    if category in ("B5*", "B5**"):
        if year > 5:
            return Decimal(0)
        n = 5 if category == "B5*" else 3
        value = base - (base - 7) * min(year, n) / n
    else:
        # B3, B5, B7 and B10 have respectively 4, 6, 8 and 11 equal cuts.
        n = int(category[1:]) + 1
        value = base * max(n - year, 0) / n
    return value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def treaty_row(page: int, printed_code: str, base: str, label: str, raw_years: list[str]) -> dict:
    """Check the printed row, then preserve both its literal terms and normalized values."""
    require(type(page) is int and 1 <= page <= PAGES and isinstance(printed_code, str)
            and CODE.fullmatch(printed_code), "page or code")
    require(isinstance(raw_years, list) and len(raw_years) == 11
            and all(isinstance(s, str) for s in (base, label, *raw_years)),
            (page, printed_code, "source terms"))
    category = "MFN" if label == FROZEN else label
    require(category in COUNTS and label != "MFN", (page, printed_code, "category"))
    if category == "CKD":
        require(base == "CKD", (page, printed_code, "CKD base"))
    else:
        require(NUMBER.fullmatch(base), (page, printed_code, "base"))
    for year, raw in enumerate(raw_years, 1):
        where = (page, printed_code, category, year)
        if category in ("X", "CKD"):
            require(raw == category, where)
        else:
            require(NUMBER.fullmatch(raw), where)
            with localcontext(Context(prec=24, rounding=ROUND_HALF_UP)):
                expected = _expected(Decimal(base.replace(",", ".")), category, year)
            require(Decimal(raw.replace(",", ".")) == expected, where)
    return {
        "page": page,
        "base": base.replace(",", "."),
        "category": category,
        "periods": [s.replace(",", ".") for s in raw_years],
        "raw": {"code": printed_code, "base": base, "category": label, "periods": list(raw_years)},
        "flags": [FLAGS[category]] if category in FLAGS else [],
    }


def cells(page) -> list[tuple[float, float, str]]:
    """Capture native text tokens and the text matrix for this exact edition."""
    result = []

    def collect(text, matrix, text_matrix, _font, _size):
        if text.strip():
            require(list(matrix) == [1, 0, 0, 1, 0, 0], "unexpected page transform")
            result.append((float(text_matrix[4]), float(text_matrix[5]), text.strip()))

    page.extract_text(visitor_text=collect)
    return result


def _categories(items):
    """The frozen-base labels wrap onto two lines in the category column."""
    entries = iter(items)
    for y, text in entries:
        if text == "Giữ nguyên":
            y2, suffix = next(entries, (y, ""))
            require(suffix == "thuế suất cơ sở" and 9.6 < y - y2 < 9.9, "wrapped category")
            yield (y + y2) / 2, FROZEN
        else:
            yield y, text


def page_rows(page_number: int, tokens):
    """Pair the spatially ordered columns and check each row against its own baseline.

    A wrapped description may put its code several lines above the numeric cells.
    Rates share one baseline. Nothing may cross into an adjacent tariff row.
    """
    codes = []
    cols = [[] for _ in CENTRES]
    title = []
    ending = []
    for x, y, text in tokens:
        if page_number == 1 and y > 465:
            title.append(text)
            continue
        if page_number == PAGES and text == "*":
            ending.append(y)
            continue
        if x < 110:
            if CODE.fullmatch(text):
                codes.append((y, text))
            else:
                require(re.fullmatch(r"(?:[0-9]{2}\.[0-9]{2}|[0-9]{4}\.[0-9]{2})", text),
                        (page_number, "HS heading"))
        elif x >= 285:
            col = bisect_right(CUTS, x)
            require(abs(CENTRES[col] - x) <= (15 if col == 1 else 5), (page_number, x))
            cols[col].append((y, text))
    if page_number == 1:
        require("TIỂU PHỤ LỤC 2A-b" in title and "(HS 2022)" in title
                and "BIỂU CAM KẾT THUẾ QUAN CỦA VIỆT NAM" in title
                and [t for t in title if t.startswith("Năm ")] == [f"Năm {n}" for n in range(1, 12)]
                and [t for t in title if re.fullmatch(r"\([0-9]+\)", t)] == [f"({n})" for n in range(1, 16)],
                "Appendix 2A-b table header")
    if page_number == PAGES:
        require(len(ending) == 15 and min(ending) == max(ending), "end of schedule")
    codes.sort(reverse=True)
    for col in cols:
        col.sort(reverse=True)
    cols[1] = list(_categories(cols[1]))
    require(codes and all(len(col) == len(codes) for col in cols), (page_number, "column counts"))
    for i, (y_code, code) in enumerate(codes):
        y_base, base = cols[0][i]
        y_label, label = cols[1][i]
        require(-0.6 <= y_code - y_base <= 102 and abs(y_label - y_base) < 0.2,
                (page_number, code, "alignment"))
        if i + 1 < len(codes):
            require(y_base - codes[i + 1][0] >= 10, (page_number, code, "adjacent row"))
        years = [column[i] for column in cols[2:]]
        require(all(y == y_base for y, value in years), (page_number, code, "shifted year"))
        yield code.replace(".", ""), treaty_row(page_number, code, base, label, [s for y, s in years])


def validate_register(rows: dict) -> None:
    require(Counter(r["category"] for r in rows.values()) == COUNTS, "treaty category counts")
    require(list(rows) == sorted(rows), "HS8 order")
    require(hashlib.sha256(encoded(rows)).hexdigest() == TREATY_SHA, "treaty output checksum")


def read_treaty(path: Path) -> dict:
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == TREATY_SHA, "treaty input checksum")
    rows = json.loads(raw)
    validate_register(rows)
    return rows


def extract_treaty(evidence: Path) -> dict:
    """Read and validate the 673 treaty pages without assuming any domestic rate."""
    notes = checked_pdf(evidence / "fta2a.pdf", NOTES_SHA, 6)
    require("HS) 2022" in notes.pages[3].extract_text(), "§C.2 nomenclature")
    table = checked_pdf(evidence / "fta2ab.pdf", TABLE_SHA, PAGES)
    rows = {}
    for n, page in enumerate(table.pages, 1):
        for code, row in page_rows(n, cells(page)):
            require(code not in rows, (n, code, "duplicate HS8"))
            rows[code] = row
    validate_register(rows)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True, help="Folder with fta2a.pdf and fta2ab.pdf")
    parser.add_argument("--output", type=Path, help="Optional treaty.json destination")
    args = parser.parse_args()
    rows = extract_treaty(args.evidence)
    if args.output:
        require(args.output.suffix == ".json", "expected JSON output path")
        args.output.write_bytes(encoded(rows))
    print(json.dumps({"rows": len(rows), "cells": len(rows) * 11, "sha256": TREATY_SHA,
                      "first_year": str(FIRST), "year_11": str(STARTS[-1]), "categories": COUNTS},
                     sort_keys=True))


if __name__ == "__main__":
    main()
