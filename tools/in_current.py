"""Rebuild reviewed 11/2018 Customs SWS evidence for 2025 and 2026.

This tool reads pinned official files offline, with PyMuPDF. It has no access
to cases or payments. A code match is evidence only within the named notice.
An absent entry cannot establish a positive charge or the absence of relief.
"""
from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re


# One resolver shared by the offline evidence builder and all case screens.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cepa.india_levy import PIN_SHA256, OUTPUT_SHA256, check, encode, resolve


IMPORTS = Path(__file__).resolve().parent.parent / "cepa" / "data" / "imports"
START, THROUGH = "2025-01-01", "2026-12-29"
BASE, RESET = "sws-11-2018.pdf", "sws-09-2020.pdf"
FEB21, DEC21 = "gazette-224869.pdf", "gazette-232249.pdf"
FEB22, MAY22 = "sws-03-2022.pdf", "gazette-235478.pdf"
FEB23, JAN24, MAR24 = "sws-04-2023.pdf", "gazette-251556.pdf", "gazette-253052.pdf"
FEB25, MAR25 = "gazette-260692.pdf", "gazette-261505.pdf"
APR25, NOV25 = "gazette-262015.pdf", "gazette-267116.pdf"
FEB26, MAY26, GOLD26 = "in-02-gaz-2026.pdf", "eg-272187.pdf", "gazette-272488.pdf"
CORRECTION = "gazette-272715.pdf"
FINANCE, AMENDMENT = "gazette-184302.pdf", "in-act-2024-2.pdf"
IGST, CIRCULAR = "sws-13-2018.pdf", "sws-03-2022-circular.pdf"
AIDC, EXEMPTIONS = "aidc-06-2025.pdf", "in-45-2025.pdf"

# The heading, operative text and predecessor footnote can fall on different
# pages. Numbers are PDF pages starting at one, not PDF library offsets.
CHAIN = (
    ("09/2020", RESET, 1, 1, 2),
    ("14/2021", FEB21, 38, 38, 38),
    ("58/2021", DEC21, 14, 14, 15),
    ("03/2022", FEB22, 1, 1, 2),
    ("24/2022", MAY22, 17, 17, 17),
    ("04/2023", FEB23, 1, 1, 2),
    ("04/2024", JAN24, 2, 2, 3),
    ("20/2024", MAR24, 5, 5, 5),
    ("07/2025", FEB25, 3, 3, 4),
    ("16/2025", MAR25, 3, 3, 4),
    ("20/2025", APR25, 3, 3, 3),
    ("44/2025", NOV25, 9, 9, 16),
    ("03/2026", FEB26, 33, 33, 34),
    ("14/2026", MAY26, 37, 40, 58),
    ("16/2026", GOLD26, 6, 6, 8),
)


def load_sources(evidence, prior, pins):
    """Verify every byte before reading a table. No unpinned file fallback."""
    pin_bytes = pins.read_bytes().replace(b"\r\n", b"\n")
    check(sha256(pin_bytes).hexdigest() == PIN_SHA256, "source manifest")
    sources = json.loads(pin_bytes)["sources"]
    payload = {}
    for name, info in sources.items():
        path = evidence / name
        if not path.is_file():
            path = prior / name
        raw = path.read_bytes()
        check(len(raw) == info["bytes"] and sha256(raw).hexdigest() == info["sha256"], name)
        payload[name] = raw

    import pymupdf as fitz

    pages = {}
    for name, raw in payload.items():
        with fitz.open(stream=raw, filetype="pdf") as doc:
            pages[name] = {}
            for pg in sources[name]["pages"]:
                text = " ".join(doc[pg - 1].get_text().split())
                pages[name][pg] = text.translate(str.maketrans("“”―‖", '""""'))
    return sources, pages


def verify_chain(pages):
    """Check the amendment links independently of the dates of effect."""
    def compact(text):
        return re.sub(r"[\s–-]", "", text)

    base = pages[BASE][1]
    check("11/2018-Customs" in base and "whole of the Social Welfare Surcharge" in base, BASE)
    check("subject to condition" in base, "11/2018 proviso")
    chain = []
    prior = "39/2019"
    for number, name, head, body, end in CHAIN:
        doc = pages[name]
        check(f"{number}Customs" in compact(doc[head]), (name, number, head))
        check("11/2018Customs" in compact(doc[body]), (name, "principal", body))
        notes = compact(" ".join(doc[p] for p in sorted(doc) if body <= p <= end))
        references = re.findall(r"11/2018Customs.{1,272}?lastamended.{0,37}?No\.?0?(\d{1,2}/20\d\d)Customs", notes)
        check(str(prior).lstrip("0") in references, (name, "predecessor", prior, references))
        chain.append({"notice": number, "source": name, "page": body, "note_page": end, "previous": prior})
        if name == MAY26:
            chain[-1]["corrigendum"] = {
                "source": CORRECTION, "page": 2, "issued": "2026-05-19",
                "locator": "G.S.R. 375(E) item 1 · 14/2026 p. 40 line 15 column 3",
            }
        prior = number
    return chain


