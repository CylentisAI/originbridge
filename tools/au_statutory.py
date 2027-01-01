"""Build an independent, offline Australian rate register from pinned public documents.

Python 3.11+, standard library only. No network access or application imports.
Supply the original tariff workbook with --originals, agreements.json.gz under --data,
and extracted public sources under --evidence. All pins are checked before parsing.
The JSON lists candidates and evidence, never a qualified origin or a duty payable.
"""
from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
import gzip
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

PINS = "2d962b19c04655ac5b2e47d5b386931e26fa423851b3908db2c60069a3d8e508"
BASELINE = "248960ea5c9e1d50b8b01998859529e424714ce628a7057a8f460d05691a3b2d"
XLSX = "uaecepa-official-text-chapter-2-annex-a-part-b-schedule-of-australia.xlsx"
ORIGINAL = "266dec4e2e737f479d26ae28227a0c59c1a9f5dc820fe38c846116b0487edbd8"
RATES = "TFRPSNAP-P1-EDMAIN-2612110156.txt"
START = "2025-10-01"
END = "2026-12-29"
COMMON = "https://www.legislation.gov.au/C2004A04997/2026-07-04/2026-07-04/text/original/epub/OEBPS/"
CHAPTERS = [(1, 15), (16, 38), (39, 59), (60, 73), (74, 97)]


def require(value, context):
    if not value:
        raise ValueError(f"Unexpected source content in {context}")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_sources(evidence, pins, data, originals):
    require(digest(pins) == PINS, pins)
    sources = json.loads(pins.read_bytes())["sources"]
    for name, meta in sources.items():
        path = evidence / name
        require(path.stat().st_size == meta["bytes"] and digest(path) == meta["sha256"], path)
    manifest = json.loads((data / "manifest.json").read_bytes())
    payload = gzip.decompress((data / "agreements.json.gz").read_bytes())
    require(hashlib.sha256(payload).hexdigest() == BASELINE == manifest["payload_sha256"], "baseline")
    require(digest(originals / XLSX) == ORIGINAL == manifest["sources"][XLSX]["sha256"], XLSX)
    sources[XLSX] = manifest["sources"][XLSX]
    for n in range(1, 8):
        sources[f"au-cta-{n}.docx"]["html"] = f"{COMMON}document_{n}/document_{n}.html"
    old = COMMON.replace("2026-07-04/2026-07-04/text/original", "2025-10-01/2025-10-01/text/1")
    for n in range(1, 7):
        sources[f"au-cta25-{n}.docx"]["html"] = f"{old}document_{n}/document_{n}.html"
    return sources, json.loads(payload)["AU"]


def clean(x):
    return " ".join(x.replace("\ufeff", "").replace("\u200b", "").split())


def xml_text(cell):
    return clean("".join(element.text or "" for element in cell.findall(".//{*}t")))


def check_xlsx(path, annex):
    """Read the national codes and six rate fields directly from XML cells."""
    found = {}
    with ZipFile(path) as book:
        words = [xml_text(t) for t in ET.fromstring(book.read("xl/sharedStrings.xml")).findall("{*}si")]
        with book.open("xl/worksheets/sheet1.xml") as stream:
            for _, row in ET.iterparse(stream, events=("end",)):
                if not row.tag.endswith("}row"):
                    continue
                fields = {}
                n = int(row.get("r"))
                for cell in row.findall("{*}c"):
                    col = re.sub("[0-9]+", "", cell.get("r"))
                    value = cell.findtext("{*}v")
                    if value is None:
                        continue
                    if cell.get("t") == "s":
                        value = words[int(value)]
                    elif cell.get("t") in (None, "n"):
                        value = Decimal(value)
                    fields[col] = value
                row.clear()
                hs = str(fields.get("A", "")).replace(".", "")
                if not re.fullmatch(r"\d{8}", hs):
                    continue
                require(hs not in found, (n, hs))
                base, *rates = [fields[x] for x in "CDEFGH"]
                steps = [v * 100 for v in rates]
                require(steps in ([0] * 5, [4, 3, 2, 1, 0]), (n, hs, steps))
                if isinstance(base, Decimal):
                    expected = [n, None, "TEI" if steps[0] == 0 else "TEP", base * 100, steps]
                else:
                    expected = [n, None, "CHECK", None, []]
                require(annex[hs] == expected, (n, hs, expected))
                found[hs] = str(base)
    require(len(found) == len(annex) == 6752, "workbook coverage")
    return found


