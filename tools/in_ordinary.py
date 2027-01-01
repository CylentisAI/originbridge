"""Offline audit of selected Indian BCD comparators for imports from the UAE.

For research only. Use a local environment with PyMuPDF. No download, network
client or OriginBridge import is used. The opening tariff and agreements are
preserved. A change in the reviewed evidence requires an explicit re-review.
"""
from __future__ import annotations

from argparse import ArgumentParser
from bisect import bisect_right
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
import gzip
import hashlib
import json
import re
import fitz

BASELINE = "248960ea5c9e1d50b8b01998859529e424714ce628a7057a8f460d05691a3b2d"
PINS = "d30cea2d53f76bca6773195ac86d10dc8ba5c3eb1d8e017cfa87eb81b3b5cda2"
CTA = "in-customs-tariff-act-1975.pdf"
MINISTRY = "in-budgetTRU-2026.pdf"
ACT = "in-act-2026.pdf"
EXEMPTIONS = "in-45-2025.pdf"
CUTOFF = "2026-12-29"


def require(value, context):
    if not value:
        raise ValueError(f"Unexpected source content in {context}")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def sources(evidence, pins, data, originals):
    require(digest(pins) == PINS, pins)
    seen = json.loads(pins.read_bytes())["sources"]
    for name, meta in seen.items():
        path = evidence / name
        require(path.stat().st_size == meta["bytes"] and digest(path) == meta["sha256"], path)
    manifest = json.loads((data / "manifest.json").read_bytes())
    payload = gzip.decompress((data / "agreements.json.gz").read_bytes())
    require(hashlib.sha256(payload).hexdigest() == BASELINE == manifest["payload_sha256"], "baseline")
    for leaf in ("annex2a.pdf", "india2026.pdf"):
        require(digest(originals / leaf) == manifest["sources"][leaf]["sha256"], leaf)
        seen[leaf] = manifest["sources"][leaf]
    return seen, json.loads(payload)


def simple_text(page):
    return " ".join(page.get_text().split())


def fixed_data(pdf):
    """Fifth Schedule. Capture the exact scope of each clause from the Act."""
    require("1st day of May, 2026" in simple_text(pdf[76]), "Finance Act 2026 s152(c)")
    by_scope = {}
    for page, expected in ((118, 16), (119, 21), (120, 18)):
        rows = simple_text(pdf[page - 1])
        pattern = r"for the entry in column \(4\) occurring against (?P<scope>[^“]{4,300}?), the entry “(?P<rate>[^”]+)”"
        items = list(re.finditer(pattern, rows))
        require(len(items) == expected, (page, "clause count"))
        for n, m in enumerate(items, 1):
            scope, printed = m["scope"], m["rate"]
            if "all the tariff items" in scope:
                codes = [scope.split("heading ")[1].replace(" ", "")]
                require(len(codes[0]) in (4, 6), scope)
            else:
                codes = re.findall(r"[0-9]{4} [0-9]{2} [0-9]{2}", scope)
                codes = [s.replace(" ", "") for s in codes]
            require(codes, scope)
            for code in codes:
                require(code not in by_scope, scope)
                by_scope[code] = {"page": page, "locator": "s152(c)(ii) and Fifth Schedule",
                                  "page_clause": n, "scope": scope, "standard_text": printed}
    require(len(by_scope) == 84, "scope total")
    return by_scope


def ministry_rows(pdf):
    """Use the ministry's separately printed table to confirm rate, scope and timing."""
    intro = simple_text(pdf[39])
    require("current applied rate of Basic Customs Duty" in intro and "1st day of May, 2026" in intro, MINISTRY)
    rows = []
    for table, start, stop, edges in [(1, 40, 45, [66, 116, 208, 440, 535]),
                                      (2, 46, 49, [66, 116, 208, 414, 485, 535])]:
        serials = []
        for page in range(start, stop + 1):
            p = pdf[page - 1]
            rules = [r["rect"] for r in p.get_drawings()]
            separators = sorted(set(round((r.y0 + r.y1) / 2, 1) for r in rules
                                    if r.height < 2 and r.x0 <= 86 <= r.x1))
            chunks = defaultdict(list)
            for x, y, a, b, w, *_ in p.get_text("words"):
                x, y = (x + a) / 2, (y + b) / 2
                i, j = bisect_right(separators, y) - 1, bisect_right(edges, x) - 1
                chunks[i, j].append((round(y), x, w))
            for i in range(len(separators) - 1):
                vals = [" ".join(w[-1] for w in sorted(chunks[i, j])) for j in range(len(edges) - 1)]
                if not re.fullmatch(r"\d+\.", vals[0]):
                    continue
                serial = int(vals[0][:-1])
                serials.append(serial)
                if table == 2 and serial not in (12, 27):
                    continue
                rows.append({"source": MINISTRY, "page": page, "printed_page": page - 2,
                             "annex": "III", "table": table, "serial": serial,
                             "scope": vals[1] if table == 1 else vals[3], "printed": vals[-1]})
        require(serials == list(range(1, 55 if table == 1 else 34)), ("TRU serials", table))
    return rows