def check_levy(pages):
    """A rate on the eligible aggregate must never be added to the customs value."""
    statute = pages[FINANCE][40]
    for text in ("110. (1)", "ten per cent. on the aggregate", "safeguard duty",
                 "countervailing duty", "anti-dumping duty", "(d) the Social Welfare Surcharge"):
        check(text in statute, (FINANCE, text))
    check("166. In the Finance Act, 2018" in pages[AMENDMENT][71] and
          "in section 110, for sub-section (5)" in pages[AMENDMENT][71], AMENDMENT)
    check("Social Welfare Surcharge leviable on Integrated tax" in pages[IGST][1] and
          "Goods and Services Tax compensation cess" in pages[IGST][1], IGST)
    check("rescinds the notification" in pages[FEB21][36] and "12/2018- Customs" in pages[FEB21][36],
          "former reduced rate")
    check("aggregate of customs duties payable" in pages[CIRCULAR][1] and
          "aggregate amount of customs duties payable is zero" in pages[CIRCULAR][1], CIRCULAR)
    check("10% on the aggregate of customs duties" in pages["blru-2026-faq.pdf"][71],
          "2026 Customs FAQ")
    return {
        "statutory_pct_of_eligible_aggregate": 10,
        "effective_pct_for_case": None,
        "references": [
            {"source": FINANCE, "page": 40, "locator": "s110(3)"},
            {"source": AMENDMENT, "page": 71, "locator": "s166(a)"},
            {"source": IGST, "page": 1, "locator": "13/2018"},
            {"source": FEB21, "page": 36, "locator": "12/2021"},
            {"source": CIRCULAR, "page": 1, "locator": "paragraphs 3–4"},
            {"source": "blru-2026-faq.pdf", "page": 71, "locator": "Q6"},
        ],
    }


def entry(state, serial, source, page, condition=None):
    check(state in ("waived", "conditional", "review"), state)
    check((state == "waived") == (condition is None), (state, serial))
    row = {"state": state, "serial": str(serial), "source": source, "page": page}
    if condition:
        row["condition"] = condition
    return row


def between(text, start, stop):
    first = text.index(start) + len(start)
    return text[first:text.index(stop, first)]


def cells(fragment):
    """Parse an exact sequence of printed headings, subheadings or tariff items."""
    for field in fragment.strip(" ,.\t").split(","):
        raw = field.strip()
        if raw == "6104 53 00 6104 59":
            # There is no comma in this copy. Preserve both as a manual check.
            for key in ("61045300", "610459"):
                yield key, "review", "Check missing separator in the 09/2020 text."
            continue
        match = re.fullmatch(r"(\d{4}(?: \d{2}){0,2})(?: \(([^()]+)\))?", raw)
        check(match, ("cell", raw))
        key, condition = match.groups()
        yield key.replace(" ", ""), "conditional" if condition else "waived", condition


def initial(pages):
    """The entire serial 1 was replaced in 2020. Serials 9–51 were omitted."""
    first, last = pages[RESET][1], pages[RESET][2]
    check("for Sl. No. 1 and the entries" in first, RESET)
    check("Sl. Nos. 9 to 51 and the entries relating thereto, shall be omitted" in last, RESET)
    rows = {}
    for pg, fragment in ((1, first[first.index("0207 13 00"):]), (2, last[:last.index('."; (ii)')])):
        for key, state, note in cells(fragment):
            check(key not in rows, (RESET, key))
            rows[key] = entry(state, 1, RESET, pg, note)
    check(len(rows) == 243 and rows["620799"]["state"] == "conditional", "2020 serial 1")
    return rows


