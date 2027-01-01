"""Resolve Indian exemption transitions using the signed Gazette and Budget explanatory annex.

Never backdate a tariff transfer solely because the resulting percentages match.
Check the earlier description, amount and end date as well. This is a scoped
history of the indexed provisions, not a complete registry of all exemptions.
"""
from collections import defaultdict, Counter
from hashlib import sha256
import json
import re

import pymupdf as fitz


G36 = "in-36-2024.pdf"
G45 = "in-45-2025.pdf"
G26 = "in-02-gaz-2026.pdf"
TRU = "in-budgetTRU-2026.pdf"
SWS = "sws-11-2018.pdf"
F25 = "in-act-2025.pdf"
F26 = "in-act-2026.pdf"
STATUTE = "in-customs-tariff-act-1975.pdf"
G12, G22 = "gazette-271497.pdf", "gazette-273940.pdf"
G14, CORRECTION = "eg-272187.pdf", "gazette-272715.pdf"
G31, G34 = "in-31-2026.pdf", "in-34-2026.pdf"
NOV = "2025-11-01"
JUL = "2024-07-24"
FEB = "2026-02-02"
MAY = "2026-05-01"
FIRST, RESUME = "2026-04-02", "2026-07-16"
SEP = "2026-09-24"

EXTRA = {
    G36: {
        "url": "https://egazette.gov.in/WriteReadData/2024/255670.pdf",
        "sha256": "30dab33fb5df343cf68bbd070529f90453bc38955c13a5ad525335fdc1a8b485",
    },
    SWS: {
        "url": "https://www.indiabudget.gov.in/budget2018-2019/ub2018-19/cen/cus1118.pdf",
        "sha256": "336c5bd616a3967ba983c0f1bd263d9f931097ab64ee5dba1cc81a15e39b3bd6",
    },
    G12: {
        "url": "https://egazette.gov.in/WriteReadData/2026/271497.pdf",
        "sha256": "62fb59f9c2941d65a4b6d25980438c70166f507e740cdef3f9b6480622d92cea",
    },
    G22: {
        "url": "https://egazette.gov.in/WriteReadData/2026/273940.pdf",
        "sha256": "aba39387c842b8ca3b42a6afef86a5e588465cf66573cf8cfa9b6e57b06b7b12",
    },
    G14: {
        "url": "https://egazette.gov.in/WriteReadData/2026/272187.pdf",
        "sha256": "a0cab0964ef261cafb7f16bcb8e257ed392b009ed40a76ad4d12c0962be605ce",
    },
    CORRECTION: {
        "url": "https://egazette.gov.in/WriteReadData/2026/272715.pdf",
        "sha256": "b727d2de54600c9a5ad39966c4addbcdd7fb01ec3f64e97506161cdf111ed52f",
    },
}


def check(ok, item):
    if not ok:
        raise ValueError(f"Indian exemption history requires review at {item!r}")


def pages(path, first, last):
    with fitz.open(path) as pdf:
        return {p: " ".join(pdf[p - 1].get_text().split()) for p in range(first, last + 1)}


def serials(pages, limit, start, header):
    """Only use sequential serials inside this particular edition of Table I."""
    parsed = {}
    for pg, text in pages.items():
        if pg == next(iter(pages)):
            text = text[text.index(start) :]
        else:
            text = re.sub(header + str(pg) + r" ", "", text) if pg % 2 else text.split("3(i)] ")[-1]
        groups = re.split(r"(?<!\S)([0-9]{1,3})\. ", text)
        if parsed:
            parsed[len(parsed)][1] += " " + groups[0]
        for key, fragment in zip(groups[1::2], groups[2::2]):
            if int(key) != len(parsed) + 1:
                continue
            parsed[int(key)] = [pg, fragment]
    check(len(parsed) == limit, (start, len(parsed)))
    return {i: (pg, line.strip()) for i, (pg, line) in parsed.items()}


def ref(source, page, label):
    return dict(source=source, page=page, locator=label)