def covers(code, ministry):
    scope = ministry["scope"]
    if ministry["table"] == 2:
        if ministry["serial"] == 12:
            return code.startswith("210690") and code != "21069051"
        return code == "48239090"
    if ministry["serial"] == 7:
        return code.startswith("1209") and code[4:6] not in ("91", "99")
    return any(code.startswith(x.strip().replace(" ", "")) for x in scope.split(","))


def canonical(x):
    return x.replace("Nil", "Free").replace(" ", "").strip(".")


def ad_valorem(x):
    if x == "Free":
        return 0
    if re.fullmatch(r"\d+(?:\.\d+)?%", x):
        return float(Decimal(x[:-1]))
    return None


def dated_documentary_rows(act, ministry, codes):
    all_scopes = fixed_data(act)
    counter = Counter()
    results = {}
    for code in sorted(codes | {k for k in all_scopes if len(k) == 8}):
        matches = [r for scope, r in all_scopes.items() if code.startswith(scope)]
        if not matches:
            continue
        one, = matches
        confirmation, = [r for r in ministry if covers(code, r)]
        printed = one["standard_text"]
        require(canonical(printed) == canonical(confirmation["printed"]), (one, confirmation))
        counter[confirmation["table"], confirmation["serial"]] += 1
        value = ad_valorem(printed)
        results[code] = {
            **one, "source": ACT, "start": "2026-05-01", "confirmation": confirmation,
            "category": "confirmed_applied" if value is not None else "specific", "general_pct": value,
            "reason": "Finance Act and Ministry applied-rate transfer agree. Confirm classification and special relief."
                      if value is not None else "Statutory amount per unit. Do not assume a percentage.",
        }
    require(len(counter) == 56, "54 Table 1 rows and 2 residual Table 2 controls")
    return results


def historical_rows(pdf):
    """Collect printed leads. No rate on an ambiguous multi-line cell."""
    require("08-05-2023" in pdf[0].get_text(), CTA)
    found = {}
    for n in range(21, 752):
        words = [(round((y+b)/2, 1), round(x, 1), w)
                 for x, y, a, b, w, *_ in pdf[n-1].get_text("words")]
        anchors = sorted((h, x) for h, x, w in words if 63 <= x < 96 and re.fullmatch(r"\d{4}", w))
        for h, x in anchors:
            at = sorted((p, w) for y, p, w in words if abs(y-h) < 2.25)
            ident = [w for p, w in at if x <= p < 135 and w.isdigit()]
            if [len(q) for q in ident] != [4, 2, 2]:
                continue
            hs = "".join(ident)
            if not "01" <= hs[:2] <= "97":
                continue
            require(hs not in found, ("duplicate First Schedule", hs))
            price = [v for p, v in at if 440 < p < 499]
            simple = [v for v in price if re.fullmatch(r"(?i)free|\d+(?:\.\d+)?%", v)]
            right = [w for p, w in at if p > 500]
            good = len(simple) == len(price) == 1 and right and right[0] in ("-", "–", "—", "..")
            # Four chapter 52 cells independently checked against the original
            # complete printed lines. Their rate column sits left of other pages.
            if hs in ("52082920", "52092920", "52102920", "52112092"):
                rate = [w for y, p, w in words if 399 <= p < 441 and h-3 <= y < h+16 and w == "10%"]
                require(rate and n in (384, 388, 391, 393), ("chapter 52", hs))
                good, simple = True, ["10%"]
            found[hs] = {"source": CTA, "page": n, "y": h,
                         "standard_text": simple[0] if good else None}
    require(len(found) == 12284, "historical lead count")
    return found


def reference_only(old, hs, note):
    v = old[hs]
    require(v["standard_text"], hs)
    return {"source": CTA, "page": v["page"], "locator": "First Schedule, HS " + hs,
            "standard_text": v["standard_text"], "general_pct": None,
            "category": "statutory_reference", "start": None, "reference_date": "2023-05-08",
            "confirmation": None, "reason": note}