def amend(rows, pages, name, page, begin, end, count, *, effective=None):
    """Apply only explicit serial 1 edits with a verified predecessor."""
    text = pages[name][page]
    start = text.index(begin) + len(begin)
    segment = text[start:text.index(end, start)] if end else text[start:]
    if name == MAY26:
        erratum = pages[CORRECTION][2]
        check(page == 40 and "19th May, 2026 G.S.R. 375(E)" in erratum
              and "No. 14/2026-Customs" in erratum
              and '(1) at page 40, in line 15, in column (3), for "inserted" read "substituted"' in erratum,
              CORRECTION)
        check('for the figures, brackets and words "0802 99 00 (other than Pecan nuts)", '
              'the figures "0802 99 90" shall be inserted;' in segment, (CORRECTION, "target"))
        segment = segment.replace("shall be inserted;", "shall be substituted;", 1)
    changes = re.findall(
        r'(?:(after|for) )?the figures?(?:, brackets and words)? "([^"]+)"'
        r'(?:, the figures?(?:, brackets and words)? "([^"]+)")? shall be (inserted|substituted|omitted)'
        r'(?: with effect from the ([^;]+))?', segment)
    check(len(changes) == segment.count("shall be") == count, (name, page, "instructions", len(changes)))
    for action, old, new, verb, when in changes:
        check(when == (effective or ""), (name, page, "date", when))
        old_fields, new_fields = list(cells(old)), list(cells(new)) if new else []
        if name == FEB22 and old_fields[0][0] == "580219":
            check("580219" not in rows and new_fields == [("58023000", "waived", None)], "580219")
            rows["58023000"] = entry("review", 1, name, page,
                                      "The 03/2022 insertion cites 580219, already replaced by 58/2021.")
            continue
        check((action, verb) in (("after", "inserted"), ("for", "substituted"), ("", "omitted")),
              (name, verb))
        for key, state, condition in old_fields:
            prior = rows.get(key)
            check(prior and prior["serial"] == "1" and prior["state"] == state
                  and prior.get("condition") == condition, (name, key, "predecessor"))
            if action != "after":
                del rows[key]
        for key, state, condition in new_fields:
            check(key not in rows, (name, key, "duplicate"))
            rows[key] = entry(state, 1, name, page, condition)


def pre_period(pages):
    rows = initial(pages)
    amend(rows, pages, FEB21, 38, "in column (2),", "2. This notification", 1)
    amend(rows, pages, DEC21, 14, "In the said notification, in the TABLE, against the serial number 1", "", 3)
    amend(rows, pages, DEC21, 15, "(iv)", "3. This notification", 2)
    amend(rows, pages, FEB22, 1, "in column (2),", "II. Serial numbers", 19)
    amend(rows, pages, MAY22, 17, "against serial number 1, in column (2)", "2. This notification", 2)
    amend(rows, pages, FEB23, 1, "(1) against Sl. No. 1", "(2) after Sl. No. 53", 2)
    return rows


def verify_dates(pages):
    checks = (
        (FEB21, 38, "come into force on the 2nd February, 2021"),
        (DEC21, 15, "come into effect on the 1st day of January, 2022"),
        (FEB22, 2, "come into force on the 2nd day of February, 2022"),
        (MAY22, 17, "come into force on the 1st day of May, 2022"),
        (FEB23, 2, "come into effect on the 2nd day of February, 2023"),
        (FEB25, 4, "come into force on the 2nd day of February, 2025"),
        (MAR25, 3, "with effect from 8th March, 2025"),
        (APR25, 3, "come into force from the 1st day of April, 2025"),
        (NOV25, 15, "come into force on the 1st day of November, 2025"),
        (FEB26, 34, "come into force on the 2nd day of February, 2026"),
        (FEB26, 33, "No. 8H and the entries relating thereto shall be omitted with effect from the 1st April, 2026"),
        (FEB26, 33, "shall be substituted with effect from the 1st April, 2026"),
        (FEB26, 33, "No. 7 and the entries relating thereto shall be omitted with effect from the 1st May, 2026"),
        (MAY26, 57, "come into effect on the 1st day of May, 2026"),
        (GOLD26, 8, "come into force on the 13th day of May, 2026"),
    )
    for name, page, text in checks:
        check(text in pages[name][page], (name, page, text))