def _temporary_table(original, extension):
    """The goods description and the tariff cell are cumulative requirements."""
    for start, amend, heading, dates, pg in ((12, 22, 3, 5, 2), (13, 23, 6, 6, 3)):
        check(
            f"{start}/2026–Customs G.S.R. {234 + start}(E)" in original[heading]
            and "description specified in column (3)" in original[heading]
            and "column (2) of the said Table" in original[heading]
            and "2. This notification shall come into force on 2nd April, 2026 and shall remain in force "
            "up to and inclusive of the 30th June, 2026."
            in original[dates],
            (G12, start),
        )
        check(
            f"30th June, 2026 No. {amend}/2026-Customs" in extension[pg]
            and f"No. {start}/2026-Customs, dated the 1st April, 2026" in extension[pg]
            and "in paragraph 2, for the figures and word “30th June, 2026”, "
            "the figures and word “15th July, 2026” shall be substituted."
            in extension[pg],
            (G22, amend),
        )
    check("duty of customs leviable thereon under the said First Schedule" in original[3], G12)
    check(
        "Agriculture Infrastructure and Development Cess" in original[6]
        and "1. 3102 30 00 Ammonium nitrate Nil 2. This notification" in original[6],
        "13/2026 · single separate cess entry",
    )
    rows = []
    for page, first, last in ((3, 1, 3), (4, 4, 29), (5, 30, 40)):
        text = original[page]
        start = text.index("Description of goods Rate") if page == 3 else 0
        text = text[text.index(f" {first}. ", start) + 1 :]
        entries = re.findall(r"(\d+)\. (\d{4}(?: \d\d){0,2}(?:, \d{4}(?: \d\d){0,2})*) (.+?) Nil", text)
        check([int(v[0]) for v in entries] == list(range(first, last + 1)), (G12, page))
        for number, scope, description in entries:
            rows.append((int(number), scope.replace(" ", "").split(","), description, page))
    raw = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    check(
        sha256(raw).hexdigest() == "0285097a11ae82a928e5525eb1f278ca71834920492cf367a17d8681eede2102",
        "40 descriptions and tariff cells in 12/2026",
    )
    return rows


def _temporary_scope(rows, tariff, codes):
    """Bind the temporary measure to national descriptions, including splits and overlaps.

    Use the older First Schedule only to identify goods. Its percentage is
    never treated as applied duty. A broader or disputed item stays on hold.
    """
    current = {"39072910", "39072990"}
    check(
        "3907 29 10 --- Poly(ether alcohols)" in tariff[283]
        and "3907 29 90 --- Other" in tariff[283]
        and "POLYMERS OF ETHYLENE, IN PRIMARY FORMS" in tariff[280]
        and "3907 61 10 --- PET flake (chip)" in tariff[283]
        and "3907 69 30 --- PET flake (chip)" in tariff[284]
        and "3907 61 90 --- Other primary form" in tariff[283]
        and "3907 69 90 --- Other primary form" in tariff[284]
        and "Styrene-butadiene rubber (SBR)" in tariff[301]
        and "4002 20 00 - Butadiene rubber" in tariff[301],
        "National splits and residual descriptions",
    )
    index = defaultdict(list)
    for pg, text in tariff.items():
        for a, b, c in re.findall(r"(?<!\d)(\d{4}) (\d\d) (\d\d)(?!\d)", text):
            index[a + b + c].append(pg)
    hits = defaultdict(list)
    for number, stems, goods, page in rows:
        candidates = {code for code in codes | current if code.startswith(tuple(stems))}
        if number == 34:
            # Other primary forms are distinct from the two flake/chip items.
            check(candidates == {"39076110", "39076190", "39076930", "39076990"}, "PET")
            candidates = {"39076110", "39076930"}
        if number == 40:
            # Other synthetic rubbers, latexes and mixtures are outside the named families.
            candidates = {k for k in candidates if k.startswith(("400211", "400219", "400220"))}
            check(len(candidates) == 6, "SBR, XSBR and BR")
        check(candidates, (G12, number))
        for code in sorted(candidates):
            check(len(set(index[code])) == 1, (STATUTE, number, code))
            hits[code].append((number, goods, page))
    check({k for k, v in hits.items() if len(v) > 1} == {"39072990"}, "polyols and PEEK")
    # Salts, narrower chemical descriptions, polymers with other grades and
    # forms, and possible XSBR or SBS classifications require identification.
    conditional = {
        "29173600",
        "29212100",
        "29221190",
        "29221200",
        "39023000",
        "39029000",
        "39071000",
        "39072910",
        "39072990",
        "39076110",
        "39076930",
        "39079120",
        "39119090",
        "40021100",
        "40021930",
        "40021990",
    }
    check(conditional <= hits.keys(), "description controls")
    for code, matches in hits.items():
        checks = [
            ref(G22, 2, "22/2026-Customs · extends 12/2026 through 15 July inclusive"),
            ref(G12, 5, "12/2026-Customs · paragraph 2 · start and original end date"),
            ref(STATUTE, index[code][0], "First Schedule · classification reference only · " + code),
        ]
        if code == "31023000":
            checks.extend(
                [
                    ref(G12, 6, "13/2026-Customs · separate AIDC exemption on ammonium nitrate"),
                    ref(G22, 3, "23/2026-Customs · AIDC extension through 15 July inclusive"),
                ]
            )
        if code in ("39076110", "39076930"):
            checks.append(ref(G45, 304, "45/2025-Customs · item 149 · polyester chips"))
        if code == "39072910":
            checks.extend(
                [
                    ref(G45, 304, "45/2025-Customs · item 150 · separate PT MEG end use"),
                    ref(G26, 23, "02/2026-Customs · item 150 extended to 31 March 2028"),
                    ref(G45, 350, "45/2025-Customs · Annexure to Table I · condition 3"),
                ]
            )
        ids = ", ".join(str(n) for n, _, _ in matches)
        goods = " or ".join(text for _, text, _ in matches)
        citation = ref(G12, matches[0][2], f"12/2026-Customs · {ids} · {goods}")
        if len(matches) > 1:
            checks.append(ref(G12, matches[1][2], "12/2026-Customs · item 30 · PEEK"))
        note = f"Temporary nil basic duty only for {goods}. Verify classification and form."
        if code in conditional:
            note += " The tariff code alone cannot establish coverage."
        kind = "conditional" if code in conditional else "confirmed_applied"
        yield code, citation, checks, note, kind


