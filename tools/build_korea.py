"""Build the Korea comparison from independently pinned official records.

python tools/build_korea.py ../full-review-20261229/research --verify
Supply research/, research/commerce/ and ../partner-kr/ or a flat directory.
Only the build requires PyMuPDF. No network or credentials at any stage.
"""
from __future__ import annotations
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_FLOOR
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import re
from xml.etree import ElementTree
from zipfile import ZipFile

DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
INPUTS = {
    "KR.pdf": [
        "Republic of Korea–UAE CEPA · English · trade in goods and origin",
        858,
        "279ab6d9af1377dacf91b35d1394c9c00d8c805f8d2b26e8c324305c3d26e3a2",
        "https://fta.motir.go.kr/webmodule/_PSD_FTA/ucp/full_agreement_Eng.pdf",
    ],
    "KR-a.pdf": [
        "Annex 2-A-1 · Korean concessions on UAE goods · HSK 2022",
        234,
        "4f31d4f0c7e5af4b75b20fc864e75565d748e04d0f4945bf5cbbb0a77b8d7d6f",
        "https://fta.motir.go.kr/webmodule/_PSD_FTA/ucp/eng/2.1.%20KOREA%20SCHEDULE%20OF%20TARIFF%20COMMITMENTS_Eng.pdf",
    ],
    "KR-origin-en.pdf": [
        "Chapter 3 and Annex 3-A · English",
        34,
        "8acfbb367fc1366e820b2c9e10d1acbeb884eb02eeecaff2134f248615d7c827",
        "https://fta.motir.go.kr/webmodule/_PSD_FTA/ucp/eng/3.%20RULES%20OF%20ORIGIN_Eng.pdf",
    ],
    "KR-origin-law.pdf": [
        "Korea FTA Customs Rule · Article 4(24) · Annex 15-10 · origin",
        11,
        "c6f7f23f8a10199c99ca6c341bb5c1ced27189b9fd109dc5640d3e5c85ec64f9",
        "https://www.law.go.kr/LSW/flDownload.do?flSeq=164044777",
    ],
    "KR-current.txt": [
        "Korea FTA Customs Decree 36017 · Article 2(24) · 1 May 2026",
        0,
        "9358bd54031ea16b8fa4bd8ab3a4029ee43b8f157b7c46a39410ee108a633c18",
        "https://www.law.go.kr/LSW/lsInfoP.do?lsId=010175",
    ],
    "KR-fta-17-9.pdf": [
        "Korea FTA Customs Decree · Annex 17-9 · statutory workbook link",
        1,
        "10830bdb4f5b174dbec536ee50b005095a5a064111b311fc5924c240e0259014",
        "https://www.law.go.kr/LSW/flDownload.do?bylClsCd=110201&flSeq=160442717&gubun=",
    ],
    "KR-fta-17-9.xlsx": [
        "Korea FTA Customs Decree · Annex 17-9 · Korean duties on UAE goods",
        0,
        "cc9875ccfbb22615d6d1452c540433709e8294d0e4c3cbf2f096c69a794f79c7",
        "https://www.law.go.kr/BYL/grtFile/law0101752026010636017KC_001709E.xlsx",
    ],
    "KR-operations.pdf": [
        "Korea Customs Service · CEPA operating guidance · 10 April 2026",
        38,
        "62adf6ae9005c034a6886f17d66a3e49eedd1e145abdf3c378da7ecf0fa5d189",
        "https://www.customs.go.kr/common/nttFileDownload.do?fileKey=fa48bd2f482e8eefc189f7b1104332d5",
    ],
    "KR-entry.html": [
        "Korea Customs Service · entry into force · 1 May 2026",
        0,
        "9a5d02d9fd047cd5f3d76b0c43762ed0e31f327867b515e5722b2e0953eb7ea4",
        "https://www.customs.go.kr/ftaportalkor/na/ntt/selectNttInfo.do?bbsId=1483&mi=3556&nttSn=10161043&nttSnUrl=68282c5c6a7e2261e47e322e12c75c65",
    ],
    "KR-HSK.xlsx": [
        "Korea Customs Service · HS codes 20260101 · KOGL Type 1",
        0,
        "020661f75ac044be0eec049013b074be77ca8fb6d13f8283666f1f3e594054e5",
        "https://www.data.go.kr/data/15049722/fileData.do",
    ],
    "KR-ordinary.xlsx": [
        "Korea Customs Service · Tariffs by commodity code 20260211 · KOGL Type 1",
        0,
        "be4450bab5dad09a6b8278371f3c078e54ac899aa098212bd09124bfd46407c4",
        "https://www.data.go.kr/data/15051179/fileData.do",
    ],
    "KR-priority": [
        "Korea Customs Service · UNI-PASS · tariff priorities",
        0,
        "f7e599213d424915e3848c4528e9937fccc680245d79ed62669568045fc8eeba",
        "https://unipass.customs.go.kr/clip/hsinfosrch/openULS0201009Q.do",
    ],
    "KR-article5-current.txt": [
        "Korea FTA Customs Act · Article 5 · priority",
        0,
        "784c87ea55b36e0ed780fd8a0f2ec2b5cf7d7b72da2faf7bdcfbb0694b3a7d86",
        "https://www.law.go.kr/LSW/lsInfoP.do?lsId=010097",
    ],
    "KR-art50-May.txt": [
        "Korean Customs Act · Article 50 · 1 April 2026 edition",
        0,
        "454befe4eeb7c90db78ac14e59f1cc6c92057feec1a904f5ce4ba5f03bd71de5",
        "https://www.law.go.kr/LSW/lsInfoP.do?ancYnChk=0&chrClsCd=010202&efYd=20260401&lsiSeq=280363&urlMode=lsInfoP",
    ],
    "KR-art50-July.txt": [
        "Korean Customs Act · Article 50 · 1 July 2026 edition",
        0,
        "6a326cac88e3c500db29a089bcf8dfa1182dea2dbdf254d411a44e45ac61a613",
        "https://www.law.go.kr/LSW/lsInfoP.do?ancNo=21208&ancYd=20251223&efYd=20260701&lsiSeq=280363",
    ],
    "KR-law-50": [
        "Korean Customs Act · Article 50 · 2 October 2026 edition",
        0,
        "cd4418e4527cc4286098de39f048ecca685f5e71f034d8698516c90eec1b9a15",
        "https://www.law.go.kr/lsLinkCommonInfo.do?lsJoLnkSeq=1026599107",
    ],
    "KR-apta": [
        "WTO RTA database · APTA participating states",
        0,
        "820bdb7725403fbc18534c92bfc7de386b2bcd9798bc80cc80f2fe7b12bc8f84",
        "https://rtais.wto.org/UI/PublicShowRTAIDCard.aspx?rtaid=140",
    ],
    "KR-71-1.pdf": [
        "Korea · Article 71 duty reductions · Annex 1 · 2026",
        1,
        "d17f6460a97669b56e25324881587eadbb1775d86817d8f54383e23d48c05111",
        "https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=166193679&bylClsCd=110201",
    ],
    "KR-71-2.pdf": [
        "Korea · Article 71 duty reductions · Annex 2 · 2026",
        6,
        "710eb772a1fd40225175e07e0ddb029fea64b4061b6122c951cba0b1c121a85c",
        "https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=166193685&bylClsCd=110201",
    ],
    "KR-71-3.pdf": [
        "Korea · Article 71 duty reductions · Annex 3 · 2026",
        41,
        "8a0c0e87e87ebfe839f61e5520783da141fa6b5fba0ed5bb12049198b245ea54",
        "https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=166193701&bylClsCd=110201",
    ],
    "KR-71-5.pdf": [
        "Korea · Article 71 duty reductions · Annex 5 · 2026",
        8,
        "4cb7d2bc564092d649b41e43eff1a58e6ce3952e78c5e2988309196d9540d6c5",
        "https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=166193793&bylClsCd=110201",
    ],
    "KR-71-7.pdf": [
        "Korea · Article 71 duty reductions · Annex 7 · 2026",
        1,
        "67890ee27230f73ea2939a3f1d64b9389faace1e6f84aec72b33d7e8906531cc",
        "https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=166193819&bylClsCd=110201",
    ],
    "KR-71-8.pdf": [
        "Korea · Article 71 duty reductions · Annex 8 · 2026",
        2,
        "6ec67b977d8a16532f0b6c09560a34dcc4f3aad4d788f6efdff406e29e036830",
        "https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=166193825&bylClsCd=110201",
    ],
    "KR-71-9.pdf": [
        "Korea · Article 71 duty reductions · Annex 9 · 2026",
        2,
        "851cbf992db8425a602823c2a016e113843d8822f8216ed3680dfc98405f92e6",
        "https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=166193833&bylClsCd=110201",
    ],
    "KR-71-10.pdf": [
        "Korea · Article 71 duty reductions · Annex 10 · 2026",
        1,
        "730f928969640c03c23e502a3e662493eb9136cd4ea98843b6c240a33ed888bb",
        "https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=166193841&bylClsCd=110201",
    ],
    "KR-71-11.pdf": [
        "Korea · Article 71 duty reductions · Annex 11 · 2026",
        1,
        "767d5f59ab31d4d7f6d476287c84147b2d09dd3a9e5faead081eb7f4d4a87342",
        "https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=166193847&bylClsCd=110201",
    ],
}
# The rule kinds distinguish conditions even where two percentages coincide.
# Keep the printed order. Longest HS prefix refines the surrounding clause.
RULES = {
    "wo": "01 02 03 04 05 06 07 08 09 10 11 12 1301 14 2201 2401 2501 3825 4001 5001 5002 5003 710110",
    "ctsh": "0901 1507 1508 1510 1511 1512 1513 1514 1515 170199",
    "cc_except_rice": "1101 110311 110412",
    "cth_except_ginseng": "13",
    "cth": "15",
    "cc_or_qvc": "1601 1603 1604 1605 1701 1702 1703 20",
    "milk_exception": "190110",
    "laver_exception": "200899",
    "cc_except_ginseng_or_qvc": "210690 220299",
    "ctsh_or_qvc": "25 28 30 31 33 34 35 36 37 38 71 81",
    "ctsh_or_qvc30": "32",
    "petroleum": "2710",
    "precious": "7106 7108 7110",
    "parts": "84 85 87 90 94",
}
QUOTA_DATES = {
    1: ("01-01", "03-31"),
    2: ("01-01", "06-30"),
    3: ("01-01", "12-31"),
    5: ("07-01", "12-31"),
    7: ("02-12", "06-30"),
    8: ("02-12", "12-31"),
    9: ("05-29", "07-31"),
    10: ("05-29", "12-31"),
    11: ("07-01", "08-15"),
}
NUMERIC = re.compile(r"[0-9]+(?:\.[0-9]+)?")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def source(root: Path, filename: str):
    for loc in (root, root / "commerce", root.parent / "partner-kr"):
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
        if name.endswith(".txt"):
            item["format"] = "visible legal text extract"
        if name in {"KR-ordinary.xlsx", "KR-HSK.xlsx"}:
            item.update(credit="Korea Customs Service", license="https://www.kogl.or.kr/info/licenseType1.do")
        out[name] = item
    return out


