"""Compare the separately published Jordan Gazette table with the UAE annex index, as printed.
Offline rebuild. Requires PyMuPDF 1.27.2.3 and Beautiful Soup 4 for the six
archived legacy displays. The other 25 are minimal non-session receipts.
Run after the UAE schedule build and before sealing the partner manifest.

No tariff arithmetic or 11-digit mapping. This extractor reads the Gazette's actual vector
rules to identify rows, validates all four column grids and assigns each native word by centre.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
GAZETTE_SHA = "2a01ea7d63e982393482fc1f954580bbdb24a6f47df3c83f3d67a2c034f84a71"
UAE_SHA = "4921030793a6f0d99057e934b6199fb1759c960b9e753971037bde000757ac91"
TABLE = range(127, 288)
COLUMNS = (52, 121, 434, 479, 528)
SEGMENTS = ((52, 121), (121, 434), (435, 479), (479, 528))
HEADERS = ("HS code", "Description", "MFN", "GAFTA")
# First physical row below these repeated headers is a wrapped description only.
CONTINUED = {
    132: "0304410000",
    133: "0304930000",
    182: "3827200000",
    202: "5206440000",
    205: "5405000000",
    219: "6703000000",
    262: "8518101000",
    263: "8524123000",
}
RATE = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?: JD/Liter|%)?")


def check(test, msg):
    if not test:
        raise ValueError(msg)


def digest(raw):
    return sha256(raw).hexdigest()


def packed(obj):
    return (
        json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n"
    ).encode("utf-8")


def cells(page):
    number = page.number + 1
    rectangles = [dr["rect"] for dr in page.get_drawings() if dr["items"][0][0] == "re"]
    y_by_col = defaultdict(list)
    verticals = Counter()
    for r in rectangles:
        if r.height < 1.1 and r.width > 20:
            y_by_col[(round(r.x0), round(r.x1))].append(round(r.y0, 2))
        if r.height > 8 and r.width < 1.1:
            verticals[round(r.x0)] += 1
    edges = sorted(y_by_col[SEGMENTS[0]])
    check(len(edges) >= 3 and len(set(edges)) == len(edges), f"Broken first column grid on p.{number}")
    check(all(sorted(y_by_col[x]) == edges for x in SEGMENTS), f"Broken horizontal grid on p.{number}")
    check(all(verticals[x] == len(edges) - 1 for x in COLUMNS), f"Broken vertical grid on p.{number}")
    grid = [[[] for _ in SEGMENTS] for _ in edges[1:]]
    page_header = []
    for x0, y0, x1, y1, word, *_ in page.get_text("words"):
        x = (x0 + x1) * 0.5
        y = (y0 + y1) * 0.5
        n = bisect_right(edges, y) - 1
        col = bisect_right(COLUMNS, x) - 1
        if y < edges[0]:
            page_header.append(word)
            continue
        check(0 <= n < len(grid) and 0 <= col < len(SEGMENTS), f"Word outside grid on p.{number} row {n}")
        grid[n][col].append(word)
    check(str(number - 2) in page_header, f"Page number on p.{number}")
    table = [tuple(" ".join(cell) for cell in line) for line in grid]
    check(table[0] == HEADERS, f"Headers changed on p.{number}")
    return edges, table


def extract_page(page):
    number = page.number + 1
    edges, table = cells(page)
    for pos, (code, label, mfn, gafta) in enumerate(table[1:], 1):
        if number in CONTINUED and pos == 1:
            check(label and not any((code, mfn, gafta)), f"Wrapped description changed p.{number}")
            continue
        check(
            re.fullmatch("[0-9]{9,10}", code) and label and RATE.fullmatch(mfn) and RATE.fullmatch(gafta),
            f"Incomplete p.{number}, row {pos} ({code}, {mfn}, {gafta})",
        )
        yield (number, pos, code, mfn, gafta)


def extract(path):
    import pymupdf as fitz

    check(digest(path.read_bytes()) == GAZETTE_SHA, "Wrong Gazette edition")
    result = []
    with fitz.open(path) as doc:
        check(len(doc) == 807, "Wrong Gazette page count")
        for n in TABLE:
            if n in CONTINUED:
                check(result[-1][2] == CONTINUED[n], f"Unexpected wrapping into p.{n}")
            result.extend(extract_page(doc[n - 1]))
    return result


def references(data=DATA):
    """Restore UAE page order using existing page transcriptions as anchors."""
    raw = gzip.decompress((data / "JO.json.gz").read_bytes())
    checked = (data / "jo-cells.json").read_bytes()
    mf = json.loads((data / "manifest.json").read_bytes())
    check(
        digest(raw) == mf["markets"]["JO"]["sha256"] and digest(checked) == mf["checks"]["jo-cells.json"],
        "Unpinned UAE input",
    )
    visual = json.loads(checked)
    check(visual["sha256"] == UAE_SHA and visual["pages"] == [15, 155], "Different UAE edition")
    indexed = json.loads(raw)
    check(len(indexed) == 6996 and len(visual["row_counts"]) == 141, "UAE count drift")
    anchors = {(p, i): (code, b, g) for p, i, code, b, g in visual["rows"]}
    identified = {(p, code): (b, g) for p, i, code, b, g in visual["rows"]}
    check(len(identified) == len(anchors) == len(visual["rows"]), "Duplicate transcription")
    rest = defaultdict(list)
    seen = set()
    for code, p, b, c, g, kind in indexed:
        check((p, code) not in seen and len(g) == 1 and not c and len(code) == 10, "Invalid UAE row")
        seen.add((p, code))
        if (p, code) in identified:
            check(identified.pop((p, code)) == (b, g[0]), "Conflicting UAE transcript")
        else:
            rest[p].append((code, b, g[0]))
    check(identified == {(102, "721310000"): ("25%", "0")}, "Unexpected short item")
    uae = []
    for p, count in enumerate(visual["row_counts"], 15):
        ordered = sorted(rest[p], reverse=True)
        for i in range(1, count + 1):
            row = anchors.pop((p, i), None) or (ordered.pop() if ordered else None)
            check(row, f"Missing UAE row {p}/{i}")
            uae.append((p, i, *row))
        check(not ordered, "Excess UAE rows")
    check(not anchors and len(uae) == 6997, "UAE physical total mismatch")
    return uae


def reconcile(uae, gazette):
    check(len(uae) == len(gazette) == 6997, "Count mismatch")
    return [(i, x, y) for i, (x, y) in enumerate(zip(uae, gazette), 1) if x[2:] != y[2:]]


LETTER = re.compile("[\u0621-\u064a]")
LIGATURE = set("اأإآ")
BOUNDARY = re.compile(r"^(?:[-–ـ]\s*)+|(?:\s*[-–ـ])+$")
TERMINAL = '."،:؛)'


def clusters(span):
    chars = span["chars"]
    i = 0
    while i < len(chars):
        data = chars[i]
        i += 1
        text = data["c"]
        if text.isspace():
            continue
        x0, _, x1, _ = data["bbox"]
        if text in LIGATURE and x1 - x0 < 0.01:
            check(i < len(chars) and chars[i]["c"] == "ل", "Unexpected lam-alef glyph")
            x0, _, x1, _ = chars[i]["bbox"]
            text = "ل" + text
            i += 1
        yield text, x0, x1


def logical_order(glyphs):
    """Repair premature punctuation only between contiguous RTL letters.

    A PDF text run can emit its leftmost punctuation before a suffix or
    word that is visibly to the right of the mark. Distances are PDF points
    in this one pinned source. Never reorder letters, digits or whole runs.
    """
    output = list(glyphs)
    i = 1
    while i < len(output) - 1:
        mark, x, _ = output[i]
        if mark not in TERMINAL:
            i += 1
            continue
        j = i + 1
        while (
            j < len(output)
            and (output[j][0] in TERMINAL or unicodedata.combining(output[j][0][0]))
            and 0 <= output[j][1] - output[j - 1][1] < 6
        ):
            j += 1
        previous, right, _ = output[i - 1]
        if not (
            j < len(output)
            and LETTER.search(previous)
            and previous != "ـ"
            and LETTER.search(output[j][0])
            and output[j][1] > output[j - 1][1]
            and -1.3 <= right - output[j][2] <= 5
            and output[j][1] - x > 5
        ):
            i = j
            continue
        k = j
        while k < len(output) and output[k][1] > x:
            if k != j and output[k][1] > output[k - 1][1] + 0.4:
                break
            k += 1
        if k > j and 0 <= output[k - 1][1] - output[j - 1][1] <= 10:
            output[i:k] = output[j:k] + output[i:j][::-1]
            i = k
        else:
            i = j
    return output


def render_line(glyphs):
    # Preserve logical PDF runs, repairing ligature decomposition and measuring
    # real word gaps. Word's RTL fragments place spare spaces on the wrong side.
    # In some mixed-direction cells the closing punctuation was emitted before
    # the run to its right. The printed position, not the word, determines it.
    glyphs = logical_order(glyphs)
    i = 0
    while i < len(glyphs) and glyphs[i][0] in {"-", "–", "ـ"}:
        i += 1
    j = i
    while j < len(glyphs) and (glyphs[j][0] in TERMINAL or unicodedata.combining(glyphs[j][0][0])):
        j += 1
    if i < j < len(glyphs) and LETTER.search(glyphs[j][0]) and glyphs[j][1] > glyphs[j - 1][1]:
        k = j
        while k < len(glyphs) and glyphs[k][1] > glyphs[i][1]:
            k += 1
        glyphs[i:k] = glyphs[j:k] + glyphs[i:j][::-1]
    pieces = []
    prev = None
    for text, x0, x1 in glyphs:
        if prev:
            last, left, right = prev
            gap = max(x0 - right, left - x1)
            if gap > 1.4:
                pieces.append(" ")
        pieces.append(text)
        if not unicodedata.combining(text[0]):
            prev = text, x0, x1
    line = "".join(pieces)
    return line.strip()


def readable(lines):
    text = " ".join(lines)
    text = BOUNDARY.sub("", text)
    text = re.sub("ـ+", "", text)
    text = re.sub(r"\s+([،؛.,:%)\]])", r"\1", text)
    text = re.sub(r"([(\[])\s+", r"\1", text)
    # Where the source prints the stop immediately after the indent, display
    # it as terminal punctuation, without losing any word or number.
    text = re.sub(r"^\.\s+([أ-ي]+)$", r"\1.", text)
    text = " ".join(text.split())
    return text


def description_page(page):
    def val(s):
        return Counter(c for c in s if not c.isspace() and c not in "ـ-–")

    number = page.number + 1
    edges, table = cells(page)
    rows = defaultdict(lambda: defaultdict(list))
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                x0, y0, x1, y1 = span["bbox"]
                ri = bisect_right(edges, (y0 + y1) * 0.5) - 1
                if ri > 0 and 120 < x0 < 434:
                    y = round(span["origin"][1])
                    rows[ri][y].extend(clusters(span))
    check(sorted(rows) == list(range(1, len(table))), f"Missing description on p.{number}")
    for index, lines in rows.items():
        code, label, mfn, gafta = table[index]
        logical = [render_line(lines[y]) for y in sorted(lines)]
        text = readable(logical)
        check(val(label) == val(text), f"Glyph mismatch on p.{number}, row {index} {code}")
        check(text, f"No description on p.{number}, row {index} {code}")
        yield (number, index, code, text)


def describe(path):
    import pymupdf as fitz

    check(digest(path.read_bytes()) == GAZETTE_SHA, "Wrong Gazette")
    output = []
    with fitz.open(path) as pdf:
        for no in TABLE:
            for n, i, code, text in description_page(pdf[no - 1]):
                if not code:
                    check(i == 1 and output[-1][2] == CONTINUED[n], f"Wrong continuation on p.{n}")
                    output[-1][3] += " " + text
                else:
                    output.append([n, i, code, text])
    return output


# Public GETs were independently matched to the original agreement-register
# downloads. This permits direct PDF page links without a new search session.
SOURCES = [
    [
        "jc-uae-instrument",
        "https://services.customs.gov.jo/JCcits/Agreements/%d8%a7%d9%84%d8%a5%d9%85%d8%a7%d8%b1%d8%a7%d8%aa2.pdf",
        "2a01ea7d63e982393482fc1f954580bbdb24a6f47df3c83f3d67a2c034f84a71",
        807,
        "Jordan Official Gazette · Supplement 5971 · UAE–Jordan CEPA",
    ],
    [
        "jc-uae-rules",
        "https://services.customs.gov.jo/JCcits/Origins/%d8%a7%d9%84%d8%a5%d9%85%d8%a7%d8%b1%d8%a7%d8%aa2.pdf",
        "8170e34e52888c17d9191b9f9914728ab2ff0891ac592fd064bdd7b2110c75d9",
        19,
        "Jordan Customs · Emirates 2 · Chapter 7 origin provisions",
    ],
    [
        "jc-arab-rules",
        "https://services.customs.gov.jo/JCcits/Origins/%d9%85.%d8%aa.%d8%ad.%d8%b9.pdf",
        "d31a6cb2695719fb0481f54b607921c83ad6031a6302afc10610f5e61e2be4c6",
        103,
        "Jordan Customs · Arab agreement tab · 2007 committee report",
    ],
    [
        "zci-28-attached",
        "https://www.zci.org.jo/sites/default/files/tmym_dyr_ljmrk_rqm_28_lsn_2025_lkhs_bdkhwl_tfqy_lshrk_lqtsdy_lshml_byn_lrdn_wlmrt_hyz_lnfdh.pdf",
        "75a65e90e380e60a88b0812c39d780511e1713ae08b7aa4915de39e4179617b6",
        3,
        "Jordan Customs · Circular 28/2025 · Zarqa Chamber copy",
    ],
    [
        "jc-declaration",
        "https://asytrade.customs.gov.jo/downloads/downloadReportFile?fileName=declaration_entry_for_asycuda.pdf",
        "99a614adca65d78bdb4f31b4afca36bc7eab61de4336624aac1518d8f5d91964",
        28,
        "Jordan Customs · ASYCUDA declaration guide",
    ],
    [
        "regional-guide",
        "https://zarqachamber.org/a1032022.pdf",
        "ea30c6587a8bc924c38d2f4a985945f8d3740e4cae31fdd742c604669f06851c",
        89,
        "League of Arab States · Arabic guide to origin rules · Zarqa Chamber copy",
    ],
]
UAE_CELLS = "3fe60994203a2bd84aacbe206364101799db7cbfcd676eff16a9ef981fffca5f"
GAZETTE_CELLS = "e026a5f1525ac76ac3ecc8907418f496013b712993d044d5387b773585cc5bf3"
LABEL_CELLS = "06583998a04cfdb533f4e92e387066213e64660b88db1e234e1e980988e4c5e9"
OBSERVED = "2026-12-29"
PORTAL = "https://services.customs.gov.jo/JCcits/Search_Cits.aspx?parent=search"
VIEW = "https://services.customs.gov.jo/JCcits/Tariff_Detail.aspx"
AGREEMENTS = "https://services.customs.gov.jo/jccits/List_Unprftab.aspx"
MISSING = {"84818010000", "84818020000", "84818070000"}
LEGACY = {"09012100900", "18069000900", "33049900290", "39233030000", "76101000000", "84818090900"}
UAE_QUERY_SHA = "b480b49b00e5d0f2d5ccff16f2065336e3bf99954d54f9d824bc8669286a0b34"


def read(path):
    return json.loads(path.read_bytes())


def hash_file(path):
    h = sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def documents(ext):
    import pymupdf as fitz

    docs = {}
    for key, url, expected, count, title in SOURCES:
        path = ext / "public" / (key + ".pdf")
        record = read(path.with_suffix(".json"))
        check(
            hash_file(path) == record["sha256"] == expected
            and record["status"] == 200
            and record["final"] == url,
            f"Wrong document {key}",
        )
        with fitz.open(path) as doc:
            check(len(doc) == count, f"Page count for {key}")
        if key in {"jc-uae-instrument", "jc-uae-rules", "jc-arab-rules"}:
            direct = read(ext / "lookups" / (key + "-direct.json"))
            check(
                direct["url"] == url
                and direct["sha256"] == expected
                and direct["status"] == 200
                and direct["method"] == "GET",
                f"Direct publication mismatch {key}",
            )
        docs[key] = dict(file=path.name, url=url, title=title, sha256=expected, pages=[1, count])
    return docs


def agreement_rows(ext):
    search = read(ext / "lookups" / "uae.json")
    result = search["result"]
    check(
        result["url"] == AGREEMENTS
        and result["http_status"] == 200
        and result["sha256"] == UAE_QUERY_SHA
        and search["search_term"] == "مارات"
        and search["display_rows"] == 3  # Two data rows and the page-number footer.
        and search["rows"]
        == [
            ["اتفاق تجاري بين الأردن والامارات", "01/01/2000 12:00:00 ص"],
            ["الإمارات2", "13/07/2025 12:00:00 ص"],
        ],
        "Changed Emirates agreement register",
    )
    return dict(
        url=AGREEMENTS,
        title="Jordan Customs · applied agreements · search مارات",
        sha256=UAE_QUERY_SHA,
        term=search["search_term"],
        earlier="2000-01-01",
        selector="الإمارات2",
        portal_start="2025-07-13",
    )


def legacy_view(root, code, item):
    from bs4 import BeautifulSoup

    path = root / f"jo-agreement-{code}.html"
    facts = read(path.with_suffix(".html.json"))
    raw = path.read_bytes()
    check(
        facts["status"] == 200
        and facts["method"] == "POST"
        and facts["url"] == PORTAL
        and facts["resolved"] == VIEW
        and facts["agreement_for"] == code
        and facts["query"] == item["query"]
        and digest(raw) == facts["sha256"],
        f"Legacy portal query {code}",
    )
    page = BeautifulSoup(raw, "html.parser")
    grid = page.select_one("table[id$=dg_tariff_agr]")
    check(grid is not None, f"No agreement table {code}")
    headings, cells = [
        [cell.get_text(" ", strip=True) for cell in row.select("th,td")] for row in grid.select("tr")
    ]
    return headings, cells, facts["checked"], facts["sha256"], item["sha256"]


def saved_view(ext, code, item):
    facts = read(ext / "lookups" / (code + ".json"))
    current = facts["result"]
    tab = facts["agreement_view"]
    label = " ".join(item["label_ar"].split())
    check(
        facts["search_term"] == code
        and facts["click"] == "الاتفاقيات"
        and facts["row"] == [code, label, item["display_duty"]]
        and current["url"] == tab["url"] == current["resolved"] == PORTAL
        and tab["resolved"] == VIEW
        and current["http_status"] == tab["http_status"] == 200
        and current["method"] == tab["method"] == "POST",
        f"Exact identifier or requested tab disagrees on {code}",
    )
    return facts["headings"], facts["cells"], tab["requested_utc"], tab["sha256"], current["sha256"]


def observations(root, ext):
    items = read(DATA / "jo-integrated.json")
    check(
        len(items) == 31 and len({v["treaty_candidate"] for v in items.values()}) == 15,
        "Portal scope changed",
    )
    result = {}
    for code, item in items.items():
        check(
            item["apply_rate"] is False
            and item["effective_on"] is None
            and re.fullmatch("[0-9]{11}", code),
            "Portal evidence must stay observational",
        )
        fields = legacy_view(root, code, item) if code in LEGACY else saved_view(ext, code, item)
        headings, cells, stamp, sha, result_sha = fields
        check(
            len(headings) == len(cells) == 8
            and headings[0] == "م.ت.ح.عربية"
            and headings[6] == "الأتفاقية الأماراتية"
            and stamp[:10] == OBSERVED
            and all(re.fullmatch("[a-f0-9]{64}", h) for h in [sha, result_sha]),
            f"Unexpected date, scope or columns {code}",
        )
        # A percent sign by itself is not a zero. Neither column names CEPA.
        expected = "%" if code in MISSING else "0%"
        check(cells[0] == cells[6] == expected, f"Agreement indicators changed on {code}")
        result[code] = dict(
            arab=None if cells[0] == "%" else cells[0],
            emirati=None if cells[6] == "%" else cells[6],
            checked=stamp,
            sha256=sha,
            query_sha256=result_sha,
        )
    return result


def build(root):
    ext = root.parent / "jordan-extension"
    check(hash_file(root / "U-JO.pdf") == UAE_SHA, "UAE agreement source changed")
    docs = documents(ext)
    gpath = ext / "public" / "jc-uae-instrument.pdf"
    gazette = extract(gpath)
    uae = references()
    delta = reconcile(uae, gazette)
    check(not delta, f"Conflicting printed tariff rows {delta[:5]}")
    check(
        digest(packed(uae)) == UAE_CELLS and digest(packed(gazette)) == GAZETTE_CELLS,
        "Source order or locators changed",
    )
    labels = describe(gpath)
    check(len(labels) == len(gazette) and digest(packed(labels)) == LABEL_CELLS, "Reinspect Arabic labels")
    rows = []
    for a, b, label in zip(uae, gazette, labels):
        check(tuple(label[:3]) == b[:3], f"Description shifted on {b[:3]}")
        rows.append([b[2], a[0], a[1], b[0], b[1], b[3], b[4], label[3]])
    response = observations(root / "commerce" / "id-jo", ext)
    reg = dict(
        schema=1,
        partner="JO",
        direction="AE exports",
        observed=OBSERVED,
        supplied_uae_sha256=UAE_SHA,
        documents=docs,
        continuations=CONTINUED,
        columns=["code", "uae_page", "uae_row", "page", "row", "mfn", "gafta", "label_ar"],
        uae_cells_sha256=UAE_CELLS,
        gazette_cells_sha256=GAZETTE_CELLS,
        label_cells_sha256=LABEL_CELLS,
        applied_agreements=agreement_rows(ext),
        portal=PORTAL,
        displays=response,
        labels=["م.ت.ح.عربية", "الأتفاقية الأماراتية"],
        apply_rate=False,
        crosswalk=False,
    )
    return reg, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, help="Original research directory, adjacent to jordan-extension"
    )
    parser.add_argument(
        "--write", action="store_true", help="Write both supplements only after every check passes"
    )
    args = parser.parse_args()
    reg, rows = build(args.source.resolve())
    for name, data in [("jo-gazette.json", reg), ("jo-gazette-lines.json.gz", rows)]:
        raw = packed(data)
        target = DATA / name
        if args.write:
            target.write_bytes(gzip.compress(raw, mtime=0) if name.endswith(".gz") else raw)
        else:
            prior = target.read_bytes()
            if name.endswith(".gz"):
                prior = gzip.decompress(prior)
            check(raw == prior, "Offline rebuild differs for " + name)
        print(name, digest(raw))


if __name__ == "__main__":
    main()