def _apply_temporary(add, by_code, ordinary, scope):
    """Preserve each existing transfer, including those effective within the relief period."""
    for code, citation, checks, note, kind in scope:
        existing = ordinary["lines"].get(code)
        if existing:
            check(
                (existing["start"], existing["category"])
                == ((NOV, "conditional") if code == "39076110" else (MAY, "confirmed_applied")),
                ("ordinary overlap", code),
            )
            if existing["start"] == MAY:
                checks.append(ref(F26, existing["page"], "Finance Act 2026 · underlying May transfer"))
        for item in by_code[code].copy():
            if (item["end"] and item["end"] <= FIRST) or RESUME <= item["start"]:
                continue
            # A later legal change within this interval must be individually reviewed.
            check(item["start"] < FIRST and item["end"] in (MAY, None, "2028-04-01"), ("overlap", code))
            if not item["end"] or item["end"] > RESUME:
                by_code[code].append({**item, "start": RESUME})
            elif existing:
                check(item["end"] == existing["start"], code)
                checks.append(ref(item["source"], item["page"], item["locator"]))
                checks.extend(item["other_refs"])
            item["end"] = FIRST
        # No surcharge assumption. Notification 13/2026 relates only to the separate cess.
        add(code, FIRST, RESUME, citation, "Nil", checks, note=note, kind=kind)