def read_sheet(path, sheet, index, width):
    """The pinned XLSX files use plain shared strings, Excel 1900 dates and cached decimal cells."""
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with ZipFile(path) as z:
        book = ElementTree.fromstring(z.read("xl/workbook.xml"))
        pages = book.findall(".//" + ns + "sheet")
        require(pages[index - 1].get("name") == sheet, f"Sheet {sheet}")
        strings = [
            "".join(t.text or "" for t in cell.iter(ns + "t"))
            for cell in ElementTree.fromstring(z.read("xl/sharedStrings.xml"))
        ]
        last = 0
        with z.open(f"xl/worksheets/sheet{index}.xml") as data:
            for _, row in ElementTree.iterparse(data):
                if row.tag != ns + "row":
                    continue
                n = int(row.attrib["r"])
                require(n == last + 1, f"Row continuity {sheet} {n}")
                last = n
                cols = [""] * width
                for cell in row:
                    i = ord(cell.attrib["r"][0]) - 65
                    if i >= width:
                        continue
                    require(
                        cell.find(ns + "f") is None and cell.get("t") in {None, "s", "n"},
                        f"Cell type {sheet} {cell.get('r')}",
                    )
                    val = cell.findtext(ns + "v") or ""
                    cols[i] = strings[int(val)] if cell.get("t") == "s" and val else val
                row.clear()
                yield n, cols