def add_priority(evidence, lines, old):
    subjects = {
        "33041000 33049910 33049920 33049930 33049940 33049950 33049990":
            "Verify the residual skin-care classification against specific preparations. "
            "Face creams and moisturising lotions have separate suffixes.",
        "76101000 76109010 76109030 76109090":
            "Door and window frames differ from other structural profiles and parts. "
            "A curtain wall description alone does not establish the supplied suffix.",
        "18069010 18069020 18069030 18069040 18069090":
            "Verify chocolate products against the residual suffix. The agreement excludes these lines.",
        "32041938 48119094 52082920 52092920 52102920 52112092 74093100":
            "Historical statutory cross-check for recovered agreement cells only.",
    }
    for codes, note in subjects.items():
        for hs in codes.split():
            require(hs not in lines, hs)
            lines[hs] = reference_only(old, hs, note + " Current effective BCD requires confirmation.")
    with fitz.open(evidence / "in-act-2024-2.pdf") as prior:
        require("1st day of October, 2024" in simple_text(prior[55]), "Finance Act 2024")
        text = simple_text(prior[99])
        require(all(h in text for h in ("7610 90 20", "7610 90 21", "7610 90 29")), "retired heading")
    for code in ("76109020", "76109021", "76109029"):
        retired = code == "76109020"
        lines[code] = {"source": "in-act-2024-2.pdf", "page": 100,
                       "locator": "Finance (No. 2) Act 2024 s111(b), Fourth Schedule (12)",
                       "category": "obsolete" if retired else "statutory_reference",
                       "start": "2024-10-01", "confirmation": None,
                       "standard_text": None if retired else "10%", "general_pct": None,
                       "reason": "The old heading 76109020 split into 76109021 for portable bridges and "
                                 "76109029 for other parts. No automatic transfer of a prior code or entitlement."}
    with fitz.open(evidence / "in-act-2025.pdf") as legislation:
        text = simple_text(legislation[69])
        require("20% or Rs. 115 per kg, whichever is higher" in text, "Finance Act 2025")
        codes = re.findall(r"6\d{3} \d{2} \d{2}", text)
        require(len(codes) == 9, codes)
    for code in codes:
        hs = code.replace(" ", "")
        lines[hs] = {
            "category": "mixed", "source": "in-act-2025.pdf", "page": 70,
            "locator": "Finance Act 2025 s103(a), Second Schedule (i)",
            "start": "2025-02-02", "general_pct": None, "standard_text": "Higher of 20% or INR 115 per kg",
            "confirmation": {"source": "in-budgetTRU-2025.pdf", "page": 8,
                             "declaration": "in-finance-bill-2025.pdf", "declaration_page": 80,
                             "locator": "TRU pp.7–8 and Finance Bill clause 98(a) immediate-effect declaration"},
            "reason": "The statutory floor requires kilograms and customs currency evidence. "
                      "Do not price solely from the older agreement percentage.",
        }
    exempt = fitz.open(evidence / EXEMPTIONS)
    require("1st day of November, 2025" in simple_text(exempt[455]), "exemption commencement")
    require("Polyester chips" in simple_text(exempt[303]), "tariff heading 3907")
    require("Commercial samples" in simple_text(exempt[344]), "samples")
    exempt.close()
    lines["39076110"] = {
        "category": "conditional", "source": EXEMPTIONS, "page": 304, "start": "2025-11-01",
        "locator": "Notification 45/2025-Customs Table I item 149",
        "general_pct": None, "standard_text": "5% for polyester chips under heading 3907",
        "confirmation": None,
        "reason": "Confirm whether the PET flake or chip satisfies the specific goods description. "
                  "An applicable exemption could lower the comparator from the 7.5% agreement base.",
    }


NOTES = [
    "UAE goods imported into India. All references concern basic customs duty only. "
    "An agreement base is historical. No claim of an effective individual duty, entitlement, "
    "exhaustive amendment review, complete national tariff, current surcharge or tax result is made.",
    "Confirmed_applied pairs each Finance Act 2026 s152(c)(ii) Fifth Schedule standard rate with "
    "the Finance Ministry TRU Annex III row explicitly transferring a current applied rate. "
    "These general comparators apply from 1 May 2026, subject to subsequent change and proof. "
    "An operative special exemption, a different classification or a trade measure can change the result. "
    "Do not infer a percentage from any other category, including the older First Schedule.",
    "A 2023 statutory row is a historical extraction only. Blank standard text means an ambiguous cell. "
    "The row can predate tariff splits and newly imposed floors. Dates do not extend beyond the evidence cut-off.",
    "Annex and in_2026_table_i are preserved opening data, before any correction or subsequent legal overlay. "
    "Do not infer an agreement calculation, classification or evidence of origin from an overlap.",
    "The Ministry scope for 48239090 expressly excludes kites under new item 48239040. "
    "Likewise 21069051 is excluded from the cited 210690 residual group.",
    "Check the exact goods, quantities and import conditions under Notification 45/2025-Customs. "
    "A broad heading or commercial use alone does not establish eligibility. Table I serials 409, 411–413 "
    "on PDF page 345 cover specified samples and prototypes under their conditions. Export-input relief and "
    "alternative exemptions require separate evidence. Failure to find a matching text string proves no absence.",
    "The cited DGTR aluminium-extrusion investigation concerns specific origins. It cannot establish "
    "either a measure against these UAE goods or the absence of other trade measures.",
]

