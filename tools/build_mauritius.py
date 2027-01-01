"""Rebuild the UAE-to-Mauritius evidence register from local source PDFs.

Use the source archive's research directory or a flat set of the same files.
The frozen national selector register is read only. Generation and verification
run offline. Page numbers refer to physical PDF pages beginning with page 1.
"""
from __future__ import annotations

import argparse
import bisect
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import unicodedata

DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
BASE_SHA = "4127dd0e57db96527e4e1c136a1b2d11c2c98a1d8d5426cfb27accf3c0578932"
PAPERS = {
    "MU.pdf": [
        "MRA · HS 2022 Integrated Tariff · 1 October 2026 · informational",
        810,
        "https://www.mra.mu/download/TariffInf011026.pdf",
        "c631ca50bfe4d5e8117983c35822af2dca858aa19285f5ce7d25de23141b035a",
    ],
    "MU-note": [
        "MRA · CEPA implementation on 1 April 2025 · notice of 30 March 2025",
        3,
        "https://www.mra.mu/download/NoticeCEPA300325.pdf",
        "8d0df6c037420be4418bd8c42129bc4e34e5fe3163cef07117a97d77948950b9",
    ],
    "MU-import-list.pdf": [
        "MRA · Annex I · UAE imports · 1 April 2025",
        24,
        "https://www.mra.mu/download/Annex1UAE.pdf",
        "e09d9a1040ca7812e4be1da68c092ab04c5895c252e3fc40be15592e5e4d5050",
    ],
    "MU-2026-notice.pdf": [
        "MRA · UAE phase-down on 1 April 2026 · notice of 31 March 2026",
        1,
        "https://www.mra.mu/download/Notice-CECPA310326.pdf",
        "a77dd78cdc492c8fb16e4d17bff7673474accc0d20ff74ea5c61ff87569aa8ea",
    ],
    "MU-phase.pdf": [
        "MRA · Annex I · India and UAE columns · 1 April 2026",
        10,
        "https://www.mra.mu/download/AnnexI-CECPA310326.pdf",
        "3f1f0ed35effe203cf9dac1bd3f7bfb266e0083df273c20abd2e7f50e14d6507",
    ],
    "MU-portal-signed.pdf": [
        "Mauritius–UAE CEPA · signed text and Annex 3A",
        270,
        "https://www.mauritiustrade.mu/ressources/pdf/UAE-MRU-CEPA-Signed.pdf",
        "4382da3258bf437ee44393eb21207a7e7b1d1e7b5f50c5d5276ecabb7bf6b217",
    ],
    "MU-a.pdf": [
        "Mauritius Annex 2A · UAE goods into Mauritius · HS 2022",
        349,
        "https://www.mauritiustrade.mu/ressources/pdf/Mauritius-schedule-to-UAE-2A.pdf",
        "ab1a53d643995246e4157db8c464baefd9052c225d0b7b9852b510e236c00a72",
    ],
    "MU-n.pdf": [
        "Mauritius Annex 2A · Notes 1 and 2",
        1,
        "https://www.mauritiustrade.mu/ressources/pdf/Notes-to-Schedule-of-the-Republic-of-Mauritius-to-UAE.pdf",
        "173f0eee63f96aad42ce029eeba5be80e7eeddb36253dfd66df76889c4214976",
    ],
    "MU-CTA.pdf": [
        "MRA · Customs Tariff Act · 1 September 2026 · informational",
        15,
        "https://www.mra.mu/download/CustomsTariffAct.pdf",
        "60f563b28151c64955a194b1434ad1a4b708dc18a696e6dd7522c4ebce7d09d7",
    ],
    "MU-reg.pdf": [
        "Mauritius · GN 48 of 2025 · amendment effective 6 June 2025",
        6,
        "https://www.mra.mu/download/CustomsTariffReg2025.pdf",
        "1a2422e667fe813ec610746fc4bb4627f3be152fd8aa2be5bd3ab1ec714abbb1",
    ],
    "MU-Notice290925.pdf": [
        "MRA · cameras, sugar excise and other changes · 1 October 2025",
        1,
        "https://www.mra.mu/download/Notice290925.pdf",
        "74d226bd470cc450718367bad1c169e99f4cc875033b20ac02173df5f1621c9f",
    ],
    "MU-Annex2-290925.pdf": [
        "MRA · Annex II · sugar excise · 1 October 2025",
        2,
        "https://www.mra.mu/download/Annex2-290925.pdf",
        "c4bdfec625cb0c99708c2a5ca6df754cfc475df72c5418a7ff103745d70066b0",
    ],
    "MU-NoticeCusLaws.pdf": [
        "MRA · amendments deemed effective on 13 June 2026",
        1,
        "https://www.mra.mu/download/NoticeCusLaws.pdf",
        "565382c3ba24c7e087fb7db1522833c3b6d6620b5cd0b95aab92f3e0b8bf832d",
    ],
    "MU-Ann1CusLaws.pdf": [
        "MRA · Annex I · tariff changes · 13 June 2026",
        2,
        "https://www.mra.mu/download/Ann1CusLaws.pdf",
        "613a430450defb52dd84bdabd2cfe210d23b39404f4d366d349c981dff8a3f7e",
    ],
    "MU-NotBudget26.pdf": [
        "MRA · tariff amendment for quartz slabs · 20 June 2026",
        1,
        "https://www.mra.mu/download/NotBudget26.pdf",
        "d12649e765ec56df8d379522ab33c254d5a9f37eb8c60ecb57e7f997a704c5a0",
    ],
    "MU-Ann1Budget26.pdf": [
        "MRA · Annex I · 6810.99.20 · 20 June 2026",
        1,
        "https://www.mra.mu/download/Ann1Budget26.pdf",
        "a71fbff399c015743c4e3f3d3b8b0a69f488ba97cf0bf6fd09dd2475ff644713",
    ],
    "MU-NotPlasticBottles.pdf": [
        "MRA · plastic bottles containing goods and other measures · 1 October 2026",
        2,
        "https://www.mra.mu/download/NotPlasticBottles.pdf",
        "f3f91035385eae96ea42c1d26aa0efc33f7e15427de3930e00a4e3fc0ff92844",
    ],
    "MU-Anx1PlasticBottles.pdf": [
        "MRA · Annex I · plastic bottles · 1 October 2026",
        1,
        "https://www.mra.mu/download/Anx1PlasticBottles.pdf",
        "4818bb2da01f5a0518c07d0acbdfbdfe1535bbeb7924af5a22b19b17145c042e",
    ],
    "MU-Anx2PlasticBottles.pdf": [
        "MRA · Annex II · prepared foods · 1 October 2026",
        2,
        "https://www.mra.mu/download/Anx2PlasticBottles.pdf",
        "e8b1f7d91319ae72ff641ab7588725d2ecb01b741cb4d211e2ff5bd77c6b41d2",
    ],
    "MU-NoticeEnergy.pdf": [
        "MRA · refrigerating appliances · 1 October 2026",
        1,
        "https://www.mra.mu/download/NoticeEnergy.pdf",
        "c25278e29cd925c4aa856b0d792fb48de94de452dc907efc5d3095e4b782c38c",
    ],
    "MU-Annx1Energy.pdf": [
        "MRA · Annex I · refrigerating appliances · 1 October 2026",
        2,
        "https://www.mra.mu/download/Annx1Energy.pdf",
        "caaf3794f541045c60a4b65a20d9f716c80ff75628bb2138325d0fe505819ab6",
    ],
    "MU-Notice301026.pdf": [
        "MRA · Food Regulations clearance fee and tax code · 1 November 2026",
        1,
        "https://www.mra.mu/download/Notice301026.pdf",
        "bc9ee575289e248a6b0cd99d1ca9c2998df347dd7a84253df83256ed41cd883b",
    ],
    "MU-Notice171126.pdf": [
        "MRA · processing against electronic payment instructions · 17 November 2026",
        1,
        "https://www.mra.mu/download/Notice171126.pdf",
        "fc1648fadf5f9b3ea901b0ae5bdf4455e3c21d48ca71243fdaf4584e57000edd",
    ],
    "MU-MRAsigned.pdf": [
        "MRA · Mauritius–UAE CEPA · independent publication of the agreement",
        270,
        "https://mra.mu/download/UAEMRUCEPA1.pdf",
        "e7fd24cf6c439645cbb1b811cb215f4ad5a4de18e9c5b33a50e81369fe2f633d",
    ],
    "MU-Plastic-1.pdf": [
        "Environment Ministry · GN 197/2020 · plastic bags",
        24,
        "https://environment.govmu.org/Documents/Legislations/B.%20Regulations/21.%20GN%20197%20of%202020%20-%20Environment%20Protection%20(Banning%20of%20Plastic%20Bags)%20Regulations%202020.pdf",
        "d243e592c02e7e31696f5dd14281faff90a0eac8c09f5662cc9f7347fc7207ae",
    ],
    "MU-Plastic-Amendment-2025.pdf": [
        "Environment Ministry · GN 96/2025 · plastic bags · polymer and standard amendments",
        3,
        "https://environment.govmu.org/Documents/Legislations/2025/Environment%20Protection%20%28Banning%20of%20Plastic%20Bags%29%20%28Amendment%29%20Regulations%202025.pdf",
        "57eb2312347ca81b9542bedfcfae4c433efd5eab7e00060145a82a13d79292c1",
    ],
    "MU-Plastic-3.pdf": [
        "Environment Ministry · GN 156/2020 · single-use products",
        15,
        "https://environment.govmu.org/Documents/Legislations/B.%20Regulations/22(i).%20GN%20156%20of%202020%20-%20%20Environment%20Protection%20(Control%20of%20single%20use%20plastic%20products)%20Regulations%202020.pdf",
        "85ad363e7db2f268b317788cfc7c0963344b07bbebefd254d04b4a58c00658f9",
    ],
    "MU-Plastic-4.pdf": [
        "Environment Ministry · GN 309/2021 · packaging schedule amendment",
        2,
        "https://environment.govmu.org/Documents/Legislations/B.%20Regulations/22(ii)_The%20Environment%20Protection%20(Control%20of%20Single%20Use%20Plastic%20Prod.)%20(Amend)%20Reg%2021%20(2).pdf",
        "23748cb1f878f1f7e72f7e3e3a1f8d4ddd8e5d4a720dadeefe69f81768734232",
    ],
    "MU-Plastic-5.pdf": [
        "Environment Ministry · GN 64/2023 · packaging amendment",
        1,
        "https://environment.govmu.org/Documents/Legislations/B.%20Regulations/64_The%20Environment%20PC%20of%20Single%20Use%20Plastic%20Products_Amd_Regulations%202023.pdf",
        "6efbf0bdbbe968ae8a2b1a24ef4ae7273d70ee91422f3d2a6b163a55320d0fee",
    ],
    "MU-Plastic-6.pdf": [
        "Environment Ministry · GN 53/2025 · packaging amendment",
        1,
        "https://environment.govmu.org/Documents/Legislations/B.%20Regulations/53_The%20Environment%20Protection%20(Control%20of%20Single%20Use%20Plastic%20Products)%20(Amd)%20Regulations%202025.pdf",
        "8b6366d9c22ecdc3a98b70c90c71fa106e0e1e19100ab61834d0d0fa56ba0981",
    ],
    "MU-Plastic-7.pdf": [
        "Environment Ministry · GN 97/2025 · polymer definition",
        2,
        "https://environment.govmu.org/Documents/Legislations/2025/Environment%20(Control%20of%20Single%20Use%20of%20Plastic%20Products)%20(Amendment%20No.%202)%20Regulations%202025.pdf",
        "00b12fb4f6792ba6e41a46da7bc23963a17273a743815136dafe646667bcf252",
    ],
    "MU-Plastic-Exemption.pdf": [
        "Environment Ministry · 18 December 2025 · conditional packaging relief through 14 January 2027",
        2,
        "https://publicnotice.govmu.org/publicnotice/wp-content/uploads/2025/12/Communique-on-exemption-to-use-single-use-plastic-products-up-to-14-January-2027.pdf",
        "464d729b12f99793b8aba5c47d5709e0f0ee18dfcb535e2f91ddb4078db96cb5",
    ],
}
TREATY = "MU-a.pdf"
SIGNED = "MU-portal-signed.pdf"
RELEASES = {"2025-04-01": "MU-import-list.pdf", "2026-04-01": "MU-phase.pdf", "2026-10-01": "MU.pdf"}
QUOTA = re.compile(r"([1-9]\d{0,2}(?:,\d{3})*) Kg at (5|7\.5)% duty")
HS8 = re.compile(r"[0-9]{8}")
DOTTED = re.compile(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def files(root):
    from pymupdf import open as open_pdf

    result = {}
    for name, (_, count, _, digest) in PAPERS.items():
        paths = (root, root / "legal", root.parent / "partner-extension")
        choices = [folder / f for folder in paths for f in (name, PAPERS[name][2].rsplit("/", 1)[-1])]
        path = next((f for f in choices if f.is_file()), None)
        if path is None:
            raise FileNotFoundError(name)
        require(sha256(path.read_bytes()).hexdigest() == digest, f"Unexpected source bytes {name}")
        with open_pdf(path, filetype="pdf") as doc:
            require(len(doc) == count, name)
        result[name] = path
    return result


def norm(text):
    return " ".join(text.split())


def title_key(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def clean_code(token):
    return re.sub(r"[\s.*]", "", token)


def source_pages(pages, name, first=1, last=None):
    from pymupdf import open as open_pdf

    with open_pdf(pages[name], filetype="pdf") as doc:
        for n in range(first, (last or len(doc)) + 1):
            yield n, *page_geometry(doc[n - 1])


# The page grids use narrow vector rules. Coalesce paired strokes, then
# assign words to cells by their midpoints. Mixed fonts (including italics
# in species names) and superscripts must stay on the same reading line.
def page_geometry(p):
    ww = [
        [round(x, 3), round(y, 3), round(a, 3), round(b, 3), t] for x, y, a, b, t, *_ in p.get_text("words")
    ]
    paths = []
    for o in p.get_cdrawings():
        x, y, a, b = o["rect"]
        if a - x < 1.2 and b - y >= 2 or b - y < 1.2 and a - x >= 4:
            paths.append([round(i, 3) for i in (x, y, a, b)])
    return ww, paths


def groups(v, eps=1.8):
    gs = []
    for x in sorted(v):
        if not gs or x > gs[-1][-1] + eps:
            gs.append([x])
        else:
            gs[-1].append(x)
    return [sum(x) / len(x) for x in gs]


def vgrid(path, minheight=2):
    return groups([(x + a) * 0.5 for x, y, a, b in path if a - x <= 1.2 and b - y > minheight])


def hgrid(path, minwidth=6):
    return groups([(y + b) * 0.5 for x, y, a, b in path if b - y <= 1.2 and a - x > minwidth])


def words_in_order(items):
    lines = []
    for y, x, t in sorted(items):
        if not lines or y > lines[-1][0] + 2.35:
            lines.append((y, []))
        lines[-1][1].append((x, t))
    return " ".join(t for _, line in lines for _, t in sorted(line))


def cells(ww, cols, rows):
    # Preserve visual reading order: line then x, merge adjacent common baseline.
    table = [[[] for _ in cols[1:]] for _ in rows[1:]]
    for x, y, a, b, t in ww:
        xc = (x + a) / 2
        yc = (y + b) / 2
        i = bisect.bisect_right(rows, yc) - 1
        j = bisect.bisect_right(cols, xc) - 1
        if 0 <= i < len(rows) - 1 and 0 <= j < len(cols) - 1:
            table[i][j].append((yc, x, t))
    return [[words_in_order(items) for items in row] for row in table]


def grid(pages, name, first=1, last=None):
    for n, words, lines in source_pages(pages, name, first, last):
        cols = vgrid(lines)
        ys = hgrid(lines)
        require(len(ys) >= 3, f"Missing grid {name} p.{n}")
        yield n, cells(words, cols, ys)


def classify(base, category, annual):
    name = category.casefold()
    if name in ("immediate", "sensitive", "exclusion"):
        target = base if name == "exclusion" else "0"
        require(annual == [target] * 5 and (name != "sensitive" or base == "0"), category)
        return name
    if name == "gradual":
        require(
            base in {"15", "30"} and annual == [str(int(base) * i // 5) for i in range(4, -1, -1)], category
        )
        return name
    if category == "Immediate: " + annual[0] and QUOTA.fullmatch(annual[0]):
        require(annual == [annual[0]] * 5 and base in {"10", "15"}, category)
        return "quota"
    rate = annual[0]
    require(
        (base, rate) in {("15", "7.5"), ("30", "15")}
        and annual == [rate] * 5
        and category == f"Immediate at {rate}% duty with the {rate}% across columns Year 1 to Year 5",
        category,
    )
    return "reduced"


def treaty(pages):
    frozen = gzip.decompress((DATA / "MU.json.gz").read_bytes())
    require(sha256(frozen).hexdigest() == BASE_SHA, "Mauritius national selectors")
    original = {r[0]: r[1:] for r in json.loads(frozen)}
    result = {}
    empty = []
    for n, rows in grid(pages, TREATY):
        require(
            rows[0]
            == [
                "Mauritius HS Code (version 2022)",
                "Description as at 01.08.2023",
                "Statistical Unit",
                "MFN Rate (%) as at 01 Aug 2023",
                "Staging Category",
                *[f"Year {i} (%)" for i in range(1, 6)],
            ],
            f"Annex header {n}",
        )
        for i, (raw, title, unit, base, term, *annual) in enumerate(rows[1:], 1):
            if not raw:
                empty.append([n, i, title, unit, base, term, annual])
                continue
            code = clean_code(raw)
            require(
                DOTTED.fullmatch(raw) and code not in result and title and base.isdecimal(),
                f"Annex p.{n} {raw}",
            )
            mode = classify(base, term, annual)
            old = [n, "", "", [], "terms"] if mode in {"quota", "reduced"} else [n, base, term, annual, ""]
            require(original.get(code) == old, f"Annex does not match frozen row {code}")
            result[code] = [n, title, unit, base, term, annual, mode]
    require(empty == [[19, 12, "", "", "", "", ["0"] * 5]], f"Unassigned Annex values {empty}")
    require(result.keys() == original.keys() and len(result) == 6874, "Incomplete treaty")
    require(
        Counter(r[-1] for r in result.values())
        == {"immediate": 6371, "sensitive": 158, "exclusion": 128, "gradual": 63, "reduced": 88, "quota": 66},
        "Stage coverage",
    )
    return result


def national_line(n, end, r, paths=()):
    # Domestic layout begins with optional heading, then HS8, description,
    # unit, General, Excise, [Levy], VAT ... AfCFTA, UAE and Agency.
    _, raw, title, unit, general, excise = r[:6]
    levy, vat = (r[6], r[7]) if len(r) == 21 else ("", r[6])
    pref = r[-2]
    code = clean_code(raw).rstrip("-")
    require(
        HS8.fullmatch(code) and title and unit and general in {"0", "5", "10", "15", "30", "100"},
        f"Missing HS8 data on p.{n} {raw}",
    )
    # Only the 2026 phase-down annex wraps the final digit below the
    # thousands separator. Keep the literal cell and validate the joined kg.
    require(
        pref in {"0", "5", "7.5", "9", "10", "12", "15", "18", "24", "30", "100"}
        or QUOTA.fullmatch(re.sub(r"(\d) (\d)", r"\1\2", pref)),
        f"UAE column {n} {raw} {pref}",
    )
    return code, [n, title, unit, general, pref, r[-1], excise, vat, levy, raw, end, list(paths)]


def header(r, n):
    h = [s.replace(" ", "") for s in r]
    return (
        h[:6] == ["Heading", "H.S.Code", "Description", "StatisticalUnit", "General", "ExciseDuty"]
        and h[-3:] == ["AfCFTA", "UAE", "Agency"]
        and (h[6:8] == ["Levy", "VAT"] if n in range(156, 163) else h[6] == "VAT")
    )


def replacement(pages, year):
    from pymupdf import open as open_pdf

    name = RELEASES[year]
    first = 2 if year == "2025-04-01" else 1
    with open_pdf(pages[name]) as d:
        body = norm(d[0].get_text(sort=True)).partition("PART II")[0]
        listed = [clean_code(s) for s in DOTTED.findall(body)]
    require(len(listed) == len(set(listed)) == (340 if first == 2 else 106), f"Part I coverage {year}")
    records = []
    pages_with_percent = []
    for n, rows in grid(pages, name, first):
        require(len(rows[0]) == 19 and header(["Heading", *rows[0]], n), f"Part II columns {name} p.{n}")
        for i, r in enumerate(rows[1:], 1):
            if r[-2] == "%":
                require(i == 1 and not r[0], f"Part II percentage header {n}")
                pages_with_percent.append(n)
                continue
            if not any(r):
                continue
            if not r[0]:
                # The Indian quota description straddles two pages in both
                # documents. Never add its final word to the UAE column.
                if not r[1]:
                    require(
                        n in (9, 14) and r[10] == "duty" and sum(map(bool, r)) == 1,
                        f"Unassigned Part II cells {n}",
                    )
                else:
                    require(
                        year == "2026-04-01"
                        and n == 3
                        and i == 3
                        and r[1] == "alcohol by volume, in can"
                        and sum(map(bool, r)) == 1,
                        f"Unassigned split description {n}",
                    )
                    records[-1][2][2] += " " + r[1]
                    records[-1][1] = n
                continue
            require(DOTTED.fullmatch(r[0]), f"Part II code {n} {r[0]}")
            records.append([n, n, ["", *r]])
    require(
        pages_with_percent == ([2] if first == 2 else list(range(1, 11))), f"Part II header coverage {name}"
    )
    book = dict(national_line(*item) for item in records)
    require(
        len(records) == len(book) == len(listed) and set(listed) == book.keys(),
        f"Part I and Part II differ {year}",
    )
    return book


def section_rows(n, ww, path):
    # Horizontal segments covering a tariff grid. Merged cells can span multiple lines.
    horiz = defaultdict(list)
    for x, y, a, b in path:
        if b - y < 1.2 and a - x >= 4:
            horiz[round(0.5 * (y + b), 1)].append((x, a))
    ys = groups([y for y, ls in horiz.items() if sum(x1 - x0 for x0, x1 in ls) >= 370])
    for top, bottom in zip(ys, ys[1:]):
        z = (top + bottom) * 0.5
        xs = groups([0.5 * (x + a) for x, y, a, b in path if y < z < b and a - x < 1.2 and b - y > 2])
        if not xs:
            continue
        if len(xs) < 14:
            continue
        j = max(range(4), key=lambda i: xs[i + 1] - xs[i])
        if j == 1:
            xs.insert(0, -10)
        expected = 22 if n in range(156, 163) else 21
        if len(xs) == expected - 1:
            xs.append(850)
        row = cells(ww, xs, [top, bottom])[0]
        if len(xs) != expected:
            require(n == 215 and abs(top - 198.4) < 0.1 and not any(row), f"Incomplete grid p.{n} at {top}")
            continue
        yield top, tuple(round(x, 2) for x in xs), row


def integrated_rows(pages):
    # Rule positions vary between sections. Recompute boundaries in each
    # row, and check every nonempty grid against its physical header.
    items = []
    total = 0
    prior = None
    for n, words, lines in source_pages(pages, "MU.pdf", 20):
        if len(lines) < 80:
            continue
        for top, xs, r in section_rows(n, words, lines):
            if not any(r):
                continue
            if r[1].replace(" ", "") == "H.S.Code":
                require(header(r, n), f"Header changed p.{n}")
                prior = (n, xs)
                total += 1
                continue
            if r[-2] == "%":
                require(not r[1] and r[4] == "%", f"Unidentified header on p.{n}")
                continue
            if r[1]:
                require(
                    DOTTED.fullmatch(r[1].rstrip("*")) or (n == 372 and r[1] == "4911.10.00 -"),
                    f"HS cell {n} {r[1]}",
                )
                if prior != (n, xs):
                    # Page 584 continues 583 without another header. On 168 a new
                    # table begins at heading 28.06 and keeps the same column order.
                    require(
                        (n == 584 and prior == (583, xs))
                        or (
                            n == 168
                            and prior[0] == 168
                            and clean_code(r[1]) in {"28061000", "28062000", "28070000", "28080000"}
                            and all(
                                xs[i] < (prior[1][i] + prior[1][i + 1]) / 2 < xs[i + 1]
                                for i in (1, 2, 4, 5, 6, -3, -2)
                            )
                        ),
                        f"Header geometry changed p.{n}",
                    )
                if n == 372 and r[1].endswith(" -"):
                    r[2] = "- " + r[2]
                # The raised exponent is extracted on a line above its unit.
                r[3] = {"2 m": "m2", "3 m": "m3"}.get(r[3], r[3])
                if r[1] == "3606.10.00":
                    # One raised cubic-centimetre exponent sits above its
                    # baseline. PDFium reads it in sequence after the unit.
                    suffix = "a 3 capacity not exceeding 300 cm"
                    require(n == 262 and r[2].endswith(suffix), "Capacity qualifier")
                    r[2] = r[2].removesuffix(suffix) + "a capacity not exceeding 300 cm3"
            if not r[1] and not r[0] and not r[2].startswith("-"):
                if top >= 103:
                    # These four isolated fragments are outside the code, description,
                    # General, UAE, excise, levy and VAT fields. Do not transfer to a row.
                    require(
                        n in {80, 293, 294, 617}
                        and all(not s for i, s in enumerate(r) if i not in {11, 14, 19}),
                        f"Unexpected grid gap p.{n}",
                    )
                    continue
                require(items and items[-1][0] + 1 == n, f"Unbound continuation p.{n}")
                base = items[-1][2]
                require(not any(r[i] for i in (3, 4, 6)), f"Unexpected rate split p.{n}")
                if r[-2]:
                    require(
                        n == 560
                        and base[1] == "7306.61.90"
                        and base[-2] == "1,680,000"
                        and r[-2] == "Kg at 5% duty",
                        "Unknown quota split",
                    )
                if any(r[i] for i in (2, 5, -2, -1)):
                    for i in (2, 5, -2, -1):
                        base[i] = norm(base[i] + " " + r[i])
                    items[-1][1] = n
                continue
            items.append([n, n, r])
    require(total == 676, "Integrated header coverage")
    return items


def integrated(pages):
    book = {}
    parents = []
    chain = {}
    for n, end, r in integrated_rows(pages):
        if r[0]:
            chain.clear()
        code = clean_code(r[1]).rstrip("-")
        depth = len(r[2]) - len(r[2].lstrip("-"))
        if code == "87042156":
            depth = 4  # undashed sibling of 55 and 57, p.722
        if code.startswith("98"):
            depth = 1  # statistical lines of heading 98.01, outside Annex 2A
        # Allow skipped indent levels. Keep only printed headings, without
        # inventing labels to fill gaps in the layout.
        chain = {i: v for i, v in chain.items() if i < depth}
        if not code:
            chain[depth] = len(parents)
            parents.append([n, end, r[0], r[2]])
        else:
            root = parents[chain[0]][2] if 0 in chain else r[0]
            require(clean_code(root) == code[:4], f"Wrong parent heading {code} {root}")
            require(code not in book, f"Duplicate HS8 {code}")
            key, entry = national_line(n, end, r, chain.values())
            require(key == code, code)
            book[code] = entry
    require(len(book) == 6978 and sum("Kg" in r[4] for r in book.values()) == 66, "Integrated coverage")
    return book, parents


def rule_form(first, second):
    if "wholly obtained" in first:
        require(second == "N/A", first)
        return {
            "kind": "wholly_obtained_materials",
            "trace": [f"{int(c):02}" for c in re.findall(r"\d+", first)],
        }
    if first == "Manufacture from metals clad with precious metals, unwrought":
        require(second == "N/A", first)
        return {"kind": "clad"}
    if "However" in first:
        require(
            first
            == "CTH However, when “parts” are classified in the same heading, the rule for that heading will be CTSH+25%"
            and second == "QVC 35%",
            first,
        )
        return {"kind": "parts", "exw": 35}
    shift = re.fullmatch(r"(CTSH|CTH)(?:\s*\+ QVC (25|35)%)?", first)
    require(shift, first)
    rule = {"kind": "shift", "ctc": shift[1]}
    if shift[2]:
        rule.update(kind="combined", combined={"EXW": int(shift[2])})
    if second == "N/A":
        return rule
    if second.startswith("SO: electrolytic,") and second.endswith(
        "SO: Manufacture from unwrought precious metals"
    ):
        return {**rule, "kind": "metal"}
    if second == "QVC 35% or chemical processing rule as per Appendix 1 of Annex 3A":
        return {**rule, "kind": "chemical", "exw": 35}
    value = re.fullmatch(r"QVC (25|30|35)%", second)
    require(value, second)
    return {**rule, "kind": "combined" if shift[2] else "either", "exw": int(value[1])}


def origin(pages):
    records = []
    continued = []
    for n, rows in grid(pages, SIGNED, 48, 61):
        require(
            rows[:2] == [["HS", "Description", "", "Rules"], ["(1)", "(2)", "(3)", "(4)"]],
            f"PSR header p.{n}",
        )
        for i, r in enumerate(rows[2:]):
            if r[0]:
                records.append([n, n, r])
            else:
                require(i == 0 and records[-1][0] == n - 1, f"Unassigned PSR {n}")
                continued.append(n)
                records[-1][1] = n
                prev = records[-1][2]
                for j in (1, 2, 3):
                    prev[j] = norm(prev[j] + " " + r[j])
    require(len(records) == 118 and continued == [52, 57, 58, 59, 60, 61], "PSR continuity")
    rules = {}
    current = None
    for start, end, (selector, label, first, second) in records:
        if ch := re.fullmatch(r"(?:Ex )?Chapter (\d\d)", selector):
            current = ch[1]
            keys = [current]
            require(selector.startswith("Ex") == ("except for" in label), selector)
        else:
            keys = re.findall(r"\d{4,6}", selector)
            require(keys and all(len(k) in (4, 6) and k[:2] == current for k in keys), selector)
        form = rule_form(first, second)
        for key in keys:
            require(key not in rules and label, selector)
            rules[key] = {
                "selector": selector,
                "page": start,
                "last": end,
                "description": label,
                "column3": first,
                "column4": second,
                "partial": selector.startswith("ex"),
                **form,
            }
    chapters = {f"{i:02}" for i in range(1, 98) if i != 77}
    require(len(rules) == 122 and {k for k in rules if len(k) == 2} == chapters, "Chapter coverage")
    require(
        {k for k, r in rules.items() if r["partial"]}
        == {"040390", "7102", "7103", "7104", "7107", "7109", "7111"},
        "Unknown ex scopes",
    )
    require(
        {k for k, r in rules.items() if r["kind"] == "chemical"} == {str(i) for i in range(28, 39)},
        "Chemical scope",
    )
    require({k for k, r in rules.items() if r["kind"] == "parts"} == {"84", "85", "90"}, "Parts scope")
    require(
        {k: r["combined"]["EXW"] for k, r in rules.items() if "combined" in r}
        == {"0902": 25, "8709": 25, "8716": 25, "94": 35, "9603": 25},
        "Combined scope",
    )
    return rules


def crosscheck(annex, books):
    # Labels help catch reassigned codes even where the rates happen to
    # agree. Ignore punctuation and spacing only. Do not infer a crosswalk.
    label_changes = {}
    for (date, rows), overlap, count, lower in zip(
        books.items(), (307, 77, 6816), (12, 11, 78), (229, 58, 222)
    ):
        shared = annex.keys() & rows.keys()
        require(len(shared) == overlap, f"Overlap {date}")
        drift = sorted(c for c in shared if title_key(annex[c][1]) != title_key(rows[c][1]))
        require(len(drift) == count, f"Description changes {date}")
        label_changes[date] = drift
        year = int(date != "2025-04-01")
        diffs = {c for c in shared if annex[c][5][year].replace(" ", "") != rows[c][4].replace(" ", "")}
        expected = {"22060063", "22060073", "22060083"}
        if date == "2026-10-01":
            expected.add("22019010")
        require(diffs == expected and diffs <= set(drift), f"Unexpected concession differences {date}")
        potential = {c for c in shared - set(drift) if "Kg" not in rows[c][4] and rows[c][4] != rows[c][3]}
        require(
            len(potential) == lower
            and all(
                float(rows[c][4]) < float(rows[c][3]) and rows[c][2].casefold() == annex[c][2].casefold()
                for c in potential
            ),
            f"Comparison candidates {date}",
        )
    for c, row in books["2026-04-01"].items():
        later = books["2026-10-01"][c]
        require(
            (row[3], row[4].replace(" ", "")) == (later[3], later[4].replace(" ", "")), f"April / October {c}"
        )
    quota = {c for c, r in annex.items() if r[-1] == "quota"}
    for name in ("2025-04-01", "2026-10-01"):
        require(quota == {c for c, row in books[name].items() if "Kg" in row[4]}, f"Quota set {name}")
    return label_changes


def legal_checks(pages):
    # Independently published agreement PDFs have different bytes. Every
    # page's embedded text must agree before we resolve their scope.
    from pymupdf import open as open_pdf

    with open_pdf(pages[SIGNED]) as left, open_pdf(pages["MU-MRAsigned.pdf"]) as right:
        for n, (a, b) in enumerate(zip(left, right, strict=True), 1):
            require(a.get_text() == b.get_text(), f"MRA and signed text diverge on p.{n}")
    markers = {
        "MU.pdf": {
            1: "only the latest official version",
            4: "no preferential rate of duty is in operation",
            7: "the rate of duty specified in the uae column",
            8: "validation of the bill of entry",
            299: "150 tons",
            304: "200 tons",
        },
        "MU-note": {1: "as from 1 april 2025", 2: "first come, first served"},
        "MU-2026-notice.pdf": {1: "on 1 april 2026"},
        "MU-n.pdf": {1: "equal annual stages"},
        SIGNED: {
            11: "for as long as",
            12: "new tariff splits",
            24: "cost of transport and insurance",
            25: "20% of the ex-works price",
            32: "one year",
            42: "not less than five years",
            46: "column 3 or 4",
            47: "non-originating materials",
            64: "separation prohibition",
            88: "bilateral safeguard",
        },
        "MU-NotPlasticBottles.pdf": {1: "exterior height exceeds", 2: "item 103"},
        "MU-NoticeCusLaws.pdf": {1: "13 june 2026"},
        "MU-Ann1CusLaws.pdf": {2: "9401.20.00"},
        "MU-Anx1PlasticBottles.pdf": {1: "3923.30.10"},
        "MU-Plastic-1.pdf": {3: "import", 4: "compostable plastic bag"},
        "MU-Plastic-3.pdf": {2: "no person shall import", 3: "obtained clearance"},
        "MU-Plastic-Exemption.pdf": {1: "local food manufacturers"},
    }
    for name, tests in markers.items():
        with open_pdf(pages[name], filetype="pdf") as d:
            for n, phrase in tests.items():
                s = norm(d[n - 1].get_text(sort=True)).casefold()
                require(phrase in s, f"Review {name} p.{n} · {phrase}")


def build(root):
    pages = files(root)
    legal_checks(pages)
    annex = treaty(pages)
    rules = origin(pages)
    books = {k: replacement(pages, k) for k in ("2025-04-01", "2026-04-01")}
    books["2026-10-01"], headings = integrated(pages)
    drift = crosscheck(annex, books)
    meta = {"schema": 1, "direction": "AE-MU", "hs": 2022, "annex_sha256": BASE_SHA}
    registry = {
        **meta,
        "sources": {
            name: {"title": title, "url": url, "pages": count, "sha256": digest}
            for name, (title, count, url, digest) in PAPERS.items()
        },
        "releases": RELEASES,
        "rules": rules,
    }
    checked = {**meta, "annex": annex, "editions": books, "drift": drift, "headings": headings}
    return {"mu-sources.json": registry, "mu-checked.json.gz": checked}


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