def verify_cross_references(pages):
    # Check the referenced descriptions as well as the tariff digits. The
    # integration must retain end-use and competing-exemption qualifications.
    checks = (
        (AIDC, 1, "13AB. 3920, 3921 Poly vinyl chloride (PVC) Flex Films"),
        (EXEMPTIONS, 296, "67. 2106 90"),
        (EXEMPTIONS, 309, "194. 71, 98 (i) Gold bars"),
        (EXEMPTIONS, 309, "195. 71, 98 Silver"),
        (EXEMPTIONS, 309, "201. 7112 Spent catalyst or ash"),
        (EXEMPTIONS, 314, "233. 7110 Platinum or Palladium"),
        (EXEMPTIONS, 329, "317. 8703"),
        (EXEMPTIONS, 330, "318. 8703"),
        (EXEMPTIONS, 331, "328. 8711"),
        (EXEMPTIONS, 332, "329. 8711"),
        (EXEMPTIONS, 335, "344. 8802 20 00, 8802 30 00, 8802 40 00"),
        (EXEMPTIONS, 342, "389. 9028 30"),
        (EXEMPTIONS, 342, "396. 9503 00 91"),
        (EXEMPTIONS, 343, "400. 9802 00 00"),
        (EXEMPTIONS, 343, "404. 9804"),
        (EXEMPTIONS, 456, "1st day of November, 2025"),
        ("in-budgetTRU-2025.pdf", 17, "9503 00 91"),
        ("in-budgetTRU-2025.pdf", 18, "Nil SWS if used for manufacture of electronic toys"),
        ("in-budgetTRU-2026.pdf", 23, "all goods under heading 9503 will be exempt from the levy of SWS"),
    )
    for name, page, text in checks:
        check(text in pages[name][page], (name, page, text))