def act_rows(path):
    with ZipFile(path) as book, book.open("word/document.xml") as stream:
        for _, element in ET.iterparse(stream, events=("end",)):
            if element.tag.endswith("}tr"):
                yield [xml_text(cell) for cell in element.findall("{*}tc")]
                element.clear()


def schedule3(evidence, prefix="au-cta"):
    found = {}
    for n, (start, end) in enumerate(CHAPTERS, 1):
        for i, row in enumerate(act_rows(evidence / f"{prefix}-{n}.docx"), 1):
            if len(row) != 3 or not re.fullmatch(r"\d{4}\.\d{2}\.\d{2}", row[0]):
                continue
            hs = row[0].replace(".", "")
            require(start <= int(hs[:2]) <= end and hs not in found, (n, i, hs))
            # For the raw tariff field, original paragraph runs are concatenated.
            # All annotations remain available and General is parsed separately.
            found[hs] = {"volume": n, "chapter": int(hs[:2]), "row": i,
                         "description": row[1], "rate_text": row[2]}
    return found


class Tables(HTMLParser):
    """The targeted official HTML exhibits have no nested tables of interest."""
    def __init__(self):
        super().__init__()
        self.tables = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self.tables[-1].append([])
        elif tag in ("td", "th") and self.tables:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data.strip())

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.tables[-1][-1].append(clean("".join(self.cell)))
            self.cell = None


def read_table(path, index=0):
    parser = Tables()
    parser.feed(path.read_text(encoding="utf-8-sig"))
    return parser.tables[index]


def abolished(path, count):
    entries = read_table(path, 1)
    require("Abolition of nuisance tariffs" in " ".join(entries[0]), path)
    ids = {row[1].replace(".", ""): int(row[0]) for row in entries[2:]}
    require(len(ids) == count and list(ids.values()) == list(range(1, count + 1)), path)
    return ids


def schedule16(evidence):
    rows = read_table(evidence / "au-schedule16.html")
    groups = {}
    hs = None
    for row in rows[1:]:
        serial, code, rate, text = row
        if code:
            hs = code.replace(".", "")
            require(hs not in groups and int(serial) == len(groups) + 1, row)
            groups[hs] = {"item": int(serial), "rates": []}
        require(hs and text, row)
        groups[hs]["rates"].append(clean(rate + " " + text))
    require(len(groups) == 257, "ABF Schedule 16")
    return groups


def periods(path):
    """ABF fixed-width tariff file. Keep only Australian rates relevant to UAE imports."""
    result = defaultdict(list)
    with path.open(encoding="ascii") as source:
        for n, line in enumerate(source, 1):
            raw = line.rstrip("\r\n")
            require(len(raw) == 139, (path, n))
            hs, scheme = raw[:8], raw[13:17].strip()
            if scheme not in ("GEN", "UAE", "DCS"):
                continue
            start = date.fromisoformat(raw[117:125]).isoformat()
            stop = raw[126:134].strip()
            stop = date.fromisoformat(stop).isoformat() if stop else None
            if start > END or (stop and stop < START):
                continue
            item = {"file_row": n, "rate_number": raw[9:12], "period": int(raw[18:22]),
                    "start": start, "end": stop, "calculation": raw[44:54].strip(),
                    "customs_value_pct": float(raw[55:68]), "quantity_rate": float(raw[69:82]),
                    "quantity_unit": raw[83:85].strip(), "second_quantity_rate": float(raw[86:99]),
                    "second_quantity_unit": raw[100:102].strip(), "other_duty_factor": float(raw[103:116])}
            result[hs, scheme].append(item)
    return result


def active(periods, hs, scheme, day):
    return [r for r in periods.get((hs, scheme), ())
            if r["start"] <= day <= (r["end"] or END)]


def percentage(rate):
    require(rate["calculation"] in ("FREE", "CALC") and rate["rate_number"] == "001"
            and not rate["quantity_rate"] and not rate["second_quantity_rate"]
            and not rate["other_duty_factor"] and not rate["quantity_unit"]
            and not rate["second_quantity_unit"], rate)
    if rate["calculation"] == "FREE":
        require(rate["customs_value_pct"] == 0, rate)
    return rate["customs_value_pct"]


