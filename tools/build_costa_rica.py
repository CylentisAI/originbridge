"""Verify both copies of the inward Costa Rica schedule, PSRs and customs notices.

python tools/build_costa_rica.py --research PATH [--write]
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
import gzip
import json
from pathlib import Path
import re

import fitz
import lxml.html
import openpyxl
import pdfplumber

from authority_source import DATA, require, clean, compact, chars, publish, receipts

REGISTRY = {
    "cr/0890-2026.pdf": (
        "1ba09b458a767cb87fbe723b43ced7d663412fda1ac9b5844bbfd2e5a62da265",
        "Costa Rica Customs · MH-DGA-RES-0890-2026",
    ),
    "cr/explanation.pdf": (
        "ef654c372015f3c2485a457b5f717ebffbb26d35f60328289e7e2969d20f838b",
        "COMEX · CEPA duty components",
    ),
    "cr/slides.pdf": (
        "22a197cf04f96aff3346a0228dafbc841bd81aa93c7457e5a3df99835890567c",
        "COMEX · CEPA cuts and scope",
    ),
    "cr/faq.html": (
        "8bf179232b37b77754ae6247c892043f9024ec60f7799a79210289bd0a91c0f4",
        "COMEX · MFN and Ley 6946",
    ),
    "CRb.pdf": (
        "962c0938e074a0301a4f1402995d29f05381542242c62520dd1565311bc02dbc",
        "COMEX · Annex 2B, Costa Rica only",
    ),
    "CRc.pdf": (
        "b793f6e193ce98b89b5ea19f999ab02478d80fe7ba19d8709e1258d65dec09f2",
        "COMEX · Chapter 2 and Annex 2B staging",
    ),
    "U-CR.pdf": (
        "fddcafab92f8ab3c2fdc0baa0b1565dd3aa249649019bddedc85bc3b3f731de7",
        "UAE Ministry of Foreign Trade · controlling English CEPA",
    ),
    "legal/CR-ch3.pdf": (
        "b67d307a38b1b4719bcf2b4f6a5844055fb6b20c3ac2d32921403276c6779021",
        "COMEX · Chapter 3, origin",
    ),
    "legal/CR-psr.pdf": (
        "9fae7191086c4ab6577041a2e8dd1e7ef7ed2fc33502df91f518ceec1e07e09b",
        "COMEX · Annex 3A",
    ),
    "legal/CR-co.pdf": (
        "7b6f41ca8cc32af3ca89a8ede1912ad0382c7a1353d98988c89643e13d67dc96",
        "COMEX · Annex 3B, certificate",
    ),
    "legal/CR-app.pdf": (
        "cb1e8c3b348b580cfe429f33950f67ab21490bb1a5ffa98316d5303fe5ab8e8a",
        "COMEX · Annex 3C, declaration",
    ),
    "cr/law.html": (
        "67f50ce2c457783b43b1941ff173c8fe1977fae7503f305fcfad44ef3b00561d",
        "Procuraduría General · Law 10618, commitments",
    ),
    "cr/dga.html": (
        "1016fb30a4af1094202811349d72f6fcd47b7ae6241d4b5c1b6f60e26752a045",
        "Ministry of Finance · publication dates",
    ),
    "cr/portal-dai.html": (
        "1d13244ba56c92afc960b47ac3748a52c27c1a65a4f29b297a877962959b7c67",
        "COMEX · Customs duties and charges",
    ),
    "cr/sac-2022.xlsx": (
        "07d546853e2f53fca8351136750dabda89d5c78f93414eb61f67820b00d0a871",
        "COMEX · TICA 11 May 2022, historical",
    ),
    "cr/119-2021.pdf": (
        "1559dc411fc2eb27500b032982269d1b2749fd2fe691f18ec315f574af7380a4",
        "DGA · 119-2021, SAC nomenclature",
    ),
    "cr/holidays.pdf": (
        "6f80b0b758770360013fa922a532f6446ff3dee2240e63f84c310a776f55eb59",
        "MTSS · national holidays 2026",
    ),
    "cr/335.pdf": (
        "6ef29ff9d3ca88e3117e6e7e42b7754dc6c343b02e5274f9f444ba0016aee28e",
        "Costa Rica Customs · MH-DGA-RES-0335-2025",
    ),
    "cr/0279-2026.pdf": (
        "7030532600fe8a4c080432a2f1945570482fdfef6fef6131ba835f030e103d0f",
        "Costa Rica Customs · MH-DGA-RES-0279-2026",
    ),
    "cr/0997-2026.pdf": (
        "d93a58be1111d42aea0f69c9e8ad4bd9865b7bdbb74f6c7eb67a78c822e6335a",
        "Costa Rica Customs · MH-DGA-RES-0997-2026",
    ),
    "cr/1205-2026.pdf": (
        "3f85f59573a591014b197ee7724eac31b1e123a78fcc63ef05f3c612b8a41da6",
        "Costa Rica Customs · MH-DGA-RES-1205-2026",
    ),
    "cr/365-2026.pdf": (
        "d087fb66c3e516eff4b0bf83cd854da5b93047fecf621c116a23c64b1509592a",
        "Costa Rica Customs · MH-DGA-RES-0365-2026",
    ),
    "cr/1456-2026.pdf": (
        "b45344142ed8b2b5e7269ebfc5dd94fab77ca60e0112b0771a97c101b3640e8a",
        "Costa Rica Customs · MH-DGA-RES-1456-2026",
    ),
    "cr/1457-2026.pdf": (
        "e1c96920b93df930a3aa70b5e6c708848f9607209539d05a56c7ae411a129c3f",
        "Costa Rica Customs · MH-DGA-RES-1457-2026",
    ),
    "cr/1947-2026.pdf": (
        "d8d6f24e426e75c57d7ea508b83a800a1b7af70c898c2c405f3c74042773b89a",
        "Costa Rica Customs · MH-DGA-RES-1947-2026",
    ),
}
HOSTS = {
    "www.trade.gov.ae",
    "www.comex.go.cr",
    "comex.go.cr",
    "www.pgrweb.go.cr",
    "portaldecomercio.comex.go.cr",
    "www.mtss.go.cr",
    "www.hacienda.go.cr",
}
# Pages with a UAE column, date of publication, effective date or business
# days after publication, and the page containing the date clause.
LAWS = {
    "335": ([7], "2025-03-20", "2025-04-01", 6),
    "0279-2026": ([5], "2026-03-06", 3, 4),
    "365-2026": ([4, 5, 6], "2026-03-17", 5, 2),
    "0997-2026": ([4], "2026-06-19", 3, 3),
    "1457-2026": ([5, 6], "2026-09-09", 10, 2),
    "1456-2026": ([3, 4, 5, 6, 7, 8], "2026-09-09", "2026-10-01", 2),
    "1947-2026": ([4, 5], "2026-12-11", "2027-01-01", 3),
}


def text(doc, page):
    return clean(doc[page - 1].get_text())


def law(root):
    # Article annex was published as Microsoft Word HTML, with another
    # 25 tables for the reverse direction. Do not import those.
    doc = lxml.html.parse(
        str(root / "law.html"), parser=lxml.html.HTMLParser(encoding="iso-8859-1", huge_tree=True)
    )
    tables = doc.findall(".//table")
    require(len(tables) == 82, len(tables))
    entries, last = {}, None
    for t, table in enumerate(tables, 1):
        for n, row in enumerate(table.findall("./tr"), 1):
            k, desc, base, mode = [clean(x.text_content()) for x in row.findall("td")]
            if k == "Código arancelario":
                continue
            if t > 57:
                require(not k or re.fullmatch(r"\d{8}", k), (t, n, k))
                continue
            if not k:
                require(last and desc and not base and not mode, (t, n))
                entries[last]["label"] += " " + desc
                continue
            require(re.fullmatch(r"[0-9]{10}", k) and k not in entries, (k, t, n))
            entries[k] = dict(table=t, law_row=n, label=desc, base=base.replace(",", "."), category=mode)
            last = k
    require(len(entries) == 7531, len(entries))
    return entries


def compare(root, rows):
    with fitz.open(root / "CRb.pdf") as doc:
        require(
            "Compromisos Arancelarios de Costa Rica" in text(doc, 1)
            and "Compromisos Arancelarios de los Emiratos" in text(doc, 200),
            "direction",
        )
        register = json.loads(gzip.decompress((DATA / "CR.json.gz").read_bytes()))
        original = {v[0]: v for v in register}
        require(
            len(register) == len(original) and original.keys() == rows.keys(), "missing Costa Rican entries"
        )
        cells = {}
        last = None
        for p in range(1, 200):
            grids = doc[p - 1].find_tables().tables
            require(len(grids) == 1 and grids[0].col_count == 10, p)
            for n, row in enumerate(grids[0].extract()[2:], 3):
                k, label, base, category = (clean(row[i]) for i in (0, 3, 4, 7))
                if not k:
                    require(last and label and not base and not category, (p, n))
                    cells[last][2] += " " + label
                    continue
                require(k not in cells, (k, p, n))
                cells[k] = [p, n, label, base.replace(",", "."), category]
                last = k
    require(rows.keys() == cells.keys(), "law vs annex")
    for k, (page, pos, label, base, mode) in cells.items():
        line = rows[k]
        require((chars(line["label"]), line["base"], line["category"]) == (chars(label), base, mode), k)
        special = k == "2106909900"
        if special:
            require(base == "15" and mode.startswith("E, excepto") and "carne de origen vegetal" in mode, k)
        expected = [k, page, "", "", [], "terms"] if special else [k, page, base, mode, [], ""]
        require(expected == original[k], (k, expected, original[k]))
        line.update(page=page, row=pos, split=special)
    require(
        Counter(v["category"] for v in rows.values() if not v["split"])
        == {"A": 6671, "B5": 330, "B10": 391, "E": 138},
        "categories",
    )


def tica(root, rows):
    # Pre-treaty reference, not a target-date tariff. Preserve repeats and
    # distinguish an empty duty cell from an explicit numeric zero.
    book = openpyxl.load_workbook(root / "sac-2022.xlsx", read_only=True, data_only=True)
    target = defaultdict(list)
    headings = defaultdict(list)
    try:
        for n, row in enumerate(book["Arancel 2022"].values, 1):
            if n == 1:
                require([row[i] for i in (0, 21, 22, 24)] == ["PARTIDA", "DAI", "IVA", "L6946"], "headers")
            k = clean(row[0])
            if re.fullmatch(r"\d{4,11}", k):
                headings[k].append(dict(row=n, label=clean(row[1])))
            if not re.fullmatch(r"\d{12}", k):
                continue
            target[k].append(dict(row=n, label=clean(row[1]), dai=row[21], levy=row[24], vat=row[22]))
    finally:
        book.close()
    pairs = {k[:10] for k in target}
    require(len(target) == 11335 and len(pairs) == 7534 and len(pairs & rows.keys()) == 7512, "TICA counts")
    require({k for k, x in target.items() if len(x) > 1} == {"293333000000", "900659100000"}, "duplicates")
    require(Counter(map(len, headings.values())) == {1: 5962, 2: 8}, "TICA group headings")
    return dict(target), dict(headings)


def publication(listing, key, day):
    token = key.replace("335", "0335-2025")
    date_print = date.fromisoformat(day).strftime("%d/%m/%Y")
    matches = [
        clean(a.getparent().text_content()) for a in listing.findall(".//a") if token in a.get("href", "")
    ]
    require(matches and any(date_print in v for v in matches), (token, day))


def effective(start, rule, clause):
    if isinstance(rule, str):
        require(
            any(x in clause for x in ("01 de abril de 2025", "01 de octubre de 2026", "01 de enero del 2027")),
            clause,
        )
        return rule
    require({3: "tercer", 5: "05 días", 10: "diez días"}[rule] in clause, rule)
    day = date.fromisoformat(start)
    # Only holiday within these four short windows. Business-day dates
    # are calculations, never treated as verified TICA implementation.
    while rule:
        day += timedelta(days=1)
        if day.weekday() < 5 and day != date(2026, 9, 15):
            rule -= 1
    return day.isoformat()


def check_notices(root):
    listing = lxml.html.parse(str(root / "dga.html"))
    publication(listing, "1205-2026", "2026-07-27")
    with fitz.open(root / "holidays.pdf") as cal:
        require("15 de setiembre" in text(cal, 1), "holiday")
    with fitz.open(root / "1205-2026.pdf") as note:
        require(
            "veintisiete de julio de dos mil veintiséis" in text(note, 1)
            and all(
                v in text(note, 2)
                for v in (
                    "31 de diciembre de 2026",
                    "0369",
                    "0370",
                    "0387",
                    "9505.10.00.00.10",
                    "01 de enero de 2027",
                    "se restablece",
                )
            ),
            "suspension",
        )
    with fitz.open(root / "335.pdf") as rule:
        require(
            all(
                v in text(rule, 5)
                for v in (
                    "sólo uno",
                    "CODI_CER (C13)",
                    "0017",
                    "CONV_INTER (C14)",
                    "número 22",
                    "PAIS_ORIGE (C15)",
                    "784",
                    "COD_DOCCER (G5)",
                    "0432",
                    "0433",
                )
            ),
            "DUA",
        )
    controls = {}
    for key, (pages, published, period, clause) in LAWS.items():
        publication(listing, key, published)
        path = root / (key + ".pdf")
        with fitz.open(path) as doc, pdfplumber.open(path) as second:
            day = effective(published, period, text(doc, clause))
            columns = None
            for page in pages:
                a = doc[page - 1].find_tables().tables[-1].extract()
                b = max(
                    second.pages[page - 1].find_tables(), key=lambda t: len(t.rows) * len(t.rows[0].cells)
                ).extract()

                # Different heading detection and rotated headers. Check every
                # body cell, including descriptions, movements and other treaties.
                def norm(grid):
                    return [[compact(v) for v in row] for row in grid]

                aa = [r for r in a[int(key == "1456-2026") :] if "DAI" not in r]
                bb = [r for r in b if not any(compact(v) == "IAD" for v in r)]
                require(norm(aa) == norm(bb), (key, page, "extractors"))
                for k, row in enumerate(a, 1):
                    arow = [clean(v) for v in row]
                    if "DAI" in arow:
                        columns = [
                            arow.index(s)
                            for s in (
                                "DAI",
                                "LEY" if "LEY" in arow else "Ley 6946",
                                "IVA",
                                "N.T." if "N.T." in arow else "NT",
                            )
                        ]
                        columns.append(
                            next(i for i, v in enumerate(arow) if v in {"EAU", "EMIRATOS", "EMIRATOS ARABES"})
                        )
                    code = compact(arow[1]).replace(".", "")
                    if not re.fullmatch(r"[0-9]{12}", code):
                        continue
                    require(code not in controls and columns, code)
                    dai, levy, vat, notes, uae = [arow[i] or None for i in columns]
                    require(uae == "0" or (key == "1947-2026" and arow[0] == "S" and not uae), (code, uae))
                    controls[code] = dict(
                        file=path.name,
                        page=page,
                        row=k,
                        label=arow[2],
                        action=arow[0] or None,
                        dai=dai,
                        levy=levy,
                        vat=vat,
                        notes=notes,
                        uae=uae,
                        published=published,
                        starts=day,
                        clause=clause,
                        business_days=period if isinstance(period, int) else None,
                    )
    require(
        Counter(v["action"] for v in controls.values()) == {"I": 44, "S": 47, "M": 1, None: 1}, "notice counts"
    )
    require(
        {v["starts"] for v in controls.values()}
        == {"2025-04-01", "2026-03-11", "2026-03-24", "2026-06-24", "2026-09-24", "2026-10-01", "2027-01-01"},
        "dates",
    )
    return controls


def technical(root, notices):
    with fitz.open(root / "explanation.pdf") as expl, fitz.open(root / "slides.pdf") as slides:
        require("1% de la Ley 6946" in text(expl, 21) and "(DAI) y Ley 6946" in text(slides, 15), "coverage")
    faq = clean(lxml.html.parse(str(root / "faq.html")).getroot().text_content())
    require("arancel NMF corresponde a la sumatoria" in faq and "(DAI) y el 1% de la Ley 6946" in faq, "MFN")
    publication(lxml.html.parse(str(root / "dga.html")), "0890-2026", "2026-06-08")
    out = defaultdict(list)
    with fitz.open(root / "0890-2026.pdf") as ice:
        clause = text(ice, 2)
        require(
            "quince de junio de dos mil veintiséis" in clause and "N°0044" in clause and "0266" in clause,
            "water ices",
        )
        for k in ("2105.00.10.00.11", "2105.00.10.00.19"):
            require(k in clause, k)
            out[k.replace(".", "")].append(
                dict(
                    file="0890-2026.pdf",
                    page=2,
                    row=None,
                    starts="2026-06-15",
                    business_days=None,
                    label="Nieves de agua, sin grasa ni proteína láctea",
                    note="Suprimir NT 0044 (importación) y NT 0266 (tránsito y exportación)",
                    cells=None,
                )
            )
    for key, pages in (("1457-2026", [3, 4, 5]), ("1456-2026", [9, 10])):
        path = root / (key + ".pdf")
        _, day, period, cpage = LAWS[key]
        with fitz.open(path) as doc, pdfplumber.open(path) as other:
            starts = effective(day, period, text(doc, cpage))
            for page in pages:
                tab = doc[page - 1].find_tables().tables[-2 if page == 5 else -1].extract()
                b = [t for t in other.pages[page - 1].find_tables() if 4 <= len(t.rows[0].cells) <= 6][
                    -1
                ].extract()

                def body(grid):
                    return [[compact(z) for z in row if z is not None] for row in grid if row[0] == "M"]

                require(body(tab) == body(b), (key, page))
                for i, row in enumerate(tab, 1):
                    if row[0] != "M":
                        continue
                    code = compact(row[1]).replace(".", "")
                    require(re.fullmatch(r"[0-9]{12}", code), code)
                    action = {9: "Eliminar NT 0059 y NT 0267", 10: "Aplicar NT 0073"}.get(page, clean(row[-1]))
                    out[code].append(
                        dict(
                            file=path.name,
                            page=page,
                            row=i,
                            starts=starts,
                            business_days=period if isinstance(period, int) else None,
                            label=clean(row[2]),
                            note=action,
                            cells=clean(row[-1]) or None,
                        )
                    )
    require(len(out) == 59 and sum(map(len, out.values())) == 60, "NT-only count")
    require(out.keys() & notices.keys() == {"290362000010", "290930900019", "380859320010"}, "overlap")
    require({k for k, v in out.items() if len(v) > 1} == {"380899300000"}, "repeats")
    return out


def grid(doc, pages):
    out = []
    for page in pages:
        table = doc[page - 1].find_tables().tables[0]
        w = table.col_count - 9
        require(w > 0, (page, w))
        cont = False
        for pos, row in enumerate(table.extract()[7:], 8):

            def join(i, j):
                return clean(" ".join(clean(v) for v in row[i:j]))

            cells = [join(0, w)] + [join(i, i + 3) for i in range(w, len(row), 3)]
            if not any(cells):
                cont = False
                continue
            if cells[0] and not cont:
                out.append([page, pos, *cells])
            else:
                for j, v in enumerate(cells):
                    out[-1][j + 2] = clean(out[-1][j + 2] + " " + v)
            cont = True
    require(len(out) == 54, len(out))
    return out


def selector(value):
    norm = value.replace(".", "").replace(" a ", " to ").replace(" y ", " and ")
    partial = norm.startswith("ex ")
    src = norm.removeprefix("ex ").replace("1207 1209", "1207, 1209")
    bounds = []
    for piece in re.split(", | and ", src):
        parts = piece.split(" to ")
        require(len(parts) <= 2 and all(re.fullmatch(r"(?:\d{4}|\d{6})", k) for k in parts), value)
        lower, upper = parts[0].ljust(6, "0"), parts[-1].ljust(6, "9")
        require(lower <= upper, value)
        bounds.append([lower, upper])
    return partial, bounds


def rule_type(a):
    if not a or a == "N/A":
        return None
    # Compare shift types, value thresholds and excluded/WO material groups
    # independently of translation.
    if "obtained" in a or "obtenidos" in a:
        kind = "WO-vegetable" if "veget" in a else "WO"
    elif a.startswith(("Electrolytic", "Separación")):
        kind = "metals"
    else:
        kind = a.replace("CSP", "CTSH").replace("CP", "CTH").replace("VCC", "QVC").split(",")[0]
        require(kind in {"CTSH", "CTH", "CC", "CTSH + QVC 25%", "QVC 35%"}, a)
        if "except" in a:
            kind += "-except"
    return kind, re.findall(r"\d+", a.replace(".", ""))


def rules(research, rows):
    with fitz.open(research / "U-CR.pdf") as doc:
        eng = grid(doc, range(43, 49))
        require(
            "not less than 35%" in text(doc, 23)
            and "Notwithstanding paragraph 1" in text(doc, 24)
            and "10% of the Ex-Works value" in text(doc, 25)
            and "either the rule" in text(doc, 41)
            and "fulfil both" in text(doc, 42),
            "headnotes",
        )
    with fitz.open(research / "legal" / "CR-psr.pdf") as doc:
        spa = grid(doc, range(4, 11))
    out = []
    for i, ((p, n, k, label, a, b), (s, pos, key, title, c, d)) in enumerate(zip(eng, spa)):
        partial, intervals = selector(k)
        require((partial, intervals) == selector(key), (k, key))
        require((rule_type(a), rule_type(b)) == (rule_type(c), rule_type(d)), (k, a, b, c, d))
        require(bool(title and label), k)
        kind, limits = rule_type(a)
        require(k != "7106, 7108 and 7110" or "Unwrought" in label, k)
        require((b == "N/A") or (b == "QVC 35%") or ("Unwrought" in label and rule_type(b)[0] == "metals"), k)
        out.append(
            dict(
                key=k,
                title=label,
                rule=a,
                alternative=None if b == "N/A" else b,
                kind=kind,
                partial=partial or "Unwrought" in label,
                intervals=intervals,
                except_from=limits if kind.endswith("-except") else [],
                page=p,
                row=n,
                es_page=s,
                es_row=pos,
                es_title=title,
                es_key=key,
                es_rule=c,
                es_alternative=d,
            )
        )
    for code, row in rows.items():
        row["rules"] = [
            i for i, rule in enumerate(out) if any(lo <= code[:6] <= hi for lo, hi in rule["intervals"])
        ]
        require(len(row["rules"]) <= 1 or (code.startswith("170199") and row["rules"] == [22, 23]), code)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--research", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    root = args.research / "cr"
    sources = receipts(args.research, REGISTRY, HOSTS)
    rows = law(root)
    codes, groups = tica(root, rows)
    changes = check_notices(root)
    notes = technical(root, changes)
    psr = rules(args.research, rows)
    compare(args.research, rows)
    for code, rec in changes.items():
        item = rows[code[:10]]
        require(
            (item["category"] == "A" and rec["uae"] in {"0", None})
            or (item["split"] and code == "210690990070" and rec["uae"] == "0"),
            code,
        )
    print(len(rows), len(codes), len(changes), len(psr), Counter(len(v["rules"]) for v in rows.values()))
    publish(
        "cr-checked.json.gz",
        dict(treaty=rows, headings=groups, rules=psr, tica=codes, changes=changes, technical=notes),
        args.write,
    )
    publish("cr-sources.json", sources, args.write)


if __name__ == "__main__":
    main()