def special(pages, day):
    """Apply remaining serials separately. Conditional descriptions do not
    create blanket waivers. Referenced concessions are not presumed to apply.
    """
    rows = {}

    def add(prefixes, serial, source, page, phrase, condition=None):
        check(phrase in pages[source][page], (source, page, phrase))
        for key in prefixes.split():
            check(re.fullmatch(r"\d{4}(?:\d{2}){0,2}", key) and key not in rows, (key, serial))
            rows[key] = entry("conditional" if condition else "waived", serial, source, page, condition)

    check("Serial numbers 3,4 and the entries relating thereto shall be omitted" in pages[FEB22][1],
          "03/2022 II")
    check("52, 54, 55, 56 and 59" in pages[FEB23][1], "04/2023 proviso")
    add("570250", 2, BASE, 2, "sub-heading 5702 50", "Check weave, pile and material.")
    add("04052000", 5, BASE, 2, "falling under tariff item 0405 20 00",
        "Dairy spread, milk fat at least 75% but below 80% by weight.")
    add("080280", 6, BASE, 2, "Areca nut falling under sub-heading 0802 80", "Check the areca nut description.")
    if day >= "2025-03-08":
        add("07134000", "5A", MAR25, 3, "Lentils (Mosur) covered under 0713 40 00",
            "Confirm lentils (Mosur) under this item.")

    recast = day >= "2025-11-01"
    if recast:
        check("52 and the entries relating thereto shall be omitted" in pages[NOV25][10], "44/2025 vii")
        if day < "2026-05-01":
            add("210690", 7, NOV25, 9, "under S. No. 67 of TABLE I", "Check 45/2025 Table I item 67.")
        add("7110", 54, NOV25, 11, "under S. No. 233 and item (a)",
            "Check rhodium and 45/2025 Table I items 233 and 232(a).")
        add("8703", 57, NOV25, 11, "S. Nos. 317 and 318", "Check 45/2025 items 317 and 318, (i)(a).")
        add("88022000 88023000 88024000", 58, NOV25, 11, "S. No. 344 of TABLE I",
            "Check 45/2025 Table I item 344 and classification.")
    else:
        add("210690", 7, BASE, 2, "S. No 103", "Check 50/2017 item 103.")
        add("9801", 52, BASE, 4, "S. No. 599", "Check 50/2017 item 599.")
        add("7110", 54, FEB23, 1, "other than – (A) Rhodium", "Check rhodium and 50/2017 items 415A and 415(a).")
        add("8802", 58, FEB23, 2, "S. No. 543A", "Check 50/2017 item 543A and classification.")

    if day < "2025-02-02":
        add("330210", 8, BASE, 2, "sub-heading 3302 10", "Check 50/2017 item 239.")
        add("8702 8704", 53, RESET, 2, "commercial vehicles", "Confirm a completely built commercial vehicle.")
        add("7113", 55, JAN24, 3, "S. Nos. 356 and 357", "Check 50/2017 items 356 and 357.")
        add("7114", 56, FEB23, 1, "56. All goods falling under heading 7114", "Check 50/2017 items 356 and 357.")
        add("8703", 57, MAR24, 5, "S. No. 526A", "Check the five specified cases under 50/2017.")
    else:
        for serial in ("8", "53"):
            check(f"No. {serial} and the entries relating thereto shall be omitted" in pages[FEB25][4],
                  ("07/2025", serial))
        add("3920 3921", "8A", FEB25, 4, "13AB of the Table", "Only PVC flex films under 11/2021 item 13AB.")
        add("9803", "8G", FEB25, 4, "8G. All goods falling under heading 9803")
        add("7113", 55, FEB25, 4, "All goods falling under heading 7113.")
        add("7114", 56, FEB25, 4, "All goods falling under heading 7114.")
        add("9018 9019 9020 9021 9022", "56C", FEB25, 4,
            "headings 9018, 9019, 9020, 9021 or 9022", "Check the separate 8/2020 exemption.")
        if recast:
            add("85414200 85414300 85414900", "8B", NOV25, 9, "69, 70, 71 and 72",
                "Check 45/2025 Table II items 69 to 72 and 24/2005.")
            add("8711", "8C", NOV25, 10, "328 and 329", "Check 45/2025 items 328 and 329.")
            add("90283010", "8D", NOV25, 10, "389 of the TABLE I", "Check 45/2025 item 389.")
            add("98020000", "8E", NOV25, 10, "400 of TABLE I", "Check 45/2025 item 400.")
            if day < "2026-04-01":
                add("9804", "8H", NOV25, 10, "404 of the TABLE I", "Check 45/2025 item 404.")
        else:
            add("85414200 85414300 85414900", "8B", FEB25, 4, "51/96-Customs", "Check 51/96 and 24/2005.")
            add("8711", "8C", FEB25, 4, "531 and 531A", "Check 50/2017 items 531 and 531A.")
            add("90283010", "8D", FEB25, 4, "581A", "Check 50/2017 item 581A.")
            add("98020000", "8E", FEB25, 4, "606A", "Check 50/2017 item 606A.")
            add("9804", "8H", FEB25, 4, "608 of the notification", "Check 50/2017 item 608.")
            add("8703", 57, FEB25, 4, "526 and 526A", "Check 50/2017 items 526 and 526A, (1)(a).")

    if day < "2026-05-13":
        if day < "2025-11-01":
            add("7112", "54A", JAN24, 2, "Spent catalyst and ash", "Check 50/2017 item 364A.")
        elif day < "2026-04-01":
            add("7112", "54A", NOV25, 11, "Spent catalyst and ash", "Check 45/2025 item 201.")
        else:
            add("7112", "54A", FEB26, 33, "Spent catalyst or ash", "Check spent catalyst or ash and metal content.")
        add("7118", "56A", JAN24, 3, "Coins of precious metals", "Only coins of precious metals.")
    else:
        check("54A and the entries relating thereto shall be omitted" in pages[GOLD26][6], "16/2026")
        add("7118", "56A", GOLD26, 6, "56A. All goods falling under heading 7118.")
    if day >= "2026-02-02":
        add("9503", 59, FEB26, 33, "59. All goods falling under heading 9503.")
    elif recast:
        add("9503", 59, NOV25, 12, "396 of TABLE I", "Check 45/2025 item 396.")
    else:
        add("9503", 59, FEB23, 2, "S. No. 591", "Check 50/2017 item 591.")
    return rows


def supplements(pages, day):
    """References defined by a separate concession or use of a goods chapter.

    These flags prompt review when no more specific match applies. A whole
    chapter is never granted relief through these checks.
    """
    if day < "2025-02-02":
        return []
    check("8F. All goods falling under chapter 98" in pages[FEB25][4], "8F")
    notices = [{"chapters": ["98"], **entry("conditional", "8F", FEB25, 4,
                                           "Check 11/2021 item 15D and the Chapter 98 provision.")}]
    if day >= "2025-11-01":
        check("56B. All goods covered under S. Nos. 194 and 195" in pages[NOV25][11], "56B")
        note = entry("conditional", "56B", NOV25, 11,
                     "Check the specified gold or silver terms in 45/2025 items 194 and 195.")
    else:
        check("56B. All goods covered under S. Nos. 356 and 357" in pages[FEB25][4], "56B")
        note = entry("conditional", "56B", FEB25, 4, "Check 50/2017 items 356 and 357.")
    return notices + [{"chapters": ["71", "98"], **note}]