def ordinary(text):
    # General is the leading rate. Preserve country-specific annotations separately.
    text = text.replace(" ", "")
    match = re.fullmatch(r"(Free|[45]%)(?:(?:CA|DCS|DCT|DC|MY): *(?:Free|[0-9.]+%))*", text)
    require(match, text)
    general = 0 if match[1] == "Free" else int(match[1][:-1])
    special = re.search(r"DCS: *(Free|[0-9.]+%)", text)
    dcs = None if not special else 0 if special[1] == "Free" else float(special[1][:-1])
    return general, dcs


def excise(hs, rates, info):
    gen = active(rates, hs, "GEN", END)
    uae = active(rates, hs, "UAE", END)
    require(gen, hs)
    for n, text in enumerate(info["rates"], 1):
        match = re.search(r"\$([0-9,]+\.[0-9]+)", text)
        require(match, (hs, text))
        number = str(n).zfill(3)
        row, = [x for x in gen if x["rate_number"] == number]
        value = Decimal(match[1].replace(",", ""))
        require(Decimal(str(row["quantity_rate"])) == value, (hs, row, text))
        qualifier = text[match.end():].strip().lower().replace(" ", "")
        unit = next((v for p, v in (("/lofalcohol", "LA"), ("/l", "L"), ("/kg", "KG"),
                                    ("/stick", "NO")) if qualifier.startswith(p)), None)
        require(unit == row["quantity_unit"], (hs, row, text))
        if row["customs_value_pct"]:
            preferred, = [x for x in uae if x["rate_number"] == number]
            require(not preferred["customs_value_pct"] and preferred["quantity_rate"] == row["quantity_rate"]
                    and preferred["quantity_unit"] == unit, (hs, preferred))
    report = {"gen": gen, "uae": uae, "dcs": active(rates, hs, "DCS", END)}
    one, = [x for x in gen if x["rate_number"] == "001"]
    start = one["start"]
    report["primary_period_start"] = start
    if start in ("2026-08-03", "2026-09-01"):
        report["indexation_source"] = "au-2026-sep.html" if start == "2026-09-01" else "au-2026-30.pdf"
    return report


def treatment(evidence, annex):
    groups = schedule16(evidence)
    for prefix in ("au-cta25", "au-cta"):
        rows = list(act_rows(evidence / f"{prefix}-6.docx"))[-257:]
        for i, row in enumerate(rows, 1):
            serial, code, rate = row
            hs = code.replace(".", "")
            require(hs in annex and i == int(serial) == groups[hs]["item"], (prefix, i, hs))
            if i > 144:
                require(rate == "4%From 1 January of year 2: 3%From 1 January of year 3: 2%"
                                "From 1 January of year 4: 1%From 1 January of year 5: Free", row)
                require(groups[hs]["rates"] == [
                    "From 1 October 2025: 4%", "From 1 January 2026: 3%", "From 1 January 2027: 2%",
                    "From 1 January 2028: 1%", "From 1 January 2029: Free"], hs)
                require(annex[hs][2:] == ["TEP", 5.0, [4, 3, 2, 1, 0]], hs)
            else:
                require(annex[hs][2] == "TEI" and ("$" in rate or
                        rate == "Applicable rate (see section 19ACA)/kg"), hs)
    require(set(k for k in annex if annex[k][2] == "TEP")
            == set(k for k in groups if groups[k]["item"] > 144), "phasing")
    return groups


def period_row(hs, scheme, rates, day):
    found = active(rates, hs, scheme, day)
    if not found:
        require(scheme != "GEN", (hs, scheme, day))
        return None
    one, = found
    percentage(one)
    return one


