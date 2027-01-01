"""Offline English display labels from Vietnam's bilingual EICN, Circular 31/2022.

Use PyMuPDF for the physical table grid and pypdf for independent text checks.
The resulting title and ancestors are display aids. The official notes and
classification still control. This module never downloads source documents.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import unicodedata

if __package__:
    from . import vn_treaty as treaty
else:
    import vn_treaty as treaty

PINS = Path(__file__).with_name("vn-origin-pins.json")
SOURCES_SHA = "9ab7c2b4e35a36624570e6f4f779693cf1826c9ee90ef155a5b15bd7e6325e5a"
EICN_SHA = "c65bf3cae06ec1f5902b1408653ee94d8effaf5d73eb933d6bad2d7389864eb1"
VOLUMES = tuple(f"eicn-{i:02}" for i in range(1, 19))
HEADER = ("Mã hàng", "Mô tả hàng hóa", "Đơn vị tính", "Code", "Description", "Unit of quantity")
HS = re.compile(r"(?:[0-9]{2}\.[0-9]{2}|[0-9]{4}\.[0-9]{2}(?:\.[0-9]{2})?)")
DASHES = re.compile(r"^(?:-\s*)*")


def sources() -> dict:
    items = json.loads(PINS.read_bytes())["sources"]
    treaty.require(hashlib.sha256(treaty.encoded(items)).hexdigest() == SOURCES_SHA, "source pins")
    return items


def _flat(text: str) -> str:
    return "".join(unicodedata.normalize("NFKC", text).split())


def _page_grid(page):
    """The facsimile is rotated. Group the ruled cell edges along each row.

    Multiple grids and variable margins occur, so recover columns from the row's
    own drawn edges. Assign words by their centres in original stream order.
    """
    rules = defaultdict(list)
    for drawing in page.get_cdrawings():
        for item in drawing["items"]:
            if item[0] != "re":
                continue
            x, y, right, bottom = (round(z, 2) for z in item[1])
            if right - x > 9 and bottom - y < 1:
                rules[x, right].append(y)
    if len({y for walls in rules.values() for y in walls}) < 5:
        return
    intervals = sorted(rules)
    starts = [x for x, right in intervals]
    rows = [[[] for _ in range(6)] for _ in intervals]
    for x, y, right, bottom, token, *_ in page.get_text("words"):
        cx = (round(x, 2) + round(right, 2)) / 2
        cy = (round(y, 2) + round(bottom, 2)) / 2
        pos = bisect_right(starts, cx) - 1
        if pos < 0 or cx >= intervals[pos][1]:
            continue
        edges = sorted(rules[intervals[pos]])
        # In vol. 6 p. 78 two cells lack the outer English unit edge.
        if len(edges) == 6 and edges[0] == 152.19:
            edges.insert(0, 78)
        treaty.require(len(edges) == 7, "six-column EICN grid")
        col = bisect_right(edges, cy) - 1
        if 0 <= col < 6:
            rows[pos][5 - col].append(token)
    for row in rows:
        yield tuple(" ".join(cell).strip() for cell in row)


def _checked_cells(source, page, fields, flat_text):
    code, vi, vi_unit, english_code, en, unit = fields
    if source == "eicn-10" and page in (66, 67) and code.startswith("7013."):
        # The unit spans the cell border on ten glassware lines. Require the
        # exact Vietnamese unit prefix and two matching complete printed codes.
        treaty.require(vi_unit == "" and english_code == "kg/chiếc/bộ" + code,
                       (source, page, code, "glassware"))
        english_code = english_code[len("kg/chiếc/bộ"):]
    where = (source, page, code)
    treaty.require(code == english_code and (not code or HS.fullmatch(code)), where)
    treaty.require(_flat(code + en + unit) in flat_text, (*where, "English text"))
    treaty.require(bool(unit) == (len(code) == 10), (*where, "unit"))
    treaty.require(not code or en, (*where, "empty title"))
    treaty.require("\ufffd" not in en + unit, (*where, "damaged characters"))
    depth = DASHES.match(en).group().count("-")
    treaty.require(depth == DASHES.match(vi).group().count("-"), (*where, "bilingual depth"))
    return code.replace(".", ""), depth, DASHES.sub("", en), unit


def _display_title(text: str) -> str:
    # Retain hyphens in line-wrapped compounds as well as conjunctions such
    # as "mono- or di-". A trailing colon belongs to the parent indentation.
    return re.sub(r"(?<=\w)- (?!(?:or|and)\b)(?=\w)", "-", text.rstrip(":"))


def _ancestry(records):
    chain, results = [], {}
    for code, depth, title, unit, source, page, end_page in records:
        treaty.require(len(chain) >= depth and title, (source, page, code, "missing parent"))
        chain = chain[:depth]
        treaty.require(not code or all(code.startswith(x["code"]) for x in chain),
                       (source, page, code, "heading prefixes"))
        row = {"title": _display_title(title), "source": source, "page": page, "through_page": end_page}
        if len(code) == 8:
            treaty.require(code not in results, (source, page, code, "duplicate HS8"))
            results[code] = {**row, "parents": chain.copy(), "unit": unit}
        else:
            chain.append({**row, "code": code})
    return results


def read_eicn(path: Path) -> dict:
    raw = path.read_bytes()
    treaty.require(hashlib.sha256(raw).hexdigest() == EICN_SHA, "EICN input checksum")
    return json.loads(raw)


def extract_eicn(evidence: Path, schedule: dict) -> dict:
    import pymupdf

    docs = sources()
    records = []
    headers = fragments = total = 0
    for source in VOLUMES:
        meta = docs[source]
        path = evidence / (source + ".pdf")
        independent = treaty.checked_pdf(path, meta["sha256"], meta["pages"])
        with pymupdf.open(path) as volume:
            treaty.require(len(volume) == meta["pages"], (source, "page count"))
            for page in volume:
                number = page.number + 1
                cells = list(_page_grid(page))
                if not cells:
                    continue
                flat = _flat(independent.pages[page.number].extract_text())
                for number_in_table, fields in enumerate(cells, 1):
                    total += 1
                    if fields == HEADER:
                        headers += 1
                        continue
                    code, depth, title, unit = _checked_cells(source, number, fields, flat)
                    if not code and not title:
                        continue
                    if not code and not depth:
                        treaty.require(number_in_table == 2 and records
                                       and records[-1][4:6] == [source, number - 1],
                                       (source, number, "unattached continuation"))
                        records[-1][2] += " " + title
                        records[-1][6] = number
                        fragments += 1
                    else:
                        records.append([code, depth, title, unit, source, number, number])
    treaty.require((total, headers, fragments) == (19242, 1493, 84), "EICN grid coverage")
    result = _ancestry(records)
    treaty.require(list(result) == list(schedule), "EICN and Appendix 2A-b code alignment")
    counts = Counter(x["source"] for x in result.values())
    treaty.require(counts == {name: docs[name]["hs8"] for name in VOLUMES}, "EICN volumes")
    treaty.require(hashlib.sha256(treaty.encoded(result)).hexdigest() == EICN_SHA, "EICN output checksum")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True, help="Folder with eicn-01.pdf … eicn-18.pdf")
    parser.add_argument("--treaty", type=Path, help="Defaults to treaty.json in the evidence folder")
    parser.add_argument("--output", type=Path, help="Optional eicn.json destination")
    args = parser.parse_args()
    schedule = treaty.read_treaty(args.treaty or args.evidence / "treaty.json")
    labels = extract_eicn(args.evidence, schedule)
    if args.output:
        treaty.require(args.output.suffix == ".json", "expected JSON output path")
        args.output.write_bytes(treaty.encoded(labels))
    print(json.dumps({"rows": len(labels), "documents": len(VOLUMES), "sha256": EICN_SHA}, sort_keys=True))


if __name__ == "__main__":
    main()