def _salts(add, act26, am, tru, old, end, correction, effective):
    """The corrigendum broadens two exemptions to the subheading. Preserve their descriptions."""
    check(
        "14/2026-Customs" in correction
        and "19th May, 2026 G.S.R. 375(E)" in correction
        and "at page 57, after line 25" in correction
        and "Notification No. 45/2025- Customs" in correction
        and "shall come into effect on the 1st day of May, 2026" in effective,
        CORRECTION,
    )
    for n in ("110A", "110B"):
        check(
            f"against S. No. {n}, for the entry in column (2), the entry “2841 90” shall be substituted"
            in correction
            and f"{n}. 2841 90 00" in am[22],
            n,
        )
    check(
        "110A. 2841 90 00 Sodium antimonate for use in manufacture of solar glass" in am[22]
        and "31st March, 2028. Nil - 3 110B." in am[22]
        and "Salts of oxometallic or peroxometallic acids of Beryllium and Rhenium Nil - -" in am[22]
        and "for tariff item 2841 90 00" in act26[111]
        and "2841 90 10 --- Ammonium metavanadate kg. 2.5% - 2841 90 90 --- Other kg. 7.5%" in act26[111],
        "284190 descriptions",
    )
    prior, line = old(G45, 110)
    check(
        line == "2841 Ammonium Metavanadate 2.5% - -"
        and "2841 90 10 2.5%" in tru[47]
        and "16. 2841 Ammonium metavanadate [S. No. 110 of TABLE I" in tru[47],
        "28419010",
    )
    split = ref(F26, 111, "Finance Act 2026 · item 10 · split of 28419000")
    add(
        "28419010",
        MAY,
        None,
        split,
        "2.5%",
        [ref(TRU, 47, "Ministry of Finance · Annex III table 2 item 16"), prior, end(110)],
    )
    add(
        "28419090",
        MAY,
        None,
        split,
        "7.5% standard or Nil for specified goods",
        [
            ref(CORRECTION, 2, "G.S.R. 375(E) · item 3 · 110A and 110B"),
            ref(G14, 57, "14/2026-Customs · effective 1 May"),
            ref(G26, 22, "02/2026-Customs · 110A and 110B"),
            ref(G45, 350, "45/2025-Customs · Annexure to Table I · condition 3"),
        ],
        kind="conditional",
        note=(
            "Check the specified beryllium or rhenium salts. Sodium antimonate for solar glass requires "
            "condition 3 and has a 31 March 2028 sunset. Review the replacement classification."
        ),
    )


def _oils(add, codes, old, tariff, change, follow):
    """Two BCD periods. Neither includes cess, surcharge, tax or valuation adjustments."""
    check(
        "31/2026-Customs G.S.R. 840(E)" in change
        and "45/2025- Customs" in change
        and "in TABLE I" in change
        and "24th day of September, 2026" in change
        and "last amended vide notification No. 25/2026-Customs" in change
        and "in TABLE I, S. No. 198 and the entries relating thereto shall be omitted" in follow[21]
        and "last amended vide notification No. 31/2026-Customs" in follow[22],
        G31,
    )
    revised = re.findall(
        r"against S. No. (\d+), in column \(4\), for the entry “([^”]+)”, the entry “([^”]+)” shall be substituted",
        change,
    )
    check([int(n) for n, _, _ in revised] == [41, 42, 46, 47, 49, 50], G31)
    stearin, exception = old(G45, 48)
    check(
        exception
        == "1511 Palm stearin, whether crude, RBD or other, having free fatty acid (FFA) 20% or more 7.5% - -",
        "Palm stearin",
    )
    for serial, before, after in revised:
        prior, line = old(G45, int(serial))
        source = ref(G31, 3, "31/2026-Customs · Table I · item " + serial)
        match = re.fullmatch(r"(\d{4} \d\d(?: \d\d)?) (All goods|Crude Palm Oil) (\S+) - -", line)
        check(match and match[3] == before, (G31, serial, line))
        stem = match[1].replace(" ", "")
        hits = sorted(k for k in codes if k.startswith(stem))
        check(len(hits) == (4 if serial == "47" else 1), (G31, hits))
        for code in hits:
            pg = 92 if code.startswith("1507") else 93
            key = f"{code[:4]} {code[4:6]} {code[6:]}"
            check(key in tariff[pg], code)
            classification = ref(STATUTE, pg, "First Schedule · classification reference only · " + code)
            for start, finish, rate, basis, other in (
                (NOV, SEP, before, prior, source),
                (SEP, None, after, source, prior),
            ):
                if code in ("15119030", "15119090"):
                    add(
                        code,
                        start,
                        finish,
                        basis,
                        f"{rate} or 7.5% under item 48",
                        [other, stearin, classification],
                        kind="conditional",
                        note="Check palm stearin and free fatty acid content. Item 48 specifies 20% or more.",
                    )
                else:
                    add(code, start, finish, basis, rate, [other, classification])