def simple_history(hs, old, current, periods, annex):
    history = []
    for start, end, col in [(START, "2025-12-31", 0), ("2026-01-01", "2026-06-30", 1),
                            ("2026-07-01", END, 1)]:
        raw = old if start < "2026-07-01" else current
        general, dcs = ordinary(raw["rate_text"])
        pref = annex[-1][col]
        refs = {}
        for scheme, expected in [("GEN", general), ("DCS", dcs), ("UAE", pref)]:
            ctl = period_row(hs, scheme, periods, start)
            require(ctl == period_row(hs, scheme, periods, end), (hs, scheme, start, end))
            if ctl:
                require(percentage(ctl) == expected, (hs, start, expected, ctl))
                refs[scheme] = ctl["file_row"]
            elif scheme == "UAE":
                # The statutory Free default is independent of the absence
                # of a preference row. Only permit absence for a free/free pair.
                require(general == pref == 0, (hs, scheme, start))
            else:
                require(scheme == "DCS" and dcs is None, (hs, scheme, start))
        segment = {"start": start, "end": end, "general_pct": general, "dcs_pct": dcs,
                   "uae_pct": pref, "period_rows": refs}
        if history and all(history[-1][k] == segment[k] for k in segment if k not in ("start", "end")):
            history[-1]["end"] = end
        else:
            history.append(segment)
    return history


def register(evidence, pins, data, originals):
    sources, annex = check_sources(evidence, pins, data, originals)
    cells = check_xlsx(originals / XLSX, annex)
    current = schedule3(evidence)
    initial = schedule3(evidence, "au-cta25")
    require(set(current) == set(initial) == set(annex), "Schedule 3")
    groups = treatment(evidence, annex)
    y24 = abolished(evidence / "au-2024-act117.html", 456)
    y26 = abolished(evidence / "au-2026-act67.html", 497)
    require(not y24.keys() & y26.keys() and (y24.keys() | y26.keys()) <= set(current), "abolitions")
    periods_by_code = periods(evidence / RATES)
    lines = {}
    for hs, row in current.items():
        baseline = annex[hs]
        info = groups.get(hs)
        old = initial[hs]
        require(row["volume"] == old["volume"], hs)
        item = {**row, "annex": baseline, "initial_row": old["row"], "initial_rate_text": old["rate_text"],
                "category": "simple", "general_pct": None, "dcs_pct": None, "schedule16": info, "history": []}
        if info and info["item"] <= 144:
            item["category"] = "excise"
            item["other_charges"] = excise(hs, periods_by_code, info)
        elif baseline[2] == "CHECK":
            require(cells[hs] in ("$1.220/kg", "5%, or, if lower, $0.45/kg TSS*") and not info, hs)
            item["category"] = "specific" if hs.startswith("04") else "mixed"
            item["base_text"] = cells[hs]
            item["other_charges"] = {s.lower(): active(periods_by_code, hs, s, END) for s in ("GEN", "UAE")}
        elif hs == "90181100":
            gen = period_row(hs, "GEN", periods_by_code, END)
            require(row["rate_text"] == old["rate_text"] == "5%" and percentage(gen) == baseline[3] == 0, hs)
            item["category"] = "conflict"
            item["conflict"] = {"source": "au-abf-ch90.html", "working_tariff": "Free",
                                "compilations": "5%", "gen": gen}
        else:
            history = simple_history(hs, old, row, periods_by_code, baseline)
            item.update(general_pct=history[-1]["general_pct"], dcs_pct=history[-1]["dcs_pct"], history=history)
            if hs in y24 or hs == "37029700":
                gen = period_row(hs, "GEN", periods_by_code, END)
                require(gen["start"] == "2024-07-01" and item["general_pct"] == 0 < baseline[3], hs)
                item["removal"] = {"effective": "2024-07-01", "source": "au-2024-proposal.pdf",
                                   "act": "au-2024-act117.html" if hs in y24 else None, "serial": y24.get(hs)}
                if hs == "37029700":
                    item["removal"].update(page=4, working_tariff="au-abf-ch37.html")
            elif hs in y26:
                require(item["general_pct"] == 0 < baseline[3] == history[0]["general_pct"], hs)
                require(history[-1]["start"] == "2026-07-01", hs)
                item["removal"] = {"effective": "2026-07-01", "source": "au-2026-act67.html", "serial": y26[hs]}
            else:
                require(item["general_pct"] == history[0]["general_pct"] == baseline[3], hs)
        lines[hs] = item
    coverage = counts(lines)
    return {"version": "AU.2026-12-29.1", "payload_sha256": BASELINE, "source_pins_sha256": PINS,
            "sources": sources, "coverage": coverage, "dates": {"from": START, "through": END,
            "original_schedule3": "2025-10-01", "latest_schedule3": "2026-07-04",
            "working_schedule16": "2026-09-01", "tariff_period_snapshot": "2026-12-11"},
            "reading": NOTES, "lines": lines}