def canonical(v):
    if not NUMERIC.fullmatch(v):
        return v
    number = Decimal(v)
    # Recover spreadsheet display precision only for demonstrable machine tails.
    # Coverage tests also compare each value against exact rational treaty arithmetic.
    rounded = number.quantize(Decimal("0.01"))
    require(abs(number - rounded) < Decimal("0.00000000001"), f"Unexpected rate precision {v}")
    return format(rounded, "f").rstrip("0").rstrip(".")


def statute(root):
    parents = {}
    labels = {}
    active = None
    subheads = []
    for n, (code, title, *raw) in read_sheet(source(root, "KR-fta-17-9.xlsx"), "협정관세율", 1, 12):
        if n <= 5:
            if n == 5:
                require(raw == [f"{year}년차" for year in range(1, 10)] + ["10년차 이후"], "Annual columns")
            continue
        title = " ".join(title.split())
        require(title and (all(raw) or not any(raw)), f"Statutory row {n}")
        if code:
            require(code.isascii() and code.isdigit() and 4 <= len(code) <= 10, f"Code {code}")
            require(code not in labels and code not in parents, f"Duplicate {code}")
            if len(code) < 10:
                require(not any(raw), f"Heading {code}")
                labels[code] = [n, title]
                active = None
                continue
            active = parents[code] = []
        else:
            require(active and not active[0][2], f"Orphan clause {n}")
            if not any(raw):
                subheads.append(n)
        active.append([n, title, [canonical(v) for v in raw] if any(raw) else []])
    require(n == 16874 and len(parents) == 11326 and len(labels) == 5388, "Statutory coverage")
    require(subheads == [736, 950, 953], "Statutory subheadings")
    require(sum(len(v) > 1 for v in parents.values()) == 71, "Statutory splits")
    require(sum(bool(w[2]) for seq in parents.values() for w in seq) == 11407, "Statutory paths")
    return parents, labels


