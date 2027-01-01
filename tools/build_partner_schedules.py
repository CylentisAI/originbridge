"""Rebuild the UAE-export reference indexes from the exact public source files.

Usage: python tools/build_partner_schedules.py SOURCE_DIR [KR MY ...]
Build dependencies only: PyMuPDF, openpyxl, pypdf. No network access. The source register
pins direction, page ranges, hashes and display units. Do not substitute a new
edition without reviewing the layouts and re-running the source tests.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from decimal import Decimal
from datetime import datetime
from functools import lru_cache
import tarfile
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

import openpyxl
import pymupdf as fitz

DATA = Path(__file__).resolve().parents[1] / "cepa/data/partners"
SOURCES = json.loads((DATA / "sources.json").read_text(encoding="utf8"))


def clean(s):
    return " ".join(str(s).split()).strip()


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verified(src, record):
    p = src / record["file"]
    if digest(p) != record["sha256"]:
        raise ValueError(f"Source changed. Inspect the new edition of {p.name}.")
    return p


def groups(words, threshold=1.65):
    """Group by baseline, then order the columns. No carry-over from adjacent rows."""
    last = -100
    row = []
    for x, y, t in sorted(words, key=lambda w: (w[1], w[0])):
        if y > last + threshold:
            if row:
                yield sorted(row)
            last = y
            row = []
        row.append((x, t))
    if row:
        yield sorted(row)


def layout_rows(iso, page, words):
    """Partition text by printed dividers, not lines of wrapped description."""
    first = {"IL": (743, 36), "KR": (119, 400), "MU": (80, 600), "CR": (85, 48),
             "AZ": (94, 85), "GE": (127, 74), "RS": (108, 475), "EAEU": (46, 700)}
    if iso not in first:
        yield from groups(words)
        return
    left, span = first[iso]
    bars = set()
    for path in page.get_cdrawings():
        for shape in path["items"]:
            if shape[0] != "re":
                continue
            x,y,r,b = shape[1]
            if x < left < r and b-y<2 and r-x >= span:
                bars.add(round((y+b)/2,1))
    boundaries = sorted(bars)
    if len(boundaries)<2:
        yield from groups(words, 3.2)
        return
    rowset = defaultdict(list)
    for x,y,t in words:
        rowset[bisect_right(boundaries, y)].append((x,y,t))
    for i in sorted(rowset):
        seq = rowset[i]
        if i==0 or i==len(boundaries) or (iso=="IL" and len([1 for x,y,t in seq if x<135]) != 1):
            yield from groups(seq, 3.2)
        else:
            yield [(x,t) for x,y,t in sorted(seq,key=lambda cell:(round(cell[1]),cell[0]))]


def col(row, a, b, sep=" "):
    return sep.join(t for x, t in row if a <= x < b)


def series(row, centers):
    bounds = [(a + b) / 2 for a, b in zip(centers, centers[1:])]
    bounds = [centers[0] - (centers[1] - centers[0]) * 0.5, *bounds, centers[-1] + (centers[-1] - centers[-2]) * 0.55]
    return [col(row, a, b) for a, b in zip(bounds, bounds[1:])]


def key(value, n):
    s = re.sub(r"[\s.]","",value)
    return s if re.fullmatch(r"[0-9]{%d}" % n, s) else ""


def short_rate(value):
    """Only single, unambiguous printed amounts. A blank is not a zero."""
    v = clean(value).strip()
    if re.fullmatch(r"[0-9]{1,4}(?:[.,][0-9]{1,4})?%?", v):
        return v.rstrip("%").replace(",", ".")
    if v in {"N.O.", "MFN", "EX", "EXC", "X", "Duty Free", "Free", "Excl.", "Excluded"}:
        return v
    return ""


def rate_cells(cells):
    vals = [short_rate(c) for c in cells]
    return vals if all(vals) else []


def raw_words(page):
    return [((x + x1) * 0.5, (y + y1) * 0.5, clean(t))
            for x, y, x1, y1, t, *_ in page.get_text("words") if t.strip()]


# Each record holds the national code, PDF page or row location, base, category,
# series, and a scope flag. Retain a page locator even for non-numeric lines.
def tabular(iso, doc, low, high):
    if iso == "MY":
        if __package__:
            from .my_rates import recover
        else:
            from my_rates import recover
        tariffs = recover(Path(doc.name))
    for n in range(low, high + 1):
        page = doc[n - 1]
        w = raw_words(page)
        for row in layout_rows(iso,page,w):
            raw = category = base = flag = ""
            annuals = []
            if iso == "CL":
                raw = key(col(row, 23, 99, ""), 8)
                base = col(row, 447, 511)
                category = col(row, 511, 589, "")
                annuals = series(row, [632,737,841])
            elif iso == "KR":
                raw = key(col(row, 85, 143, ""), 10)
                category = col(row, 467, 548, "")
                base = col(row, 395, 467)
            elif iso == "CR":
                raw = key(col(row, 24, 119, ""), 10)
                category = col(row, 468, 560, "")
                base = col(row, 406, 468)
            elif iso == "GE":
                raw = key(col(row, 28, 144, ""), 11)
                category = col(row, 515, 584, "")
                base = col(row, 446, 515)
            elif iso == "AZ":
                printed = col(row, 31, 154, "")
                raw = key(printed.removesuffix("*"), 10)
                if printed.endswith("*"):
                    flag = "terms"
                category = col(row, 673, 813, "")
                base = col(row, 472, 673)
            elif iso == "IL":
                raw = key(col(row, 65, 134, ""), 10)
                if col(row, 137, 182) != "1":
                    continue
                category = col(row, 717, 786, "")
                base = col(row, 483, 566)
                if col(row, 615, 670).lower() == "yes":
                    flag = "quota"
            elif iso == "RS":
                raw = key(col(row, 80, 118, ""), 10)
                category = col(row, 280, 320, "")
                base = col(row, 234, 280)
                annuals = series(row, [343, 391, 440, 488, 537])
            elif iso == "MU":
                raw = key(col(row, 40, 130, ""), 8)
                category = col(row, 427, 490, "")
                base = col(row, 365, 427)
                annuals = series(row, [520, 574, 630, 688, 751])
            elif iso == "CD":
                raw = key(col(row, 23, 67, ""), 8)
                # Annex 2A prints category *and* duration. A alone can
                # indicate either immediate treatment or five stages.
                pair = col(row, 173, 213, ""), col(row, 213, 258, "")
                category = {("A","0"): "A0", ("A","5"): "A5", ("B","10"): "B10",
                            ("C","Exclu"): "C"}.get(pair, "")
                base = col(row, 322, 362)
                annuals = series(row, [383.0+39.8*j for j in range(10)])
            elif iso == "EAEU":
                raw = key(col(row, 10, 64, ""), 10)
                category = col(row, 199, 257, "")
                base = col(row, 257, 321)
                annuals = [col(row, 321+62.4*j, 321+62.4*(j+1)) for j in range(8)]
            elif iso == "MY":
                for j, (x, text) in enumerate(row[:-1]):
                    if x < 188 and re.fullmatch(r"\d{4}\.\d{2}\.\d\d", text) and row[j+1][0] < 213:
                        raw = key(text + row[j+1][1], 10)
                        break
                    # The gazette sometimes prints 9024.90 00 00, with a
                    # space instead of a full stop before the AHTN suffix.
                    if (x < 188 and re.fullmatch(r"\d{4}\.\d{2}", text) and j+2<len(row)
                            and row[j+2][0]<203 and re.fullmatch(r"\d\d",row[j+1][1])
                            and re.fullmatch(r"\d\d",row[j+2][1])):
                        raw = key(text + row[j+1][1] + row[j+2][1],10)
                        break
                # No fallback to the first text line. A rate can continue
                # below with a unit charge or currency alternative.
                annuals = tariffs.get((raw,n), [])
            elif iso == "ID":
                # The 2023 gazette contains an OCR layer. Publish a page pointer
                # by default. Annual values require an additional check.
                raw = key(col(row, 92, 136, ""), 8)
                flag = "page"
            else:
                raise KeyError(iso)
            if not raw or raw.startswith("00"):
                continue
            category = category.replace("Е", "E").replace("Х", "X").replace("–", "-")
            if not re.fullmatch(r"[-A-Za-z0-9()+%.]{1,24}", category):
                category = ""
            if iso=="KR" and category not in {"A","B","C","X"}:
                category=base=""
                flag="terms"
            if iso=="IL" and not re.fullmatch(r"(?:0|3|5|X|x|MFN-[0-9]{1,2}%)",category):
                if "trq" in category.lower():
                    flag="quota"
                else:
                    flag=flag or "terms"
                category=""
            if "TRQ" in category.upper():
                flag="quota"
            if (iso=="MU" and not category) or (iso=="CR" and not category):
                base=""
                annuals=[]
                flag="terms"
            simple = short_rate(base)
            values = rate_cells(annuals)
            if not flag and ((iso=="MY" and not values) or (iso != "MY" and (not simple or not category)) or (annuals and not values)):
                flag = "terms"
            yield [raw, n, simple, category, values, flag]
        if n % 100 == 0:
            fitz.TOOLS.store_shrink(100)



def decimal_text(value):
    return format(Decimal(str(value)).quantize(Decimal("0.00001")), "f").rstrip("0").rstrip(".") or "0"


def ukraine(z):
    sheet_name, = [s for s in z.namelist() if s.endswith(".xlsx") and "/2A_" in s]
    book = openpyxl.load_workbook(BytesIO(z.read(sheet_name)), data_only=True, read_only=True)
    ws = book.active
    if ws["A2"].value != "ТАРИФНИЙ ГРАФІК УКРАЇНИ":
        raise ValueError("Unrecognised Ukraine schedule")
    for n, cells in enumerate(ws.iter_rows(min_row=10), 10):
        code = key(str(cells[0].value), 10)
        if not code:
            continue
        category = clean(cells[3].value).replace("Е", "E").replace(" ", "")
        rates = []
        flag = "excluded" if category == "Виключення" else ""
        base = short_rate(cells[2].value)
        if not base and cells[2].value is not None:
            # Keep the exact national unit. Never recast euros/litre as a percentage.
            base = clean(cells[2].value)
            flag = "specific"
        for cell in cells[4:9]:
            if isinstance(cell.value,(float,int)) and "%" in cell.number_format:
                rates.append(decimal_text(Decimal(str(cell.value)) * 100))
            elif flag=="specific" and isinstance(cell.value,(float,int)) and cell.value==0:
                rates.append("0")
            elif isinstance(cell.value,str) and cell.value.strip():
                rates.append(clean(cell.value))
                flag = flag or "specific"
            else:
                rates=[]
                break
        if not base or len(rates)!=5:
            flag = flag or "terms"
        yield [code, n, base, category, rates, flag]
    book.close()


def turkiye(z):
    # The ministry ZIP omits the filename language bit. Do not use the
    # mis-decoded dotless i to choose sheets. Map the industrial column with
    # the heading key in the accompanying Turkish abbreviations document.
    from xml.etree import ElementTree
    notes, = [name for name in z.namelist() if name.endswith(".docx")]
    with ZipFile(BytesIO(z.read(notes))) as brief:
        raw = ElementTree.fromstring(brief.read("word/document.xml"))
        text = clean(" ".join(raw.itertext()))
        if not re.search(r"3\s*:\s*Birleşik Arap Emirlikleri",text):
            raise ValueError("Review industrial rate column before rebuilding")
    for f in z.namelist():
        m = re.match(r"^(I|II|III|IV) .*\.xlsx$", f)
        if not m:
            continue
        part = m.group(1)
        book = openpyxl.load_workbook(BytesIO(z.read(f)),data_only=True,read_only=True)
        for ws in book.worksheets:
            if ws.title=="Module1":
                continue
            column = None
            for n,row in enumerate(ws.values,1):
                if n<9:
                    if "BAE" in (clean(t) for t in row):
                        column = next(i for i,c in enumerate(row) if clean(c)=="BAE")
                        continue
                    if part=="II" and row[2:5]==(1,2,3):
                        column = 4
                        continue
                first = row[0]
                if not first or column is None:
                    continue
                code = str(first)
                if isinstance(first,int) and len(code)==11:
                    code="0"+code
                code=key(code,12)
                if not code:
                    continue
                if part=="II" and column==4 and int(code[:2])<25:
                    raise ValueError(f"Unexpected chapter {code}")
                raw = row[column]
                rate = decimal_text(raw) if isinstance(raw,(int,float)) else short_rate(raw)
                flag = "terms" if row[1] or not rate or part in {"III","IV"} else ""
                yield [code, f"{part} · {clean(ws.title)} · {n}", "", "", [rate] if rate else [], flag]
            if column is None and ws.max_row>10:
                raise ValueError(f"No UAE column on {f} {ws.title}")
        book.close()


@lru_cache(maxsize=65536)
def cusmod_date(s):
    # CusMod uses English short month names even on non-English machines.
    match = re.fullmatch(r"([A-Za-z]{3}) +(\d+) +(\d+) +(\d+):(\d+)(AM|PM)", s)
    if match is None:
        raise ValueError("Unknown date in tariff extract")
    month, day, year, hour, minutes, ampm = match.groups()
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    return datetime(int(year), months.index(month)+1, int(day),
                    int(hour)%12 + 12*(ampm=="PM"), int(minutes))


def cusmod(path):
    """Join active ten-digit items to NML and explicit UAE rows in NZ Customs.

    The treaty contains a general elimination commitment, not a New Zealand
    line table. The national data supplies a separate classification index.
    Absence of a UAE row never creates a derived concession.
    """
    cutoff = datetime(2026,12,29,4,0,1)
    with tarfile.open(path, "r:gz") as source:
        def read(name, size):
            f = source.extractfile(name)
            next(f)
            for i, line in enumerate(f,2):
                fields = line.decode("latin1").rstrip("\r\n").split("~")
                if len(fields)!=size:
                    raise ValueError(f"Check {name} row {i}")
                yield i, "".join(fields[:5]), fields
        if source.extractfile("time_stamp.txt").read().strip()!=b"Tue Dec 29 04:00:01 AM NZDT 2026":
            raise ValueError("Review NZ tariff timestamp and cutoff")
        items = {}
        for i, code, t in read("Tariff_Details.csv",15):
            if cusmod_date(t[12])<=cutoff<cusmod_date(t[13]):
                if code in items or not re.fullmatch("[0-9]{10}",code) or not re.fullmatch("[A-Z]",t[5]):
                    raise ValueError("Ambiguous CusMod item")
                items[code] = i,t[5]
        rates = defaultdict(dict)
        for j, code, r in read("Tariff_Rates.csv",16):
            group = r[5]
            if code not in items or group not in ("NML","UAE"):
                continue
            if cusmod_date(r[6])<=cutoff<cusmod_date(r[7]):
                if group in rates[code]:
                    raise ValueError("Multiple active tariff rates")
                formula = r[9]
                # Readme pp. 1–3. Do not interpret unit / excise / manual rates
                # as percentages, including where the formula has a factor A.
                value = ""
                if not r[8] and not any(r[11:]):
                    if formula == "1" and not r[10]:
                        value = "0"
                    if formula == "3" and re.fullmatch(r"[0-9]+[.][0-9]+",r[10]):
                        value = format(Decimal(r[10]).normalize(),"f")
                rates[code][group] = j,formula,value
        for code,(i,letter) in sorted(items.items()):
            k,standard,base = rates[code]["NML"]
            pos = f"D{i}-{letter} N{k}"
            if "UAE" in rates[code]:
                j,formula,rate = rates[code]["UAE"]
                yield [code, f"{pos} U{j}", base, "UAE-"+formula, [rate] if rate else [],
                       "" if base and rate else "terms"]
            else:
                yield [code,pos,base,"NML-"+standard,[],"normal" if base else "terms"]


def indonesia_chart(path, scanned):
    """Retain the PDF text-layer locators separately from dual-read cells.

    The original PDF's OCR layer contains out-of-order and misread numbers.
    Conflicting, repeated and unmatched text-only hits remain page leads.
    Quota references never create a percentage rate.
    """
    with fitz.open(path) as doc:
        words = list(tabular("ID",doc,*SOURCES["ID"]["sources"][0]["pages"]))
    covered = {r[0] for r in scanned}
    positions = defaultdict(set)
    for code,page,*_ in words:
        if code not in covered:
            positions[code].add(page)
    # Preserve text-only lookup as such. These items are excluded from any
    # amount, legal match or coverage of dual-read rows.
    for code,pages in positions.items():
        for page in pages:
            scanned.append([code,page,"","",[],"locator"])
    quotas = json.loads((DATA/"quotas-id.json").read_text(encoding="utf8"))
    special = {c:g["page"] for g in quotas for c in g["codes"]}
    if sum(len(g["codes"]) for g in quotas)!=len(special):
        raise ValueError("Check duplicate Indonesian quota references")
    for code,page in special.items():
        if code not in covered and code not in positions:
            scanned.append([code,page,"","",[],"quota"])
    for row in sorted(scanned,key=lambda x:(x[1],x[0])):
        if row[0] in special:
            row[-1]="quota"
        yield row


def load_data(src, iso, first_pass=False):
    source = SOURCES[iso]
    record = source["sources"][0]
    path = verified(src, record)
    if iso in {"TR","UA"}:
        with ZipFile(path) as archive:
            yield from (turkiye(archive) if iso == "TR" else ukraine(archive))
    elif iso in {"VN","JO","KH","ID"}:
        if __package__:
            from .partner_ocr.confirmed import scan_rows
        else:
            from partner_ocr.confirmed import scan_rows
        documents = source["sources"][:3 if iso=="VN" else 1]
        for part in documents[1:]:
            verified(src,part)
        reviewed = json.loads((DATA/"reviewed-3.json").read_text(encoding="utf8"))[iso]["checks"]
        if iso=="ID" and not first_pass:
            if __package__:
                from .partner_ocr.indonesia_lines import aligned_rows
            else:
                from partner_ocr.indonesia_lines import aligned_rows
            index = next(d for d in source["sources"] if d.get("use")=="classification")
            manual = json.loads((DATA/"id-cells.json").read_text(encoding="utf8"))
            if manual["sha256"]!=record["sha256"] or manual["serial_source_sha256"]!=index["sha256"]:
                raise ValueError("Recheck manual transcriptions against this source edition")
            annual = json.loads((DATA/"id-annual.json").read_bytes())
            quotas = json.loads((DATA/"id-allocations.json").read_bytes())
            if annual["source_sha256"]!=record["sha256"] or quotas["source_sha256"]!=record["sha256"]:
                raise ValueError("Review Indonesia annual readings against this edition")
            rows = aligned_rows(src, path, verified(src,index), manual, reviewed, annual, quotas)
        elif iso=="JO" and not first_pass:
            if __package__:
                from .partner_ocr.jordan_lines import align
            else:
                from partner_ocr.jordan_lines import align
            rows = align(src, record, json.loads((DATA/"jo-cells.json").read_bytes()), reviewed)
        elif iso=="KH" and not first_pass:
            if __package__:
                from .partner_ocr.cambodia_lines import align
            else:
                from partner_ocr.cambodia_lines import align
            rows = align(src, record, json.loads((DATA/"kh-annual.json").read_bytes()), reviewed)
        else:
            rows = list(scan_rows(src,iso,documents,reviewed,first_pass))
        if iso=="VN":
            if __package__:
                from .vn_decree import reconcile
            else:
                from vn_decree import reconcile
            rows = reconcile(src, source["sources"], rows, DATA)
        if iso=="ID":
            yield from indonesia_chart(path, rows)
        else:
            yield from rows
    elif iso == "NZ":
        with fitz.open(path) as pdf:
            t = clean(pdf[23].get_text())
            if "New Zealand shall eliminate all customs duties on originating goods" not in t:
                raise ValueError(t[:120])
        yield from cusmod(verified(src,source["sources"][1]))
    else:
        with fitz.open(path) as doc:
            yield from tabular(iso, doc, *record["pages"])


def write(iso, rows):
    if not rows and SOURCES[iso]["kind"] not in {"general","portal"}:
        raise ValueError("Empty schedule "+iso)
    for row in rows:
        code, loc, base, stage, rates, check = row
        assert key(code, SOURCES[iso]["digits"]) == code and loc
        assert not rates or len(rates) == len(SOURCES[iso]["periods"]), row
    order = sum(b[0]<a[0] for a,b in zip(rows,rows[1:]))
    rows.sort(key=lambda x:x[0])
    main = json.dumps(rows,ensure_ascii=False,separators=(",",":")).encode("utf-8")
    out = DATA / f"{iso}.json.gz"
    out.write_bytes(gzip.compress(main,compresslevel=9,mtime=0))
    counts = Counter(r[0] for r in rows)
    flags = Counter(r[-1] for r in rows)
    stages = Counter(r[3] for r in rows)
    info = dict(sha256=sha256(main).hexdigest(),rows=len(rows),unique=len(counts),
                multiple=sum(n>1 for n in counts.values()),with_series=sum(bool(r[4]) and None not in r[4] for r in rows),
                cells=sum(sum(v is not None for v in r[4]) for r in rows),
                with_category=sum(bool(r[3]) for r in rows),review=dict(sorted(flags.items())))
    print(iso,len(rows),info["unique"],"series",info["with_series"],"inversions",order,"flags",flags.most_common(5),
          "stages",stages.most_common(7),flush=True)
    return info


def supplemental_digest(name):
    return (sha256(gzip.decompress((DATA / name).read_bytes())).hexdigest()
            if name.endswith(".gz") else digest(DATA / name))


def seal(previous):
    # Hash the source register, independently reviewed rows and separately
    # checked quota references. Each compressed payload is pinned by its
    # logical JSON digest so compressor metadata can differ across systems.
    supplements = ["kh-ordinary.json.gz", "kh-customs.json.gz", "kh-sources.json", "id-periods.json.gz", "id-law-chapters.json", "id-law-measures.json", "id-law-sources.json", "id-law-v1.json.gz", "il-sources.json", "il-checked.json.gz", "mu-sources.json", "mu-checked.json.gz", "ua-sources.json", "ua-checked.json.gz", "eaeu-sources.json", "eaeu-checked.json.gz", "cd-sources.json", "cd-checked.json.gz", "az-sources.json", "az-checked.json.gz", "tr-sources.json", "tr-checked.json.gz", "ge-sources.json", "ge-checked.json.gz", "cr-checked.json.gz", "cr-sources.json", "kr-sources.json", "kr-checked.json.gz", "my-sources.json", "my-checked.json.gz", "cl-sources.json", "cl-checked.json.gz", "id-customs-v1.json", "rs-sources.json", "rs-checked.json.gz", "jo-gazette.json", "jo-gazette-lines.json.gz", "nz-checked.json.gz", "nz-sources.json", "vn-checks.json", "vn-stage.json.gz", "vn-origin.json.gz", "vn-eicn.json.gz", "vn-ordinary.json.gz", "vn-sources.json", "kh-annual.json", "id-annual.json", "id-allocations.json", "id-cells.json", "id-staging.json", "jo-classification.json", "jo-integrated.json", "jo-cells.json", "jo-candidates.json", "quotas-id.json", "reviewed-1.json", "reviewed-2.json", "reviewed-3.json"]
    body = {"schema":2,"direction":"AE exports","register_sha256":digest(DATA/"sources.json"),
            "checks":{k:supplemental_digest(k) for k in supplements},"markets":previous}
    (DATA/"manifest.json").write_text(json.dumps(body,sort_keys=True,indent=2)+"\n",
                                      encoding="utf8",newline="\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--first-pass", action="store_true", help="Only use the initial dual readings for ID and KH")
    parser.add_argument("markets", nargs="*")
    args = parser.parse_args()
    manifest = DATA / "manifest.json"
    previous = json.loads(manifest.read_text(encoding="utf8"))["markets"] if args.markets and manifest.exists() else {}
    for iso in args.markets or SOURCES:
        entries = list(load_data(args.source,iso,args.first_pass and iso in {"ID","KH"}))
        previous[iso] = write(iso, entries)
    seal(previous)


if __name__ == "__main__":
    main()
