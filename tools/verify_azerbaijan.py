"""Replay Azerbaijan PDF columns and active national HTML cells with independent readers."""
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path
from hashlib import sha256
import argparse
import re
import gzip
import json
import pypdfium2 as pdfium

DATA = Path(__file__).resolve().parents[1] / "cepa/data/partners"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def packed(x):
    return (json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def digest(x):
    return sha256(packed(x)).hexdigest()


def compact(s):
    return "".join(s.split())


def pdf_check(path, expected):
    check(
        sha256(path.read_bytes()).hexdigest()
        == "d601355bcda0401071422771453db9fbbc6c84ea3522dd6bc67fc53dbec93458",
        "Unexpected annex PDF",
    )
    errors = []
    summary = []
    with pdfium.PdfDocument(path) as doc:
        for n in range(429, 1270):
            pg = doc[n - 1]
            text = pg.get_textpage()
            h = pg.get_height()

            def band(a, b):
                # Merged unpriced subheading after the final item on p.462
                bottom = 524 if n == 462 else 566
                return text.get_text_bounded(a, h - bottom, b, h - 109)

            codes = [
                compact(x).strip("*")
                for x in band(50, 174).splitlines()
                if re.fullmatch(r"\d{10}\*?", compact(x))
            ]
            rates = compact(band(473, 672))
            roles = compact(band(690, 780))
            source = expected[n]
            for field, ref, result in (
                ("code", [row[0] for row in source], codes),
                ("terms", compact("".join(row[1] for row in source)), rates),
                ("category", "".join(row[2] for row in source), roles),
            ):
                if ref != result:
                    i = next(
                        (i for i, pair in enumerate(zip(ref, result)) if pair[0] != pair[1]),
                        min(len(ref), len(result)),
                    )
                    errors.append((field, n, ref[max(0, i - 6) : i + 15], result[max(0, i - 6) : i + 15]))
            summary.append((n, codes, rates, roles))
            text.close()
            pg.close()

    return summary, errors


class Domestic(HTMLParser):
    def __init__(self):
        super().__init__()
        self.table = self.row = self.skip = 0
        self.buf = None
        self.row_data = None
        self.sheet = []
        self.stopped = False

    def handle_starttag(self, name, attrs):
        if self.stopped:
            return
        if name == "div" and re.fullmatch("edn[0-9]+", dict(attrs).get("id", "")):
            self.stopped = True
        elif name == "table":
            self.table += 1
            self.row = 0
        elif name == "tr":
            self.row += 1
            self.row_data = []
        elif name == "td":
            self.buf = []
        elif name in ("a", "s"):
            self.skip += 1

    def handle_data(self, s):
        if not self.stopped and self.buf is not None and not self.skip:
            self.buf.append(s)

    def handle_endtag(self, name):
        if self.stopped:
            return
        if name in ("a", "s"):
            self.skip -= 1
        elif name == "td":
            self.row_data.append(" ".join("".join(self.buf).split()))
            self.buf = None
        elif name == "tr" and len(self.row_data) >= 4:
            code, desc, unit, rate, *rest = self.row_data
            code = compact(code.split("*")[0])
            if re.fullmatch(r"[0-9]{10}", code):
                self.sheet.append([code, self.table, self.row, desc, unit, rate])
            self.row_data = None


def independent_law(f):
    parser = Domestic()
    h = sha256()
    with f.open("rb") as stream:
        while block := stream.read(262144):
            h.update(block)
            parser.feed(block.decode("cp1251", errors="replace"))
    parser.close()
    check(
        h.hexdigest() == "1a8cece48efd07a334adad0a3f4441b0bd9d5bb5b64d384a1281406459436462",
        "Unexpected Decision 500 HTML",
    )
    rows = parser.sheet
    check(len(rows) == 10727, "Incomplete domestic publication")

    return rows


def run(path, domestic):
    register = (DATA / "az-sources.json").read_bytes()
    check(
        sha256(register).hexdigest() == "a686f318e7677382cfd4a650526bcc1687a554ca9221aac962bd04f54ebff65e",
        "Unexpected Azerbaijan evidence registry",
    )
    reg = json.loads(register)
    raw = gzip.decompress((DATA / "az-checked.json.gz").read_bytes())
    check(sha256(raw).hexdigest() == reg["rows_sha256"], "Unexpected packaged rows")
    pages = defaultdict(list)
    native = []
    for k, a, b, flags in json.loads(raw):
        if a:
            pages[a[0]].append((a[1], k, a[3], a[4]))
        if b:
            native.append([k, b[0], b[1], b[2], b[3], b[4]])
    image_cells, mismatches = pdf_check(
        path, {n: [row[1:] for row in sorted(rows)] for n, rows in pages.items()}
    )
    check(
        not mismatches and digest(image_cells) == reg["independent_schedule_sha256"],
        "Different PDF columns " + str(mismatches[:3])[:240],
    )
    html_cells = independent_law(domestic)
    check(
        sorted(native) == sorted(html_cells) and digest(html_cells) == reg["independent_domestic_sha256"],
        "Different domestic rows",
    )
    summary = dict(
        cepa_pdf_sha256=sha256(path.read_bytes()).hexdigest(),
        pdf_engine="PDFium",
        pdfium_version=str(pdfium.PYPDFIUM_INFO),
        domestic_engine="html.parser",
        pages=len(image_cells),
        codes=sum(len(v[1]) for v in image_cells),
        national=len(html_cells),
        pdf_columns_sha256=digest(image_cells),
        domestic_rows_sha256=digest(html_cells),
        categories=dict(Counter(x[3] for p in pages.values() for x in p)),
        conflicts=0,
        register_sha256=reg["rows_sha256"],
    )
    return summary


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("annex", type=Path, help="Local Ministry of Economy tariff schedule PDF")
    args.add_argument("domestic", type=Path, help="Local static Decision 500 consolidated HTML")
    opts = args.parse_args()
    print(packed(run(opts.annex, opts.domestic)).decode().rstrip())
