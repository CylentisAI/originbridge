"""Verify selected Indonesia trade safeguards against archived government originals.

python tools/build_indonesia_measures.py EVIDENCE_ROOT [--write]
This build never downloads anything. The service consumes its small dated register.
No amount in this file represents a liability or a granted country exception.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, timedelta
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

import fitz
from bs4 import BeautifulSoup

from authority_source import clean, publish, require, sha
from build_indonesia_law import LAST, ROUTE, EDITION, encoded, baseline

NAME = "id-law-measures.json"
SCHEDULE = "661f9bed723c43e226132fca002f4a4b53432718024713bead0b126533d96a5a"
REGISTRY = "1f2367ba3576072ad9782f3b5991dfd445c408a519e0a7e83dee8e37c2a4f7fd"

# Signed PDF page of promulgation, promulgation date, JDIH effective date,
# UAE annex item and page when present. Original publication dates on
# electronic signature images were read separately from the JDIH index.
LAWS = {
    10: (7, "2021-02-03", "2021-02-17", 116, 9, "Carpets and textile floor coverings"),
    142: (11, "2021-10-22", "2021-11-12", 115, 13, "Apparel and accessories"),
    157: (7, "2021-11-09", "2021-11-30", 118, 10, "Cigarette and non-porous plug wrap paper"),
    174: (7, "2021-12-03", "2021-12-24", 114, 9, "Expansible polystyrene"),
    33: (6, "2022-03-30", "2022-04-01", 0, 0, "Chapter 57 amendment to PMK 10/2021"),
    35: (5, "2022-03-30", "2022-04-01", 0, 0, "Paper amendment to PMK 157/2021"),
    38: (13, "2022-03-30", "2022-04-01", 0, 0, "Apparel amendment to PMK 142/2021"),
    45: (6, "2023-05-05", "2023-05-22", 114, 8, "Curtains, blinds, valances and furnishings"),
    46: (6, "2023-05-05", "2023-05-22", 114, 8, "Staple-fibre yarn"),
    74: (6, "2023-08-22", "2023-09-05", 115, 8, "Country and procedural amendment to PMK 10/2021"),
    75: (6, "2023-08-22", "2023-09-05", 115, 8, "Roll-bond and fin evaporators"),
    151: (6, "2023-12-28", "2024-01-04", 116, 8, "Cigarette and non-porous plug wrap paper"),
    48: (5, "2024-08-06", "2024-08-09", 117, 15, "Fabrics by segment"),
    49: (6, "2024-08-06", "2024-08-20", 115, 8, "Carpets and textile floor coverings"),
    8: (6, "2025-02-10", "2025-02-22", 115, 9, "Slag wool and rock wool"),
    29: (5, "2025-05-14", "2025-05-23", 118, 8, "Expansible polystyrene"),
    67: (5, "2025-10-20", "2025-10-30", 114, 8, "Cotton yarn"),
    98: (5, "2025-12-31", "2026-01-10", 116, 8, "Woven cotton fabrics"),
    36: (5, "2026-05-21", "2026-05-22", 0, 0, "Curtains, blinds, valances and furnishings"),
    37: (6, "2026-05-21", "2026-05-22", 117, 9, "Staple-fibre yarn"),
    97: (6, "2026-12-29", "2027-01-05", 117, 9, "Polyethylene tarpaulins"),
}

MONTHS = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split()


def local_day(iso):
    day = date.fromisoformat(iso)
    return f"{day.day:02} {MONTHS[day.month-1]} {day.year}"


def html(f):
    return clean(BeautifulSoup(f.read_bytes(), "html.parser").get_text(" ", strip=True))


def registry(root):
    sources = {}
    pages = {}
    dates = {}
    folder = root / "partner-id3"

    def add(path, title, host="jdih.kemenkeu.go.id"):
        rec = json.loads(path.with_suffix(path.suffix + ".json").read_bytes())
        url = rec["url"]
        loc = urlsplit(url)
        digest = sha(path.read_bytes())
        require(rec["status"] == 200 and rec["sha256"] == digest and rec["accessed"][:10] == LAST, path)
        require(
            loc.scheme == "https" and loc.hostname == host and not loc.username and not loc.fragment, path
        )
        pg = []
        if path.suffix == ".pdf":
            with fitz.open(path) as doc:
                pg = [1, len(doc)]
                pages[path.name] = {p.number + 1: clean(p.get_text()) for p in doc}
        sources[path.name] = dict(
            file=path.name,
            title="Indonesia · " + title,
            url=url,
            sha256=digest,
            pages=pg,
            retrieved=LAST,
            size=path.stat().st_size,
        )
        return url

    for n, (page, pub, start, ae, ae_page, subject) in LAWS.items():
        year = int(pub[:4])
        slug = f"sg-{year}-{n}"
        title = f"PMK {n}/{year} · {subject}"
        link = add(folder / (slug + ".pdf"), title)
        note = folder / (slug + ".html")
        add(note, title + " · JDIH dates")
        require(urlsplit(link).path in note.read_text(encoding="utf8"), slug)
        record = html(note)
        require(
            "Tindakan Pengamanan" in record
            and f"Tanggal Pengundangan {local_day(pub)} Tanggal Berlaku {local_day(start)} -" in record,
            slug,
        )
        dates[n] = record.split("Tanggal Berlaku " + local_day(start) + " - ")[-1].split(" Tempat Terbit")[0]
        pdf = pages[slug + ".pdf"]
        require("Diundangkan" in pdf[page], slug)
        if ae:
            row = pdf[ae_page]
            require(
                "United Arab Emirates" in row
                and (n == 157 and "118." in row or re.search(rf"\b{ae}\.? United Arab Emirates", row)),
                slug,
            )
        else:
            require(
                n in {33, 35, 38, 36} and not any("United Arab Emirates" in p for p in pdf.values()), slug
            )
        if n in {33, 35, 38}:
            require("1 April 2022" in pdf[page - 1], slug)
        elif n in {36, 37}:
            require("tanggal 22 Mei 2026" in pdf[page - 1], slug)
        elif n in {45, 46, 74, 75, 48, 49, 8, 29}:
            days = {48: 3, 29: 7}.get(n, 10)
            require(re.search(rf"setelah {days} \([^)]*\) hari kerja", pdf[page - 1]), slug)
        else:
            days = (date.fromisoformat(start) - date.fromisoformat(pub)).days
            require(re.search(rf"setelah {days} \([^)]*\) hari terhitung", pdf[page - 1]), slug)
        if n not in {33, 35, 38}:
            combined = " ".join(pdf.values()).lower()
            require("preferensi" in combined and "favoured" in combined, slug)
            if n != 36:
                require("retroactive" in combined and "asal" in combined, slug)
    add(folder / "evap.html", "KPPI · Evaporator extension investigation closed", "kppi.kemendag.go.id")
    require(
        all(
            k in html(folder / "evap.html")
            for k in ("22 Juni 2026", "menghentikan penyelidikan perpanjangan", "ex8418.99.10")
        ),
        "KPPI",
    )
    # This customs directory conflicts with the signed act and predates its
    # publication. Retain the conflict. No numeric period is chosen for PMK 8.
    add(folder / "wool0.html", "DJBC · Mineral wool commencement conflict", "peraturan.beacukai.go.id")
    require("Mulai Berlaku : 02-Feb-2025" in html(folder / "wool0.html"), "Wool chronology")
    require(sha(encoded(sources)) == REGISTRY, ("Source edition", sha(encoded(sources))))
    return sources, {n: pages[f"sg-{v[1][:4]}-{n}.pdf"] for n, v in LAWS.items()}, dates


def identifiers(page):
    return [
        (c.replace(".", ""), bool(prefix))
        for prefix, c in re.findall(r"(ex)?(\d{4}\.\d{2}\.\d{2})", page.replace("8418 .99.10", "8418.99.10"))
    ]


# Counts and page checks are independent of general-duty arithmetic.
# Currency figures retain the Indonesian separators and the source units.
# Where the annex uses a table, bind the units to each individual row.
GENERAL = {
    174: (3, 3, 1, "tonne", "2.452.711 2.428.184 2.403.902"),
    157: (3, 4, 8, "tonne", "4.000.000 3.961.950"),
    45: (2, 3, 8, "kg", "22.717,00 16.595,00 10.473,00"),
    46: (2, 3, 6, "kg", "766,00 553,00 340,00"),
    75: (2, 3, 1, "pct", "12,5 11 9,5"),
    151: (2, 3, 8, "tonne", "3.923.900 3.885.850 3.847.800"),
    8: (3, 7, 2, "kg", "20.284 18.256 16.430"),
    29: (2, 6, 1, "kg", "2.352,478 2.328,473 2.304,468"),
    67: (3, 6, 27, "kg", "7.500 7.388 7.277"),
    36: (3, 6, 8, "kg", "9.841 9.248"),
    37: (3, 7, 6, "kg", "324 308"),
    97: (3, 7, 2, "kg", "13.400 12.391 11.458"),
}


def generic(n, pages):
    scope, table, count, unit, raw = GENERAL[n]
    source = 35 if n == 157 else n
    codes = identifiers(pages[source][scope])
    require(len(codes) == count, (n, codes))
    rates = raw.split()
    page = pages[n][table]
    if n == 174:
        page += " " + pages[n][table + 1]
    if unit == "kg":
        listed = re.findall(r"Rp *([\d.,]+) */(?:[Kk]g|kilogram)\b", page)
        require(listed == rates, (n, listed))
    elif unit == "tonne":
        require(re.findall(r"\b\d\.\d{3}\.\d{3}\b", page) == rates and "Ton" in page, n)
    else:
        require(
            n == 75
            and "Persentase (%)" in page
            and re.findall(r"terhitung (?:sejak tanggal |setelah tanggal )([\d,]+) ", page) == rates,
            n,
        )
    return {
        code: [scope, table, None, ex, None, False if n == 36 else True, unit, rates] for code, ex in codes
    }


def carpets(n, pages, all_codes):
    chapter = {c for c in all_codes if c.startswith("57")}
    require(len(chapter) == 64 and "Bab 57" in pages[49][2], "Chapter 57 coverage")
    if n == 49:
        rates = re.findall(r"Rp ([\d.]+)/meter persegi", pages[49][3])
        require(rates == ["74.461", "71.058", "67.811"], rates)
        return {c: [2, 3, None, False, None, True, "m2", rates] for c in chapter}
    # The older order was amended to enumerate 64 explicit national codes.
    # Confirm each item, including whitespace artefacts, independently.
    result = {}
    page = (pages[10][3] + pages[10][4]).replace(" ", "").replace("Rp8l.", "Rp81.")
    rates = re.findall(r"Rp([\d.,]+)/m2", page)
    require(rates == ["85.679,00", "81.763,00", "78.027,00"], rates)
    for i in range(3, 6):
        for serial, key in re.findall(r"([0-9]{1,3})\.(\d{4}\.\d{2}\.\d{2})", pages[33][i].replace(" ", "")):
            require(int(serial) == len(result) + 1, key)
            result[key.replace(".", "")] = [i, 3, int(serial), False, None, True, "m2", rates]
    require(set(result) == chapter, "PMK 33/2022")
    return result


def apparel(pages):
    # Amendment 38 replaces Article 1 only. Article 2 limits the country
    # exception to eight headwear and neckwear codes, not all 131 codes.
    restriction = pages[142][7].split("segmen headwear dan neckwear")[-1]
    exempt = {c for c, _ in identifiers(restriction)}
    require(
        exempt
        == {"61171010", "61171090", "62143010", "62143090", "62144010", "62144090", "62149010", "62149090"},
        exempt,
    )
    result = {}
    for i in range(4, 13):
        # Optical I before 57 is a vertical rule. The scan really does say
        # 77 twice for 6203.33 and 6203.39. Store the printed serial number.
        seq = pages[38][i].replace(" ", "").replace("l", "1")
        if i == 9:
            require(seq.count("RpSS.575,00") == 4, "PMK 38 p9")
            seq = seq.replace("RpSS.575,00", "Rp55.575,00")
        require("November" in seq and "2024)" in seq and "/piece" in seq, i)
        pattern = r"([0-9]{1,3})\.(\d{4}\.\d{2}\.\d{2})Rp([\d.]+,00)Rp([\d.]+,00)Rp([\d.]+,00)"
        for serial, key, *rates in re.findall(pattern, seq):
            expected = len(result) + 1
            code = key.replace(".", "")
            require(int(serial) == (77 if expected == 78 else expected), (key, serial))
            result[code] = [i, i, int(serial), False, None, code in exempt, "piece", rates]
    require(
        len(result) == 131
        and exempt <= result.keys()
        and [k for k, r in result.items() if r[2] == 77] == ["62033300", "62033900"],
        "Apparel",
    )
    require(
        Counter(tuple(row[-1]) for row in result.values())
        == {
            ("63.000,00", "59.850,00", "56.858,00"): 36,
            ("59.400,00", "56.430,00", "53.609,00"): 35,
            ("58.500,00", "55.575,00", "52.796,00"): 21,
            ("36.360,00", "34.542,00", "32.815,00"): 16,
            ("19.260,00", "18.297,00", "17.382,00"): 11,
            ("19.800,00", "18.810,00", "17.870,00"): 8,
            ("27.900,00", "26.505,00", "25.180,00"): 4,
        },
        "Apparel rate groups",
    )
    return result


def fabrics(pages):
    result = {}
    legend = pages[48][15]
    require(
        "117. United Arab Emirates √ X X X X" in legend
        and "( √ ) = dikenakan Bea Masuk Tindakan Pengamanan" in legend
        and "( X ) = tidak dikenakan Bea Masuk Tindakan Pengamanan" in legend,
        "Segment matrix",
    )
    segment = None
    for i in range(6, 10):
        pattern = (
            r"(?:(?P<segment>[A-E])\. Segmen .*? )?(\d+)\. (ex)?(\d{4}\.\d{2}\.\d{2}) (?:Kain [^0-9]+? )?"
        )
        pattern += r"Rp ([\d.]+)/(meter|kg) Rp ([\d.]+)/\6 Rp ([\d.]+)/\6"
        page = pages[48][i]
        for letter, serial, ex, key, r1, unit, r2, r3 in re.findall(pattern, page):
            segment = letter or segment
            require(int(serial) == len(result) + 1 and segment, (key, segment, serial, i))
            result[key.replace(".", "")] = [
                i,
                i,
                int(serial),
                bool(ex),
                segment,
                segment != "A",
                "m" if unit == "meter" else "kg",
                [r1, r2, r3],
            ]
    require(
        len(result) == 107
        and Counter(row[4] for row in result.values()) == {"A": 26, "B": 23, "C": 24, "D": 9, "E": 25},
        "Fabric segments",
    )
    require([c for c, r in result.items() if r[3]] == ["54071020"], "ex fabric")
    return result


def woven(pages):
    result = {}
    scope = identifiers(pages[98][2])
    require("BMTP (Rp/ Meter)" in pages[98][6], "PMK 98 unit")
    pattern = r"(\d+)\. (\d{4}\.\d{2}\.\d{2}) (\d\.\d{3}) (\d\.\d{3}) (\d\.\d{3})"
    for serial, key, *rates in re.findall(pattern, pages[98][6]):
        require(int(serial) == len(result) + 1, key)
        result[key.replace(".", "")] = [2, 6, int(serial), False, None, True, "m", rates]
    require(len(result) == 16 and [(c, False) for c in result] == scope, "Cotton scope")
    require(
        [k for k, r in result.items() if r[-1] == ["3.000", "2.800", "2.600"]] == ["52091190", "52122100"],
        "Cotton groups",
    )
    return result


# Scope, tariff treatment, exception conditions and the trigger event. Annex
# rows and promulgation pages are added separately by the evidence reader.
ARTICLES = {
    10: (3, 4, 5, 6),
    142: (7, 8, 9, 10),
    157: (4, 5, 6),
    174: (3, 4, 5, 6),
    33: (3, 5),
    35: (3, 4),
    38: (3, 12),
    74: (3, 4, 5),
    45: (2, 3, 4, 5),
    46: (2, 3, 4, 5),
    75: (2, 3, 4, 5),
    151: (2, 3, 4, 5),
    48: (2, 3, 4),
    49: (2, 3, 4, 5),
    8: (3, 4, 5),
    29: (2, 3, 4),
    67: (3, 4),
    98: (2, 3, 4),
    36: (3, 4),
    37: (3, 4, 5),
    97: (3, 4, 5),
}


def build(root):
    sources, pages, ends = registry(root)
    codes = {r[0] for r in baseline(EDITION, SCHEDULE)["rows"]}
    tables = {n: generic(n, pages) for n in GENERAL}
    tables.update(
        {
            10: carpets(10, pages, codes),
            49: carpets(49, pages, codes),
            142: apparel(pages),
            48: fabrics(pages),
            98: woven(pages),
        }
    )
    require(len(codes) == 11414 and set(tables) == set(LAWS) - {33, 35, 38, 74}, "Scope")
    require(
        len(tables[48]) == 107
        and sum(r[6] == "m" for r in tables[48].values()) == 74
        and tables[48]["58109200"][6] == "m",
        "PMK 48 units",
    )
    for a, b in [(10, 49), (45, 36), (46, 37), (174, 29), (157, 151)]:
        require(
            tables[a].keys() == tables[b].keys()
            and all(tables[a][c][3] == tables[b][c][3] for c in tables[b]),
            (a, b),
        )
    orders = {}
    by_code = {}
    for n, (page, pub, start, ae, ae_page, _) in LAWS.items():
        prefix = f"sg-{pub[:4]}-{n}"
        order = dict(
            number=n,
            publication=pub,
            start=start,
            publication_page=page,
            articles=ARTICLES[n],
            document=prefix + ".pdf",
            record=prefix + ".html",
            ae_item=ae or None,
            ae_page=ae_page or None,
        )
        orders[str(n)] = order
        if n not in tables:
            continue
        first = date.fromisoformat(start)
        duration = 2 if n in {157, 36, 37} else 3
        stop = first.replace(year=first.year + duration) - timedelta(days=1)
        require(ends[n] in {"s.d. Dicabut", local_day(stop.isoformat())}, (n, ends[n]))
        if n == 142:
            # Printed periods II and III run from 12 November to 11 November.
            require(stop == date(2024, 11, 11), "PMK 38 expiry")
        order.update(end=stop.isoformat(), years=duration)
        for key, row in tables[n].items():
            scope, rate, _, _, _, _, unit, series = row
            require(
                key in codes
                and len(series) == duration
                and unit in {"m", "m2", "kg", "pct", "tonne", "piece"},
                (n, key),
            )
            source = {142: 38, 10: 33, 157: 35}.get(n, n)
            require(scope in pages[source] and rate in pages[38 if n == 142 else n], key)
            windows = by_code.setdefault(key, [])
            require(not windows or windows[-1][1] < first, key)
            windows.append((n, stop))
    result = {
        "schema": 1,
        "checked": LAST,
        "direction": ROUTE,
        "ordinary_sha256": SCHEDULE,
        "registry_sha256": REGISTRY,
        "sources": sources,
        "orders": orders,
        "tables": {str(n): v for n, v in tables.items()},
    }
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("--write", action="store_true", help="Write the safeguard register after all checks.")
    args = cli.parse_args()
    publish(NAME, build(args.root), args.write)


if __name__ == "__main__":
    main()