def hsk(root, parents):
    def excel_day(num):
        return (date(1899, 12, 30) + timedelta(days=int(num))).isoformat()

    out = {}
    skipped = []
    for n, (code, start, end, ko, en) in read_sheet(source(root, "KR-HSK.xlsx"), "Sheet 1", 1, 5):
        if n == 1:
            require(code == "HS부호" and en == "영문품목명", "HS catalogue fields")
            continue
        if len(code) < 10:
            continue
        if code not in parents:
            skipped.append(code)
            continue
        require(code not in out and ko and en and excel_day(end) == "2026-12-31", f"HS catalogue {n}")
        out[code] = [n, excel_day(start), excel_day(end), " ".join(ko.split()), " ".join(en.split())]
    require(n == 12470 and skipped == ["2424000000"] and out.keys() == parents.keys(), "HS coverage")
    return out


def ordinary(root, parents):
    out = defaultdict(list)
    ignored = Counter()
    for n, row in read_sheet(source(root, "KR-ordinary.xlsx"), "2.12", 2, 9):
        if n == 1:
            require(row[:3] == ["품목번호", "관세율구분", "관세율"], "KCS headers")
            continue
        code, tag, pct, *tail = row
        require(code in parents, f"Unexpected ordinary code {code}")
        # R is LDC, U is North Korean origin, E* is APTA. F by itself is a
        # separate international rate. Never silently treat it as another FTA.
        if tag in {"R", "U"} or tag.startswith("E") or (tag.startswith("F") and len(tag) > 1):
            ignored[tag] += 1
            continue
        out[code].append([n, tag, canonical(pct), *tail])
    require(n == 380217 and not any(k.startswith("FAE") for k in ignored), "KCS February scope")
    counts = Counter(v[1] for rows in out.values() for v in rows)
    require((counts["A"], counts["C"], counts["F"]) == (11326, 9943, 192), "KCS coverage")
    for code, records in out.items():
        require(sum(w[1] == "A" for w in records) == 1 and sum(w[1] == "C" for w in records) <= 1, code)
    return dict(out)