AMENDMENTS = [
    {"source": "in-45-2025.pdf", "reference": "45/2025-Customs, 24 October 2025",
     "start": "2025-11-01", "scope": "See especially Table I rows 147, 149, 204, 409 and 411–413."},
    {"source": "in-45-2025-amend.pdf", "reference": "GSR 807(E), 31 October 2025", "scope": "Page 425 C-140 to C-130."},
    {"source": "in-48-2025.pdf", "reference": "48/2025-Customs"},
    {"source": "in-02-gaz-2026.pdf", "reference": "02/2026-Customs",
     "scope": "PDF pages 23–24 include removal of 147 and 204 on 1 May 2026 alongside statutory transfer."},
    {"source": "in-06-2026.pdf", "reference": "06/2026-Customs"},
    {"source": "in-15-2026.pdf", "reference": "15/2026-Customs"},
    {"source": "in-45-2025corr.pdf", "reference": "GSR 476(E), 12 June 2026", "scope": "Page 291 1993 to 1983."},
    {"source": "in-25-2026.pdf", "reference": "25/2026-Customs"},
    {"source": "in-31-2026.pdf", "reference": "31/2026-Customs"},
    {"source": "in-34-2026.pdf", "reference": "34/2026-Customs"},
]


def register(evidence, pins, data_dir, originals):
    refs, data = sources(evidence, pins, data_dir, originals)
    require(all(a["source"] in refs for a in AMENDMENTS), "amendment pins")
    with fitz.open(evidence / CTA) as historical:
        prior = historical_rows(historical)
    with fitz.open(evidence / ACT) as act, fitz.open(evidence / MINISTRY) as ministry:
        lines = dated_documentary_rows(act, ministry_rows(ministry), set(prior) | set(data["IN_2026"]))
    add_priority(evidence, lines, prior)
    groups = defaultdict(list)
    for code in sorted(lines):
        r = lines[code]
        require(re.fullmatch(r"[0-9]{8}", code) and r["source"] in refs, code)
        require((r["general_pct"] is not None) == (r["category"] == "confirmed_applied"), code)
        r.update(annex=data["IN"].get(code), in_2026_table_i=data["IN_2026"].get(code), statute_2023=prior.get(code))
        base, notified = r["annex"], r["in_2026_table_i"]
        if not (base and base[4] and notified and r["category"] == "confirmed_applied"):
            continue
        ordinary = r["general_pct"]
        require(ordinary >= notified[2], ("ordinarily lower than preference", code))
        bucket = "same" if ordinary == base[3] else (
            "now_free" if ordinary == 0 else "lower_positive" if ordinary < base[3] else "higher")
        groups[bucket].append(code)
    cats = Counter(r["category"] for r in lines.values())
    require(cats == dict(confirmed_applied=128, specific=3, mixed=9, obsolete=1, conditional=1,
                         statutory_reference=25), cats)
    agreement_overlap = {k: len(v) for k, v in groups.items()}
    require(agreement_overlap == dict(now_free=37, lower_positive=21, same=27), agreement_overlap)
    coverage = dict(lines=len(lines), categories=dict(cats), historical_anchors=len(prior),
                    agreement_overlap=agreement_overlap, table1=54, table2_residuals=2)
    return {"version": "IN.2026-12-29.1", "cutoff": CUTOFF, "payload_sha256": BASELINE,
            "source_pins_sha256": PINS, "sources": refs, "coverage": coverage, "overlap": dict(groups),
            "lines": lines, "notes": NOTES, "amendments": AMENDMENTS}


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--evidence", type=Path, required=True)
    cli.add_argument("--pins", type=Path, help="Default is in-ordinary-pins.json inside --evidence.")
    cli.add_argument("--data", type=Path, required=True)
    cli.add_argument("--originals", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--verify", action="store_true", help="Check existing JSON, with no writes.")
    args = cli.parse_args()
    pins = args.pins or args.evidence / "in-ordinary-pins.json"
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