def counts(lines):
    categories = Counter(v["category"] for v in lines.values())
    require(categories == {"simple": 6598, "specific": 5, "mixed": 4, "excise": 144, "conflict": 1}, categories)
    simple = [v for v in lines.values() if v["category"] == "simple"]
    by_date = Counter(v["removal"]["effective"] for v in simple if "removal" in v)
    require(by_date == {"2024-07-01": 457, "2026-07-01": 497}, by_date)
    dist = Counter(v["general_pct"] for v in simple)
    require(dist == {0: 4191, 4: 10, 5: 2397}, dist)
    dcs = Counter(v["dcs_pct"] for v in simple if v["dcs_pct"] is not None)
    require(dcs == {0: 153, 3: 3, 4: 490}, dcs)
    charges = Counter(v["other_charges"]["primary_period_start"]
                      for v in lines.values() if v["category"] == "excise")
    require(charges["2026-08-03"] == 96 and charges["2026-09-01"] == 13, charges)
    return {"lines": len(lines), "categories": dict(categories), "general_pct": dict(dist),
            "different_from_positive_annex_base": dict(by_date), "possible_dcs_pct": dict(dcs),
            "phased": sum(bool(v["schedule16"]) for v in simple), "excise_start": dict(charges)}


NOTES = [
    "UAE goods imported into Australia. The Annex 2A base is retained and is not a live comparator.",
    "Schedule 3 row numbers count every OOXML table row in the indicated volume, starting at 1. "
    "Initial refers to the 1 October 2025 compilation, subsequent text to 4 July 2026. "
    "Both express the general percentage before concessions or other charges. "
    "Adjacent runs in rate_text are concatenated, including separately labelled special rates.",
    "Use only dated simple history intervals inclusive of start and end. Their second control is "
    "the ABF Tariff Rate Period Snapshot, where file rows start at 1. The evidence cut-off is "
    "29 December 2026 and no blank expiry can justify a future operational rate.",
    "Customs Tariff Act 1995 ss 13N, 16(1)(v), 16(4D). Schedule 16 applies to UAE originating goods. "
    "Where unlisted the preference is Free, subject to the Act and valid evidence.",
    "Part 4 of Schedule 1 to the Customs Tariff Regulations 2004 includes the UAE. "
    "DCS is a separate conditional comparator under ss 14 and 16(1)(g) and requires its own "
    "origin determination. No entitlement is inferred. Check any existing concession before pricing.",
    "The 2024 notice included 3702.97.00 on page 4. It does not have a serial in the subsequent "
    "Act 117 list. Both compilations, the working tariff and the GEN period confirm Free.",
    "Schedule 16 items 1 to 144 require excise review. The raw compilation can contain unindexed rates. "
    "Consult the operative working schedule, relevant notices and exact product and unit. The period "
    "data include additional codes such as 044. Do not sum or substitute fixed rates automatically.",
    "No payable duty, refund, currency conversion or importer entitlement is represented. "
    "Confirm classification, origin, proof, other preferences, trade remedies and date of entry.",
]


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--evidence", type=Path, required=True)
    cli.add_argument("--pins", type=Path, help="Default is au-statutory-pins.json inside --evidence.")
    cli.add_argument("--data", type=Path, required=True)
    cli.add_argument("--originals", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--verify", action="store_true", help="Check existing JSON, with no writes.")
    args = cli.parse_args()
    pins = args.pins or args.evidence / "au-statutory-pins.json"
    bundle = register(args.evidence, pins, args.data, args.originals)
    body = (json.dumps(bundle, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    if args.verify:
        require(body == args.out.read_bytes(), args.out)
    else:
        with args.out.open("xb") as stream:
            stream.write(body)
    print(json.dumps(bundle["coverage"], sort_keys=True))
    print(hashlib.sha256(body).hexdigest(), args.out.name)


if __name__ == "__main__":
    main()