def grid(page):
    """Parse horizontal borders under the description, including partial lines
    in the three split yogurt rows. Testing only page-wide borders loses 641."""
    lines = [item[1] for obj in page.get_drawings() for item in obj["items"] if item[0] == "re"]
    x = sorted({round(line.x0) for line in lines if line.width < 1 and line.height > 50})
    y = sorted(
        {(line.y0 + line.y1) / 2 for line in lines if line.height < 1 and line.x0 < 154 and line.x1 > 402}
    )
    require(len(x) == 6 and len(y) >= 3, f"Incomplete grid {page.number+1}")
    cells = [[[] for _ in range(5)] for _ in range(len(y) - 1)]
    for left, top, right, bottom, word, *_ in page.get_text("words"):
        col = bisect_right(x, (left + right) / 2) - 1
        row = bisect_right(y, (top + bottom) / 2) - 1
        if 0 <= col < 5 and 0 <= row < len(y) - 1:
            cells[row][col].append(word)
    for record in cells:
        if any(record):
            yield (page.number + 1, *[" ".join(cell) for cell in record])


def treaty(root):
    import pymupdf

    def schedule(name, start, end):
        with pymupdf.open(source(root, name)) as doc:
            rows = [row for p in range(start - 1, end) for row in grid(doc[p])]
        require(len(rows) == 11466 and rows[0][1] == "No.", f"Schedule coverage {name}")
        return rows[1:]

    full = schedule("KR.pdf", 21, 251)
    separate = schedule("KR-a.pdf", 1, 234)
    out = {}
    serial = 0
    for part, item in zip(full, separate, strict=True):
        page, no, code, label, base, category = item
        require(
            part[1:3] == item[1:3] and part[5].replace(" ", "") == category.replace(" ", ""), f"Schedule {no}"
        )
        # The full agreement's text layer truncates 'greater' on excluded
        # greater-of clause 2032. Keep the complete standalone publication.
        if no == "2032":
            require(part[4] + " greater" == base and category == "X", "Sesamum seeds")
        else:
            require(
                part[4].replace(",", "").replace(" ", "") == base.replace(",", "").replace(" ", ""),
                f"Base {no}",
            )
        if code:
            serial += 1
            require(
                no == str(serial) and re.fullmatch("[0-9]{10}", code) and code not in out, f"Serial {serial}"
            )
            active = out[code] = []
        else:
            require(
                not no and active and not active[0][-1] and label.startswith("-"), f"Split after {serial}"
            )
        require(label and bool(base) == bool(category), f"Clause {serial}")
        active.append([part[0], page, serial, label, base, category])
    require(serial == 11293 and sum(len(rows) > 1 for rows in out.values()) == 70, "Treaty coverage")
    tags = Counter(row[-1] for rows in out.values() for row in rows)
    require(
        tags == {"A": 8903, "B": 1171, "C": 441, "X": 876, "": 73, "TR (50% Reduction, 5 years)": 1},
        "Treaty staging",
    )
    return out


def schedule_rates(raw, category):
    """Reconstruct the decree's one-decimal display across all ten columns.
    This includes TR's displayed year-five half-rate at one decimal.
    The runtime separately tests its exact treaty endpoint before use.
    """
    if not NUMERIC.fullmatch(raw):
        return None
    if category == "X":
        return [raw] * 10
    if category == "A":
        return ["0"] * 10
    n = 5 if category == "B" else 10
    end = 5 if category.startswith("TR") else n
    return [
        canonical(str((Decimal(raw) * (n - min(i, end)) / n).quantize(Decimal("0.1"), rounding=ROUND_FLOOR)))
        for i in range(1, 11)
    ]


def reconcile(annex, legal):
    require(
        len(annex.keys() - legal.keys()) == 26 and len(legal.keys() - annex.keys()) == 59, "Transpositions"
    )
    simple = compound = 0
    for code, rows in annex.items():
        stat = legal.get(code)
        # Split child descriptions may have moved, even with the same number
        # of paths. Never infer a treaty-to-statute mapping from row order.
        if len(rows) != 1 or not stat or len(stat) != 1:
            continue
        expected = schedule_rates(*rows[0][-2:])
        if expected is None:
            compound += 1
            continue
        require(expected == stat[0][2], f"Staging discrepancy {code} {expected} / {stat[0][2]}")
        simple += 1
    require((simple, compound) == (11133, 64), "Direct code coverage")
    return simple


def scopes(root, name, first, last, border):
    import pymupdf

    result = {}
    rules = []
    with pymupdf.open(source(root, name)) as doc:
        for n in range(first, last + 1):
            words = doc[n - 1].get_text("words")
            tokens = sorted(
                (y, x, w)
                for x, y, z, b, w, *_ in words
                if x < border and z <= border + 1 and w != "2022" and re.fullmatch(r"\d+(?:\.\d+)?,?", w)
            )
            for _, _, w in tokens:
                code = w.rstrip(",").replace(".", "").zfill(2)
                require(code not in result, f"Duplicate selector {code}")
                result[code] = n
            rules.extend(
                re.findall("WO|CC|CTSH|CTH|QVC30|QVC40|N/A", " ".join(w[4] for w in words if w[0] > 270))
            )
    return result, rules