def periods(pages):
    verify_dates(pages)
    verify_cross_references(pages)
    dates = (START, "2025-02-02", "2025-03-08", "2025-04-01", "2025-11-01",
             "2026-02-02", "2026-04-01", "2026-05-01", "2026-05-13")
    series = []
    first = pre_period(pages)
    for i, start in enumerate(dates):
        if start == "2025-02-02":
            amend(first, pages, FEB25, 3, "against Sl. No. 1", "", 4)
        elif start == "2025-04-01":
            amend(first, pages, APR25, 3, "against Sl. No. 1", "2. 11/2021", 1)
        elif start == "2026-05-01":
            amend(first, pages, FEB26, 33, "against Sl. No. 1", "(ii) Sl. No. 7", 4, effective="1st May, 2026")
            amend(first, pages, MAY26, 40, "against Sl. No. 1", "16. Notification", 1)
        elif start == "2026-05-13":
            amend(first, pages, GOLD26, 6, "against Sl. No. 1", "(ii) Sl. No. 54A", 1)
        rest = special(pages, start)
        check(first.keys().isdisjoint(rest), ("overlap", start))
        rows = {**first, **rest}
        if "2025-02-02" <= start < "2026-02-02":
            # Serial 1 lists this exact item, while serial 59 and the
            # following year's TRU explanation raise an end-use question.
            check(rows["95030091"]["state"] == "waived", "07/2025 I(iv)")
            rows["95030091"] = entry("review", "1, 59", FEB25, 3,
                                      "Check parts for electronic toy manufacture against both TRU notes.")
        end = ((date.fromisoformat(dates[i + 1]) - timedelta(days=1)).isoformat()
               if i + 1 < len(dates) else THROUGH)
        series.append({"start": start, "through": end, "rows": rows,
                       "supplements": supplements(pages, start), "counts": dict(Counter(
                           r["state"] for r in rows.values()))})
    check(series[-1]["counts"] == {"waived": 282, "conditional": 23, "review": 3}, "latest prefixes")
    return series


def create(evidence, prior=None, pins=None):
    evidence = Path(evidence)
    prior = Path(prior) if prior else evidence.parent / "in-au"
    pins = Path(pins) if pins else IMPORTS / "in-current-pins.json"
    sources, pages = load_sources(evidence, prior, pins)
    chain = verify_chain(pages)
    levy = check_levy(pages)
    series = periods(pages)
    for p in series:
        for r in (*p["rows"].values(), *p["supplements"]):
            check(r["page"] in sources[r["source"]]["pages"], r)
    controls = {
        "33049910": "unmatched", "33049930": "unmatched", "33049990": "unmatched", "33041000": "unmatched",
        "76101000": "unmatched", "76109010": "unmatched", "18069090": "unmatched", "18069010": "unmatched",
        "84818090": "unmatched", "25041010": "waived", "25062010": "waived", "28112200": "waived",
        "38011000": "waived", "21069051": "waived", "95030091": "waived", "95030010": "waived",
        "71123000": "waived", "71189000": "waived", "39204300": "conditional", "58023000": "review",
    }
    priority = {code: resolve(series, code, THROUGH) for code in controls}
    check({k: r["state"] for k, r in priority.items()} == controls, "priority controls")
    return {
        "schema": "in-sws-1", "through": THROUGH, "start": START,
        "scope": "11/2018-Customs as amended. Confirm classification, other waivers, duties and actual entry.",
        "sources": sources, "chain": chain, "levy": levy, "periods": series, "priority": priority,
    }


def verify_book(path):
    """Check a shipped book offline. Reading already verified data needs no PDF library."""
    raw = Path(path).read_bytes().replace(b"\r\n", b"\n")
    check(sha256(raw).hexdigest() == OUTPUT_SHA256, "stored supplement")
    return json.loads(raw)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path, help="priority-current archive")
    parser.add_argument("--prior", type=Path, help="prior India and Australia archive")
    parser.add_argument("--pins", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--verify", action="store_true", help="Compare output bytes without writing")
    args = parser.parse_args()
    doc = create(args.evidence, args.prior, args.pins)
    raw = encode(doc)
    check(sha256(raw).hexdigest() == OUTPUT_SHA256, "rebuilt supplement")
    if args.verify or not args.out:
        path = args.out or IMPORTS / "in-current.json"
        check(encode(verify_book(path)) == raw, "output bytes")
    else:
        args.out.write_bytes(raw)
    print(json.dumps({"sha256": sha256(raw).hexdigest(), "through": THROUGH,
                      "prefixes": doc["periods"][-1]["counts"]}, sort_keys=True))


if __name__ == "__main__":
    main()