def create(evidence, ordinary, codes):
    files = {}
    for name, pin in EXTRA.items():
        path = evidence / name
        if name in (G12, G22, CORRECTION) and not path.is_file():
            path = evidence.parent / "priority-current" / name
        check(sha256(path.read_bytes()).hexdigest() == pin["sha256"], name)
        files[name] = path
    for name in (G45, G26, TRU, F25, F26, STATUTE, G31, G34):
        check(
            sha256((evidence / name).read_bytes()).hexdigest() == ordinary["sources"][name]["sha256"], name
        )
    g36 = pages(evidence / G36, 4, 6)
    g45 = pages(evidence / G45, 293, 332)
    am = pages(evidence / G26, 5, 34)
    tru = pages(evidence / TRU, 6, 49)
    act25 = pages(evidence / F25, 42, 89)
    act26 = pages(evidence / F26, 110, 120)
    sws = pages(evidence / SWS, 1, 1)[1]
    check("from the whole of the Social Welfare Surcharge" in sws and "11/2018-Customs" in sws, SWS)
    check("whole of the Social Welfare Surcharge" in g36[4] and "24th day of July, 2024" in g36[6], G36)
    check("1st day of November, 2025" in pages(evidence / G45, 456, 456)[456], G45)
    check(all("2nd day of February, 2026" in am[p] for p in (5, 30, 34)), G26)
    check("after the 30th day of April, 2026" in am[5] and "36/2024-Customs" in am[5], G26)
    omitted = {
        int(v)
        for v in re.findall(
            r"\d+", am[5].split("36/2024-Customs")[1].split("Sl. Nos.")[1].split("and entries")[0]
        )
    }
    check(omitted == {5, 6, 7, 8, 9, 10, 12, 13, 14, 21, 38, 39, *range(42, 56)}, omitted)
    check(
        "11/2018-Customs" in am[33]
        and all(
            f"“{items}” shall be inserted with effect from the 1st May, 2026" in am[33]
            for items in ("2504, 2506,", "2811 22 00,", "3801,", "2106 90 51,")
        ),
        "03/2026",
    )
    check("59. All goods falling under heading 9503." in am[33], "03/2026 toys")
    ending = {}
    for p in range(21, 31):
        for m in re.finditer(
            r"S\.?\s*No\.\s*(\d+)[^;]{5,98}omitted with effect from the 1st day of May, 2026", am[p]
        ):
            ending[int(m[1])] = p
    check(len(ending) == 49, "02/2026")
    head = r"^.*?3\(i\)\].{0,35}? "
    table36 = serials(g36, 55, "1. 2504", head)
    table45 = serials(g45, 329, "1. ", head)
    # References in Annex III are in order, including rows broken across pages.
    # Locate the printed old item independently from its new statutory amount.
    concordance = [
        (int(n), G36 if doc == "36/2024" else G45, p)
        for p in range(40, 46)
        for n, doc in re.findall(r"\[S\. No\. ([\d]+) .*?notification No\. (36/2024|45/2025)", tru[p])
    ]
    check(len(concordance) == 54 and len(set(concordance)) == 54, "Annex III Table 1")
    for p, number in ((47, 67), (49, 165)):
        check(f"S. No. {number} of TABLE I" in tru[p], p)

    by_code = defaultdict(list)
    reason = (
        "Use only for the stated goods. Check classification, conditions and more favourable alternatives."
    )

    def add(
        code,
        start,
        end,
        source,
        amount,
        refs,
        *,
        note=reason,
        kind="confirmed_applied",
        removal=None,
        exempt=False,
    ):
        pct = None
        if kind == "confirmed_applied":
            pct = 0 if amount in ("Nil", "Free") else float(amount.removesuffix("%"))
        item = {
            **source,
            "start": start,
            "end": end,
            "category": kind,
            "general_pct": pct,
            "standard_text": amount,
            "reason": note,
            "confirmation": refs[0] if refs else None,
            "other_refs": refs[1:],
            "waiver": exempt,
        }
        if removal:
            item.update(removal)
        by_code[code].append(item)

    def later(n):
        return ref(G26, ending[n], f"02/2026-Customs · item {n} ends 30 April 2026")

    close36 = ref(G26, 5, "01/2026-Customs · 6 · exemption changes")

    def old(doc, number):
        page, line = (table36 if doc == G36 else table45)[number]
        name = "36/2024" if doc == G36 else "45/2025"
        return ref(doc, page, f"{name}-Customs · item {number}"), line

    def norm(text):
        return text.lower().replace(" ", "").replace("metric", "").replace("-", "")

    transfers = Counter()
    for code, item in ordinary["lines"].items():
        if item["start"] != MAY:
            continue
        c = item["confirmation"]
        if c["table"] == 1:
            n, doc, pg = concordance[c["serial"] - 1]
        else:
            n, doc, pg = {12: (67, G45, 47), 27: (165, G45, 49)}[c["serial"]]
        first, line = old(doc, n)
        if doc == G36:
            check(
                n not in omitted and code.startswith(re.sub(r"^280490 00", "28049000", line).split()[0]),
                (code, n),
            )
        else:
            check(
                n in ending
                and (
                    n == 115
                    and code == "38089330"
                    and "Gibberellic acid" in line
                    or any(
                        code.startswith(scope)
                        for scope in re.findall(r"(?<!\d)\d{4,8}(?!\d)", line.replace(" ", ""))
                    )
                ),
                (code, n, line),
            )
        checked = [
            ref(TRU, pg, f"Ministry of Finance · Annex III · table {c['table']} · {c['serial']}"),
            close36 if doc == G36 else later(n),
        ]
        existing = c["printed"]

        check(norm(existing) in norm(line), (n, code, line, existing))
        kind = item["category"]
        note = reason
        if n in (165, 67) and doc == G45:
            kind = "conditional"
            note = (
                "Check the document description. The 10% exemption excludes kites. The later item split is not retroactive."
                if n == 165
                else "Check whether alcoholic preparations fall outside the ordinary exemption before comparing."
            )
        add(
            code,
            JUL if doc == G36 else NOV,
            MAY,
            first,
            existing,
            checked,
            note=note,
            kind=kind,
            exempt=doc == G36,
        )
        transfers[doc, n] += 1
    check(len(transfers) == 56 and sum(transfers.values()) == 131, transfers)

    # The February notice ended 22 no-longer-needed entries. The Ministry
    # records that these already carried nil rates in the First Schedule.
    keep = {int(k) for k in re.findall(r"(?:^| )\d+\. (\d+) ", tru[38].split("TABLE 6")[-1])}
    check(keep == omitted - {21, 38, 39, 55}, "Table 6 continuations")
    for n in sorted(keep):
        before, line = old(G36, n)
        stem = line.split()[0]
        check(line.endswith(" Nil") and stem.isdigit(), n)
        # The broader 2617 heading includes ores other than antimony.
        if n == 14:
            stem = "26171000"
        later_note = ref(TRU, 38, "Ministry of Finance · Annex II Table 6 · continuation of item " + str(n))
        for c in sorted({c for c in codes if c.startswith(stem)} | ({stem} if len(stem) == 8 else set())):
            add(c, JUL, FEB, before, "Nil", [close36, later_note], exempt=True)
            if c == "26151000":
                add(c, FEB, MAY, later_note, "Free", [close36, before])
            else:
                add(c, FEB, None, later_note, "Free", [close36, before])

    potassium, row = old(G36, 21)
    check(row == "28152000 Potassium hydroxide Nil" and "increased from Nil to 7.5%" in tru[8], "28152000")
    fifty = ref(TRU, 8, "Ministry of Finance · Chapter 28 · potassium hydroxide")
    add("28152000", JUL, FEB, potassium, "Nil", [close36, fifty], exempt=True)
    add("28152000", FEB, None, fifty, "7.5%", [close36, potassium])
    for n, pg, serial, subject, hs in [
        (38, 22, "110B", "Salts of oxometallic", "28419000"),
        (39, 22, "111A", "Compounds, inorganic or organic", "2846"),
        (55, 25, "226A", "Unwrought", "81129200"),
    ]:
        prior, source_row = old(G36, n)
        check(
            subject in source_row
            and source_row.endswith(" Nil")
            and re.search(serial + r"\..*?" + subject + r".*?Nil - -", am[pg]),
            n,
        )
        updated = ref(G26, pg, "02/2026-Customs · item " + serial)
        turn = ref(TRU, 18 if n == 55 else 8, "Ministry of Finance · transfer of item " + str(n))
        for c in sorted(k for k in codes if k.startswith(hs)):
            restricted = c in {"28419000", "81129200", "28469090"}
            warning = {
                "81129200": "Check the listed metals, physical form and national code. Nil treatment covers only the specified materials.",
                "28469090": "Check whether this is a compound of a rare earth metal. Review yttrium and scandium compounds separately.",
                "28419000": "Only the specified salts are covered. Also check the 2026 solar glass end-use exemption and any classification split.",
            }.get(c, reason)
            kind = "conditional" if restricted else "confirmed_applied"
            add(c, JUL, FEB, prior, "Nil", [close36, turn], note=warning, kind=kind, exempt=True)
            add(c, FEB, MAY if n == 38 else None, updated, "Nil", [turn, prior], note=warning, kind=kind)
    check("84A. 2612 20 00 Monazite Nil" in am[21], "26122000")
    add(
        "26122000",
        FEB,
        None,
        ref(G26, 21, "02/2026-Customs · 84A"),
        "Nil",
        [ref(TRU, 7, "Ministry of Finance · Chapter 26")],
        kind="conditional",
        note="Only monazite has the cited exemption. Confirm the exact thorium ore or concentrate.",
    )
    # Hafnium was described under 261590 in the Ministry papers, but the
    # Schedule itself places the new item in 261510. No automatic concordance.
    check("2615 10 10 --- Hafnium" in act26[111] and "2615 90 Hafnium" in tru[47], "Hafnium")
    for c in ("26151010", "26151090"):
        add(
            c,
            MAY,
            None,
            ref(F26, 111, "Finance Act 2026 · Chapter 26 · new items"),
            "Free",
            [ref(TRU, 47, "Annex III Table 2 · item 15")],
            note="Check the new code and agreement counterpart. No substitution from an older classification.",
        )
    check(
        "2106 90 51" in act26[110] and "2106 90 59" in act26[110] and "4823 90 40" in act26[114],
        "Description splits",
    )
    add(
        "21069050",
        MAY,
        None,
        ref(F26, 110, "Finance Act 2026 · Chapter 21"),
        None,
        [ref(TRU, 47, "Annex III Table 2 · item 12")],
        kind="obsolete",
        removal={"successors": ["21069051", "21069059"]},
        note="The earlier beverage-preparation item split by description. Check strength and use.",
    )
    for c, rate, pg, t in [
        ("21069051", "150%", 110, 47),
        ("21069059", "50%", 110, 47),
        ("48239040", "20%", 114, 49),
    ]:
        add(
            c,
            MAY,
            None,
            ref(F26, pg, "Finance Act 2026 · new tariff item " + c),
            rate,
            [ref(TRU, t, "Annex III Table 2 · new item")],
        )

    check("1st May, 2025" in act25[42] and "Third Schedule" in act25[42], F25)
    for n, hs, pg, method, actp, rate in (
        (137, ("38229090",), 23, 12, 88, "10%"),
        (217, ("73181500", "73181600", "73182990"), 24, 16, 89, "15%"),
    ):
        before, line = old(G45, n)
        check(
            f"All goods {rate}" in line
            and f"S. No. {n} and the entries relating thereto shall be omitted;" in am[pg]
            and f"S.No. {n}" in tru[method]
            and "shall continue vide the First Schedule" in tru[method],
            n,
        )
        for hs8 in hs:
            stem = "382290" if n == 137 else hs8
            check(
                hs8 in line.replace(" ", "")
                and re.search(stem + r".{0,163}“" + rate + "”", act25[actp].replace(" ", "")),
                hs8,
            )
            finance = ref(F25, actp, "Finance Act 2025 · s 103(b) and Third Schedule")
            follow = ref(TRU, method, "Ministry of Finance · continuing duty on " + hs8)
            close = ref(G26, pg, f"02/2026-Customs · item {n} omitted on 2 February 2026")
            add(hs8, NOV, FEB, before, rate, [finance, close, follow])
            add(hs8, FEB, None, finance, rate, [follow, close, before])

    waivers = {}
    for c in sorted(set(codes) | {"21069051"}):
        if c.startswith(("2504", "2506", "3801", "9503")) or c in ("28112200", "21069051"):
            waivers[c] = {
                "start": FEB if c.startswith("9503") else MAY,
                "source": ref(G26, 33, "03/2026-Customs · amendments to 11/2018"),
                "original": ref(SWS, 1, "11/2018-Customs · SWS exemption"),
            }
    for c, periods in by_code.items():
        periods.sort(key=lambda x: x["start"])
        check(all(a["end"] and a["end"] <= b["start"] for a, b in zip(periods, periods[1:])), c)
        existing = ordinary["lines"].get(c)
        if existing:
            check(periods[-1]["end"] == existing["start"], c)
    # Only after all ordinary transfer and expiry checks have passed, apply
    # temporary relief over those periods. The statutory pack remains unchanged.
    effective = pages(evidence / F26, 77, 77)[77]
    check(
        "152. In the Customs Tariff Act" in effective
        and "with effect from the 1st day of May, 2026" in effective
        and "(i) the Fourth Schedule; and (ii) the Fifth Schedule" in effective,
        F26,
    )
    condition = pages(evidence / G45, 350, 350)[350]
    check(
        "ANNEXURE to TABLE I" in condition
        and "3. If the importer follows the procedure set out in the Customs (Import of Goods at Concessional "
        "Rate of Duty or for Specified End Use) Rules, 2022."
        in condition,
        (G45, "condition 3"),
    )
    _salts(
        add,
        act26,
        am,
        tru,
        old,
        later,
        pages(files[CORRECTION], 2, 2)[2],
        pages(files[G14], 57, 57)[57],
    )
    _oils(
        add,
        codes,
        old,
        pages(evidence / STATUTE, 92, 93),
        pages(evidence / G31, 3, 3)[3],
        pages(evidence / G34, 21, 22),
    )
    # Account for the parallel end-use routes without presuming they apply.
    for n, subjects, task in (
        (146, ("39021000", "39023000", "39029000"), "capacitor grade plastic film"),
        (150, ("39072910",), "spandex yarn"),
    ):
        prior, line = old(G45, n)
        check(
            task in line
            and "31st March, 2026 Nil - 3" in line
            and f"against S. No. {n}, in column (3), in the proviso, for the figures, letters and word "
            "“31st March, 2026”, the figures, letters and word “31st March, 2028” shall be substituted"
            in am[23],
            (n, task),
        )
        for code in subjects:
            check(code.startswith(line.split()[0]), (code, line))
            add(
                code,
                NOV,
                "2028-04-01",
                prior,
                "Nil only under specified conditions",
                [
                    ref(G26, 23, f"02/2026-Customs · item {n} extended through 31 March 2028"),
                    ref(G45, 350, "45/2025-Customs · Annexure to Table I · condition 3"),
                ],
                kind="conditional",
                note=f"Verify the specified material, its use in manufacturing {task} and condition 3.",
            )
    chips, line = old(G45, 149)
    check(line == "3907 Polyester chips 5% - -", line)
    check(ordinary["lines"]["39076110"]["category"] == "conditional", "PET counterpart")
    add(
        "39076930",
        NOV,
        None,
        chips,
        "5% for polyester chips under heading 3907",
        [ref(STATUTE, 284, "First Schedule · 39076930 · PET flake (chip)")],
        kind="conditional",
        note="Verify flake versus chip and coverage by item 149. Confirm the exact form before comparing.",
    )
    rows = _temporary_table(pages(files[G12], 3, 6), pages(files[G22], 2, 3))
    scope = list(_temporary_scope(rows, pages(evidence / STATUTE, 161, 301), codes))
    check(
        Counter(item[-1] for item in scope) == {"confirmed_applied": 54, "conditional": 16},
        "temporary classifications",
    )
    _apply_temporary(add, by_code, ordinary, scope)
    for code, periods in by_code.items():
        periods.sort(key=lambda x: x["start"])
        check(all(not item["end"] or item["start"] < item["end"] for item in periods), code)
        check(all(a["end"] and a["end"] <= b["start"] for a, b in zip(periods, periods[1:])), code)
    return {
        "sources": EXTRA,
        "lines": dict(by_code),
        "waivers": waivers,
        "coverage": {
            "lines": len(by_code),
            "entries": sum(map(len, by_code.values())),
            "transfers": sum(transfers.values()),
            "exemptions": len(waivers),
        },
    }