def origin(root):
    """Match every selector in two English tables and the Korean implementing rule.
    Preserve ex scopes, exceptions and process alternatives as distinct kinds."""
    full, one = scopes(root, "KR.pdf", 572, 578, 161)
    chapter, two = scopes(root, "KR-origin-en.pdf", 26, 31, 145)
    domestic, _ = scopes(root, "KR-origin-law.pdf", 7, 11, 214)
    rule = {key: kind for kind, items in RULES.items() for key in items.split()}
    require(
        len(rule) == 72 and list(full) == list(chapter) == list(domestic) and full.keys() == rule.keys(),
        "PSR coverage",
    )
    expected = {
        "wo": "WO N/A",
        "ctsh": "CTSH N/A",
        "cc_except_rice": "CC N/A",
        "cth_except_ginseng": "CTH N/A",
        "cth": "CTH N/A",
        "cc_or_qvc": "CC QVC40",
        "milk_exception": "CC QVC40",
        "laver_exception": "CC N/A",
        "cc_except_ginseng_or_qvc": "CC QVC40",
        "ctsh_or_qvc": "CTSH QVC40",
        "ctsh_or_qvc30": "CTSH QVC30",
        "petroleum": "",
        "precious": "CTSH N/A",
        "parts": "CTSH QVC40 N/A",
    }
    # The precious metals alternative occupies one combined row. Chapter
    # 94's English rule straddles a page break in the complete agreement.
    terms = " ".join(expected[rule[key]] for key in full if key not in {"7108", "7110"}).split()
    require(two == terms and one == terms[:-3] + ["N/A", "CTSH", "QVC40"], "PSR signatures")
    return {key: [rule[key], full[key], chapter[key], domestic[key]] for key in full}


def quota_index(root, ordinary):
    """Article 71 tables describe subsets. Record HS6 for conservative checks,
    never as an entitlement, even when a 2026 quota rate is printed as zero."""
    import pymupdf

    result = []
    for annex, (start, end) in QUOTA_DATES.items():
        name = f"KR-71-{annex}.pdf"
        selectors = defaultdict(list)
        with pymupdf.open(source(root, name)) as doc:
            for page in doc:
                words = [
                    (x, y, w)
                    for x, y, _, _, w, *_ in page.get_text("words")
                    if x < 128 and re.fullmatch("[0-9]+", w)
                ]
                for x, y, w in words:
                    if x >= 91 or len(w) != 4:
                        continue
                    child = [s for i, j, s in words if 24 < i - x < 45 and abs(j - y) < 1 and len(s) == 2]
                    require(len(child) <= 1, f"Multiple subheadings {name} p{page.number+1}")
                    if child:
                        selectors[w + child[0]].append(page.number + 1)
        result.append(
            {"annex": annex, "start": "2026-" + start, "through": "2026-" + end, "codes": dict(selectors)}
        )
    require([len(row["codes"]) for row in result] == [2, 20, 135, 28, 3, 1, 3, 1, 3], "Article 71 scope")
    feb = {code[:6] for code, records in ordinary.items() if any(line[1].startswith("P") for line in records)}
    indexed = {code for row in result for code in row["codes"]}
    require(feb <= indexed and len(indexed - feb) == 12, "Article 71 overlays")
    return result


def build(root):
    sources = verify_sources(root)
    legal, labels = statute(root)
    titles = hsk(root, legal)
    kcs = ordinary(root, legal)
    annex = treaty(root)
    registry = {
        "schema": 1,
        "direction": "AE-KR",
        "sources": sources,
        "rules": origin(root),
        "quotas": quota_index(root, kcs),
        "matched": reconcile(annex, legal),
    }
    book = {
        "schema": 1,
        "direction": "AE-KR",
        "annex": annex,
        "legal": legal,
        "headings": labels,
        "hsk": titles,
        "kcs": kcs,
    }
    return {"kr-sources.json": registry, "kr-checked.json.gz": book}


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
